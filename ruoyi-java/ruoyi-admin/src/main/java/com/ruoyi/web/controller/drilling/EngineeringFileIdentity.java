package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.http.HttpStatus;

/** File editions belong to an engineering level, independently of numerical revisions. */
final class EngineeringFileIdentity {
  static final Map<String,String> ROLES=Map.of("ENGINEERING_REPORT","工程设计","TRAJECTORY_DATA","测斜数据","PRODUCTION_DATA","钻井报表","CEMENTING_DATA","固井数据","WELL_SUMMARY","完井数据");
  private static final String MIGRATION="FILE_LEVEL_IDENTITY_V1";
  static void migrate(JdbcTemplate db){
    db.execute("CREATE TABLE IF NOT EXISTS drilling_engineering_file_identity(document_file_id BIGINT PRIMARY KEY,node_id BIGINT NOT NULL,document_role VARCHAR(32) NOT NULL,edition_no INT NOT NULL,file_name VARCHAR(255) NOT NULL,content_sha256 CHAR(64) NOT NULL,UNIQUE KEY uk_file_level_name(node_id,file_name),UNIQUE KEY uk_file_level_edition(node_id,document_role,edition_no),UNIQUE KEY uk_file_level_content(node_id,document_role,content_sha256),FOREIGN KEY(document_file_id) REFERENCES drilling_engineering_document_file(document_file_id) ON DELETE CASCADE,FOREIGN KEY(node_id) REFERENCES drilling_engineering_node(node_id),CHECK(edition_no>0)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci");
    new TransactionTemplate(new DataSourceTransactionManager(Objects.requireNonNull(db.getDataSource()))).executeWithoutResult(tx->{
      db.queryForList("SELECT migration_key FROM drilling_engineering_migration WHERE migration_key=? FOR UPDATE",MIGRATION);
      if(!db.queryForList("SELECT migration_key FROM drilling_engineering_migration WHERE migration_key=?",MIGRATION).isEmpty())return;
      var before=new LinkedHashMap<String,Object>();before.put("documents",db.queryForList("SELECT * FROM drilling_engineering_document"));before.put("files",db.queryForList("SELECT * FROM drilling_engineering_document_file"));
      // Old PLAN/SURVEY entries are internal data revisions, not extra file levels.
      db.update("UPDATE drilling_engineering_document d JOIN drilling_engineering_node old ON old.node_id=d.node_id JOIN (SELECT field_id,wellbore_id,MIN(node_id) node_id FROM drilling_engineering_node WHERE node_type='WELLBORE' AND status='ACTIVE' GROUP BY field_id,wellbore_id) owner ON owner.field_id=old.field_id AND owner.wellbore_id=old.wellbore_id SET d.node_id=owner.node_id WHERE old.node_type IN ('PLAN','SURVEY')");
      var rows=db.queryForList("SELECT df.*,d.node_id,d.document_role,d.revision_id,r.revision_note,n.node_name,n.node_type,n.well_id,w.well_name,s.file_id,s.source_format,s.metadata_json,f.sha256,f.original_name,COALESCE(sr.status,'PENDING') review_status FROM drilling_engineering_document_file df JOIN drilling_engineering_document d ON d.document_id=df.document_id JOIN drilling_engineering_node n ON n.node_id=d.node_id JOIN drilling_source_document s ON s.source_id=df.source_id JOIN data_file f ON f.file_id=s.file_id LEFT JOIN drilling_well w ON w.well_id=n.well_id LEFT JOIN drilling_engineering_revision r ON r.revision_id=d.revision_id LEFT JOIN drilling_source_review sr ON sr.source_id=s.source_id ORDER BY df.create_time,df.document_file_id");
      Map<String,Integer> editions=new HashMap<>();Map<String,Long> content=new HashMap<>();Set<String> usedNames=new HashSet<>();List<Long> removed=new ArrayList<>();
      for(var row:rows){
        long file=id(row.get("document_file_id")),node=id(row.get("node_id"));
        String role=normalizeRole(row),state=Objects.toString(row.get("usage_state"),"DRAFT");
        db.update("UPDATE drilling_engineering_document SET document_role=? WHERE document_id=?",role,row.get("document_id"));
        if("DELETED".equals(state))continue;
        String key=node+":"+role+":"+row.get("sha256");
        if(content.containsKey(key)){db.update("DELETE FROM drilling_engineering_document_file WHERE document_file_id=?",file);removed.add(file);continue;}
        content.put(key,file);String group=node+":"+role;int edition=editions.merge(group,1,Integer::sum);
        var properties=SourceRegistryController.obj(row.get("properties_json"));
        String custom=Objects.toString(properties.get("display_name"),"").trim();
        String name=!custom.isBlank()&&!usedNames.contains(node+":"+custom.toLowerCase(Locale.ROOT))?custom:defaultName(Objects.toString(row.get("well_name"),Objects.toString(row.get("node_name"),"工程")),role,edition);
        // A legitimate manual name survives cleanup. Resolve only actual
        // same-level collisions, never alter the archived original filename.
        if(usedNames.contains(node+":"+name.toLowerCase(Locale.ROOT)))name=defaultName(Objects.toString(row.get("node_name"),"工程"),role,edition)+"_"+file;
        usedNames.add(node+":"+name.toLowerCase(Locale.ROOT));
        String normalized=Set.of("FORBIDDEN","WITHDRAWN").contains(state)?"FORBIDDEN":"CONFIRMED".equals(row.get("review_status"))?"ACTIVE":"DRAFT";
        properties.remove("canonical_document_file_id");properties.remove("auto_display_name");properties.put("display_name",name);
        String reason=Objects.toString(properties.getOrDefault("revision_reason",properties.get("note")),"");if(reason.isBlank())reason=Objects.toString(row.get("revision_note"),"");properties.put("revision_reason",reason);
        db.update("UPDATE drilling_engineering_document_file SET edition_no=?,usage_state=?,file_label=?,properties_json=? WHERE document_file_id=?",edition,normalized,name,JSON.toJSONString(properties),file);
        insert(db,file,node,role,edition,name,Objects.toString(row.get("sha256")));
      }
      db.update("DELETE d FROM drilling_engineering_document d LEFT JOIN drilling_engineering_document_file df ON df.document_id=d.document_id WHERE df.document_file_id IS NULL");
      before.put("removed_duplicate_file_relations",removed);before.put("retained_original_objects",true);
      db.update("INSERT INTO drilling_engineering_migration(migration_key,manifest_json) VALUES(?,?)",MIGRATION,JSON.toJSONString(before));
    });
    migrateOwnerNames(db);
  }
  /** Correct generated names only; well-level multi-bore reports stay at well level. */
  private static void migrateOwnerNames(JdbcTemplate db){
    final String migration="FILE_OWNER_NAMES_V3";
    new TransactionTemplate(new DataSourceTransactionManager(Objects.requireNonNull(db.getDataSource()))).executeWithoutResult(tx->{
      db.queryForList("SELECT migration_key FROM drilling_engineering_migration WHERE migration_key=? FOR UPDATE",MIGRATION);
      if(!db.queryForList("SELECT migration_key FROM drilling_engineering_migration WHERE migration_key=?",migration).isEmpty())return;
      var changed=new ArrayList<Map<String,Object>>();
      var rows=db.queryForList("SELECT i.*,df.file_label,df.properties_json,n.node_type,n.node_name,w.well_name,b.wellbore_name FROM drilling_engineering_file_identity i JOIN drilling_engineering_document_file df ON df.document_file_id=i.document_file_id JOIN drilling_engineering_node n ON n.node_id=i.node_id LEFT JOIN drilling_well w ON w.well_id=n.well_id LEFT JOIN drilling_wellbore b ON b.wellbore_id=n.wellbore_id ORDER BY i.document_file_id");
      for(var row:rows){
        String old=Objects.toString(row.get("file_name")),role=Objects.toString(row.get("document_role"));int edition=((Number)row.get("edition_no")).intValue();
        var properties=SourceRegistryController.obj(row.get("properties_json"));
        String legacy=defaultName(Objects.toString(row.get("well_name"),Objects.toString(row.get("node_name"),"工程")),role,edition);
        String previousBoreName=defaultName(Objects.toString(row.get("node_name"),"工程"),role,edition);
        if(!old.equals(legacy)&&!old.equals(previousBoreName)&&!"SYSTEM".equals(properties.get("name_source")))continue;
        String corrected=defaultName(ownerName(row),role,edition);
        if(old.equals(corrected))continue;
        // Never overwrite a legitimate manual name in this level.
        if(!db.queryForList("SELECT document_file_id FROM drilling_engineering_file_identity WHERE node_id=? AND file_name=? AND document_file_id<>?",row.get("node_id"),corrected,row.get("document_file_id")).isEmpty())continue;
        changed.add(new LinkedHashMap<>(row));properties.put("display_name",corrected);properties.put("name_source","SYSTEM");properties.remove("auto_display_name");
        db.update("UPDATE drilling_engineering_file_identity SET file_name=? WHERE document_file_id=?",corrected,row.get("document_file_id"));
        db.update("UPDATE drilling_engineering_document_file SET file_label=?,properties_json=? WHERE document_file_id=?",corrected,JSON.toJSONString(properties),row.get("document_file_id"));
      }
      db.update("INSERT INTO drilling_engineering_migration(migration_key,manifest_json) VALUES(?,?)",migration,JSON.toJSONString(Map.of("previous_rows",changed,"scope","generated file names only; no owner, edition or trajectory-pointer changes")));
    });
  }
  static String ownerName(Map<String,Object> node){
    if(Set.of("WELLBORE","PLAN","SURVEY").contains(Objects.toString(node.get("node_type"),""))){
      String bore=Objects.toString(node.get("wellbore_name"),Objects.toString(node.get("node_name"),"")).trim();
      String well=Objects.toString(node.get("well_name"),"").trim();
      if(!bore.isBlank())return well.isBlank()||bore.toLowerCase(Locale.ROOT).startsWith(well.toLowerCase(Locale.ROOT))?bore:well+"_"+bore;
    }
    return Objects.toString(node.get("node_name"),Objects.toString(node.get("well_name"),"工程"));
  }
  static String normalizeRole(Map<String,Object> row){
    String role=Objects.toString(row.get("document_role"),"");
    var p=SourceRegistryController.obj(row.get("properties_json"));
    if("DESIGN".equals(p.get("trajectory_kind"))&&Set.of("TRAJECTORY_DATA","TRAJECTORY_REPORT").contains(role))return "ENGINEERING_REPORT";
    if(ROLES.containsKey(role))return role;
    String text=Objects.toString(row.get("original_name"),"").toLowerCase(Locale.ROOT);
    if(text.matches(".*(固井|cement).*"))return "CEMENTING_DATA";
    if(text.matches(".*(完井|completion|well.?summary).*"))return "WELL_SUMMARY";
    if(text.matches(".*(日报|班报|drilling.?report|daily.?report).*"))return "PRODUCTION_DATA";
    if("ACTUAL".equals(p.get("trajectory_kind"))||"TRAJECTORY_REPORT".equals(role)||text.matches(".*(测斜|井斜|survey|_actual).*"))return "TRAJECTORY_DATA";
    return "ENGINEERING_REPORT";
  }
  static Long canonicalNode(JdbcTemplate db,Long node){
    var n=db.queryForMap("SELECT node_id,field_id,wellbore_id,node_type FROM drilling_engineering_node WHERE node_id=?",node);
    if(Set.of("PLAN","SURVEY").contains(n.get("node_type"))){var rows=db.queryForList("SELECT node_id FROM drilling_engineering_node WHERE field_id=? AND wellbore_id=? AND node_type='WELLBORE' AND status='ACTIVE' ORDER BY node_id LIMIT 1",n.get("field_id"),n.get("wellbore_id"));if(!rows.isEmpty())return id(rows.get(0).get("node_id"));}
    return node;
  }
  static void lock(JdbcTemplate db,Long node){db.queryForList("SELECT node_id FROM drilling_engineering_node WHERE node_id=? FOR UPDATE",node);}
  static int nextEdition(JdbcTemplate db,Long node,String role){Integer maximum=db.queryForObject("SELECT MAX(i.edition_no) FROM drilling_engineering_file_identity i JOIN drilling_engineering_document_file df ON df.document_file_id=i.document_file_id WHERE i.node_id=? AND JSON_CONTAINS(COALESCE(JSON_EXTRACT(df.properties_json,'$.document_roles'),JSON_ARRAY(i.document_role)),JSON_QUOTE(?))",Integer.class,node,role);return maximum==null?1:maximum+1;}
  static String defaultName(String asset,String role,int edition){return asset.replaceAll("[\\\\/:*?\"<>|\\p{Cntrl}]","_")+"_"+ROLES.getOrDefault(role,"工程设计")+"_"+edition;}
  static String name(Object value){String name=Objects.toString(value,"").trim();if(name.isBlank()||name.length()>255||name.matches("(?s).*[\\p{Cntrl}].*"))throw new IllegalArgumentException("文件名称不能为空，最多255个字符，不能含控制字符");return name;}
  static int edition(Object value,int fallback){if(value==null)return fallback;try{double number=Double.parseDouble(value.toString());if(!Double.isFinite(number)||number<1||number>Integer.MAX_VALUE||number!=Math.rint(number))throw new NumberFormatException();return (int)number;}catch(Exception e){throw new IllegalArgumentException("文件版次必须为正整数");}}
  static void check(JdbcTemplate db,Long node,String role,int edition,String name,Long except){
    if(!ROLES.containsKey(role))throw new IllegalArgumentException("文件用途仅支持工程设计、测斜数据、钻井报表、固井数据、完井数据");
    for(var row:db.queryForList("SELECT document_file_id,file_name,document_role,edition_no FROM drilling_engineering_file_identity WHERE node_id=? AND (file_name=? OR (document_role=? AND edition_no=?))",node,name,role,edition)){
      if(except!=null&&except.equals(id(row.get("document_file_id"))))continue;
      throw new ResponseStatusException(HttpStatus.CONFLICT,name.equalsIgnoreCase(Objects.toString(row.get("file_name")))?"同一工程层级的文件名称已存在":"同一工程层级的文件用途与版次已存在，请刷新后修改版次");
    }
  }
  static void insert(JdbcTemplate db,Long file,Long node,String role,int edition,String name,String hash){check(db,node,role,edition,name,file);db.update("INSERT INTO drilling_engineering_file_identity(document_file_id,node_id,document_role,edition_no,file_name,content_sha256) VALUES(?,?,?,?,?,?)",file,node,role,edition,name,hash);}
  static void metadata(JdbcTemplate db,Long file,Map<String,Object> input){
    var row=db.queryForMap("SELECT * FROM drilling_engineering_file_identity WHERE document_file_id=? FOR UPDATE",file);Long node=id(row.get("node_id"));lock(db,node);
    String role=Objects.toString(row.get("document_role")),name=input.containsKey("file_name")?name(input.get("file_name")):Objects.toString(row.get("file_name"));int edition=edition(input.get("file_edition_no"),((Number)row.get("edition_no")).intValue());
    check(db,node,role,edition,name,file);
    var old=db.queryForMap("SELECT df.properties_json,df.usage_state,s.file_id FROM drilling_engineering_document_file df JOIN drilling_source_document s ON s.source_id=df.source_id WHERE df.document_file_id=?",file);
    String state=Objects.toString(input.getOrDefault("file_usage_state",old.getOrDefault("usage_state","ACTIVE")));if(!Set.of("ACTIVE","DRAFT","FORBIDDEN").contains(state))throw new IllegalArgumentException("文件状态仅支持草稿、启用、禁用");
    if(!"ACTIVE".equals(state))EngineeringUsageGuard.requireFileUnused(db,id(old.get("file_id")));
    var properties=SourceRegistryController.obj(old.get("properties_json"));properties.put("display_name",name);String reason=Objects.toString(input.getOrDefault("file_revision_reason",properties.getOrDefault("revision_reason","")),"").trim();if(reason.length()>1000)throw new IllegalArgumentException("文件修订原因最多1000字");properties.put("revision_reason",reason);
    var roles=FilePurposes.normalize(input.getOrDefault("document_roles",properties.get("document_roles")),role);FilePurposes.check(db,node,edition,file,roles);properties.put("document_roles",roles);
    if(!name.equals(Objects.toString(row.get("file_name"))))properties.put("name_source","MANUAL");
    db.update("UPDATE drilling_engineering_file_identity SET file_name=?,edition_no=? WHERE document_file_id=?",name,edition,file);
    db.update("UPDATE drilling_engineering_document_file SET file_label=?,edition_no=?,usage_state=?,properties_json=? WHERE document_file_id=?",name,edition,state,JSON.toJSONString(properties),file);
  }
  private static Long id(Object value){return SourceRegistryController.id(value);}
}
