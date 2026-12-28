package com.ruoyi.web.controller.drilling;

import java.util.*;
import com.alibaba.fastjson.JSON;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import static org.junit.jupiter.api.Assertions.*;

class BuiltinAttitudeServiceTest {
  static class ReadOnlyDb extends JdbcTemplate {
    List<Map<String,Object>> bha=List.of();
    List<Map<String,Object>> mwd=List.of();
    final List<Map<String,Object>> design=List.of(Map.of("md",0,"inclination",0,"azimuth",20,"north",100,"east",200,"tvd",0));
    @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
      if(sql.contains("FROM drilling_mwd_measurement"))return mwd;
      if(sql.startsWith("SELECT record_id,record_json FROM")){
        if(sql.contains("drilling_bha_run")){
          var rows=new ArrayList<Map<String,Object>>();long id=1;
          for(var row:bha)rows.add(Map.of("record_id",id++,"record_json",row.get("record_json")));
          return rows;
        }
        return List.of();
      }
      if(sql.contains("FROM drilling_file_data_source"))return List.of();
      assertTrue(sql.contains("trajectory_kind='DESIGN'"));
      assertArrayEquals(new Object[]{12L},args);
      return design;
    }
  }
  static class CapturingEngine extends NativeEngineSupport {
    String endpoint;Map<String,Object> input;java.time.Duration timeout;
    CapturingEngine(){super(new JdbcTemplate());}
    @Override @SuppressWarnings("unchecked") public Map<String,Object> json(String path,Object body){
      endpoint=path;input=(Map<String,Object>)body;return Map.of("model_version","att_t2_des_v1");
    }
    @Override public Map<String,Object> json(String path,Object body,java.time.Duration timeout){this.timeout=timeout;return json(path,body);}
  }
  static List<Map<String,Object>> stations(){
    var result=new ArrayList<Map<String,Object>>();
    for(int i=0;i<4;i++)result.add(new LinkedHashMap<>(Map.of("md",i*30,"inclination",10,"azimuth",20,"north",100,"east",200,"tvd",i*29)));
    return result;
  }
  @Test void committedGeometryUsesSystemNamesAndCurrentDesign(){
    var db=new ReadOnlyDb();var engine=new CapturingEngine();var service=new BuiltinAttitudeService(db,engine);var rows=stations();
    var result=service.infer(12L,rows,Map.of("predictionStep",28,"sensorOffsetM",10),Map.of());
    assertEquals("/prediction/attitude/infer",engine.endpoint);
    assertSame(rows,engine.input.get("stations"));assertSame(db.design,engine.input.get("design_stations"));
    assertEquals(28.,((Map<?,?>)engine.input.get("prediction_windows")).get("trend_length_m"));
    assertEquals(12L,engine.input.get("wellbore_id"));assertEquals(10,engine.input.get("sensor_offset_m"));assertEquals(28.,engine.input.get("prediction_step"));
    assertNotSame(rows.get(3),engine.input.get("current_pose"));
    assertEquals("att_t2_des_v1",result.get("model_version"));
  }
  @Test void sensorOffsetComesFromTheStoredBhaRunUnlessSetManually(){
    var db=new ReadOnlyDb();db.bha=List.of(Map.of("record_json","{\"from_md\":0,\"to_md\":50,\"sensor_offset_m\":8}"),Map.of("record_json","{\"from_md\":50,\"to_md\":500,\"sensor_offset_m\":12.5}"));
    var engine=new CapturingEngine();var service=new BuiltinAttitudeService(db,engine);
    service.infer(12L,stations(),Map.of("sensorOffsetM",10),Map.of());
    assertEquals(12.5,engine.input.get("sensor_offset_m"));assertEquals(12.5,((Map<?,?>)engine.input.get("prediction_windows")).get("zero_length_m"));
    service.infer(12L,stations(),Map.of("sensorOffsetM",9,"sensorOffsetSource","MANUAL"),Map.of());
    assertEquals(9,engine.input.get("sensor_offset_m"));
  }
  @Test void onlineInputUsesActualBhaMwdChannelsAndWobRpmModeDetection(){
    var db=new ReadOnlyDb();
    db.bha=List.of(
      Map.of("record_json",JSON.toJSONString(Map.of("from_md",0,"to_md",100,"combination_no","DESIGN-1","data_role","DESIGN"))),
      Map.of("record_json",JSON.toJSONString(Map.of("from_md",0,"to_md",100,"combination_no","ACTUAL-1","data_role","ACTUAL","sensor_offset_m",10,
          "components",List.of(Map.of("name","PDC","outer_diameter_mm",215.9,"inner_diameter_mm",100,"length_m",1.2)))))
    );
    db.mwd=List.of(
      Map.of("md",80,"values_json",Map.of("toolface_deg",45,"weight_on_bit",20,"rotary_speed",0,"flow_rate",30,"pump_pressure",10)),
      Map.of("md",90,"values_json",Map.of("toolface_deg",50,"wob",20,"rpm",60,"flow_rate",31,"standpipe_pressure",11))
    );
    var engine=new CapturingEngine();new BuiltinAttitudeService(db,engine).infer(12L,stations(),Map.of(),Map.of());
    var bha=(List<?>)engine.input.get("bha_runs");assertEquals(1,bha.size());assertEquals("ACTUAL-1",((Map<?,?>)bha.get(0)).get("bha_id"));
    var parameters=(List<?>)engine.input.get("drilling_parameters");assertEquals(2,parameters.size());assertEquals(20.,((Number)((Map<?,?>)parameters.get(0)).get("wob")).doubleValue());
    var segments=(List<?>)engine.input.get("segs");assertEquals("slide",((Map<?,?>)segments.get(0)).get("mode"));assertEquals("rotary",((Map<?,?>)segments.get(1)).get("mode"));
    assertEquals("SYSTEM_DATABASE",engine.input.get("engineering_data_source"));
  }

  @Test void automaticTrainingRequiresBothConfiguredSwitches(){
    var engine=new CapturingEngine();var service=new BuiltinAttitudeService(new ReadOnlyDb(),engine);
    service.infer(12L,stations(),Map.of("autoIncrementalTraining",true),Map.of("automation",Map.of("trainingEnabled",false)));
    assertEquals(false,engine.input.get("auto_incremental_training"));
    service.infer(12L,stations(),Map.of("autoIncrementalTraining",false),Map.of());
    assertEquals(false,engine.input.get("auto_incremental_training"));
    service.infer(12L,stations(),Map.of("autoIncrementalTraining",true,"minimumNewSamples",20,"trainingIntervalSeconds",600),Map.of());
    assertEquals(true,engine.input.get("auto_incremental_training"));
    assertEquals(20,((Map<?,?>)engine.input.get("training_policy")).get("minimumNewSamples"));
    assertEquals(600,((Map<?,?>)engine.input.get("training_policy")).get("intervalSeconds"));
  }
  @Test void automaticTrainingDefaultsToTenThousandNewSamples(){
    var engine=new CapturingEngine();var service=new BuiltinAttitudeService(new ReadOnlyDb(),engine);
    service.infer(12L,stations(),Map.of("autoIncrementalTraining",true),Map.of("automation",Map.of("trainingEnabled",true)));
    assertEquals(10000,((Map<?,?>)engine.input.get("training_policy")).get("minimumNewSamples"));
  }
  @Test void missingMeasuredHistoryIsRejectedBeforeEngineCall(){
    var engine=new CapturingEngine();var service=new BuiltinAttitudeService(new ReadOnlyDb(),engine);
    assertThrows(IllegalArgumentException.class,()->service.infer(12L,List.of(),Map.of(),Map.of()));
    assertNull(engine.endpoint);
  }
  @Test void configuredInferenceDeadlineIsForwarded(){
    var engine=new CapturingEngine();var service=new BuiltinAttitudeService(new ReadOnlyDb(),engine);
    service.infer(12L,stations(),Map.of("timeoutSeconds",1),Map.of());
    assertEquals(java.time.Duration.ofSeconds(1),engine.timeout);
    assertThrows(IllegalArgumentException.class,()->service.infer(12L,stations(),Map.of("timeoutSeconds",0),Map.of()));
  }
}
