package com.ruoyi.web.controller.drilling;
import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
class AlarmEvaluationRangeTest {
 Map<String,Object> defaults(String position){return DrillingAlgorithmDefaults.merged(Map.of("automation",Map.of("alarmPositions",List.of(position)),"prediction",Map.of("sensorOffsetM",10,"trajectoryAssessment",Map.of("rodLengthM",10,"controlRods",1,"trendRods",3))));}
 Map<String,Object> payload(){return Map.of("reference",Map.of("stations",List.of(Map.of("md",0),Map.of("md",1000),Map.of("md",1010,"source","PREDICTED_TRAINED_MODEL"),Map.of("md",1020,"source","PREDICTED_TRAINED_MODEL"),Map.of("md",1040,"source","PREDICTED_TRAINED_MODEL"))));}
 Map<String,Object> scan(){return Map.of("operating_risk_level","RED","profile",List.of(Map.of("md",1000,"risk_level","RED","center_distance",1),Map.of("md",1010,"risk_level","BLUE","center_distance",50),Map.of("md",1015,"risk_level","ORANGE","center_distance",8),Map.of("md",1020,"risk_level","BLUE","center_distance",50),Map.of("md",1030,"risk_level","RED","center_distance",4),Map.of("md",1040,"risk_level","BLUE","center_distance",50)));}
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
  var nc=AlarmEvaluationRange.futureRisk(payload(),scan(),defaults("NC"));assertEquals("ORANGE",nc.get("risk_level"));assertEquals(1015.,nc.get("risk_md"));
  var np=AlarmEvaluationRange.futureRisk(payload(),scan(),defaults("NP"));assertEquals("RED",np.get("risk_level"));assertEquals(4.,np.get("min_distance"));assertEquals(1040.,np.get("alarm_end_md"));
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

 @Test void firstAvoidanceInTheLastRodUsesTheLatestMeasurementAndConfiguredSound(){
  var request=Map.<String,Object>of("reference",Map.of("stations",List.of(
      Map.of("md",570),Map.of("md",580),Map.of("md",590,"source","TRAINED_MODEL"),
      Map.of("md",617,"source","PREDICTED_TRAINED_MODEL"))));
  var scan=Map.of("profile",List.of(Map.of("md",570,"risk_level","RED","center_distance",1,"sf",0.5),
      Map.of("md",590,"risk_level","BLUE","center_distance",7,"sf",3.4),
      Map.of("md",599,"risk_level","BLUE","center_distance",6.16,"sf",3.2),
      Map.of("md",615,"risk_level","RED","center_distance",5.0,"sf",2.6),
      Map.of("md",617,"risk_level","RED","center_distance",4.83,"sf",2.45)));
  var settings=DrillingAlgorithmDefaults.merged(Map.of("automation",Map.of("alarmPositions",List.of("NP"),"replanningSfThreshold",1.9)));
  var audit=AlarmEvaluationRange.futureRisk(request,scan,settings);
  assertEquals(580.,audit.get("measured_md"));assertEquals(617.,audit.get("alarm_end_md"));
  assertEquals(615.,audit.get("avoidance_md"));assertEquals("RED",audit.get("risk_level"));
  var policy=AutomationPolicy.from(settings);
  assertTrue(AutomationPolicy.notify(policy,Map.of(),"PREDICTED",null,"RED","NP"));
  var rule=AutomationPolicy.alarmRule(policy,"NP","RED");
  assertEquals(true,rule.get("sound"));assertEquals(true,rule.get("popup"));
  var nc=AlarmEvaluationRange.futureRisk(request,scan,Map.of("automation",Map.of("alarmPositions",List.of("NC"))));
  assertEquals("BLUE",nc.get("risk_level"));assertFalse(nc.containsKey("avoidance_md"));
  var input=Map.<String,Object>of("maximum_md",580,"prediction_result",Map.of("prediction_window",Map.of("bit_md",590,"trend_end_md",617)));
  var gate=ReplanningCollisionGate.evaluate("REPLANNING_ASSESSMENT",input,Map.of("status","COMPLETED","results",List.of(scan)),policy);
  assertTrue(Boolean.TRUE.equals(gate.get("requires_replanning")));assertEquals("CENTER_DISTANCE",gate.get("trigger_reason"));
 }
}
