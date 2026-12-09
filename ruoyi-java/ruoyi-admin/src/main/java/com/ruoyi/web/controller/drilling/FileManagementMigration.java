package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;

/** One-time conversion. Retires the former file/engineering revision storage after checking file references. */
final class FileManagementMigration {
  private final JdbcTemplate db;
  FileManagementMigration(JdbcTemplate db){this.db=db;}
  private boolean table(String name){return db.queryForObject("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name=? AND table_type='BASE TABLE'",Integer.class,name)>0;}
  private boolean column(String t,String c){return db.queryForObject("SELECT COUNT(*) FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name=? AND column_name=?",Integer.class,t,c)>0;}
  private void add(String t,String c,String ddl){if(!column(t,c))db.execute("ALTER TABLE "+t+" ADD COLUMN "+c+" "+ddl);}
  private boolean constraint(String name){return db.queryForObject("SELECT COUNT(*) FROM information_schema.table_constraints WHERE table_schema=DATABASE() AND table_name='data_file' AND constraint_name=?",Integer.class,name)>0;}
  void migrate(){
    if(!table("data_file"))return;
    if(db.queryForObject("SELECT COUNT(*) FROM drilling_schema_version WHERE version_code='V103_FILE_TABLES' AND status='APPLIED'",Integer.class)>0)return;
    add("data_file","system_name","VARCHAR(255) NULL");add("data_file","edition_no","INT NOT NULL DEFAULT 1");
    add("data_file","block_id","BIGINT NULL");add("data_file","well_id","BIGINT NULL");add("data_file","wellbore_id","BIGINT NULL");
    add("data_file","revision_reason","VARCHAR(1000) NOT NULL DEFAULT ''");add("data_file","file_status","VARCHAR(16) NOT NULL DEFAULT 'ACTIVE'");add("data_file","file_format","VARCHAR(32) NOT NULL DEFAULT 'UNKNOWN'");
    add("data_file","parse_status","VARCHAR(24) NOT NULL DEFAULT 'UNPARSED'");add("data_file","confirmed_by","VARCHAR(64) NULL");add("data_file","confirmed_at","DATETIME NULL");add("data_file","updated_at","DATETIME NULL");
    add("drilling_well","engineering_category","VARCHAR(24) NOT NULL DEFAULT 'WELL'");add("drilling_well","catalog_row_version","INT NOT NULL DEFAULT 1");
    add("drilling_wellbore","catalog_status","VARCHAR(16) NOT NULL DEFAULT 'ACTIVE'");add("drilling_wellbore","catalog_row_version","INT NOT NULL DEFAULT 1");
    db.execute("CREATE TABLE IF NOT EXISTS drilling_file_purpose(file_id BIGINT NOT NULL,purpose_code VARCHAR(32) NOT NULL,PRIMARY KEY(file_id,purpose_code),FOREIGN KEY(file_id) REFERENCES data_file(file_id) ON DELETE CASCADE) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4");
    db.execute("CREATE TABLE IF NOT EXISTS drilling_file_data_source(file_data_source_id BIGINT AUTO_INCREMENT PRIMARY KEY,file_id BIGINT NOT NULL,data_table VARCHAR(64) NOT NULL,data_record_id BIGINT NOT NULL,data_column VARCHAR(64) NOT NULL DEFAULT '',source_location VARCHAR(384) NOT NULL DEFAULT '',source_row_no INT NOT NULL DEFAULT 0,source_column_name VARCHAR(128) NOT NULL DEFAULT '',UNIQUE KEY uk_file_data(file_id,data_table,data_record_id,data_column,source_location,source_row_no,source_column_name),KEY ix_data_file(data_table,data_record_id),FOREIGN KEY(file_id) REFERENCES data_file(file_id) ON DELETE CASCADE) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4");
    db.execute("CREATE TABLE IF NOT EXISTS drilling_file_parse_cache(file_id BIGINT PRIMARY KEY,parse_result_json JSON NOT NULL,error_message TEXT NULL,created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,expires_at DATETIME NOT NULL,KEY ix_parse_expiry(expires_at),FOREIGN KEY(file_id) REFERENCES data_file(file_id) ON DELETE CASCADE) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4");
    if(db.queryForObject("SELECT COUNT(*) FROM drilling_schema_version WHERE version_code='V103_FILE_METADATA' AND status='APPLIED'",Integer.class)==0){
    db.update("UPDATE data_file SET system_name=COALESCE(NULLIF(display_name,''),original_name),edition_no=version_no,file_format=CASE WHEN original_name LIKE '%.%' THEN LEFT(LOWER(SUBSTRING_INDEX(original_name,'.',-1)),32) ELSE 'UNKNOWN' END");
    if(table("drilling_engineering_node")){
      db.update("UPDATE drilling_well w JOIN drilling_engineering_node n ON n.well_id=w.well_id AND n.node_type='WELL' AND n.entity_kind='PLANNED_RELIEF' SET w.engineering_category=n.entity_kind");
      db.update("UPDATE drilling_wellbore b SET catalog_status='ARCHIVED' WHERE EXISTS(SELECT 1 FROM drilling_engineering_node n WHERE n.wellbore_id=b.wellbore_id AND n.node_type='WELLBORE' AND n.status='ARCHIVED') AND NOT EXISTS(SELECT 1 FROM drilling_engineering_node n WHERE n.wellbore_id=b.wellbore_id AND n.node_type='WELLBORE' AND n.status='ACTIVE')");
    }
    if(table("drilling_file_source")){
      var files=db.queryForList("SELECT f.file_id FROM data_file f ORDER BY f.file_id");
      for(var file:files){Object fileId=file.get("file_id");
        var sources=db.queryForList("SELECT source_id,parse_status,reviewed_by,reviewed_at FROM drilling_file_source WHERE file_id=? ORDER BY (status='CONFIRMED') DESC,reviewed_at DESC,source_id DESC",fileId);
        if(!sources.isEmpty()){var source=sources.get(0);db.update("UPDATE data_file SET parse_status=?,confirmed_by=?,confirmed_at=? WHERE file_id=?",source.get("parse_status"),source.get("reviewed_by"),source.get("reviewed_at"),fileId);}
        var attached=db.queryForList("SELECT df.*,d.document_role,n.node_type,n.well_group_id AS assigned_group,n.well_id AS assigned_well,n.wellbore_id AS assigned_bore,r.revision_note FROM drilling_engineering_document_file df JOIN drilling_file_source s ON s.source_id=df.source_id JOIN drilling_engineering_document d ON d.document_id=df.document_id JOIN drilling_engineering_node n ON n.node_id=d.node_id LEFT JOIN drilling_engineering_revision r ON r.revision_id=d.revision_id WHERE s.file_id=? ORDER BY (JSON_EXTRACT(df.properties_json,'$.canonical_document_file_id') IS NULL) DESC,df.document_file_id DESC",fileId);
        if(!attached.isEmpty()){
          var selected=attached.get(0);var props=SourceRegistryController.obj(selected.get("properties_json"));
          db.update("UPDATE data_file SET system_name=?,edition_no=?,revision_reason=?,file_status=?,file_format=? WHERE file_id=?",Objects.toString(props.get("display_name"),Objects.toString(selected.get("file_label"),"")),selected.get("edition_no"),Objects.toString(props.get("revision_reason"),Objects.toString(selected.get("revision_note"),"")),selected.get("usage_state"),selected.get("representation_format"),fileId);
          var groupIds=new LinkedHashSet<Object>();var wellIds=new LinkedHashSet<Object>();var boreIds=new LinkedHashSet<Object>();
          boolean groupFile=false,wellFile=false;
          for(var row:attached){groupIds.add(row.get("assigned_group"));if(row.get("assigned_well")!=null)wellIds.add(row.get("assigned_well"));if(row.get("assigned_bore")!=null)boreIds.add(row.get("assigned_bore"));String type=Objects.toString(row.get("node_type"));if(type.equals("INBOX")||type.equals("WELL_GROUP"))groupFile=true;if(type.equals("WELL"))wellFile=true;
            var p=SourceRegistryController.obj(row.get("properties_json"));for(String role:FilePurposes.normalize(p.get("document_roles"),Objects.toString(row.get("document_role"))))db.update("INSERT IGNORE INTO drilling_file_purpose(file_id,purpose_code) VALUES(?,?)",fileId,role);
          }
          Object block=null,group=null,well=null,bore=null;
          if(groupIds.size()>1){var marks=String.join(",",Collections.nCopies(groupIds.size(),"?"));var blocks=db.queryForList("SELECT DISTINCT block_id FROM drilling_well_group WHERE well_group_id IN ("+marks+")",groupIds.toArray());if(blocks.size()!=1)throw new IllegalStateException("同一文件跨区块归属，须先核对文件编号："+fileId);block=blocks.get(0).get("block_id");}
          else if(groupFile||wellIds.size()!=1)group=groupIds.iterator().next();
          else if(wellFile||boreIds.size()!=1)well=wellIds.iterator().next();
          else bore=boreIds.iterator().next();
          db.update("UPDATE data_file SET block_id=?,well_group_id=?,well_id=?,wellbore_id=? WHERE file_id=?",block,group,well,bore,fileId);
        }
      }
      // Field mappings are small audit instructions, not copies of parsed values.
      db.update("UPDATE drilling_operation_log l JOIN drilling_file_source s ON JSON_UNQUOTE(JSON_EXTRACT(l.detail_json,'$.sourceId'))=CAST(s.source_id AS CHAR) SET l.detail_json=JSON_SET(l.detail_json,'$.sourceId',s.file_id) WHERE l.action='MAP_SOURCE_FIELDS'");
      // Existing MWD source identifiers are translated once; they are not retained as a second file identifier.
      if(table("drilling_mwd_measurement")&&column("drilling_mwd_measurement","source_id"))db.update("UPDATE drilling_mwd_measurement m JOIN drilling_file_source s ON s.source_id=m.source_id SET m.source_id=s.file_id");
    }
    db.update("UPDATE data_file SET system_name=original_name WHERE system_name IS NULL OR system_name=''");
    if(db.queryForObject("SELECT COUNT(*) FROM data_file WHERE (block_id IS NOT NULL)+(well_group_id IS NOT NULL)+(well_id IS NOT NULL)+(wellbore_id IS NOT NULL)>1 OR ((block_id IS NOT NULL)+(well_group_id IS NOT NULL)+(well_id IS NOT NULL)+(wellbore_id IS NOT NULL)=0 AND NOT(file_category='REFERENCE' AND business_type='STANDARD'))",Long.class)!=0)throw new IllegalStateException("存在工程归属不明确的文件，迁移停止");
      db.update("INSERT INTO drilling_schema_version(version_code,script_name,status,applied_by,notes) VALUES('V103_FILE_METADATA','FileManagementMigration','APPLIED','application','旧文件元数据转换完成，允许中断后继续清理旧表')");
    }
    // Large temporary arrays are reproducible from originals. No permanent parse/confirmation JSON is carried over.
    for(String view:List.of("drilling_import_candidate","drilling_import_manifest","drilling_import_section"))db.execute("DROP VIEW IF EXISTS "+view);
    for(String old:List.of("drilling_engineering_file_identity","drilling_engineering_head","drilling_engineering_revision_data","drilling_engineering_document_file","drilling_engineering_document","drilling_engineering_revision","drilling_import_buffer","drilling_file_source","drilling_engineering_node"))if(table(old)){
      for(var fk:db.queryForList("SELECT DISTINCT table_name,constraint_name FROM information_schema.key_column_usage WHERE constraint_schema=DATABASE() AND referenced_table_name=?",old))db.execute("ALTER TABLE `"+fk.get("TABLE_NAME")+"` DROP FOREIGN KEY `"+fk.get("CONSTRAINT_NAME")+"`");
      db.execute("DROP TABLE "+old);
    }
    if(table("drilling_mwd_measurement")&&column("drilling_mwd_measurement","source_id"))db.execute("ALTER TABLE drilling_mwd_measurement CHANGE COLUMN source_id file_id BIGINT NULL");
    if(table("drilling_mwd_measurement")&&db.queryForObject("SELECT COUNT(*) FROM information_schema.table_constraints WHERE constraint_schema=DATABASE() AND table_name='drilling_mwd_measurement' AND constraint_name='fk_mwd_file'",Integer.class)==0)db.execute("ALTER TABLE drilling_mwd_measurement ADD CONSTRAINT fk_mwd_file FOREIGN KEY(file_id) REFERENCES data_file(file_id)");
    for(String col:List.of("display_name","version_no","parent_file_id"))if(column("data_file",col)){
      for(var fk:db.queryForList("SELECT constraint_name FROM information_schema.key_column_usage WHERE table_schema=DATABASE() AND table_name='data_file' AND column_name=? AND referenced_table_name IS NOT NULL",col))db.execute("ALTER TABLE data_file DROP FOREIGN KEY `"+fk.get("CONSTRAINT_NAME")+"`");
      db.execute("ALTER TABLE data_file DROP COLUMN "+col);
    }
    for(String[] scope:new String[][]{{"block_id","drilling_block"},{"well_group_id","drilling_well_group"},{"well_id","drilling_well"},{"wellbore_id","drilling_wellbore"}})if(!constraint("fk_file_scope_"+scope[0]))db.execute("ALTER TABLE data_file ADD CONSTRAINT fk_file_scope_"+scope[0]+" FOREIGN KEY("+scope[0]+") REFERENCES "+scope[1]+"("+scope[0]+")");
    db.execute("ALTER TABLE data_file MODIFY system_name VARCHAR(255) NOT NULL");
    if(!constraint("ck_file_scope"))db.execute("ALTER TABLE data_file ADD CONSTRAINT ck_file_scope CHECK((block_id IS NOT NULL)+(well_group_id IS NOT NULL)+(well_id IS NOT NULL)+(wellbore_id IS NOT NULL)<=1)");
    if(!constraint("ck_file_edition"))db.execute("ALTER TABLE data_file ADD CONSTRAINT ck_file_edition CHECK(edition_no>0)");
    for(String scope:List.of("block_id","well_group_id","well_id","wellbore_id"))if(db.queryForObject("SELECT COUNT(*) FROM information_schema.statistics WHERE table_schema=DATABASE() AND table_name='data_file' AND index_name=?",Integer.class,"ix_file_"+scope+"_name")==0)db.execute("ALTER TABLE data_file ADD KEY ix_file_"+scope+"_name("+scope+",system_name)");
    db.update("INSERT INTO drilling_schema_version(version_code,script_name,status,applied_by,notes) VALUES('V103_FILE_TABLES','FileManagementMigration','APPLIED','application','文件登记、用途、正式数据来源、解析暂存四表；删除工程修订和目录副本')");
  }
}
