package com.ruoyi.web.controller.drilling;

import java.util.*;

/** One persisted business key per identity. Raw source evidence is never renamed. */
final class EngineeringFieldNames {
  static final Map<String,List<String>> ALIASES;
  private static final Set<String> CONTAINERS=Set.of("metadata","engineering","confirmed_engineering",
      "engineering_tables","basic","entity_basic","reference","proposed","confirmed","values","properties",
      "BLOCK","FIELD","WELL","WELLBORE","source_evidence","descriptor");
  private static final Set<String> LISTS=Set.of("associations","engineering_relations","targets","files","extractions","trajectories");
  static {
    var aliases=new LinkedHashMap<String,List<String>>();
    aliases.put("field",List.of("site","well_group","site_name"));
    aliases.put("block",List.of("development_block"));
    aliases.put("location",List.of("administrative_location"));
    aliases.put("structural_position",List.of("geological_structure"));
    ALIASES=Collections.unmodifiableMap(aliases);
  }
  private EngineeringFieldNames() {}
  static Map<String,Object> normalize(Map<String,Object> input) { return normalize(input,false); }
  static Map<String,Object> normalize(Map<String,Object> input,boolean strict) {
    var result=new LinkedHashMap<String,Object>(input);
    var conflicts=new ArrayList<Object>();
    if(result.get("field_alias_conflicts") instanceof List<?> previous)conflicts.addAll(previous);
    for(var entry:ALIASES.entrySet()){
      var keys=new ArrayList<String>();keys.add(entry.getKey());keys.addAll(entry.getValue());
      Object selected=null;
      for(String key:keys){
        Object value=result.get(key);
        if(value instanceof String text)value=text.trim();
        if(value==null||"".equals(value))continue;
        if(selected==null){selected=value;result.put(entry.getKey(),value);}
        else if(!Objects.equals(selected,value)){
          if(strict)throw new IllegalArgumentException("字段 "+entry.getKey()+" 与旧字段 "+key+" 的值冲突，请只提交确认后的统一字段");
          var conflict=Map.of("field",entry.getKey(),"canonical_value",selected,"source_key",key,"source_value",value);
          if(!conflicts.contains(conflict))conflicts.add(conflict);
        }
      }
      entry.getValue().forEach(result::remove);
    }
    if(!conflicts.isEmpty())result.put("field_alias_conflicts",conflicts);
    for(String key:CONTAINERS)if(result.get(key) instanceof Map<?,?> map)
      result.put(key,normalize(stringMap(map),strict));
    for(String key:LISTS)if(result.get(key) instanceof List<?> list)
      result.put(key,list.stream().map(item->item instanceof Map<?,?> map?normalize(stringMap(map),strict):item).toList());
    return result;
  }
  private static Map<String,Object> stringMap(Map<?,?> input){
    var result=new LinkedHashMap<String,Object>();input.forEach((key,value)->result.put(key.toString(),value));return result;
  }
}
