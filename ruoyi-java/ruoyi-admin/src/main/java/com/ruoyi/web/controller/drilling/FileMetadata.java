package com.ruoyi.web.controller.drilling;

import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.http.HttpStatus;

/** File naming, editions and scope constraints against the single file register. */
final class FileMetadata {
  static final Map<String,String> ROLES=Map.of("ENGINEERING_REPORT","工程设计","TRAJECTORY_DATA","测斜数据","PRODUCTION_DATA","钻井报表","CEMENTING_DATA","固井数据","WELL_SUMMARY","完井数据");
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
  static String ownerName(Map<String,Object> node){
    if(Set.of("WELLBORE","PLAN","SURVEY").contains(Objects.toString(node.get("node_type"),""))){
      String bore=Objects.toString(node.get("wellbore_name"),Objects.toString(node.get("node_name"),"")).trim();
      String well=Objects.toString(node.get("well_name"),"").trim();
      if(!bore.isBlank())return well.isBlank()||bore.toLowerCase(Locale.ROOT).startsWith(well.toLowerCase(Locale.ROOT))?bore:well+"_"+bore;
    }
    return Objects.toString(node.get("node_name"),Objects.toString(node.get("well_name"),"工程"));
  }
  static String defaultName(String asset,String role,int edition){return asset.replaceAll("[\\\\/:*?\"<>|\\p{Cntrl}]","_")+"_"+ROLES.getOrDefault(role,"工程设计")+"_"+edition;}
  static String name(Object value){String name=Objects.toString(value,"").trim();if(name.isBlank()||name.length()>255||name.matches("(?s).*[\\p{Cntrl}].*"))throw new IllegalArgumentException("文件名称不能为空，最多255个字符，不能含控制字符");return name;}
  static int edition(Object value,int fallback){if(value==null)return fallback;try{double number=Double.parseDouble(value.toString());if(!Double.isFinite(number)||number<1||number>Integer.MAX_VALUE||number!=Math.rint(number))throw new NumberFormatException();return (int)number;}catch(Exception e){throw new IllegalArgumentException("文件版次必须为正整数");}}
  static void lock(JdbcTemplate db,Long node){
    if(node<0){long base=node<-2000000000000L?-2000000000000L:-1000000000000L;String table=base==-2000000000000L?"drilling_well_group":"drilling_block";String key=base==-2000000000000L?"well_group_id":"block_id";db.queryForList("SELECT "+key+" FROM "+table+" WHERE "+key+"=? FOR UPDATE",base-node);}
    else {boolean bore=node%10==2;db.queryForList("SELECT "+(bore?"wellbore_id":"well_id")+" FROM "+(bore?"drilling_wellbore":"drilling_well")+" WHERE "+(bore?"wellbore_id":"well_id")+"=? FOR UPDATE",node/10);}
  }
  static int nextEdition(JdbcTemplate db,Long node,String role){return nextEdition(db,node,role,null);}
  static int nextEdition(JdbcTemplate db,Long node,String role,Long except){Integer max=db.queryForObject("SELECT MAX(f.edition_no) FROM "+FileSql.FILES+" f JOIN drilling_file_purpose p ON p.file_id=f.file_id WHERE f.node_id=? AND p.purpose_code=? AND f.status='ACTIVE' AND (? IS NULL OR f.file_id<>?)",Integer.class,node,role,except,except);return max==null?1:max+1;}
  static void requireConfirmedForActivation(Map<String,Object> file,String state){
    if("ACTIVE".equals(state)&&file.get("confirmed_at")==null)
      throw new IllegalArgumentException("请先确认文件的工程关联和解析结果，再启用文件");
  }
  static void check(JdbcTemplate db,Long node,String role,int edition,String name,Long except){
    if(!ROLES.containsKey(role))throw new IllegalArgumentException("文件用途无效");
    Integer count=db.queryForObject("SELECT COUNT(*) FROM "+FileSql.FILES+" f WHERE f.node_id=? AND f.system_name=? AND (? IS NULL OR f.file_id<>?) AND f.status='ACTIVE'",Integer.class,node,name,except,except);
    if(count>0)throw new ResponseStatusException(HttpStatus.CONFLICT,"同一工程层级的文件系统名称已存在");
    FilePurposes.check(db,node,edition,except,List.of(role));
  }
  static void assign(JdbcTemplate db,Long file,Map<String,Object> node){
    String type=Objects.toString(node.get("node_type"));Object block=null,group=null,well=null,bore=null;
    switch(type){case "BLOCK"->block=node.get("block_id");case "WELL_GROUP","INBOX"->group=node.get("well_group_id");case "WELL"->well=node.get("well_id");case "WELLBORE","PLAN","SURVEY"->bore=node.get("wellbore_id");default->throw new IllegalArgumentException("请选择实际工程层级");}
    db.update("UPDATE data_file SET block_id=?,well_group_id=?,well_id=?,wellbore_id=? WHERE file_id=?",block,group,well,bore,file);
  }
  static void assignCommon(JdbcTemplate db,Long file,List<Map<String,Object>> associations){
    if(associations.isEmpty())return;
    var blocks=new LinkedHashSet<Long>();var groups=new LinkedHashSet<Long>();var wells=new LinkedHashSet<Long>();var bores=new LinkedHashSet<Long>();
    for(var a:associations){groups.add(SourceRegistryController.id(a.get("resolved_well_group_id")));wells.add(SourceRegistryController.id(a.get("resolved_well_id")));bores.add(SourceRegistryController.id(a.get("resolved_wellbore_id")));blocks.add(SourceRegistryController.id(a.get("resolved_block_id")));}
    if(blocks.size()!=1||blocks.contains(null))throw new IllegalArgumentException("同一文件的工程数据必须属于同一区块");
    var n=new LinkedHashMap<String,Object>();n.put("node_type","BLOCK");n.put("block_id",blocks.iterator().next());
    if(groups.size()==1&&!groups.contains(null)){n.put("node_type","WELL_GROUP");n.put("well_group_id",groups.iterator().next());
      if(wells.size()==1&&!wells.contains(null)){n.put("node_type","WELL");n.put("well_id",wells.iterator().next());
        if(bores.size()==1&&!bores.contains(null)){n.put("node_type","WELLBORE");n.put("wellbore_id",bores.iterator().next());}}}
    assign(db,file,n);
  }
  static void insert(JdbcTemplate db,Long file,Long node,String role,int edition,String name,String hash){check(db,node,role,edition,name,file);db.update("UPDATE data_file SET system_name=?,edition_no=? WHERE file_id=?",name,edition,file);db.update("INSERT IGNORE INTO drilling_file_purpose(file_id,purpose_code) VALUES(?,?)",file,role);}
  static void metadata(JdbcTemplate db,Long file,Map<String,Object> input){
    db.queryForList("SELECT file_id FROM data_file WHERE file_id=? FOR UPDATE",file);
    var row=db.queryForMap("SELECT * FROM "+FileSql.FILES+" f WHERE file_id=?",file);Long node=SourceRegistryController.id(row.get("node_id"));lock(db,node);
    var previous=db.queryForList("SELECT purpose_code FROM drilling_file_purpose WHERE file_id=? ORDER BY purpose_code",String.class,file);
    String fallback=previous.isEmpty()?"ENGINEERING_REPORT":previous.get(0);
    var roles=FilePurposes.normalize(input.getOrDefault("document_roles",previous),fallback);
    String name=name(input.getOrDefault("file_name",row.get("system_name")));int edition=edition(input.get("file_edition_no"),((Number)row.get("edition_no")).intValue());
    FilePurposes.check(db,node,edition,file,roles);check(db,node,roles.get(0),edition,name,file);
    String state=Objects.toString(input.getOrDefault("file_usage_state",row.get("file_status")));if(!Set.of("ACTIVE","DRAFT","FORBIDDEN").contains(state))throw new IllegalArgumentException("文件状态仅支持草稿、启用、禁用");
    if(!state.equals("ACTIVE"))EngineeringUsageGuard.requireFileUnused(db,file);
    String reason=Objects.toString(input.getOrDefault("file_revision_reason",row.get("revision_reason")),"").trim();if(reason.length()>1000)throw new IllegalArgumentException("文件修订原因最多1000字");
    db.update("UPDATE data_file SET system_name=?,edition_no=?,file_status=?,revision_reason=?,updated_at=NOW() WHERE file_id=?",name,edition,state,reason,file);
    db.update("DELETE FROM drilling_file_purpose WHERE file_id=?",file);for(String role:roles)db.update("INSERT INTO drilling_file_purpose(file_id,purpose_code) VALUES(?,?)",file,role);
  }
}
