package com.ruoyi.web.controller.drilling;

import java.math.BigDecimal;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;

/** Merge observations by engineering identity without choosing a conflicting source. */
final class EngineeringEquipmentMerge {
  private static Map<String,Object> obj(Object x){return SourceRegistryController.obj(x);}
  private static boolean empty(Object x){return x==null||x.toString().isBlank();}
  private static Object normalized(Object x){
    if(x instanceof Number)return new BigDecimal(x.toString()).stripTrailingZeros().toPlainString();
    if(x instanceof Map<?,?> m){var out=new TreeMap<String,Object>();m.forEach((k,v)->{if(!k.toString().startsWith("_")&&!k.toString().startsWith("source_"))out.put(k.toString(),normalized(v));});return out;}
    if(x instanceof List<?> l)return l.stream().map(EngineeringEquipmentMerge::normalized).toList();
    return x==null?null:x.toString().trim();
  }
  private static String identity(String group,Map<String,Object> r){
    List<String> keys=switch(group){
      case "drilling_time"->List.of("md");
      case "formations"->!empty(r.get("base_md"))?List.of("base_md"):!empty(r.get("design_base_md"))?List.of("design_base_md"):List.of("design_base_tvd");
      case "mud_performance"->List.of("sample_date","sample_time","sample_md","sample_point");
      case "drilling_logs"->List.of("date","start_time","end_time","from_md","to_md","hole_depth_md");
      case "stabilizers"->List.of("from_md","to_md","stabilizer_no");
      case "bha_runs","motors","bits"->List.of("from_md","to_md");
      default->List.of();
    };
    if(keys.isEmpty()||keys.stream().allMatch(k->empty(r.get(k))))return null;
    // Incomplete intervals and undated logs cannot identify the same observation.
    if(Set.of("bha_runs","motors","bits","stabilizers").contains(group)&&(empty(r.get("from_md"))||empty(r.get("to_md"))))return null;
    if("drilling_logs".equals(group)&&empty(r.get("date")))return null;
    return Objects.toString(r.get("data_role"),"ACTUAL")+keys.stream().map(k->Objects.toString(normalized(r.get(k)),"")).toList().toString();
  }
  private static void provenance(Map<String,Object> target,Map<String,Object> incoming,Object source){
    var evidence=new ArrayList<Object>();
    if(target.get("_provenance") instanceof List<?> p)evidence.addAll(p);
    if(incoming.get("_provenance") instanceof List<?> p)for(Object item:p){if(!evidence.contains(item))evidence.add(item);}
    else {var p=new LinkedHashMap<String,Object>();if(source!=null)p.put("source_id",source);for(String k:List.of("source_locator","source_row"))if(incoming.get(k)!=null)p.put(k,incoming.get(k));if(!p.isEmpty()&&!evidence.contains(p))evidence.add(p);}
    target.put("_provenance",evidence);target.put("_source_count",evidence.size());
  }
  private static void add(String group,LinkedHashMap<String,Map<String,Object>> rows,Object raw,Object source){
    var incoming=EngineeringFieldNames.normalizeEngineering(group,obj(raw));String identity=identity(group,incoming);
    String key=identity==null?"unkeyed:"+SurveyVersionMetadata.canonical(normalized(incoming)):identity;
    var target=rows.get(key);
    if(target==null){target=new LinkedHashMap<>(incoming);rows.put(key,target);provenance(target,incoming,source);return;}
    var conflicts=new LinkedHashMap<>(obj(target.get("_conflicts")));
    var prior=obj(incoming.get("_conflicts"));
    for(var entry:incoming.entrySet()){
      String k=entry.getKey();Object value=entry.getValue();
      if(k.startsWith("_")||k.startsWith("source_")||empty(value))continue;
      if(conflicts.containsKey(k)||prior.containsKey(k))continue;
      Object old=target.get(k);
      if(empty(old))target.put(k,value);
      else if(!Objects.equals(normalized(old),normalized(value))){conflicts.put(k,new ArrayList<>(List.of(old,value)));target.put(k,null);}
    }
    for(var entry:prior.entrySet()){var values=new ArrayList<Object>();if(conflicts.get(entry.getKey()) instanceof List<?> list)values.addAll(list);if(entry.getValue() instanceof List<?> list)for(Object item:list)if(!values.contains(item))values.add(item);conflicts.put(entry.getKey(),values);target.put(entry.getKey(),null);}
    // A third source may add another candidate; never fill a known conflict as a gap.
    for(String k:new ArrayList<>(conflicts.keySet())){var values=new ArrayList<Object>((List<?>)conflicts.get(k));Object candidate=incoming.get(k);if(!empty(candidate)&&values.stream().noneMatch(v->Objects.equals(normalized(v),normalized(candidate))))values.add(candidate);conflicts.put(k,values);target.put(k,null);}
    if(!conflicts.isEmpty()){target.put("_conflicts",conflicts);target.put("_merge_status","CONFLICT");}
    provenance(target,incoming,source);
  }
  static Map<String,Object> merge(List<Map<String,Object>> sources,Map<String,Object> reference){
    var result=new LinkedHashMap<String,Object>();var current=obj(reference.get("engineering_equipment"));
    var confirmed=reference.get("engineering_equipment_confirmed_groups") instanceof List<?> list?list:List.of();
    for(String group:EngineeringEquipmentData.GROUPS){
      boolean imported=Boolean.TRUE.equals(reference.get("engineering_equipment_import_cache"));
      if(current.get(group) instanceof List<?> rows&&(confirmed.contains(group)||(rows.isEmpty()&&!imported))){result.put(group,rows.stream().map(row->EngineeringFieldNames.normalizeEngineering(group,obj(row))).toList());continue;}
      var merged=new LinkedHashMap<String,Map<String,Object>>();var seen=new HashSet<Object>();
      for(var source:sources){Object id=source.get("source_id");if(id!=null&&!seen.add(id))continue;Object raw=obj(source.get("engineering_tables")).get(group);if(raw instanceof List<?> rows)for(Object row:rows)add(group,merged,row,id);}
      if(!imported&&current.get(group) instanceof List<?> rows)for(Object row:rows)add(group,merged,row,null);
      result.put(group,new ArrayList<>(merged.values()));
    }
    return result;
  }
  static List<Map<String,Object>> sources(JdbcTemplate db,Object well,Object bore){
    String projection=String.join(",",EngineeringEquipmentData.GROUPS.stream().sorted().map(k->"'"+k+"',JSON_EXTRACT(s.metadata_json,'$.engineering_tables."+k+"')").toList());
    return db.queryForList("SELECT s.source_id,JSON_OBJECT("+projection+") AS engineering_tables FROM drilling_source_document s JOIN drilling_engineering_document_file df ON df.source_id=s.source_id JOIN drilling_engineering_document d ON d.document_id=df.document_id JOIN drilling_engineering_node n ON n.node_id=d.node_id WHERE n.well_id=? AND (n.wellbore_id IS NULL OR n.wellbore_id=?) AND n.status='ACTIVE' AND df.usage_state='ACTIVE' ORDER BY s.source_id",well,bore);
  }
  static boolean conflicted(Map<String,Object> row){return row!=null&&!obj(row.get("_conflicts")).isEmpty();}
}
