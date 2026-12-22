package com.ruoyi.web.controller.drilling;

import java.util.*;

/** Import rows need identity and dataset descriptors; full cells stay on the detail endpoints. */
final class SourceReviewSummary {
  private static final Set<String> OMIT=Set.of("metadata_json","payload_json","raw_json","document",
      "blocks","rows","raw_cells","stations","records","text_excerpt","content_text");
  static Map<String,Object> compact(Map<String,Object> value){
    var result=new LinkedHashMap<String,Object>();
    var metadata=value.get("metadata") instanceof Map<?,?> raw?raw:Map.of();
    var tables=metadata.get("engineering_tables") instanceof Map<?,?> rawTables?rawTables:Map.of();
    var categories=new ArrayList<Map<String,Object>>();
    var extractionKinds=new HashSet<String>();
    if(value.get("extractions") instanceof List<?> extractions)for(Object item:extractions)
      if(item instanceof Map<?,?> extraction && extraction.get("row_count") instanceof Number count && count.intValue()>0)
        extractionKinds.add(Objects.toString(extraction.get("kind"),""));
    for(String key:List.of("basic","targets","design_nodes","design_details","survey","target_points","formations","bha_runs","stabilizers","motors","bits","drilling_time","mud_performance","drilling_logs","borehole_diameters","drilling_reports","drilling_activities")){
      if(("survey".equals(key)&&extractionKinds.contains("ACTUAL"))||("design_details".equals(key)&&extractionKinds.contains("DESIGN")))continue;
      Object rows=tables.get(key);int count=rows instanceof List<?> list?list.size():rows instanceof Map<?,?> fields&&!fields.isEmpty()?1:0;
      if(count>0)categories.add(Map.of("key",key,"count",count));
    }
    Object measurements=metadata.get("business_measurements");
    int measurementCount=measurements instanceof Map<?,?> map&&map.get("records") instanceof List<?> list?list.size():0;
    if(measurementCount>0)categories.add(Map.of("key","business_measurements","count",measurementCount));
    value.forEach((key,item)->{
      if(OMIT.contains(key))return;
      if("engineering_tables".equals(key)&&item instanceof Map<?,?> descriptorTables){
        var descriptors=new LinkedHashMap<String,Object>();
        for(String name:List.of("basic","locators","unit_metadata"))if(descriptorTables.containsKey(name))descriptors.put(name,clean(descriptorTables.get(name)));
        result.put(key,descriptors);
      }else result.put(key,clean(item));
    });
    if(!categories.isEmpty())result.put("import_categories",categories);
    return result;
  }
  private static Object clean(Object value){
    if(value instanceof Map<?,?> map){var normalized=new LinkedHashMap<String,Object>();map.forEach((k,v)->normalized.put(k.toString(),v));return compact(normalized);}
    if(value instanceof List<?> list)return list.stream().map(SourceReviewSummary::clean).toList();
    return value;
  }
}
