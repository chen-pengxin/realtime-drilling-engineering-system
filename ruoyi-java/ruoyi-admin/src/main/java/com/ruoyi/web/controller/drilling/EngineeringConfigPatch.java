package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import com.alibaba.fastjson.serializer.SerializerFeature;
import java.util.*;

/** A section save changes only explicitly supplied fields in that section. */
final class EngineeringConfigPatch {
  private EngineeringConfigPatch() {}
  static final Map<String,Set<String>> SECTIONS=Map.of(
      "1",Set.of("errorModel","thresholds","scanStep","neighborSearchMarginM","neighborManualSearchRadiusM","neighborScreeningMethod","neighborScreeningSegmentLengthM"),
      "units",Set.of("quantityUnits"),"geomagnetic",Set.of("geomagneticReference"),
      "planning",Set.of("planning"),"nextControl",Set.of("nextControl"),"4",Set.of("automation","prediction"),
      "visualization",Set.of("visualization"),"prediction",Set.of("prediction"));
  static Map<String,Object> apply(Object original,String section,Map<String,Object> patch){
    var allowed=SECTIONS.get(section);
    if(allowed==null||patch.keySet().stream().anyMatch(key->!allowed.contains(key)&&!"$remove".equals(key)))throw new IllegalArgumentException("配置修改超出当前栏目");
    var result=JSON.parseObject(DrillingAlgorithmDefaults.json(original),Map.class);
    if(patch.containsKey("$remove")){
      if(!(patch.get("$remove") instanceof List<?> paths))throw new IllegalArgumentException("配置删除路径须为数组");
      for(Object raw:paths){
        if(!(raw instanceof List<?> path)||path.isEmpty()||path.stream().anyMatch(key->!(key instanceof String)||((String)key).isEmpty())||!allowed.contains(path.get(0)))
          throw new IllegalArgumentException("配置删除超出当前栏目");
        remove(result,path);
      }
    }
    merge(result,patch);
    return result;
  }
  private static void merge(Map<String,Object> target,Map<String,Object> patch){
    for(var entry:patch.entrySet()){
      String key=entry.getKey();Object value=entry.getValue();
      if("$remove".equals(key))continue;
      if(value instanceof Map<?,?> map){
        var child=new LinkedHashMap<>(AutomationInputs.obj(target.get(key)));
        merge(child,AutomationInputs.obj(map));target.put(key,child);
      }else target.put(key,value);
    }
  }
  private static void remove(Map<String,Object> target,List<?> path){
    Map<?,?> parent=target;
    for(int i=0;i<path.size()-1;i++){
      if(!(parent.get(path.get(i)) instanceof Map<?,?> child))return;
      parent=child;
    }
    parent.remove(path.get(path.size()-1));
  }
  static String json(Map<String,Object> value){return JSON.toJSONString(value,SerializerFeature.WriteMapNullValue);}
}
