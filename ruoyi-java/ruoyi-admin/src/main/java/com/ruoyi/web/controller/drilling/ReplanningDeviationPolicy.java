package com.ruoyi.web.controller.drilling;
import java.util.*;

/** Plane selection belongs to replanning, while forecast window settings belong to prediction. */
final class ReplanningDeviationPolicy {
  static Map<String,Object> defaults(){
    var planes=new LinkedHashMap<String,Object>();for(String key:List.of("horizontal","vertical","normal"))planes.put(key,new LinkedHashMap<>(Map.of("enabled",key.equals("normal"),"thresholdM",5.)));
    return new LinkedHashMap<>(Map.of("planes",planes));
  }
  static Map<String,Object> planes(Map<String,Object> planning){
    var result=defaults();ReplanningScenarios.merge(result,SourceRegistryController.obj(planning.get("deviation")));
    var configured=SourceRegistryController.obj(result.get("planes"));var out=new LinkedHashMap<String,Object>();
    if(!Set.of("horizontal","vertical","normal").containsAll(configured.keySet()))throw new IllegalArgumentException("未知偏离判断平面");
    for(String key:List.of("horizontal","vertical","normal")){
      var row=SourceRegistryController.obj(configured.get(key));Object raw=row.get("thresholdM");
      if(!(row.get("enabled") instanceof Boolean)||!(raw instanceof Number))throw new IllegalArgumentException("偏离判断开关或阈值类型不正确");
      double value=((Number)raw).doubleValue();if(!Double.isFinite(value)||value<=0||value>10000)throw new IllegalArgumentException("平面允许偏差必须为0至10000m之间的正数");
      out.put(key,Map.of("enabled",row.get("enabled"),"threshold_m",value));
    }return out;
  }
  private ReplanningDeviationPolicy(){}
}
