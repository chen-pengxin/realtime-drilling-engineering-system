package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;

/** Authoritative cleaned business rows. Original-file previews are not a business database. */
final class EngineeringBusinessStore {
  static final Map<String,String> TABLES=Map.ofEntries(
      Map.entry("formations","drilling_formation"),Map.entry("bha_runs","drilling_bha_run"),
      Map.entry("stabilizers","drilling_stabilizer"),Map.entry("motors","drilling_motor"),Map.entry("bits","drilling_bit"),
      Map.entry("drilling_time","drilling_time"),Map.entry("mud_performance","drilling_mud_property"),Map.entry("drilling_logs","drilling_daily_log"),Map.entry("borehole_diameters","drilling_borehole_diameter"));
  private static Map<String,Object> obj(Object value){return SourceRegistryController.obj(value);}
  static void schema(JdbcTemplate db){
    for(String name:TABLES.values())db.execute("CREATE TABLE IF NOT EXISTS "+name+" (record_id BIGINT AUTO_INCREMENT PRIMARY KEY,wellbore_id BIGINT NOT NULL,row_order INT NOT NULL,record_json JSON NOT NULL,UNIQUE KEY uk_business_order(wellbore_id,row_order),FOREIGN KEY(wellbore_id) REFERENCES drilling_wellbore(wellbore_id) ON DELETE CASCADE) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4");
    db.execute("CREATE TABLE IF NOT EXISTS drilling_training_generation(generation_id BIGINT AUTO_INCREMENT PRIMARY KEY,wellbore_id BIGINT NOT NULL,survey_version_id BIGINT NOT NULL,content_sha256 CHAR(64) NOT NULL,row_count INT NOT NULL,valid_count INT NOT NULL,data_json JSON NOT NULL,create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,UNIQUE KEY uk_training_generation(survey_version_id,content_sha256),FOREIGN KEY(wellbore_id) REFERENCES drilling_wellbore(wellbore_id) ON DELETE CASCADE,FOREIGN KEY(survey_version_id) REFERENCES drilling_trajectory_version(survey_version_id) ON DELETE CASCADE) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4");
    db.execute("CREATE TABLE IF NOT EXISTS drilling_wellbore_basic(wellbore_id BIGINT PRIMARY KEY,values_json JSON NOT NULL,FOREIGN KEY(wellbore_id) REFERENCES drilling_wellbore(wellbore_id) ON DELETE CASCADE) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4");
    db.execute("CREATE TABLE IF NOT EXISTS drilling_design_node(node_id BIGINT AUTO_INCREMENT PRIMARY KEY,survey_version_id BIGINT NOT NULL,node_order INT NOT NULL,md DOUBLE NOT NULL,record_json JSON NOT NULL,UNIQUE KEY uk_design_node(survey_version_id,node_order),FOREIGN KEY(survey_version_id) REFERENCES drilling_trajectory_version(survey_version_id) ON DELETE CASCADE) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4");
  }
  /** Only the rows of one group, without provenance lookups; used on the prediction path. */
  static List<Map<String,Object>> rows(JdbcTemplate db,Object bore,String group){
    String table=TABLES.get(group);if(table==null)throw new IllegalArgumentException("未知工程数据表");
    var rows=new ArrayList<Map<String,Object>>();
    for(var stored:db.queryForList("SELECT record_json FROM "+table+" WHERE wellbore_id=? ORDER BY row_order",bore))rows.add(obj(stored.get("record_json")));
    return rows;
  }
  static Map<String,Object> equipment(JdbcTemplate db,Object bore){
    var out=new LinkedHashMap<String,Object>();
    for(var group:TABLES.entrySet()){
      var rows=new ArrayList<Map<String,Object>>();
      Map<Object,List<Map<String,Object>>> groupedSources=new HashMap<>();
      if("borehole_diameters".equals(group.getKey()))for(var source:db.queryForList("SELECT s.data_record_id,s.file_id source_id,s.source_location source_locator,s.source_row_no source_row FROM drilling_file_data_source s JOIN drilling_borehole_diameter d ON d.record_id=s.data_record_id WHERE s.data_table='drilling_borehole_diameter' AND d.wellbore_id=? ORDER BY s.file_id",bore)){
        Object record=source.remove("data_record_id");groupedSources.computeIfAbsent(record,key->new ArrayList<>()).add(source);
      }
      for(var stored:db.queryForList("SELECT record_id,record_json FROM "+group.getValue()+" WHERE wellbore_id=? ORDER BY row_order",bore)){
        var row=obj(stored.get("record_json"));row.put("_record_id",stored.get("record_id"));
        var sources="borehole_diameters".equals(group.getKey())?groupedSources.getOrDefault(stored.get("record_id"),List.of()):db.queryForList("SELECT file_id source_id,source_location source_locator,source_row_no source_row FROM drilling_file_data_source WHERE data_table=? AND data_record_id=? ORDER BY file_id",group.getValue(),stored.get("record_id"));
        if(!sources.isEmpty()){row.put("_provenance",sources);row.put("_source_count",sources.size());}
        rows.add(row);
      }
      out.put(group.getKey(),rows);
    }
    return out;
  }
  static List<Map<String,Object>> diameterProfile(JdbcTemplate db,Object bore){
    if(bore==null)return List.of();
    return db.queryForList("SELECT record_json FROM drilling_borehole_diameter WHERE wellbore_id=? ORDER BY row_order",bore).stream()
        .map(row->obj(row.get("record_json")))
        .filter(row->!EngineeringEquipmentMerge.conflicted(row)&&row.get("md") instanceof Number&&row.get("hole_diameter_m") instanceof Number)
        .map(row->Map.of("md",row.get("md"),"hole_diameter_m",row.get("hole_diameter_m")))
        .sorted(Comparator.comparingDouble(row->((Number)row.get("md")).doubleValue())).toList();
  }
  static void equipment(JdbcTemplate db,Object bore,String group,Object values){
    String table=TABLES.get(group);if(table==null)throw new IllegalArgumentException("未知工程数据表");
    var existing=db.queryForList("SELECT record_id,record_json FROM "+table+" WHERE wellbore_id=? ORDER BY row_order",bore);
    var prior=new HashMap<String,Object>();var available=new HashSet<Object>();
    for(var old:existing){var value=obj(old.get("record_json"));String key=EngineeringEquipmentMerge.identity(group,value);if(key==null)key=SurveyVersionMetadata.canonical(value);prior.put(key,old.get("record_id"));available.add(old.get("record_id"));}
    // Shift positions first so a reorder cannot collide with an unchanged row's unique index.
    db.update("UPDATE "+table+" SET row_order=-record_id WHERE wellbore_id=?",bore);
    var retained=new HashSet<Object>();int order=0;
    if(values instanceof List<?> rows)for(Object value:rows){
      var row=new LinkedHashMap<String,Object>(obj(value));Object requested=row.remove("_record_id");
      Object evidence=row.remove("_provenance");row.remove("_source_count");
      String key=EngineeringEquipmentMerge.identity(group,row);if(key==null)key=SurveyVersionMetadata.canonical(row);
      Object record=requested!=null&&available.contains(SourceRegistryController.id(requested))?SourceRegistryController.id(requested):prior.get(key);
      row.remove("source_locator");row.remove("source_row");row.remove("source_id");
      if(record==null||retained.contains(record)){
        db.update("INSERT INTO "+table+"(wellbore_id,row_order,record_json) VALUES(?,?,?)",bore,order,JSON.toJSONString(row));record=db.queryForObject("SELECT LAST_INSERT_ID()",Long.class);
      }else db.update("UPDATE "+table+" SET row_order=?,record_json=? WHERE record_id=? AND wellbore_id=?",order,JSON.toJSONString(row),record,bore);
      retained.add(record);order++;
      if(evidence instanceof List<?> sources)for(Object item:sources){var source=obj(item);Object sourceFile=source.get("source_id");Long file=sourceFile!=null&&sourceFile.toString().matches("[0-9]+")?SourceRegistryController.id(sourceFile):null;if(file!=null){FileDataSources.link(db,file,table,record,Objects.toString(source.get("source_locator"),""),source.get("source_row"));}}
    }
    for(Object record:available)if(!retained.contains(record)){db.update("DELETE FROM drilling_file_data_source WHERE data_table=? AND data_record_id=?",table,record);db.update("DELETE FROM "+table+" WHERE record_id=? AND wellbore_id=?",record,bore);}
    if("borehole_diameters".equals(group)){
      var profile=diameterProfile(db,bore);
      if(profile.isEmpty())db.update("UPDATE drilling_wellbore SET reference_json=JSON_REMOVE(reference_json,'$.borehole_diameter_signature') WHERE wellbore_id=?",bore);
      else db.update("UPDATE drilling_wellbore SET reference_json=JSON_SET(COALESCE(reference_json,JSON_OBJECT()),'$.borehole_diameter_signature',?) WHERE wellbore_id=?",NativeEngineSupport.hash(SurveyVersionMetadata.canonical(profile)),bore);
    }

  }
  static Map<String,Object> basic(JdbcTemplate db,Object bore){var rows=db.queryForList("SELECT values_json FROM drilling_wellbore_basic WHERE wellbore_id=?",bore);return rows.isEmpty()?new LinkedHashMap<>():obj(rows.get(0).get("values_json"));}
  static void basic(JdbcTemplate db,Object bore,Map<String,Object> values){db.update("INSERT INTO drilling_wellbore_basic(wellbore_id,values_json) VALUES(?,?) ON DUPLICATE KEY UPDATE values_json=VALUES(values_json)",bore,JSON.toJSONString(values));}
  static void designNodes(JdbcTemplate db,Object version,Object nodes){
    db.update("DELETE FROM drilling_design_node WHERE survey_version_id=?",version);
    if(nodes instanceof List<?> rows){var batch=new ArrayList<Object[]>();int i=0;for(Object row:rows){var r=obj(row);if(r.get("md")!=null)batch.add(new Object[]{version,i++,r.get("md"),JSON.toJSONString(r)});}DrillingRowInsert.insert(db,"INSERT INTO drilling_design_node(survey_version_id,node_order,md,record_json) VALUES",batch,"");}
  }
  static List<Map<String,Object>> designNodes(JdbcTemplate db,Object version){return db.queryForList("SELECT record_json FROM drilling_design_node WHERE survey_version_id=? ORDER BY node_order",version).stream().map(r->obj(r.get("record_json"))).toList();}
  static void compactReference(JdbcTemplate db,Object version,Object parent,Map<String,Object> reference){
    Object nodes=reference.remove("design_nodes");
    if(nodes==null&&parent!=null)nodes=designNodes(db,parent);
    if(nodes!=null)designNodes(db,version,nodes);
    reference.remove("design_details");reference.remove("source_engineering_basic");
  }
  private EngineeringBusinessStore(){}
}
