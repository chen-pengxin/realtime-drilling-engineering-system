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
      "planning",Set.of("planning"),"4",Set.of("automation","prediction"),
      "visualization",Set.of("visualization"),"prediction",Set.of("prediction"));
  static Map<String,Object> apply(Object original,String section,Map<String,Object> patch){
    var allowed=SECTIONS.get(section);
    if(allowed==null||!allowed.containsAll(patch.keySet()))throw new IllegalArgumentException("配置修改超出当前栏目");
    var result=JSON.parseObject(DrillingAlgorithmDefaults.json(original),Map.class);
    merge(result,patch);
    return result;
  }
  private static void merge(Map<String,Object> target,Map<String,Object> patch){
    for(var entry:patch.entrySet()){
      String key=entry.getKey();Object value=entry.getValue();
      if(value instanceof Map<?,?> map&&!"settings".equals(key)){
        var child=new LinkedHashMap<>(AutomationInputs.obj(target.get(key)));
        merge(child,AutomationInputs.obj(map));target.put(key,child);
      }else target.put(key,value);
    }
  }
  static String json(Map<String,Object> value){return JSON.toJSONString(value,SerializerFeature.WriteMapNullValue);}
}
