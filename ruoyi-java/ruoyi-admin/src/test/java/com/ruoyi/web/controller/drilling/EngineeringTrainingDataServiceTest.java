package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import com.alibaba.fastjson.JSON;
import com.ruoyi.common.utils.spring.SpringUtils;
import com.ruoyi.framework.security.DrillingDataScope;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.support.DefaultListableBeanFactory;
import org.springframework.jdbc.core.JdbcTemplate;

class EngineeringTrainingDataServiceTest {
  @Test void circularArcPositionsAndAttitudesAgreeWithAnalyticQuarterCircle() {
    var a=station(0,0,90,1000,2000,0);
    var b=station(60,60,90,1000,2000,0);
    var p=EngineeringTrainingDataService.interpolate(a,b,30);
    double radius=60/Math.toRadians(60);
    assertEquals(30,n(p,"inclination"),1e-10);assertEquals(90,n(p,"azimuth"),1e-10);
    assertEquals(1000,n(p,"north"),1e-10);
    assertEquals(2000+radius*(1-Math.cos(Math.toRadians(30))),n(p,"east"),1e-9);
    assertEquals(radius*Math.sin(Math.toRadians(30)),n(p,"tvd"),1e-9);
  }

  @Test void azimuthWrapAndStraightSectionsDoNotFabricateToolface() {
    var a=station(0,60,350,0,0,0);var b=station(10,60,10,0,0,0);
    var p=EngineeringTrainingDataService.interpolate(a,b,5);
    assertTrue(n(p,"azimuth")<1e-8||n(p,"azimuth")>360-1e-8);
    assertTrue(n(p,"inclination")<60,"球面方向的中间井斜不应使用线性插值");
    assertNull(EngineeringTrainingDataService.toolface(a,a));
    assertEquals(0,EngineeringTrainingDataService.toolface(a,station(1,65,350,0,0,0)),1e-8);
    assertEquals(180,EngineeringTrainingDataService.toolface(a,station(1,55,350,0,0,0)),1e-8);
    assertThrows(IllegalArgumentException.class,()->EngineeringTrainingDataService.interpolate(station(0,0,0,0,0,0),station(1,180,0,0,0,0),.5));
  }

  @Test void missingEngineeringItemsRemainNullAndUsableAndCoordinatesAreRelativeToWellhead() throws Exception {
    withScope(()->{
      var db=new Fixture();var data=db.service().generate(1L,7L);var rows=rows(data);
      assertEquals("READY_WITH_GAPS",data.get("status"));assertEquals(11,rows.size());assertEquals(11,data.get("valid_total"));assertEquals(11,data.get("null_total"));
      assertEquals(0,n(rows.get(0),"north"));assertEquals(0,n(rows.get(0),"east"));assertEquals(0,n(rows.get(0),"horizontal_displacement"));
      assertNull(rows.get(0).get("toolface_deg"));
      assertTrue(rows.stream().allMatch(r->Boolean.TRUE.equals(r.get("training_eligible"))));assertNull(rows.get(0).get("mud_density"));assertNull(rows.get(0).get("drilling_mode"));
      assertEquals(9,db.sourceReads,"只读取正式业务表，不查询来源文件JSON");
    });
  }

  @Test void currentEngineeringRevisionProducesCompleteOneMetreRecordsWithoutWriting() throws Exception {
    withScope(()->{
      var db=new Fixture();db.current=completeEquipment();var data=db.service().generate(1L,7L);
      assertEquals("READY",data.get("status"));assertEquals(11,data.get("valid_total"));
      for(var row:rows(data)){
        assertEquals("COMPOSITE",row.get("drilling_mode"));assertEquals(60,n(row,"drilling_speed"));
        assertEquals("泥岩",row.get("lithology"));assertEquals(0,n(row,"rheology_3rpm"));
        assertEquals("LZ185",row.get("motor_model"));assertEquals(10,n(row,"zero_length_m"));
        assertEquals("VALID",row.get("cleaning_status"));
      }
    });
  }

  @Test void intervalAssociationUsesDailyFootageAndFormationBoundariesRatherThanNearestBottom() throws Exception {
    withScope(()->{
      var db=new Fixture();db.current=completeEquipment();
      db.current.put("drilling_logs",List.of(log(4,4,"滑动钻进",0),log(10,6,"复合钻进",60)));
      db.current.put("drilling_time",List.of(time(0,0),time(4,0),time(5,60),time(10,60)));
      db.current.put("formations",List.of(Map.of("base_md",4,"thickness_m",4,"formation","上层"),Map.of("base_md",10,"thickness_m",6,"formation","下层")));
      var rows=rows(db.service().generate(1L,7L));
      assertEquals("SLIDING",rows.get(4).get("drilling_mode"));assertEquals("L",rows.get(4).get("drilling_speed"));
      assertEquals("COMPOSITE",rows.get(5).get("drilling_mode"));assertEquals("上层",rows.get(4).get("formation_description"));assertEquals("下层",rows.get(5).get("formation_description"));
      db.current.put("mud_performance",List.of(mud(4),mud(6)));
      rows=rows(db.service().generate(1L,7L));
      assertNull(rows.get(3).get("mud_density"));assertNotNull(rows.get(5).get("mud_density"));assertNull(rows.get(7).get("mud_density"));
    });
  }

  @Test void drillingModeUsesActualWobAndRpmThresholds() {
    assertEquals("SLIDING",EngineeringTrainingDataService.mode(Map.of("wob",20,"rpm",0)));
    assertEquals("SLIDING",EngineeringTrainingDataService.mode(Map.of("weight_on_bit",20,"drilling_speed",4)));
    assertEquals("COMPOSITE",EngineeringTrainingDataService.mode(Map.of("wob",20,"rpm",5.1)));
    assertEquals("",EngineeringTrainingDataService.mode(Map.of("wob",20,"rpm",5)));
    assertEquals("",EngineeringTrainingDataService.mode(Map.of("wob",0,"rpm",2)));
    assertEquals("",EngineeringTrainingDataService.mode(Map.of("wob",20)));
  }

  @Test void contradictorySourcesAndMixedWorkModesAreExcluded() throws Exception {
    withScope(()->{
      var db=new Fixture();db.current=completeEquipment();
      db.current.put("drilling_time",List.of(time(0,120),time(10,120)));
      var data=db.service().generate(1L,7L);assertEquals(0,data.get("valid_total"));
      assertEquals("CONFLICT",rows(data).get(5).get("cleaning_status"));
      assertEquals("",EngineeringTrainingDataService.mode(Map.of("work_summary","滑动钻进后复合钻进","drilling_mode","SLIDING")));
      assertEquals("COMPOSITE",EngineeringTrainingDataService.mode(Map.of("work_summary","钻井","wob",50,"rpm",50)));
      assertEquals("",EngineeringTrainingDataService.mode(Map.of("work_summary","起下钻","rpm",50)));
    });
  }

  @Test void sourceTablesAreDeduplicatedAndCurrentExplicitEmptyRevisionIsRespected() throws Exception {
    withScope(()->{
      var db=new Fixture();db.sourceTables=completeEquipment();db.duplicateSource=true;
      var data=db.service().generate(1L,7L);assertEquals(11,data.get("valid_total"));
      assertEquals(1,SourceRegistryController.obj(data.get("sources")).get("motors"));
      db.current=Map.of("motors",List.of());data=db.service().generate(1L,7L);
      assertEquals(11,data.get("valid_total"));assertNull(rows(data).get(5).get("motor_type"));
    });
  }

  @Test void sourceConflictIsExcludedFromTrainingAndNewDepthsAreKept() throws Exception {
    withScope(()->{
      var db=new Fixture();db.current=completeEquipment();db.sourceTables=Map.of("drilling_time",List.of(time(0,120),time(10,120)));
      var data=db.service().generate(1L,7L);assertEquals(0,data.get("valid_total"));
      assertTrue(rows(data).stream().allMatch(r->"CONFLICT".equals(r.get("cleaning_status"))));
    });
  }

  @Test void designOnlyBoreReturnsAnExpectedEmptyStateAndInvalidSurveysAreRejected() throws Exception {
    withScope(()->{
      var db=new Fixture();db.hasActual=false;
      var data=db.service().generate(1L,7L);assertEquals("INSUFFICIENT_SURVEY",data.get("status"));assertEquals(0,data.get("total"));assertEquals(0,db.sourceReads);
      db.hasActual=true;db.stations=List.of(station(0,0,0,0,0,0),station(0,5,0,0,0,0));
      assertThrows(IllegalArgumentException.class,()->db.service().generate(1L,7L));
    });
  }

  private static Map<String,Object> station(double md,double inc,double azi,double n,double e,double tvd){return Map.of("md",md,"inclination",inc,"azimuth",azi,"north",n,"east",e,"tvd",tvd);}
  private static Map<String,Object> log(int depth,int footage,String work,int rpm){return Map.of("hole_depth_md",depth,"daily_footage_m",footage,"work_summary",work,"rpm",rpm,"wob",50,"flow_rate",30,"standpipe_pressure",10);}
  private static Map<String,Object> time(int md,int rpm){return Map.of("md",md,"rpm",rpm,"wob",50,"flow_rate",30,"standpipe_pressure",10,"lithology","泥岩");}
  private static Map<String,Object> mud(int md){var row=new LinkedHashMap<String,Object>();row.put("sample_md",md);row.put("mud_density",1.1);row.put("funnel_viscosity_s",35);row.put("sand_content_pct",0);row.put("ph",8);row.put("rheology_3rpm",0);row.put("rheology_300rpm",20);row.put("rheology_600rpm",40);row.put("fluid_loss_ml",5);row.put("filter_cake_mm",.2);return row;}
  private static Map<String,Object> completeEquipment(){
    var tables=new LinkedHashMap<String,Object>();tables.put("bha_runs",List.of(Map.of("from_md",0,"to_md",10,"sensor_offset_m",10)));
    tables.put("motors",List.of(Map.of("from_md",0,"to_md",10,"motor_type","螺杆","outer_diameter_mm",185,"bend_angle_deg",1.25,"model","LZ185","total_length_m",8)));
    tables.put("drilling_logs",List.of(log(10,10,"复合钻进",60)));tables.put("drilling_time",List.of(time(0,60),time(10,60)));
    tables.put("mud_performance",List.of(mud(0),mud(10)));tables.put("formations",List.of(Map.of("base_md",10,"thickness_m",10,"formation","测试层")));return tables;
  }
  private static List<Map<String,Object>> rows(Map<String,Object> data){return ((List<?>)data.get("rows")).stream().map(SourceRegistryController::obj).toList();}
  private static double n(Map<String,Object> row,String key){return ((Number)row.get(key)).doubleValue();}
  private static class Fixture extends JdbcTemplate {
    Map<String,Object> current=Map.of(),sourceTables=Map.of();boolean hasActual=true,duplicateSource=false;int sourceReads;
    List<Map<String,Object>> stations=List.of(station(0,30,90,1000,2000,0),station(10,30,90,1000,2005,Math.sqrt(75)));
    EngineeringTrainingDataService service(){return new EngineeringTrainingDataService(new SourceRegistrySupport(this));}
    @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
      if(sql.contains("FROM drilling_wellbore"))return List.of(Map.of("well_id",3,"reference_json",JSON.toJSONString(Map.of("engineering_equipment",current)),"wellhead_n",1000,"wellhead_e",2000));
      if(sql.contains("FROM drilling_trajectory_head"))return hasActual?List.of(Map.of("survey_version_id",99,"reference_json","{}")):List.of();
      if(sql.contains("FROM drilling_trajectory_station")){assertEquals(99L,args[0]);return stations;}
      if(sql.startsWith("SELECT record_id,record_json FROM ")){
        sourceReads++;
        String table=sql.split(" ")[3];String group=EngineeringBusinessStore.TABLES.entrySet().stream().filter(e->e.getValue().equals(table)).findFirst().orElseThrow().getKey();
        var formal=EngineeringEquipmentMerge.merge(List.of(Map.of("source_id",5,"engineering_tables",sourceTables)),Map.of("engineering_equipment",current));
        var values=(List<?>)formal.get(group);return java.util.stream.IntStream.range(0,values.size()).mapToObj(i->Map.<String,Object>of("record_id",(long)i+1,"record_json",JSON.toJSONString(values.get(i)))).toList();
      }
      if(sql.contains("FROM drilling_file_data_source"))return List.of();
      throw new AssertionError(sql);
    }
    @Override public int update(String sql,Object... args){throw new AssertionError("生成训练数据不得写入业务数据库");}
  }
  private static void withScope(Runnable body) throws Exception {
    var field=SpringUtils.class.getDeclaredField("beanFactory");field.setAccessible(true);var before=field.get(null);
    var factory=new DefaultListableBeanFactory();factory.registerSingleton("scope",new DrillingDataScope(new JdbcTemplate(),null){@Override public void requireAccess(Long id){assertEquals(1L,id);}});
    new SpringUtils().postProcessBeanFactory(factory);try{body.run();}finally{field.set(null,before);}
  }
}
