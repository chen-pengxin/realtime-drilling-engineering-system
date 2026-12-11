package com.ruoyi.web.controller.drilling;

import java.util.*;

/** Per-task calculation choices; uncertainty budgets remain engineering settings. */
final class TaskCalculationSettings {
  static String scanMethod(Object raw,Object fallback){
    String method=String.valueOf(raw==null?fallback:raw);
    if(!Set.of("all","closest","normal_plane","horizontal_plane").contains(method))
      throw new IllegalArgumentException("扫描方法无效");
    return method;
  }
  static double positive(Object raw,String label){
    if(!(raw instanceof Number n)||!Double.isFinite(n.doubleValue())||n.doubleValue()<=0)
      throw new IllegalArgumentException(label+"必须为大于0的有限数值");
    return ((Number)raw).doubleValue();
  }
  static Map<String,Object> errorModel(Map<String,Object> configured,Map<String,Object> request){
    var model=new LinkedHashMap<String,Object>(configured);
    model.put("distance_method",scanMethod(SourceRegistryController.obj(request.get("error_model")).get("distance_method"),configured.getOrDefault("distance_method","all")));
    return model;
  }
  static Map<String,Object> prediction(Map<String,Object> configured,Object overrides){
    var settings=new LinkedHashMap<String,Object>(configured);
    var requested=SourceRegistryController.obj(overrides);
    for(String key:List.of("sensorOffsetM","sensorOffsetSource","trajectoryAssessment"))if(requested.containsKey(key))settings.put(key,requested.get(key));
    PredictionAssessmentPolicy.validate(settings);
    return settings;
  }
  private TaskCalculationSettings(){}
}
