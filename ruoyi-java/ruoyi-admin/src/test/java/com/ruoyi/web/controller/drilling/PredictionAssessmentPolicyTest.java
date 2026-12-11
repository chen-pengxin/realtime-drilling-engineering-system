package com.ruoyi.web.controller.drilling;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import static org.junit.jupiter.api.Assertions.*;

class PredictionAssessmentPolicyTest {
 @Test void windows_and_planes_use_independent_global_configuration(){
  var prediction=new LinkedHashMap<String,Object>(Map.of("sensorOffsetM",10,"trajectoryAssessment",Map.of("rodLengthM",9,"controlRods",2,"trendRods",5,"planes",Map.of("horizontal",Map.of("enabled",true,"thresholdM",12),"normal",Map.of("enabled",false)))));
  assertEquals(45.,PredictionAssessmentPolicy.trendLength(prediction));
  assertEquals(List.of(0.,9.,18.,27.,36.,45.),PredictionAssessmentPolicy.horizons(prediction));
  assertEquals(10.,PredictionAssessmentPolicy.windows(prediction).get("zero_length_m"));
  assertEquals(Map.of("enabled",true,"threshold_m",12.),ReplanningDeviationPolicy.planes(Map.of("deviation",SourceRegistryController.obj(prediction.get("trajectoryAssessment")))).get("horizontal"));
  assertEquals(false,((Map<?,?>)ReplanningDeviationPolicy.planes(Map.of("deviation",SourceRegistryController.obj(prediction.get("trajectoryAssessment")))).get("normal")).get("enabled"));
  assertEquals(5.,((Map<?,?>)ReplanningDeviationPolicy.planes(Map.of()).get("normal")).get("threshold_m"));
 }
 @Test void trend_defaults_to_28_metres_and_unitless_rod_settings_keep_their_length(){
  assertEquals(List.of(0.,9.,18.,27.,28.),PredictionAssessmentPolicy.horizons(Map.of()));
  for(var rods:List.of(Map.<String,Object>of("trendRods",5),Map.<String,Object>of("rodLengthM",9,"trendRods",5))){
   assertEquals(45.,PredictionAssessmentPolicy.trendLength(Map.of("trajectoryAssessment",rods)));
   var merged=DrillingAlgorithmDefaults.merged(Map.of("prediction",Map.of("trajectoryAssessment",rods)));
   assertEquals(45.,PredictionAssessmentPolicy.trendLength(SourceRegistryController.obj(merged.get("prediction"))));
  }
  assertEquals(28.,PredictionAssessmentPolicy.trendLength(SourceRegistryController.obj(DrillingAlgorithmDefaults.merged(null).get("prediction"))));
 }
 @Test void invalid_windows_and_thresholds_are_rejected_before_saving(){
  for(var settings:List.of(Map.of("controlRods",5,"trendRods",2),Map.of("rodLengthM",30,"trendRods",100),Map.of("planes",Map.of("normal",Map.of("thresholdM",0))),Map.of("planes",Map.of("horizontal",Map.of("enabled","false")))))
   assertThrows(IllegalArgumentException.class,()->{PredictionAssessmentPolicy.validate(Map.of("trajectoryAssessment",settings));ReplanningDeviationPolicy.planes(Map.of("deviation",settings));});
 }
 @Test void network_uses_the_same_model_curve_and_interpolated_np_endpoint(){
  var request=new LinkedHashMap<String,Object>(Map.of("reference",Map.of("canonical_coordinates",true,"stations",List.of(Map.of("md",1000),Map.of("md",1060,"predicted",true))),"incremental_to_md",1000));
  var context=Map.<String,Object>of("predicted_stations",List.of(Map.of("md",1010),Map.of("md",1030),Map.of("md",1050)));
  var audit=Map.<String,Object>of("status","COMPLETED","predicted_endpoint",Map.of("md",1040));
  PredictionAssessmentPolicy.bindForecast(request,context,audit,1000);
  var rows=AutomationInputs.rows(SourceRegistryController.obj(request.get("reference")).get("stations"));
  assertEquals(List.of(1000,1010,1030,1040),rows.stream().map(r->r.get("md")).toList());
  assertTrue(rows.stream().skip(1).allMatch(r->Boolean.TRUE.equals(r.get("predicted"))));
  assertFalse(request.containsKey("incremental_to_md"));assertEquals(1000.,request.get("evaluation_from_md"));
  assertEquals(1000.,request.get("incremental_from_md"));
 }
 @Test void incomplete_np_evaluation_never_creates_a_partial_scan_window(){
  assertThrows(IllegalArgumentException.class,()->PredictionAssessmentPolicy.bindForecast(new LinkedHashMap<>(),Map.of(),Map.of("status","WAITING_INPUT"),1000));
 }
 static class StateDb extends JdbcTemplate {
  Map<String,Object> row=new LinkedHashMap<>(Map.of("high_count",0,"triggered",false));int writes=0;
  @Override public int update(String sql,Object... args){writes++;if(sql.startsWith("UPDATE")){row.put("high_count",args[0]);row.put("last_level",args[1]);row.put("triggered",args[2]);row.put("survey_version_id",args[3]);row.put("config_version",args[4]);assertEquals("DEVIATION",args[7]);}return 1;}
  @Override public Map<String,Object> queryForMap(String sql,Object... args){assertTrue(sql.contains("FOR UPDATE"));return row;}
 }
 @Test void deviation_triggers_without_fabricating_collision_risk_levels(){
  var db=new StateDb();var trigger=new AutomationTriggers(db);var policy=AutomationPolicy.defaults();policy.put("replanningConsecutiveResults",2);
  var rules=new ArrayList<Map<String,Object>>();for(Object value:(List<?>)policy.get("alarmRules")){var row=new LinkedHashMap<>(SourceRegistryController.obj(value));if("NP".equals(row.get("position"))&&"YELLOW".equals(row.get("level")))row.put("autoReplan",true);rules.add(row);}policy.put("alarmRules",rules);
  var input=new LinkedHashMap<String,Object>(Map.of("well_group_id",1,"wellbore_id",2,"survey_version_id",10,"engineering_config_version",3));
  assertFalse(trigger.deviation(input,true,policy));assertEquals("DEVIATED",db.row.get("last_level"));
  assertFalse(trigger.deviation(input,true,policy));assertEquals(1,db.row.get("high_count"));
  input.put("survey_version_id",11);assertTrue(trigger.deviation(input,true,policy));
  assertFalse(trigger.deviation(input,false,policy));assertEquals(0,db.row.get("high_count"));assertEquals("NORMAL",db.row.get("last_level"));
  int count=db.writes;policy.put("alarmMinimumLevel","RED");
  assertFalse(trigger.deviation(input,true,policy));assertEquals(count,db.writes,"所选位置在最低报警等级以上没有启用自动再规划时不创建触发记录");
  policy.put("replanningDeviationEnabled",false);assertFalse(trigger.deviation(input,true,policy));assertEquals(count,db.writes,"废弃的独立偏离开关不再参与触发判定");
 }
}
