package com.ruoyi.web.controller.drilling;

import java.util.*;

/** Import rows need identity and dataset descriptors; full cells stay on the detail endpoints. */
final class SourceReviewSummary {
  private static final Set<String> OMIT=Set.of("metadata_json","payload_json","raw_json","document",
      "blocks","rows","raw_cells","stations","records","text_excerpt","content_text");
  static Map<String,Object> compact(Map<String,Object> value){
    var result=new LinkedHashMap<String,Object>();
    value.forEach((key,item)->{
      if(OMIT.contains(key))return;
      if("engineering_tables".equals(key)&&item instanceof Map<?,?> tables){
        var descriptors=new LinkedHashMap<String,Object>();
        for(String name:List.of("basic","locators","unit_metadata"))if(tables.containsKey(name))descriptors.put(name,clean(tables.get(name)));
        result.put(key,descriptors);
      }else result.put(key,clean(item));
    });
    return result;
  }
  private static Object clean(Object value){
    if(value instanceof Map<?,?> map){var normalized=new LinkedHashMap<String,Object>();map.forEach((k,v)->normalized.put(k.toString(),v));return compact(normalized);}
    if(value instanceof List<?> list)return list.stream().map(SourceReviewSummary::clean).toList();
    return value;
  }
}
