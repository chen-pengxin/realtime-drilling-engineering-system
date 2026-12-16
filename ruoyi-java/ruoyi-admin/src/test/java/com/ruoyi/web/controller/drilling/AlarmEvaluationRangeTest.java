package com.ruoyi.web.controller.drilling;
import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
class AlarmEvaluationRangeTest {
 Map<String,Object> defaults(String position){return DrillingAlgorithmDefaults.merged(Map.of("automation",Map.of("alarmPositions",List.of(position)),"prediction",Map.of("sensorOffsetM",10,"trajectoryAssessment",Map.of("rodLengthM",10,"controlRods",1,"trendRods",3))));}
 Map<String,Object> payload(){return Map.of("reference",Map.of("stations",List.of(Map.of("md",0),Map.of("md",1000),Map.of("md",1010,"source","PREDICTED_TRAINED_MODEL"),Map.of("md",1020,"source","PREDICTED_TRAINED_MODEL"),Map.of("md",1040,"source","PREDICTED_TRAINED_MODEL"))));}
 Map<String,Object> scan(){return Map.of("operating_risk_level","RED","profile",List.of(
     profile(1000,.5,1,"RED"),profile(1010,3.4,50,"BLUE"),profile(1015,2.4,8,"ORANGE"),
     profile(1020,3.2,50,"BLUE"),profile(1030,1.4,4,"RED"),profile(1040,1.2,50,"ORANGE")));}
 Map<String,Object> profile(double md,double sf,double distance,String risk){return Map.of("md",md,"risk_level",risk,"operating_risk_level",risk,"separation_factor_risk_level",risk,"sf",sf,"center_distance",distance);}
 @Test void positions_expand_and_empty_selection_disables_both_sources(){
  assertEquals(AlarmEvaluationRange.POSITIONS,AutomationPolicy.from(defaults("NP")).get("alarmPositions"));
  assertEquals(List.of("MEASURED","BIT","NC"),AutomationPolicy.from(defaults("NC")).get("alarmPositions"));
  var disabled=AutomationPolicy.from(Map.of("automation",Map.of("alarmPositions",List.of())));assertEquals(List.of(),disabled.get("alarmSources"));
  assertThrows(IllegalArgumentException.class,()->defaults("SQL"));
  assertThrows(IllegalArgumentException.class,()->AutomationPolicy.from(Map.of("automation",Map.of("alarmPositions",List.of("NP","NP")))));
 }
 @Test void measured_position_does_not_inherit_historical_trajectory_risk(){
  var scan=Map.of("profile",List.of(Map.of("md",10,"risk_level","RED","center_distance",1),Map.of("md",1000,"risk_level","BLUE","center_distance",30)));
  var audit=AlarmEvaluationRange.measuredRisk(payload(),scan,defaults("MEASURED"));assertEquals("BLUE",audit.get("risk_level"));assertEquals(1000.,audit.get("alarm_end_md"));
 }
 @Test void scope_uses_worst_risk_in_the_entire_selected_interval_only(){
  assertTrue(AlarmEvaluationRange.futureRisk(payload(),scan(),defaults("MEASURED")).isEmpty());
  var bit=AlarmEvaluationRange.futureRisk(payload(),scan(),defaults("BIT"));assertEquals("BLUE",bit.get("risk_level"));assertEquals(1010.,bit.get("alarm_end_md"));
  var nc=AlarmEvaluationRange.futureRisk(payload(),scan(),defaults("NC"));assertEquals("ORANGE",nc.get("risk_level"));assertFalse(nc.containsKey("avoidance_md"));
  var np=AlarmEvaluationRange.futureRisk(payload(),scan(),defaults("NP"));assertEquals("RED",np.get("risk_level"));assertEquals(4.,np.get("min_distance"));assertEquals(1040.,np.get("alarm_end_md"));assertEquals(1030.,np.get("first_alarm_sf_hit_md"));
 }
 @Test void incomplete_or_unknown_forecast_never_resolves_an_alarm(){
  assertTrue(AlarmEvaluationRange.futureRisk(payload(),Map.of("profile",List.of(Map.of("md",1039,"risk_level","BLUE","center_distance",20))),defaults("NP")).isEmpty());
  var unknown=Map.of("profile",List.of(Map.of("md",1010,"risk_level","UNKNOWN","center_distance",20)));assertTrue(AlarmEvaluationRange.futureRisk(payload(),unknown,defaults("BIT")).isEmpty());
 }
 @Test void customized_prediction_lengths_and_explicit_bit_md_control_the_scope(){
  var d=DrillingAlgorithmDefaults.merged(Map.of("automation",Map.of("alarmPositions",List.of("NC")),"prediction",Map.of("sensorOffsetM",12,"trajectoryAssessment",Map.of("rodLengthM",9,"controlRods",2,"trendRods",5))));
  assertEquals(1030.,AlarmEvaluationRange.end(AutomationPolicy.from(d),SourceRegistryController.obj(d.get("prediction")),1000,1012));
  assertEquals(1048.,AlarmEvaluationRange.end(AutomationPolicy.from(d),SourceRegistryController.obj(d.get("prediction")),1000,1030));
 }

 @Test void npReplanningAndAlarmNotificationUseIndependentThresholdsAndActions(){
  var request=Map.<String,Object>of("reference",Map.of("stations",List.of(
      Map.of("md",570),Map.of("md",580),Map.of("md",590,"source","TRAINED_MODEL"),
      Map.of("md",617,"source","PREDICTED_TRAINED_MODEL"))));
  var scan=Map.of("profile",List.of(profile(570,.5,1,"RED"),
      profile(590,3.4,7,"BLUE"),profile(599,3.2,6.16,"BLUE"),
      profile(605,1.6,5.2,"YELLOW"),profile(610,1.5,5.0,"ORANGE"),
      profile(615,1.49,4.9,"ORANGE"),profile(617,1.4,4.83,"ORANGE")));
  var settings=DrillingAlgorithmDefaults.merged(Map.of("automation",Map.of("alarmPositions",List.of("NP"),"replanningSfThreshold",1.8,"replanningNpSfThreshold",1.9)));
  var audit=AlarmEvaluationRange.futureRisk(request,scan,settings);
  assertEquals(580.,audit.get("measured_md"));assertEquals(617.,audit.get("alarm_end_md"));
  assertEquals("ORANGE",audit.get("risk_level"));assertEquals(615.,audit.get("avoidance_md"));assertEquals(1.5,audit.get("sf_threshold"));
  var policy=AutomationPolicy.from(settings);
  assertTrue(AutomationPolicy.notify(policy,Map.of(),"PREDICTED",null,audit.get("risk_level"),"NP"));
  var rule=AutomationPolicy.alarmRule(policy,"NP","ORANGE");
  assertEquals(true,rule.get("sound"));assertEquals(true,rule.get("popup"));
  var nc=AlarmEvaluationRange.futureRisk(request,scan,Map.of("automation",Map.of("alarmPositions",List.of("NC"))));
  assertEquals("BLUE",nc.get("risk_level"));assertFalse(nc.containsKey("avoidance_md"));
  var input=Map.<String,Object>of("maximum_md",580,"prediction_result",Map.of("prediction_window",Map.of("bit_md",590,"trend_end_md",617)));
  var gate=ReplanningCollisionGate.evaluate("REPLANNING_ASSESSMENT",input,Map.of("status","COMPLETED","results",List.of(scan)),policy);
  assertTrue(Boolean.TRUE.equals(gate.get("requires_replanning")));assertEquals("SF",gate.get("trigger_reason"));assertEquals(605.,gate.get("first_sf_hit_md"));
 }

 @Test void popupAlarmThresholdsRemainSeparateFromNpReplanningThreshold(){
  var request=Map.<String,Object>of("reference",Map.of("stations",List.of(Map.of("md",580),Map.of("md",590,"source","TRAINED_MODEL"),Map.of("md",617,"source","PREDICTED_TRAINED_MODEL"))));
  var scan=Map.of("risk_level","RED","profile",List.of(profile(590,1.9001,4.9,"RED"),profile(617,1.9001,4.8,"RED")));
  var settings=DrillingAlgorithmDefaults.merged(Map.of("automation",Map.of("alarmPositions",List.of("NP"),"alarmNpSfThreshold",1.4,"replanningNpSfThreshold",1.9)));
  var audit=AlarmEvaluationRange.futureRisk(request,scan,settings);
  assertEquals("RED",audit.get("risk_level"));
  var policy=AutomationPolicy.from(settings);
  assertTrue(AutomationPolicy.notify(policy,Map.of(),"PREDICTED",null,audit.get("risk_level"),"NP"));
  var input=Map.<String,Object>of("maximum_md",580,"prediction_result",Map.of("prediction_window",Map.of("bit_md",590,"trend_end_md",617)));
  var gate=ReplanningCollisionGate.evaluate("REPLANNING_ASSESSMENT",input,Map.of("status","COMPLETED","results",List.of(scan)),policy);
  assertEquals(false,gate.get("requires_replanning"));assertEquals("SAFE",gate.get("trigger_reason"));
  assertEquals("NP",gate.get("position"));
  var blueProfile=Map.<String,Object>of("profile",List.of(profile(590,1.499,4.9,"BLUE"),profile(617,1.499,4.8,"BLUE")));
  var underThreshold=Map.<String,Object>of("status","COMPLETED","results",List.of(blueProfile));
  var replanOnly=ReplanningCollisionGate.evaluate("REPLANNING_ASSESSMENT",input,underThreshold,policy);
  assertEquals(true,replanOnly.get("requires_replanning"));
  var noPopup=AlarmEvaluationRange.futureRisk(request,blueProfile,settings);
  assertEquals("BLUE",noPopup.get("risk_level"));
  assertFalse(AutomationPolicy.notify(policy,Map.of(),"PREDICTED",null,noPopup.get("risk_level"),"NP"));
  var alarmOnlySettings=DrillingAlgorithmDefaults.merged(Map.of("automation",Map.of("alarmPositions",List.of("NP"),"alarmNpSfThreshold",1.7,"replanningNpSfThreshold",1.4)));
  var alarmOnlyProfile=Map.<String,Object>of("profile",List.of(profile(590,1.6,6,"BLUE"),profile(617,1.6,6,"BLUE")));
  var alarmOnly=AlarmEvaluationRange.futureRisk(request,alarmOnlyProfile,alarmOnlySettings);
  assertEquals("ORANGE",alarmOnly.get("risk_level"));assertEquals(590.,alarmOnly.get("avoidance_md"));
  var noReplan=ReplanningCollisionGate.evaluate("REPLANNING_ASSESSMENT",input,Map.of("status","COMPLETED","results",List.of(alarmOnlyProfile)),AutomationPolicy.from(alarmOnlySettings));
  assertEquals(false,noReplan.get("requires_replanning"));
 }
}
