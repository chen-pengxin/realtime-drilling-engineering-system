package com.ruoyi.web.controller.drilling;

import java.math.BigDecimal;
import java.util.*;

/** Numerical identity excludes only documented presentation preferences. */
final class EngineeringComputationConfig {
  private EngineeringComputationConfig() {}

  static Map<String,Object> project(Map<String,Object> defaults,String stage) {
    var result=new TreeMap<String,Object>(defaults);
    result.remove("visualization");
    removeFields(result,"errorModel",Set.of("ellipsoidColor"));
    // Custom unit definitions also serve file parsing and remain significant.
    removeFields(result,"quantityUnits",Set.of("displayUnits","fieldUnits","doglegIntervalM"));
    if("COLLISION".equals(stage))result.remove("prediction");
    return result;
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
