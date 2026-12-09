package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.datasource.init.ScriptUtils;

/** Apply the first-version domain model before any application writers start. */
final class FirstVersionDataModel {
  private final JdbcTemplate db;
  FirstVersionDataModel(JdbcTemplate db){this.db=db;}
  private boolean table(String name){return db.queryForObject("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name=?",Integer.class,name)>0;}
  private boolean column(String table,String column){return db.queryForObject("SELECT COUNT(*) FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name=? AND column_name=?",Integer.class,table,column)>0;}
  private void add(String table,String column,String ddl){if(!column(table,column))db.execute("ALTER TABLE `"+table+"` ADD COLUMN `"+column+"` "+ddl);}
  private void dropForeignKeys(String target){
    for(var r:db.queryForList("SELECT DISTINCT table_name,constraint_name FROM information_schema.key_column_usage WHERE table_schema=DATABASE() AND referenced_table_name=?",target))db.execute("ALTER TABLE `"+r.get("TABLE_NAME")+"` DROP FOREIGN KEY `"+r.get("CONSTRAINT_NAME")+"`");
  }
  public void migrate(){
    if(!table("drilling_well")||db.queryForObject("SELECT COUNT(*) FROM drilling_schema_version WHERE version_code='V101_FIRST_VERSION_MODEL' AND status='APPLIED'",Integer.class)>0)return;
    renameHierarchy();mergeVersions();mergeFileState();
    EngineeringBusinessStore.schema(db);materializeBusiness();
    for(String name:List.of("drilling_document_section","drilling_document_parse","drilling_source_extraction","drilling_reference_material","drilling_well_alias","drilling_well_group_config","drilling_engineering_migration"))if(table(name)){dropForeignKeys(name);db.execute("DROP TABLE `"+name+"`");}
    db.execute((org.springframework.jdbc.core.ConnectionCallback<Void>)c->{ScriptUtils.executeSqlScript(c,new ClassPathResource("drilling/import-buffer.sql"));return null;});
    normalizeKeys();cleanMeasurementCopies();
    db.update("INSERT INTO drilling_schema_version(version_code,script_name,status,applied_by,notes) VALUES('V101_FIRST_VERSION_MODEL','FirstVersionDataModel','APPLIED','application','井组统一命名；正式业务数据独立存储；合并文件确认状态与轨迹版本；临时解析缓存')");
  }
  private void renameHierarchy(){
    for(String old:List.of("drilling_field","drilling_field_config","drilling_field_member","drilling_field_organization","drilling_field_wellbore"))if(table(old))db.execute("RENAME TABLE `"+old+"` TO `"+old.replace("drilling_field","drilling_well_group")+"`");
    for(var c:db.queryForList("SELECT table_name,column_name FROM information_schema.columns WHERE table_schema=DATABASE() AND (column_name LIKE '%field_id' OR column_name IN ('field_name','field_code'))")){
      String t=c.get("TABLE_NAME").toString(),old=c.get("COLUMN_NAME").toString();
      db.execute("ALTER TABLE `"+t+"` RENAME COLUMN `"+old+"` TO `"+old.replace("field_id","well_group_id").replace("field_name","well_group_name").replace("field_code","well_group_code")+"`");
    }
    var checks=db.queryForList("SELECT t.table_name,t.constraint_name,c.check_clause FROM information_schema.table_constraints t JOIN information_schema.check_constraints c ON c.constraint_schema=t.constraint_schema AND c.constraint_name=t.constraint_name WHERE t.table_schema=DATABASE() AND t.constraint_type='CHECK' AND c.check_clause LIKE '%''FIELD''%'");
    for(var r:checks){String t=r.get("TABLE_NAME").toString(),n=r.get("CONSTRAINT_NAME").toString();db.execute("ALTER TABLE `"+t+"` DROP CHECK `"+n+"`");db.execute("ALTER TABLE `"+t+"` ADD CONSTRAINT `"+n+"` CHECK ("+r.get("CHECK_CLAUSE").toString().replace("'FIELD'","'WELL_GROUP'")+") NOT ENFORCED");}
    for(String t:List.of("drilling_engineering_node","drilling_organization_scope"))if(table(t)){
      String col=t.equals("drilling_engineering_node")?"node_type":"scope_type";if(column(t,col))db.update("UPDATE "+t+" SET "+col+"='WELL_GROUP' WHERE "+col+"='FIELD'");
    }
    for(var r:checks)db.execute("ALTER TABLE `"+r.get("TABLE_NAME")+"` ALTER CHECK `"+r.get("CONSTRAINT_NAME")+"` ENFORCED");
    for(String name:List.of("length_unit","angle_unit","tvd_positive","default_sf_threshold","config_json"))if(column("drilling_well_group",name))db.execute("ALTER TABLE drilling_well_group DROP COLUMN `"+name+"`");
    db.update("UPDATE sys_menu SET perms=REPLACE(perms,'drilling:field:','drilling:wellGroup:') WHERE perms LIKE '%drilling:field:%'");
  }
  private void mergeVersions(){
    if(!table("drilling_survey_version"))return;
    var links=db.queryForList("SELECT table_name,column_name,referenced_column_name,constraint_name FROM information_schema.key_column_usage WHERE table_schema=DATABASE() AND referenced_table_name IN ('drilling_survey_version','drilling_trajectory_version')");
    dropForeignKeys("drilling_survey_version");dropForeignKeys("drilling_trajectory_version");
    var extension=new ArrayList<String>();
    if(table("drilling_trajectory_version")){
      if(db.queryForObject("SELECT COUNT(*) FROM drilling_trajectory_version t LEFT JOIN drilling_survey_version s ON s.survey_version_id=t.survey_version_id WHERE s.survey_version_id IS NULL",Long.class)>0)throw new IllegalStateException("轨迹版本表存在缺少业务头的数据，迁移已停止");
      for(var c:db.queryForList("SELECT column_name,column_type FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='drilling_trajectory_version' AND column_name NOT IN ('survey_version_id','create_time') ORDER BY ordinal_position")){
        String name=c.get("COLUMN_NAME").toString();add("drilling_survey_version",name,c.get("COLUMN_TYPE")+" NULL");extension.add(name);
      }
      db.update("UPDATE drilling_survey_version s JOIN drilling_trajectory_version t ON t.survey_version_id=s.survey_version_id SET "+String.join(",",extension.stream().map(c->"s.`"+c+"`=t.`"+c+"`").toList()));
      db.execute("DROP TABLE drilling_trajectory_version");
    }
    db.execute("RENAME TABLE drilling_survey_version TO drilling_trajectory_version");
    if(table("drilling_survey_station"))db.execute("RENAME TABLE drilling_survey_station TO drilling_trajectory_station");
    // Defaults permit the header and geometry/reference update in the same transaction.
    db.execute("ALTER TABLE drilling_trajectory_version MODIFY well_id BIGINT NULL,MODIFY version_no INT NOT NULL DEFAULT 0,MODIFY config_version INT NOT NULL DEFAULT 0,MODIFY source_format VARCHAR(32) NOT NULL DEFAULT 'UNKNOWN',MODIFY reference_json JSON NULL,ADD UNIQUE KEY uk_trajectory_content(wellbore_id,trajectory_kind,content_sha256),ADD UNIQUE KEY uk_trajectory_number(wellbore_id,trajectory_kind,trajectory_version_no)");
    for(var link:links){String t=link.get("TABLE_NAME").toString();if(t.equals("drilling_trajectory_version"))continue;if(t.equals("drilling_survey_version"))t="drilling_trajectory_version";if(t.equals("drilling_survey_station"))t="drilling_trajectory_station";if(!table(t))continue;String c=link.get("COLUMN_NAME").toString();restoreForeignKey(t,c,link.get("CONSTRAINT_NAME").toString(),link.get("REFERENCED_COLUMN_NAME").toString());}
    db.execute("ALTER TABLE drilling_trajectory_version ADD CONSTRAINT fk_trajectory_wellbore FOREIGN KEY(wellbore_id) REFERENCES drilling_wellbore(wellbore_id)");
  }
  private void restoreForeignKey(String table,String column,String name,String primary){
    if(db.queryForObject("SELECT COUNT(*) FROM `"+table+"` c LEFT JOIN drilling_trajectory_version p ON c.`"+column+"`=p.`"+primary+"` WHERE c.`"+column+"` IS NOT NULL AND p.`"+primary+"` IS NULL",Long.class)>0)
      throw new IllegalStateException("轨迹版本关联存在孤立记录："+table+"."+column);
    // In-place addition avoids copying large persisted plan/collision JSON after validating the references.
    db.execute((org.springframework.jdbc.core.ConnectionCallback<Void>)connection->{
      try(var statement=connection.createStatement()){
        statement.execute("SET FOREIGN_KEY_CHECKS=0");
        try{statement.execute("ALTER TABLE `"+table+"` ADD CONSTRAINT `"+name+"` FOREIGN KEY (`"+column+"`) REFERENCES drilling_trajectory_version(`"+primary+"`), ALGORITHM=INPLACE");}
        finally{statement.execute("SET FOREIGN_KEY_CHECKS=1");}
      }
      return null;
    });
  }
  private void mergeFileState(){
    if(table("drilling_source_document"))db.execute("RENAME TABLE drilling_source_document TO drilling_file_source");
    add("drilling_file_source","status","VARCHAR(24) NOT NULL DEFAULT 'PENDING'");add("drilling_file_source","confirmed_json","JSON NULL");add("drilling_file_source","reviewed_by","VARCHAR(64) NULL");add("drilling_file_source","reviewed_at","DATETIME NULL");add("drilling_file_source","review_note","VARCHAR(500) NULL");
    if(table("drilling_source_review")){db.update("UPDATE drilling_file_source s JOIN drilling_source_review r ON r.source_id=s.source_id SET s.status=r.status,s.confirmed_json=r.confirmed_json,s.reviewed_by=r.reviewed_by,s.reviewed_at=r.reviewed_at,s.review_note=r.review_note");dropForeignKeys("drilling_source_review");db.execute("DROP TABLE drilling_source_review");}
    if(table("drilling_source_measurement"))db.execute("RENAME TABLE drilling_source_measurement TO drilling_mwd_measurement");
    if(table("drilling_mwd_measurement")){
      db.execute("ALTER TABLE drilling_mwd_measurement MODIFY source_id BIGINT NULL");
      add("drilling_mwd_measurement","source_name","VARCHAR(255) NULL");
      if(db.queryForObject("SELECT COUNT(*) FROM information_schema.statistics WHERE table_schema=DATABASE() AND table_name='drilling_mwd_measurement' AND index_name='uk_stream_measurement'",Integer.class)==0)db.execute("ALTER TABLE drilling_mwd_measurement ADD UNIQUE KEY uk_stream_measurement(wellbore_id,source_name,record_sha256)");
    }
  }
  private void materializeBusiness(){
    for(var bore:db.queryForList("SELECT wellbore_id,well_id,reference_json FROM drilling_wellbore")){
      Object id=bore.get("wellbore_id");var ref=SourceRegistryController.obj(bore.get("reference_json"));
      var sourceIds=db.queryForList("SELECT DISTINCT s.source_id FROM drilling_file_source s JOIN drilling_engineering_document_file f ON f.source_id=s.source_id JOIN drilling_engineering_document d ON d.document_id=f.document_id JOIN drilling_engineering_node n ON n.node_id=d.node_id WHERE n.well_id=? AND (n.wellbore_id IS NULL OR n.wellbore_id=?) AND n.status='ACTIVE' AND f.usage_state='ACTIVE' ORDER BY s.source_id",Long.class,bore.get("well_id"),id);
      var sources=new ArrayList<Map<String,Object>>();
      for(Long sourceId:sourceIds)sources.add(db.queryForMap("SELECT source_id,JSON_EXTRACT(metadata_json,'$.engineering_tables') engineering_tables FROM drilling_file_source WHERE source_id=?",sourceId));
      var basic=new LinkedHashMap<String,Object>(EngineeringBusinessStore.basic(db,id));for(var source:sources)basic.putAll(SourceRegistryController.obj(SourceRegistryController.obj(source.get("engineering_tables")).get("basic")));basic.putAll(SourceRegistryController.obj(ref.get("engineering_basic")));
      if(!basic.isEmpty())EngineeringBusinessStore.basic(db,id,basic);
      var existing=EngineeringBusinessStore.equipment(db,id);var preserved=new LinkedHashMap<String,Object>(ref);if(!preserved.containsKey("engineering_equipment"))preserved.put("engineering_equipment",existing);
      var values=EngineeringEquipmentMerge.merge(sources,preserved);for(String group:EngineeringBusinessStore.TABLES.keySet())EngineeringBusinessStore.equipment(db,id,group,values.get(group));
      for(String key:List.of("engineering_basic","engineering_equipment","engineering_equipment_import_cache","engineering_equipment_confirmed_groups"))ref.remove(key);
      db.update("UPDATE drilling_wellbore SET reference_json=? WHERE wellbore_id=?",JSON.toJSONString(ref),id);
    }
    for(var v:db.queryForList("SELECT survey_version_id FROM drilling_trajectory_version WHERE JSON_CONTAINS_PATH(reference_json,'one','$.design_nodes','$.design_details')")){
      var ref=SourceRegistryController.obj(db.queryForObject("SELECT reference_json FROM drilling_trajectory_version WHERE survey_version_id=?",String.class,v.get("survey_version_id")));EngineeringBusinessStore.designNodes(db,v.get("survey_version_id"),ref.remove("design_nodes"));
      ref.remove("design_details");db.update("UPDATE drilling_trajectory_version SET reference_json=? WHERE survey_version_id=?",JSON.toJSONString(ref),v.get("survey_version_id"));
    }
    db.update("UPDATE drilling_file_source SET metadata_json=JSON_REMOVE(metadata_json,'$.engineering_tables','$.business_measurements','$.text_excerpt','$.original_engineering_tables','$.entity_basic'),diagnostics_json=NULL");
  }
  private void cleanMeasurementCopies(){
    if(table("drilling_mwd_measurement")){
      String paths=String.join(",",EngineeringFieldNames.GEOMETRY_KEYS.stream().map(k->"'$."+k+"'").toList());
      long last=0;
      for(;;){
        var ids=db.queryForList("SELECT measurement_id FROM drilling_mwd_measurement WHERE measurement_id>? ORDER BY measurement_id LIMIT 5000",Long.class,last);
        if(ids.isEmpty())break;long end=ids.get(ids.size()-1);
        db.update("DELETE FROM drilling_mwd_measurement WHERE measurement_id>? AND measurement_id<=? AND JSON_LENGTH(JSON_REMOVE(values_json,"+paths+",'$.timestamp','$.observed_at'))=0",last,end);
        db.update("UPDATE drilling_mwd_measurement SET values_json=JSON_SET(JSON_REMOVE(values_json,"+paths+"),'$.md',md),units_json=JSON_SET(JSON_REMOVE(units_json,"+paths+"),'$.md','m') WHERE measurement_id>? AND measurement_id<=?",last,end);
        last=end;
      }
    }
    for(var row:db.queryForList("SELECT source_id,source_path FROM drilling_file_source")){
      String path=Objects.toString(row.get("source_path"),"").replace('\\','/');
      if(path.startsWith("/")||path.matches("^[A-Za-z]:/.*"))db.update("UPDATE drilling_file_source SET source_path=? WHERE source_id=?",path.substring(path.lastIndexOf('/')+1),row.get("source_id"));
    }
  }
  private Object keys(Object x){
    if(x instanceof Map<?,?> m){var out=new LinkedHashMap<String,Object>();m.forEach((key,value)->{String k=key.toString().replace("field_id","well_group_id").replace("fieldId","wellGroupId").replace("field_name","well_group_name").replace("fieldName","wellGroupName");if(k.equals("field")&&(m.containsKey("well")||m.containsKey("wellbore")||m.containsKey("block")))k="well_group";out.put(k,keys(value));});return out;}
    if(x instanceof List<?> l)return l.stream().map(this::keys).toList();
    return "FIELD".equals(x)?"WELL_GROUP":x;
  }
  private void normalizeKeys(){
    for(var col:db.queryForList("SELECT table_name,column_name FROM information_schema.columns WHERE table_schema=DATABASE() AND data_type='json' AND table_name IN ('drilling_file_source','drilling_wellbore','drilling_trajectory_version','drilling_engineering_node','drilling_engineering_document','drilling_engineering_document_file','drilling_neighbor_selection','drilling_workspace_draft','drilling_realtime_connector','drilling_engineering_config')")){
      String t=col.get("TABLE_NAME").toString(),c=col.get("COLUMN_NAME").toString();
      var pk=db.queryForList("SELECT column_name FROM information_schema.key_column_usage WHERE table_schema=DATABASE() AND table_name=? AND constraint_name='PRIMARY' ORDER BY ordinal_position",String.class,t);if(pk.isEmpty())continue;
      for(var row:db.queryForList("SELECT "+String.join(",",pk.stream().map(k->"`"+k+"`").toList())+",`"+c+"` AS payload FROM `"+t+"` WHERE CAST(`"+c+"` AS CHAR) REGEXP '\"(field|field_id|fieldId|field_name|fieldName|resolved_field_id|import_scope_field_id)\"'")){
        Object parsed=JSON.parse(row.get("payload").toString());var args=new ArrayList<Object>();args.add(JSON.toJSONString(keys(parsed)));pk.forEach(k->args.add(row.get(k)));db.update("UPDATE `"+t+"` SET `"+c+"`=? WHERE "+String.join(" AND ",pk.stream().map(k->"`"+k+"`=?").toList()),args.toArray());
      }
    }
  }
}
