package com.ruoyi.web.controller.drilling;

import java.math.BigDecimal;
import java.util.*;

/** Compare only the inputs consumed by the requested calculation. */
final class EngineeringComputationConfig {
  private EngineeringComputationConfig() {}

  static Map<String,Object> project(Map<String,Object> defaults,String stage) {
    var result=new TreeMap<String,Object>();
    var collision=Set.of("engineVersion","scanStep","errorModel","thresholds","neighborSearchMarginM","neighborScreeningMethod","neighborScreeningSegmentLengthM");
    switch(stage==null?"ALL":stage){
      case "COLLISION", "PREPARE" -> copy(result,defaults,collision);
      case "PREDICTION" -> copy(result,defaults,Set.of("engineVersion","prediction"));
      case "LEARNING" -> copy(result,defaults,Set.of("prediction"));
      case "PREDICTED_COLLISION", "REPLANNING_ASSESSMENT" -> {
        copy(result,defaults,collision);copy(result,defaults,Set.of("prediction"));
        var planning=AutomationInputs.obj(defaults.get("planning"));
        if(planning.containsKey("deviation"))result.put("deviation",planning.get("deviation"));
      }
      case "REPLANNING_TRIGGER" -> {
        result.putAll(project(defaults,"REPLANNING_ASSESSMENT"));
        var gate=new TreeMap<String,Object>();var policy=AutomationPolicy.from(defaults);
        copy(gate,policy,Set.of("replanningSfThreshold","replanningNpSfThreshold","replanningCenterDistanceM","replanningTriggerMode","replanningConsecutiveResults","replanningSources"));
        result.put("replanning_gate",gate);
      }
      case "REPLANNING" -> {copy(result,defaults,collision);copy(result,defaults,Set.of("planning","prediction"));}
      case "SURVEY" -> copy(result,defaults,Set.of("reference","geomagneticReference","quantityUnits"));
      default -> {result.putAll(defaults);result.remove("visualization");}
    }
    if(result.containsKey("errorModel"))result.put("sf_geometry_policy","sf-geometry-v1");
    removeFields(result,"errorModel",Set.of("ellipsoidColor"));
    // Custom unit definitions also serve file parsing and remain significant.
    removeFields(result,"quantityUnits",Set.of("displayUnits","fieldUnits","doglegIntervalM"));
    if(stage!=null)removeFields(result,"prediction",Set.of("popupAlarmEnabled","soundAlarmEnabled","alarmTone","alertMinimumLevel"));
    if(stage!=null&&!"LEARNING".equals(stage))removeFields(result,"prediction",Set.of("autoIncrementalTraining","minimumNewSamples","sampleThresholdPolicyVersion","trainingIntervalSeconds","autoActivate","trainOnRevision"));
    var prediction=AutomationInputs.obj(result.get("prediction"));
    if(prediction.containsKey("trajectoryAssessment")){
      removeFields(prediction,"trajectoryAssessment",Set.of("displayWindows"));
      result.put("prediction",prediction);
    }
    return result;
  }
  private static void copy(Map<String,Object> target,Map<String,Object> source,Set<String> keys){
    for(String key:keys)if(source.containsKey(key))target.put(key,source.get(key));
  }
  private static void removeFields(Map<String,Object> result,String key,Set<String> names) {
    if(!(result.get(key) instanceof Map<?,?> raw))return;
    var fields=new TreeMap<String,Object>();raw.forEach((k,v)->fields.put(String.valueOf(k),v));
    names.forEach(fields::remove);
    if(fields.isEmpty())result.remove(key);else result.put(key,fields);
  }
  static boolean matches(Map<String,Object> previous,Map<String,Object> current,String stage) {
    return signature(previous,stage).equals(signature(current,stage));
  }
  static String signature(Map<String,Object> defaults,String stage) {
    return SurveyVersionMetadata.canonical(normalize(project(defaults,stage)));
  }
  private static Object normalize(Object value) {
    if(value instanceof Map<?,?> map){var out=new TreeMap<String,Object>();map.forEach((k,v)->out.put(String.valueOf(k),normalize(v)));return out;}
    if(value instanceof List<?> list)return list.stream().map(EngineeringComputationConfig::normalize).toList();
    if(value instanceof Number n){try{return new BigDecimal(n.toString()).stripTrailingZeros();}catch(NumberFormatException invalid){return value;}}
    return value;
  }
}
