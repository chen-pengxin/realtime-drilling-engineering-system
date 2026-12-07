package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.http.HttpStatus;

/** File editions belong to an engineering level, independently of numerical revisions. */
final class EngineeringFileIdentity {
  static final Map<String,String> ROLES=Map.of("ENGINEERING_REPORT","工程设计","TRAJECTORY_DATA","测斜数据","PRODUCTION_DATA","钻井报表","CEMENTING_DATA","固井数据","WELL_SUMMARY","完井数据");
  static void initialize(JdbcTemplate db){
    db.execute("CREATE TABLE IF NOT EXISTS drilling_engineering_file_identity(document_file_id BIGINT PRIMARY KEY,node_id BIGINT NOT NULL,document_role VARCHAR(32) NOT NULL,edition_no INT NOT NULL,file_name VARCHAR(255) NOT NULL,content_sha256 CHAR(64) NOT NULL,UNIQUE KEY uk_file_level_name(node_id,file_name),UNIQUE KEY uk_file_level_edition(node_id,document_role,edition_no),UNIQUE KEY uk_file_level_content(node_id,document_role,content_sha256),FOREIGN KEY(document_file_id) REFERENCES drilling_engineering_document_file(document_file_id) ON DELETE CASCADE,FOREIGN KEY(node_id) REFERENCES drilling_engineering_node(node_id),CHECK(edition_no>0)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci");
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
    var n=db.queryForMap("SELECT node_id,well_group_id,wellbore_id,node_type FROM drilling_engineering_node WHERE node_id=?",node);
    if(Set.of("PLAN","SURVEY").contains(n.get("node_type"))){var rows=db.queryForList("SELECT node_id FROM drilling_engineering_node WHERE well_group_id=? AND wellbore_id=? AND node_type='WELLBORE' AND status='ACTIVE' ORDER BY node_id LIMIT 1",n.get("well_group_id"),n.get("wellbore_id"));if(!rows.isEmpty())return id(rows.get(0).get("node_id"));}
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
    var old=db.queryForMap("SELECT df.properties_json,df.usage_state,s.file_id FROM drilling_engineering_document_file df JOIN drilling_file_source s ON s.source_id=df.source_id WHERE df.document_file_id=?",file);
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
