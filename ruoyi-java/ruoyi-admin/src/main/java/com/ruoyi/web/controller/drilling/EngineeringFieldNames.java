package com.ruoyi.web.controller.drilling;

import java.util.*;

/** One persisted business key per identity. Raw source evidence is never renamed. */
final class EngineeringFieldNames {
  static final Map<String,List<String>> ALIASES;
  static final Map<String,List<String>> MEASUREMENT_ALIASES = Map.of(
      "timestamp",List.of("observed_at"),"flow_rate",List.of("flow"),
      "toolface",List.of("toolface_deg"),"offset_north",List.of("offset_n"),
      "offset_east",List.of("offset_e"),"dogleg",List.of("dls"));
  private static final Set<String> CONTAINERS=Set.of("metadata","engineering","confirmed_engineering",
      "engineering_tables","basic","entity_basic","reference","proposed","confirmed","values","properties",
      "BLOCK","WELL_GROUP","WELL","WELLBORE","source_evidence","descriptor");
  private static final Set<String> LISTS=Set.of("associations","engineering_relations","targets","files","extractions","trajectories");
  static {
    var aliases=new LinkedHashMap<String,List<String>>();
    aliases.put("well_group",List.of("site","field","site_name"));
    aliases.put("block",List.of("development_block"));
    aliases.put("location",List.of("administrative_location"));
    aliases.put("structural_position",List.of("geological_structure"));
    ALIASES=Collections.unmodifiableMap(aliases);
  }
  private EngineeringFieldNames() {}
  static Map<String,Object> normalize(Map<String,Object> input) { return normalize(input,false); }
  static Map<String,Object> normalize(Map<String,Object> input,boolean strict) {
    var result=normalizeAliases(input,ALIASES,strict);
    for(String key:CONTAINERS)if(result.get(key) instanceof Map<?,?> map)
      result.put(key,normalize(stringMap(map),strict));
    for(String key:LISTS)if(result.get(key) instanceof List<?> list)
      result.put(key,list.stream().map(item->item instanceof Map<?,?> map?normalize(stringMap(map),strict):item).toList());
    return result;
  }
  /** Canonical business measurements; absolute coordinates are not aliases of offsets. */
  static Map<String,Object> normalizeMeasurements(Map<String,Object> input) {
    var result=new LinkedHashMap<String,Object>(input==null?Map.of():input);
    // Historical station.dogleg held an interval angle. Curvature is the
    // unambiguous source for severity; never rewrite the persisted record.
    var declared=result.get("_units") instanceof Map<?,?> map?map:Map.of();
    if(!result.containsKey("dogleg_angle")&&!declared.containsKey("dogleg")&&result.get("curvature") instanceof Number curvature&&Double.isFinite(curvature.doubleValue()))
      result.put("dogleg",Math.toDegrees(curvature.doubleValue())*30);
    return normalizeAliases(result,MEASUREMENT_ALIASES,false);
  }
  // Geometry is held by the trajectory station. MWD contains additional drilling channels only.
  static final List<String> GEOMETRY_KEYS=List.of("north","east","northing","easting","offset_north","offset_east","offset_n","offset_e","tvd","inclination","azimuth","md","dogleg","dls","curvature","dogleg_angle","closure_distance","closure_azimuth","horizontal_length","apparent_horizontal_length","total_displacement","true_azimuth","total_azimuth","build_rate","turn_rate","channels");
  static Map<String,Object> additionalMeasurements(Map<String,Object> input){
    var values=normalizeMeasurements(input);GEOMETRY_KEYS.forEach(values::remove);
    for(String key:List.of("timestamp","observed_at","well_id","source","device_source","_units","units"))values.remove(key);
    return values;
  }
  /** Flatten extension channels carried in a realtime event's raw source record. */
  static Map<String,Object> realtimeAdditionalMeasurements(Map<String,Object> input){
    var values=new LinkedHashMap<String,Object>();
    if(input!=null&&input.get("raw") instanceof Map<?,?> raw)
      values.putAll(additionalMeasurements(stringMap(raw)));
    var direct=additionalMeasurements(input);
    direct.remove("raw");
    values.putAll(direct);
    return values;
  }
  /** Keep source unit declarations beside the canonical values in MWD storage. */
  static Map<String,Object> realtimeMeasurementUnits(Map<String,Object> input){
    var units=new LinkedHashMap<String,Object>();
    if(input!=null&&input.get("raw") instanceof Map<?,?> raw)
      collectUnits(stringMap(raw),units);
    collectUnits(input,units);
    return units;
  }
  private static void collectUnits(Map<String,Object> input,Map<String,Object> units){
    if(input==null)return;
    for(String key:List.of("_units","units"))
      if(input.get(key) instanceof Map<?,?> declared)units.putAll(stringMap(declared));
  }
  /** Legacy log viscosity is funnel time; live sensor viscosity remains dynamic viscosity. */
  static Map<String,Object> normalizeEngineering(String group,Map<String,Object> input) {
    var result=normalize(input);
    if(!"drilling_logs".equals(group))return result;
    var sourceValues=new LinkedHashMap<String,Object>(SourceRegistryController.obj(result.get("source_values")));
    if(sourceValues.containsKey("viscosity")){
      Object original=sourceValues.remove("viscosity");
      sourceValues.putIfAbsent("funnel_viscosity_s",original);result.put("source_values",sourceValues);
    }
    Object legacy=result.remove("viscosity");
    if(legacy==null)return result;
    Object current=result.get("funnel_viscosity_s");
    if(current==null||"".equals(current))result.put("funnel_viscosity_s",legacy);
    else if(!sameValue(current,legacy)){
      var conflicts=new LinkedHashMap<String,Object>(SourceRegistryController.obj(result.get("_conflicts")));
      conflicts.put("funnel_viscosity_s",List.of(current,legacy));
      result.put("funnel_viscosity_s",null);result.put("_conflicts",conflicts);result.put("_merge_status","CONFLICT");
    }
    return result;
  }
  private static Map<String,Object> normalizeAliases(Map<String,Object> input,Map<String,List<String>> aliases,boolean strict) {
    var result=new LinkedHashMap<String,Object>(input==null?Map.of():input);
    var conflicts=new ArrayList<Object>();
    if(result.get("field_alias_conflicts") instanceof List<?> previous)conflicts.addAll(previous);
    for(var entry:aliases.entrySet()){
      var keys=new ArrayList<String>();keys.add(entry.getKey());keys.addAll(entry.getValue());
      Object selected=null;
      for(String key:keys){
        Object value=result.get(key);
        if(value instanceof String text)value=text.trim();
        if(value==null||"".equals(value))continue;
        if(selected==null){selected=value;result.put(entry.getKey(),value);}
        else if(!sameValue(selected,value)){
          if(strict)throw new IllegalArgumentException("字段 "+entry.getKey()+" 与旧字段 "+key+" 的值冲突，请只提交确认后的统一字段");
          var conflict=Map.of("field",entry.getKey(),"canonical_value",selected,"source_key",key,"source_value",value);
          if(!conflicts.contains(conflict))conflicts.add(conflict);
        }
      }
      entry.getValue().forEach(result::remove);
    }
    if(!conflicts.isEmpty())result.put("field_alias_conflicts",conflicts);
    return result;
  }
  private static boolean sameValue(Object left,Object right){
    if(Objects.equals(left,right))return true;
    if(left instanceof Number&&right instanceof Number)try{
      return new java.math.BigDecimal(left.toString()).compareTo(new java.math.BigDecimal(right.toString()))==0;
    }catch(NumberFormatException ignored){return false;}
    return false;
  }
  private static Map<String,Object> stringMap(Map<?,?> input){
    var result=new LinkedHashMap<String,Object>();input.forEach((key,value)->result.put(key.toString(),value));return result;
  }
}
