package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import com.ruoyi.common.utils.ShiroUtils;
import com.ruoyi.framework.security.DrillingDataScope;
import jakarta.annotation.PostConstruct;
import java.util.*;
import java.util.stream.Stream;
import org.springframework.core.io.ClassPathResource;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.init.ScriptUtils;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

/** Engineering hierarchy and file metadata; formal trajectory versions remain independent. */
@Service
public class EngineeringLibraryService {
  // Catalog entities are shown in the same library as documents. Negative
  // ids are synthetic tree ids and cannot collide with AUTO_INCREMENT nodes.
  private static final long BLOCK_SCOPE = -1_000_000_000_000L;
  private static final long WELL_GROUP_SCOPE = -2_000_000_000_000L;
  final JdbcTemplate db;
  private final TrajectoryVersionSupport trajectories;
  @org.springframework.beans.factory.annotation.Autowired
  private StagedSourceCleanup stagedSources;
  public EngineeringLibraryService(SourceRegistrySupport schema, TrajectoryVersionSupport trajectories) {
    this.db=schema.jdbc; this.trajectories=trajectories;
  }
  static Long id(Object v){return SourceRegistryController.id(v);}
  static Map<String,Object> obj(Object v){return SourceRegistryController.obj(v);}
  static String str(Map<String,Object>b,String k,String fallback){return Objects.toString(b.get(k),fallback).trim();}
  static String required(Map<String,Object>b,String k,int max){return SourceRegistryController.required(b,k,max);}
  private static long scopeId(long base,long id){return base-id;}
  private static boolean isScope(Long id){return id!=null&&id<0;}
  private static String scopeType(long id){
    if(id<=BLOCK_SCOPE-1 && id>WELL_GROUP_SCOPE) return "BLOCK";
    if(id<=WELL_GROUP_SCOPE-1) return "WELL_GROUP";
    return "";
  }
  private static long scopeValue(long id,long base){return -(id-base);}
  private Map<String,Object> scopeNode(Long wellGroupId,Long id){
    String type=scopeType(id); if(type.isEmpty()) return null;
    Map<String,Object> row=new LinkedHashMap<>();
    row.put("node_id",id); row.put("well_group_id",wellGroupId); row.put("status","ACTIVE");
    row.put("row_version",1); row.put("scope_type",type); row.put("node_type",type);
    row.put("parent_id",null); row.put("entity_kind","UNKNOWN");
    if("BLOCK".equals(type)){
      var rows=db.queryForList("SELECT block_id,block_code,block_name,basin,location,operator_name,structural_position,description,province,authorized_user,coordinate_system,magnetic_declination,meridian_convergence,construction_status,enabled FROM drilling_block WHERE block_id=? AND status='0'",scopeValue(id,BLOCK_SCOPE));
      if(rows.isEmpty()) throw new IllegalArgumentException("区块不存在"); var b=rows.get(0);
      row.put("block_id",b.get("block_id")); row.put("node_code",b.get("block_code")); row.put("node_name",b.get("block_name"));
      row.put("basin",b.get("basin")); row.put("location",b.get("location")); row.put("operator_name",b.get("operator_name"));
      row.put("structural_position",b.get("structural_position"));   row.put("description",b.get("description")); row.put("province",b.get("province")); row.put("authorized_user",b.get("authorized_user")); row.put("coordinate_system",b.get("coordinate_system"));   row.put("magnetic_declination",b.get("magnetic_declination")); row.put("meridian_convergence",b.get("meridian_convergence")); row.put("construction_status",b.get("construction_status")); row.put("enabled",b.get("enabled"));
    } else if("WELL_GROUP".equals(type)){
      var rows=db.queryForList("SELECT well_group_id,block_id,well_group_code,well_group_name,operator_name,location,structural_position,description,province,authorized_user,coordinate_system,magnetic_declination,meridian_convergence,construction_status,enabled FROM drilling_well_group WHERE well_group_id=? AND status='0'",scopeValue(id,WELL_GROUP_SCOPE));
      if(rows.isEmpty()) throw new IllegalArgumentException("井组不存在"); var f=rows.get(0);
      row.put("well_group_id",f.get("well_group_id")); row.put("block_id",f.get("block_id")); row.put("node_code",f.get("well_group_code")); row.put("node_name",f.get("well_group_name"));
      row.put("operator_name",f.get("operator_name")); row.put("location",f.get("location")); row.put("structural_position",f.get("structural_position"));
        row.put("description",f.get("description")); row.put("province",f.get("province")); row.put("authorized_user",f.get("authorized_user")); row.put("coordinate_system",f.get("coordinate_system"));   row.put("magnetic_declination",f.get("magnetic_declination")); row.put("meridian_convergence",f.get("meridian_convergence")); row.put("construction_status",f.get("construction_status")); row.put("enabled",f.get("enabled"));
      row.put("parent_id",scopeId(BLOCK_SCOPE,((Number)f.get("block_id")).longValue()));
    } else return null;
    row.put("file_count",db.queryForObject("SELECT COUNT(*) FROM "+FileSql.FILES+" f WHERE "+("BLOCK".equals(type)?"f.block_id":"f.well_group_id")+"=? AND f.status='ACTIVE'",Integer.class,"BLOCK".equals(type)?row.get("block_id"):row.get("well_group_id")));
    return row;
  }
  void access(Long wellGroupId,boolean write){
    if(write)DrillingDataScope.current().requireRole(wellGroupId,"OWNER","ENGINEER");
    else DrillingDataScope.current().requireAccess(wellGroupId);
  }
  private String nodeProjection(){
    return "SELECT n.*,b.engineering_status,w.well_group_id AS owner_well_group_id,w.well_code,w.well_name,w.well_type,w.location AS well_location,w.operator_name AS well_operator_name,w.structural_position AS well_structural_position,w.remark AS well_remark,w.source_reference AS well_source_reference,w.wellhead_n,w.wellhead_e,w.wellhead_tvd,w.magnetic_declination,w.meridian_convergence,w.metadata_json AS well_metadata_json FROM "+FileSql.DIRECTORIES+" n LEFT JOIN drilling_wellbore b ON b.wellbore_id=n.wellbore_id LEFT JOIN drilling_well w ON w.well_id=n.well_id ";
  }
  public Map<String,Object> node(Long id,boolean write){
    if(isScope(id)){
      var n=scopeNode(null,id); if(n==null)throw new IllegalArgumentException("工程节点不存在");
      return n;
    }
    // FileSql.DIRECTORIES can expose the same synthetic wellbore node in
    // several groups. Resolve context-free lookups to the owning group.
    var rows=db.queryForList(nodeProjection()+"WHERE n.node_id=? ORDER BY CASE WHEN n.well_group_id=w.well_group_id THEN 0 ELSE 1 END,n.well_group_id LIMIT 1",id);
    if(rows.isEmpty())throw new IllegalArgumentException("工程节点不存在");
    var n=rows.get(0);access(id(n.get("well_group_id")),write);return n;
  }
  public Map<String,Object> nodeInWellGroup(Long wellGroupId,Long nodeId,boolean write){
    if(!isScope(nodeId)){
      access(wellGroupId,write);
      // A wellbore may be referenced from several groups as a neighbor. Its
      // synthetic node id is shared across those directory rows, so always
      // resolve the row in the requested group instead of taking an arbitrary
      // match and comparing its group afterwards.
      var rows=db.queryForList(nodeProjection()+"WHERE n.node_id=? AND n.well_group_id=?",nodeId,wellGroupId);
      if(rows.isEmpty())throw new IllegalArgumentException("节点不属于所选井组");
      var n=rows.get(0);
      if(write&&!Objects.equals(wellGroupId,id(n.get("owner_well_group_id"))))
        throw new IllegalArgumentException("邻井引用节点为只读，不能修改");
      return n;
    }
    access(wellGroupId,write);
    var n=scopeNode(wellGroupId,nodeId);
    if(n==null)throw new IllegalArgumentException("工程节点不存在");
    var wellGroup=db.queryForMap("SELECT f.well_group_id,f.block_id FROM drilling_well_group f WHERE f.well_group_id=?",wellGroupId);
    boolean belongs=switch(scopeType(nodeId)){
      case "BLOCK" -> Objects.equals(id(wellGroup.get("block_id")),id(n.get("block_id"))) || ShiroUtils.isAdmin(ShiroUtils.getUserId());
      case "WELL_GROUP" -> wellGroupId.equals(id(n.get("well_group_id")));
      default -> false;
    };
    if(!belongs)throw new IllegalArgumentException("目录节点不属于所选井组的工程层级");
    return n;
  }

  void logOperation(Long p,String action,Object detail){
    db.update("INSERT INTO drilling_operation_log(well_group_id,user_id,action,resource_type,detail_json) VALUES(?,?,?,'ENGINEERING_LIBRARY',?)",p,ShiroUtils.getUserId(),action,JSON.toJSONString(detail));
  }
  public List<Map<String,Object>> tree(Long wellGroupId){
    access(wellGroupId,false);
    var context=db.queryForMap("SELECT f.well_group_id,f.block_id FROM drilling_well_group f WHERE f.well_group_id=?",wellGroupId);
    long blockId=((Number)context.get("block_id")).longValue();
    var rows=new ArrayList<Map<String,Object>>();
    rows.add(scopeNode(wellGroupId,scopeId(BLOCK_SCOPE,blockId)));
    rows.add(scopeNode(wellGroupId,scopeId(WELL_GROUP_SCOPE,wellGroupId)));
    var library=db.queryForList("SELECT n.*,b.engineering_status,w.well_code,w.well_name,w.well_type,w.location AS well_location,w.operator_name AS well_operator_name,w.structural_position AS well_structural_position,w.remark AS well_remark,w.source_reference AS well_source_reference,w.wellhead_n,w.wellhead_e,w.wellhead_tvd,w.magnetic_declination,w.meridian_convergence,w.metadata_json AS well_metadata_json,(SELECT COUNT(*) FROM "+FileSql.DOCUMENTS+" d JOIN "+FileSql.DOCUMENT_FILES+" f ON f.document_id=d.document_id WHERE d.node_id=n.node_id) file_count FROM "+FileSql.DIRECTORIES+" n LEFT JOIN drilling_wellbore b ON b.wellbore_id=n.wellbore_id LEFT JOIN drilling_well w ON w.well_id=n.well_id WHERE n.status='ACTIVE' AND n.well_group_id=? ORDER BY n.node_id",wellGroupId);
    for(var row:library){
      row.put("properties",obj(row.remove("properties_json"))); row.put("well_metadata",obj(row.remove("well_metadata_json")));
      String type=Objects.toString(row.get("node_type"),"");
      if(Set.of("BLOCK","WELL_GROUP").contains(type))continue;
      Object parent=row.get("parent_id");
      if(parent==null || (parent instanceof Number n && n.longValue()<0))row.put("parent_id",scopeId(WELL_GROUP_SCOPE,wellGroupId));
      rows.add(row);
    }
    return rows;
  }
  public List<Map<String,Object>> catalogTree(){
    String allowed=DrillingDataScope.current().predicate("f.well_group_id");
    var allowedFields=db.queryForList("SELECT f.well_group_id,f.block_id FROM drilling_well_group f WHERE f.status='0' AND ("+allowed+") ORDER BY f.well_group_name");
    var rows=new ArrayList<Map<String,Object>>();
    boolean administrator=ShiroUtils.isAdmin(ShiroUtils.getUserId());
    if(allowedFields.isEmpty()&&!administrator)return rows;
    Set<Long> wellGroupIds=new LinkedHashSet<>(),blockIds=new LinkedHashSet<>();
    for(var f:allowedFields){wellGroupIds.add(id(f.get("well_group_id")));blockIds.add(id(f.get("block_id")));}
    if(administrator){
      db.queryForList("SELECT block_id FROM drilling_block WHERE status='0'",Long.class).forEach(blockIds::add);
      db.queryForList("SELECT well_group_id FROM drilling_well_group WHERE status='0'",Long.class).forEach(wellGroupIds::add);
    }
    Map<Long,Map<String,Object>> blocks=new LinkedHashMap<>(),wellGroups=new LinkedHashMap<>();
    if(blockIds.isEmpty())return rows;
    String blockMarks=String.join(",",Collections.nCopies(blockIds.size(),"?"));
    for(var b:db.queryForList("SELECT block_id,block_code,block_name,basin,location,operator_name,structural_position,description,province,authorized_user,coordinate_system,magnetic_declination,meridian_convergence,construction_status,enabled FROM drilling_block WHERE status='0' AND block_id IN ("+blockMarks+") ORDER BY block_name",blockIds.toArray())){
      Long id=id(b.get("block_id"));var n=new LinkedHashMap<String,Object>();n.put("node_id",scopeId(BLOCK_SCOPE,id));n.put("well_group_id",null);n.put("parent_id",null);n.put("scope_type","BLOCK");n.put("node_type","BLOCK");n.put("node_code",b.get("block_code"));n.put("node_name",b.get("block_name"));n.put("block_id",id);n.put("basin",b.get("basin"));n.put("location",b.get("location"));n.put("operator_name",b.get("operator_name"));n.put("structural_position",b.get("structural_position"));n.put("description",b.get("description"));n.put("province",b.get("province"));n.put("authorized_user",b.get("authorized_user"));n.put("coordinate_system",b.get("coordinate_system"));n.put("magnetic_declination",b.get("magnetic_declination"));n.put("meridian_convergence",b.get("meridian_convergence"));n.put("construction_status",b.get("construction_status"));n.put("enabled",b.get("enabled"));n.put("status","ACTIVE");blocks.put(id,n);rows.add(n);
    }
    String allowedFieldMarks=wellGroupIds.isEmpty()?"NULL":String.join(",",Collections.nCopies(wellGroupIds.size(),"?"));
    for(var f:db.queryForList("SELECT f.well_group_id,f.block_id,f.well_group_code,f.well_group_name,f.operator_name,f.location,f.structural_position,f.description,f.province,f.authorized_user,f.coordinate_system,f.magnetic_declination,f.meridian_convergence,f.construction_status,f.enabled FROM drilling_well_group f WHERE f.status='0' AND f.well_group_id IN ("+allowedFieldMarks+") ORDER BY f.well_group_name",wellGroupIds.toArray()) ){
      Long id=id(f.get("well_group_id")),block=id(f.get("block_id"));var n=new LinkedHashMap<String,Object>();n.put("node_id",scopeId(WELL_GROUP_SCOPE,id));n.put("well_group_id",null);n.put("parent_id",scopeId(BLOCK_SCOPE,block));n.put("scope_type","WELL_GROUP");n.put("node_type","WELL_GROUP");n.put("node_code",f.get("well_group_code"));n.put("node_name",f.get("well_group_name"));n.put("well_group_id",id);n.put("block_id",block);n.put("operator_name",f.get("operator_name"));n.put("location",f.get("location"));n.put("structural_position",f.get("structural_position"));n.put("description",f.get("description"));n.put("province",f.get("province"));n.put("authorized_user",f.get("authorized_user"));n.put("coordinate_system",f.get("coordinate_system"));n.put("magnetic_declination",f.get("magnetic_declination"));n.put("meridian_convergence",f.get("meridian_convergence"));n.put("construction_status",f.get("construction_status"));n.put("enabled",f.get("enabled"));n.put("status","ACTIVE");wellGroups.put(id,n);rows.add(n);
    }
    if(wellGroupIds.isEmpty())return rows;
    String fieldMarks=String.join(",",Collections.nCopies(wellGroupIds.size(),"?"));
    // Prefer the real owner's directory entry over an older neighbor alias.
    // The former wellGroup-id ordering could move a test well under Volve F merely
    // because its cross-wellGroup reference happened to have a smaller wellGroup id.
    var library=db.queryForList("SELECT n.*,b.engineering_status,w.status AS well_status,w.well_code,w.well_name,w.well_type,w.location AS well_location,w.operator_name AS well_operator_name,w.structural_position AS well_structural_position,w.remark AS well_remark,w.source_reference AS well_source_reference,w.wellhead_n,w.wellhead_e,w.wellhead_tvd,w.magnetic_declination,w.meridian_convergence,w.metadata_json AS well_metadata_json FROM "+FileSql.DIRECTORIES+" n LEFT JOIN drilling_wellbore b ON b.wellbore_id=n.wellbore_id LEFT JOIN drilling_well w ON w.well_id=n.well_id WHERE n.status='ACTIVE' AND n.well_group_id IN ("+fieldMarks+") ORDER BY CASE WHEN n.well_group_id=w.well_group_id THEN 0 ELSE 1 END,n.well_group_id,n.node_id",wellGroupIds.toArray());
    Map<Long,Long> canonicalNodes=new HashMap<>();
    Map<String,Long> canonicalAssets=new HashMap<>();
    for(var item:library){
      String type=Objects.toString(item.get("node_type"),"");
      Object identity="WELL".equals(type)?item.get("well_id"):"WELLBORE".equals(type)?item.get("wellbore_id"):null;
      if(identity!=null){
        String key=type+":"+identity;
        canonicalNodes.put(id(item.get("node_id")),canonicalAssets.computeIfAbsent(key,k->id(item.get("node_id"))));
      }else canonicalNodes.put(id(item.get("node_id")),id(item.get("node_id")));
    }
    Set<Long> emitted=new HashSet<>();
    for(var row:library){
      row.put("properties",obj(row.remove("properties_json"))); row.put("well_metadata",obj(row.remove("well_metadata_json")));
      Long ownerWellGroup=id(row.get("well_group_id"));
      String type=Objects.toString(row.get("node_type"),"");
      if(Set.of("BLOCK","WELL_GROUP").contains(type))continue;
      if("WELL".equals(row.get("node_type"))){
        Long canonical=canonicalNodes.get(id(row.get("node_id")));
        if(!emitted.add(canonical)) continue;
        row.put("parent_id",scopeId(WELL_GROUP_SCOPE,ownerWellGroup));
      } else if("WELLBORE".equals(row.get("node_type"))){
        Long canonical=canonicalNodes.get(id(row.get("node_id")));
        if(!emitted.add(canonical)) continue;
        Long parent=id(row.get("parent_id"));
        row.put("parent_id",canonicalNodes.getOrDefault(parent,parent));
      } else if(row.get("parent_id")==null || (row.get("parent_id") instanceof Number n && n.longValue()<0)) {
        row.put("parent_id",scopeId(WELL_GROUP_SCOPE,ownerWellGroup));
      } else if(canonicalNodes.containsKey(id(row.get("parent_id")))) {
        row.put("parent_id",canonicalNodes.get(id(row.get("parent_id"))));
      } else if("INBOX".equals(type)) {
        row.put("parent_id",scopeId(WELL_GROUP_SCOPE,ownerWellGroup));
      }
      rows.add(row);
    }
    return rows;
  }
  public Map<String,Object> engineeringNode(Long nodeId){ return node(nodeId,false); }

  /** Describe the user's import scope. Parsed descendants may be edited, but
   * the selected level and all of its ancestors are immutable constraints. */
  public Map<String,Object> importScope(Long wellGroupId, Long nodeId) {
    var result = new LinkedHashMap<String,Object>();
    if (nodeId == null) return result;
    Map<String,Object> selected;
    if (isScope(nodeId)) selected = scopeNode(wellGroupId, nodeId);
    else selected = nodeInWellGroup(wellGroupId, nodeId, false);
    if (selected == null) return result;
    String type = Objects.toString(selected.get("node_type"), "").toUpperCase(Locale.ROOT);
    result.put("import_scope_type", type);
    result.put("import_scope_node_id", nodeId);
    result.put("import_scope_id", nodeId);
    Long blockId = id(selected.get("block_id"));
    Long selectedWellGroup = "BLOCK".equals(type)?null:id(selected.get("well_group_id"));
    Long wellId = id(selected.get("well_id"));
    Long boreId = id(selected.get("wellbore_id"));
    if ("BLOCK".equals(type)) blockId = id(selected.get("block_id"));
    if (selectedWellGroup == null && blockId != null && !"BLOCK".equals(type)) {
      var row = db.queryForList("SELECT well_group_id FROM drilling_well_group WHERE block_id=? AND status='0' ORDER BY well_group_id LIMIT 1", blockId);
      if (!row.isEmpty()) selectedWellGroup = id(row.get(0).get("well_group_id"));
    }
    if (selectedWellGroup != null) {
      result.put("import_scope_well_group_id", selectedWellGroup);
      var row = db.queryForList("SELECT f.block_id FROM drilling_well_group f WHERE f.well_group_id=?", selectedWellGroup);
      if (!row.isEmpty()) blockId = id(row.get(0).get("block_id"));
    }
    if (wellId != null) result.put("import_scope_well_id", wellId);
    if (boreId != null) result.put("import_scope_wellbore_id", boreId);
    if (blockId != null) result.put("import_scope_block_id", blockId);
    return result;
  }
  String descendants(){return "WITH RECURSIVE scope AS (SELECT node_id FROM "+FileSql.DIRECTORIES+" drilling_engineering_node WHERE node_id=? UNION ALL SELECT n.node_id FROM "+FileSql.DIRECTORIES+" n JOIN scope s ON n.parent_id=s.node_id WHERE n.status='ACTIVE') ";}
  /** Resolve paths in one query for a whole page, including uploaded files. */
  private void decorateDocumentPaths(List<Map<String,Object>> rows){
    var paths=new HashMap<Long,String>();
    for(var row:rows){Long node=id(row.get("node_id"));if(node==null)continue;
      String path=paths.get(node);
      if(path==null){
        Map<String,Object> n=node<0?scopeNode(id(row.get("well_group_id")),node):db.queryForMap("SELECT * FROM "+FileSql.DIRECTORIES+" n WHERE node_id=? ORDER BY well_group_id LIMIT 1",node);
        var names=new ArrayList<String>();Object group=n.get("well_group_id");
        if(node<-2000000000000L)group=-2000000000000L-node;
        if(node<0&&node>-2000000000000L){names.add(Objects.toString(n.get("node_name"),""));}
        else if(group!=null){var g=db.queryForMap("SELECT k.block_name,g.well_group_name FROM drilling_well_group g JOIN drilling_block k ON k.block_id=g.block_id WHERE g.well_group_id=?",group);names.add(g.get("block_name").toString());names.add(g.get("well_group_name").toString());}
        if(n.get("well_id")!=null)names.add(db.queryForObject("SELECT well_name FROM drilling_well WHERE well_id=?",String.class,n.get("well_id")));
        if(n.get("wellbore_id")!=null)names.add(db.queryForObject("SELECT wellbore_name FROM drilling_wellbore WHERE wellbore_id=?",String.class,n.get("wellbore_id")));
        path=String.join(" / ",names);paths.put(node,path);
      }
      row.put("engineering_path",path);applyScopedDisplayName(row);
    }
  }

  private void applyScopedDisplayName(Map<String,Object> row){var properties=obj(row.getOrDefault("file_properties",row.get("properties_json")));String name=Objects.toString(properties.getOrDefault("display_name",properties.get("auto_display_name")),"");if(!name.isBlank())row.put("display_name",name);row.put("file_revision_reason",Objects.toString(properties.getOrDefault("revision_reason",properties.get("note")),""));String primary=Objects.toString(row.get("document_role"),"");if(properties.get("document_roles") instanceof List<?>||FileMetadata.ROLES.containsKey(primary))row.put("document_roles",FilePurposes.normalize(properties.get("document_roles"),primary));}

  public List<Map<String,Object>> sourceAssociations(Long sourceId){
    var file=db.queryForList("SELECT * FROM "+FileSql.FILES+" f WHERE f.file_id=? AND f.status='ACTIVE'",sourceId);
    if(file.isEmpty())return List.of();var f=file.get(0);
    Long group=id(f.get("well_group_id"));
    if(f.get("direct_block_id")!=null){var allowed=db.queryForList("SELECT g.well_group_id FROM drilling_well_group g WHERE g.block_id=? AND ("+DrillingDataScope.current().predicate("g.well_group_id")+") ORDER BY g.well_group_id LIMIT 1",Long.class,f.get("direct_block_id"));if(allowed.isEmpty())return List.of();group=allowed.get(0);}
    else access(group,false);
    var n=nodeInWellGroup(group,id(f.get("node_id")),false);
    var rows=new ArrayList<Map<String,Object>>();
    for(String purpose:db.queryForList("SELECT purpose_code FROM drilling_file_purpose WHERE file_id=? ORDER BY purpose_code",String.class,sourceId)){var row=new LinkedHashMap<String,Object>(n);row.put("document_role",purpose);rows.add(row);}
    decorateDocumentPaths(rows);
    return rows;
  }

  /** Validate explicit upload ownership before parsing or storing file bytes. */
  @Transactional public Map<String,Object> fileTarget(Long wellGroupId,Long nodeId){
    var target=nodeInWellGroup(wellGroupId,nodeId,true);
    if(!"ACTIVE".equals(target.get("status"))||Boolean.TRUE.equals(obj(target.get("properties_json")).get("reference_only")))throw new IllegalArgumentException("请在所属工程层级管理文件");
    return target;
  }

  public Map<String,Object> uploadTarget(Long wellGroupId,Long nodeId,Long wellboreId,String role,String kind){
    return uploadTarget(wellGroupId,nodeId,wellboreId,role,kind,null,null);
  }
  public Map<String,Object> uploadTarget(Long wellGroupId,Long nodeId,Long wellboreId,String role,String kind,Long documentId,Integer expectedEditionNo){
    access(wellGroupId,true);
    if(!Set.of("TRAJECTORY_DATA","TRAJECTORY_REPORT","WELL_SUMMARY","ENGINEERING_REPORT","PRODUCTION_DATA","CEMENTING_DATA","ARCHIVE","REFERENCE").contains(role))throw new IllegalArgumentException("文件用途无效");
    Map<String,Object> document=null;
    if(documentId!=null){
      document=documentContext(wellGroupId,documentId,true);
      if(expectedEditionNo==null||expectedEditionNo<1)throw new IllegalArgumentException("更新文件必须提供原文件的当前版次");
      if(nodeId!=null&&!nodeId.equals(id(document.get("node_id"))))throw new IllegalArgumentException("文件新版本必须保留原工程归属");
      nodeId=id(document.get("node_id"));
      if(!role.equals(document.get("document_role")))throw new IllegalArgumentException("文件新版本不能更改资料用途");
      String originalKind=Objects.toString(document.get("trajectory_kind"),"");
      if(!originalKind.isBlank()&&!originalKind.equals(kind))throw new IllegalArgumentException("文件新版本不能更改设计或实钻类别");
    }
    if(nodeId==null&&wellboreId==null)return null; // Legacy staging imports remain supported.
    if(nodeId==null){
      var bore=db.queryForList("SELECT b.well_id,w.well_group_id FROM drilling_wellbore b JOIN drilling_well w ON w.well_id=b.well_id JOIN drilling_well_group_wellbore x ON x.wellbore_id=b.wellbore_id WHERE x.well_group_id=? AND b.wellbore_id=? AND w.status<>'ARCHIVED'",wellGroupId,wellboreId);
      if(bore.isEmpty())throw new IllegalArgumentException("井眼不属于当前井组");
      access(id(bore.get(0).get("well_group_id")),true);
      registerWellboreReference(wellGroupId,wellboreId);
      nodeId=db.queryForObject("SELECT MIN(node_id) FROM "+FileSql.DIRECTORIES+" drilling_engineering_node WHERE well_group_id=? AND wellbore_id=? AND node_type='WELLBORE' AND status='ACTIVE'",Long.class,wellGroupId,wellboreId);
    }
    var requested=nodeInWellGroup(wellGroupId,nodeId,false);
    var n=Set.of("BLOCK","WELL_GROUP","WELL").contains(requested.get("node_type"))?new LinkedHashMap<String,Object>(requested):fileTarget(wellGroupId,nodeId);
    if(!"ACTIVE".equals(n.get("status"))||Boolean.TRUE.equals(obj(n.getOrDefault("properties",n.get("properties_json"))).get("reference_only")))throw new IllegalArgumentException("请在所属井组选择可编辑的资料目录");
    // A block upload is an unassigned staging import.  The parser review will
    // resolve its wellGroup, well and wellbore before any document association is
    // created.
    if (Set.of("BLOCK","WELL_GROUP","WELL","INBOX").contains(requested.get("node_type"))
        || ("WELLBORE".equals(requested.get("node_type")) && (kind == null || kind.isBlank()))) n.put("staging_scope", true);
    if(wellboreId!=null&&!wellboreId.equals(id(n.get("wellbore_id"))))throw new IllegalArgumentException("上传节点与所选井眼不一致");
    validateFileUsage(n,role,kind);
    if (n.get("wellbore_id")==null && kind!=null && !kind.isBlank() && Set.of("TRAJECTORY_DATA","TRAJECTORY_REPORT").contains(role)) return null;
    if(n.get("well_id")!=null)access(db.queryForObject("SELECT well_group_id FROM drilling_well WHERE well_id=?",Long.class,n.get("well_id")),true);
    if(document!=null){n.put("upload_document_id",documentId);n.put("upload_expected_edition_no",expectedEditionNo);n.put("upload_revision_id",document.get("revision_id"));}
    return n;
  }

  static void validateFileUsage(Map<String,Object> node,String role,String kind){
    String type=Objects.toString(node.get("node_type"),"").toUpperCase(Locale.ROOT);
    String normalizedKind=Objects.toString(kind,"").trim().toUpperCase(Locale.ROOT);
    boolean trajectory=Set.of("TRAJECTORY_DATA","TRAJECTORY_REPORT").contains(role)
        || "ENGINEERING_REPORT".equals(role) && "DESIGN".equals(normalizedKind);
    if (!trajectory) {
      if (!normalizedKind.isBlank()) throw new IllegalArgumentException("非轨迹资料不能指定设计或实钻类别");
      return;
    }

    // Block/wellGroup/well/folder uploads are staging imports.  The parser fills
    // the trajectory category and the engineer may correct it in the same
    // upload form before the single confirmation checkbox is submitted.
    if (Set.of("BLOCK","WELL_GROUP","INBOX","WELL").contains(type)) {
      if (!normalizedKind.isBlank()) throw new IllegalArgumentException("批量解析阶段不能在资料目录上指定轨迹类别，请在解析结果中确认");
      return;
    }
    if (!Set.of("DESIGN","ACTUAL").contains(normalizedKind))
      throw new IllegalArgumentException("轨迹数据必须指定设计轨道或实钻测斜");
    if ("WELLBORE".equals(type)) {
      // Direct API callers must choose a concrete trajectory directory.  The
      // catalog upload dialog is the exception: a wellbore-level batch is a
      // parser staging import and can determine DESIGN/ACTUAL per file before
      // the single confirmation checkbox is submitted.
      if (normalizedKind.isBlank() && !Boolean.TRUE.equals(node.get("staging_scope")))
        throw new IllegalArgumentException("井眼上传轨迹资料必须先选择设计轨道或实钻测斜资料目录");
      return;
    }
    if ("PLAN".equals(type) && !"DESIGN".equals(normalizedKind)
        || "SURVEY".equals(type) && !"ACTUAL".equals(normalizedKind))
      throw new IllegalArgumentException("文件用途与所选资料目录不一致");
  }

  public Map<String,Object> documentContext(Long wellGroupId,Long documentId,boolean write){
    access(wellGroupId,write);
    var rows=db.queryForList("SELECT f.*,f.file_id document_id,f.file_id source_id,f.edition_no latest_edition_no,f.system_name document_title,COALESCE((SELECT MIN(purpose_code) FROM drilling_file_purpose p WHERE p.file_id=f.file_id),'ENGINEERING_REPORT') document_role FROM "+FileSql.FILES+" f WHERE f.file_id=? AND f.status='ACTIVE'",documentId);
    if(rows.isEmpty())throw new IllegalArgumentException("文件不存在");var result=rows.get(0);
    if(!Objects.equals(id(result.get("well_group_id")),wellGroupId)){var groups=db.queryForList("SELECT block_id FROM drilling_well_group WHERE well_group_id=?",wellGroupId);if(result.get("direct_block_id")==null||groups.isEmpty()||!Objects.equals(id(groups.get(0).get("block_id")),id(result.get("direct_block_id"))))throw new IllegalArgumentException("文件不属于所选工程范围");}
    result.put("node_type",result.get("wellbore_id")!=null?"WELLBORE":result.get("well_id")!=null?"WELL":"WELL_GROUP");
    decorateDocumentPaths(List.of(result));return result;
  }

  /** Run before parsing/storing bytes. Hold the document lock until upload commits. */
  public void validateFileEdition(Map<String,Object> target,String sha256){
    if(target==null||target.get("upload_document_id")==null)return;
    var rows=db.queryForList("SELECT file_id,edition_no,sha256 FROM "+FileSql.FILES+" data_file WHERE file_id=? FOR UPDATE",target.get("upload_document_id"));
    if(rows.isEmpty()||!Objects.equals(id(rows.get(0).get("edition_no")),id(target.get("upload_expected_edition_no"))))throw new ResponseStatusException(HttpStatus.CONFLICT,"文件版次已变化，请刷新后重试");
  }
  public Map<String,Object> contents(Long nodeId,String keyword,String role,String trajectoryKind,int page,int size,String sort,String order){
    var n=node(nodeId,false);return fileContents(id(n.get("well_group_id")),n,keyword,role,page,size,sort,order);
  }
  private List<Map<String,Object>> trajectoryVersions(Long wellGroupId,Long nodeId,boolean fieldScope){
    Collection<?> boreIds;
    if(fieldScope){
      boreIds=db.queryForList("SELECT DISTINCT b.wellbore_id FROM drilling_well_group_wellbore x JOIN drilling_wellbore b ON b.wellbore_id=x.wellbore_id WHERE x.well_group_id=?",Long.class,wellGroupId);
    }else{
      boreIds=db.queryForList("WITH RECURSIVE scope AS (SELECT node_id FROM "+FileSql.DIRECTORIES+" drilling_engineering_node WHERE node_id=? UNION ALL SELECT n.node_id FROM "+FileSql.DIRECTORIES+" n JOIN scope s ON n.parent_id=s.node_id WHERE n.status='ACTIVE') SELECT DISTINCT n.wellbore_id FROM "+FileSql.DIRECTORIES+" n JOIN scope s ON s.node_id=n.node_id WHERE n.wellbore_id IS NOT NULL",Long.class,nodeId);
      if(boreIds.isEmpty()){
        var row=db.queryForList("SELECT well_id,node_type FROM "+FileSql.DIRECTORIES+" drilling_engineering_node WHERE node_id=?",nodeId);
        if(!row.isEmpty()&&"WELL".equals(row.get(0).get("node_type")))boreIds=db.queryForList("SELECT wellbore_id FROM drilling_wellbore WHERE well_id=?",Long.class,row.get(0).get("well_id"));
      }
    }
    if(boreIds.isEmpty())return List.of();
    String marks=String.join(",",Collections.nCopies(boreIds.size(),"?"));
    var args=new ArrayList<Object>();args.add(wellGroupId);args.addAll(boreIds);
    String kindFilter="";
    if(!fieldScope){
      var selected=node(nodeId,false);
      if(Set.of("PLAN","SURVEY").contains(selected.get("node_type"))){
        kindFilter=" AND t.trajectory_kind=?";
        args.add("PLAN".equals(selected.get("node_type"))?"DESIGN":"ACTUAL");
      }
    }
    return TrajectoryProvenance.reviewStatus(db,RealtimeDataVersions.businessVersions(db.queryForList("SELECT t.survey_version_id,t.wellbore_id,t.trajectory_kind,t.source_locator,t.content_sha256,t.label,t.revision_note,t.create_time,t.trajectory_version_no AS version_no,t.quality_status,s.parent_version_id,(SELECT pv.trajectory_version_no FROM drilling_trajectory_version pv WHERE pv.survey_version_id=s.parent_version_id) AS parent_version_no,s.quality_summary_json AS realtime_quality_summary,s.import_mode,s.source_format,s.max_md,COALESCE(h.survey_version_id=t.survey_version_id,0) is_current,(SELECT COUNT(*) FROM drilling_trajectory_station st WHERE st.survey_version_id=t.survey_version_id) station_count,w.well_id,w.well_code,w.well_name,b.wellbore_code,b.wellbore_name,k.block_name,fld.well_group_name,f.original_name,f.display_name,COALESCE(sr.status,CASE WHEN s.source_file_id IS NULL THEN 'CONFIRMED' ELSE 'PENDING' END) AS source_review_status FROM drilling_trajectory_version t JOIN drilling_trajectory_version s ON s.survey_version_id=t.survey_version_id JOIN drilling_wellbore b ON b.wellbore_id=t.wellbore_id JOIN drilling_well w ON w.well_id=b.well_id LEFT JOIN drilling_well_group fld ON fld.well_group_id=w.well_group_id LEFT JOIN drilling_block k ON k.block_id=fld.block_id LEFT JOIN drilling_trajectory_head h ON h.wellbore_id=t.wellbore_id AND h.trajectory_kind=t.trajectory_kind LEFT JOIN "+FileSql.FILES+" f ON f.file_id=s.source_file_id LEFT JOIN "+FileSql.SOURCES+" sr ON sr.source_id=(SELECT sd.source_id FROM "+FileSql.SOURCES+" sd WHERE sd.file_id=s.source_file_id ORDER BY sd.source_id DESC LIMIT 1) WHERE EXISTS(SELECT 1 FROM drilling_well_group_wellbore x WHERE x.well_group_id=? AND x.wellbore_id=t.wellbore_id) AND t.wellbore_id IN ("+marks+")"+kindFilter+" ORDER BY k.block_name,fld.well_group_name,w.well_name,b.wellbore_name,t.trajectory_kind,(t.quality_status='READY') DESC,t.trajectory_version_no DESC",args.toArray())));
  }
  public Map<String,Object> scopedContents(Long wellGroupId,Long nodeId,String keyword,String role,String trajectoryKind,int page,int size,String sort,String order){
    return fileContents(wellGroupId,nodeInWellGroup(wellGroupId,nodeId,false),keyword,role,page,size,sort,order);
  }
  private Map<String,Object> fileContents(Long group,Map<String,Object> n,String keyword,String role,int page,int size,String sort,String order){
    page=Math.max(1,page);size=Math.max(1,Math.min(100,size));
    String where=switch(Objects.toString(n.get("node_type"))){case "BLOCK"->"f.block_id=?";case "WELL_GROUP"->"f.well_group_id=?";case "WELL"->"f.well_id=?";default->"f.wellbore_id=?";};
    Object scope=switch(Objects.toString(n.get("node_type"))){case "BLOCK"->n.get("block_id");case "WELL_GROUP"->group;case "WELL"->n.get("well_id");default->n.get("wellbore_id");};
    String filter=" FROM "+FileSql.FILES+" f WHERE f.status='ACTIVE' AND "+where+" AND (?='' OR f.system_name LIKE ? OR f.original_name LIKE ?) AND (?='' OR EXISTS(SELECT 1 FROM drilling_file_purpose p WHERE p.file_id=f.file_id AND p.purpose_code=?))";
    if("BLOCK".equals(n.get("node_type")))filter+=" AND "+FileSql.accessible("f");
    var args=new ArrayList<Object>(Arrays.asList(scope,keyword,"%"+keyword+"%","%"+keyword+"%",role,role));
    long total=db.queryForObject("SELECT COUNT(*)"+filter,Long.class,args.toArray());
    String column=Map.of("name","f.system_name","date","f.create_time","role","f.file_id").getOrDefault(sort,"f.create_time");args.add(size);args.add((page-1)*size);
    var rows=db.queryForList("SELECT f.*,f.file_id source_id,f.file_id document_id,f.file_id document_file_id,f.file_format representation_format,f.file_status file_usage_state,f.system_name file_label,f.well_group_id source_well_group_id,f.edition_no latest_edition_no,COALESCE((SELECT MIN(purpose_code) FROM drilling_file_purpose p WHERE p.file_id=f.file_id),'ENGINEERING_REPORT') document_role"+filter+" ORDER BY "+column+("asc".equalsIgnoreCase(order)?" ASC":" DESC")+",f.file_id DESC LIMIT ? OFFSET ?",args.toArray());
    for(var row:rows){if(row.get("direct_block_id")!=null)row.put("source_well_group_id",FileSql.readGroup(db,row,group));row.put("document_roles",db.queryForList("SELECT purpose_code FROM drilling_file_purpose WHERE file_id=? ORDER BY purpose_code",String.class,row.get("file_id")));row.put("file_revision_reason",row.get("revision_reason"));row.put("file_properties",Map.of("display_name",row.get("system_name"),"revision_reason",row.get("revision_reason")));}
    decorateDocumentPaths(rows);
    var children=tree(group).stream().filter(x->Objects.equals(id(x.get("parent_id")),id(n.get("node_id")))).toList();
    var versions="BLOCK".equals(n.get("node_type"))?List.of():trajectoryVersions(group,id(n.get("node_id")),"WELL_GROUP".equals(n.get("node_type")));
    return Map.of("node",n,"files",rows,"total",total,"revisions",List.of(),"trajectoryVersions",versions,"children",children);
  }

  public List<Map<String,Object>> targets(Long wellGroupId, Long wellboreId) {
    access(wellGroupId, false);
    var bore = db.queryForList("SELECT b.well_id FROM drilling_wellbore b JOIN drilling_well_group_wellbore x ON x.wellbore_id=b.wellbore_id WHERE x.well_group_id=? AND b.wellbore_id=?", wellGroupId, wellboreId);
    if (bore.isEmpty()) return List.of();
    Long wellId = id(bore.get(0).get("well_id"));
    var rows = db.queryForList("SELECT target_id,well_group_id,well_id,target_name,target_type,geometry_json,tolerance_json,status,create_by,create_time,update_time FROM drilling_target WHERE well_group_id=? AND well_id=? AND status='ACTIVE' ORDER BY target_id", wellGroupId, wellId);
    for (var row : rows) {
      var geometry=obj(row.remove("geometry_json"));
      var tolerance=obj(row.remove("tolerance_json"));
      var shape=geometry.get("shape") instanceof Map<?,?> nested?obj(nested):Map.<String,Object>of();
      row.put("geometry", geometry); row.put("tolerance", tolerance);
      for (String key : List.of("elevation","north","east","tvd","closure_distance","closure_azimuth","shape","radius","radius_m","height","height_m","width","width_m","length","length_m","longitudinal_tolerance_m","lateral_tolerance_m","vertical_tolerance_m","axis_azimuth_deg","dip_angle","dip_direction","remark"))
        if (geometry.containsKey(key)) row.put(key, geometry.get(key));
        else if (shape.containsKey(key)) row.put(key, shape.get(key));
      if (row.get("radius") == null && tolerance.get("radius") != null) row.put("radius", tolerance.get("radius"));
      for (String key : List.of("longitudinal_tolerance_m","lateral_tolerance_m","vertical_tolerance_m"))
        if (row.get(key) == null && tolerance.get(key) != null) row.put(key, tolerance.get(key));
    }
    return rows;
  }

  @Transactional public Map<String,Object> createTarget(Long wellGroupId, Long wellboreId, Map<String,Object> body) {
    access(wellGroupId, true);
    var bore = db.queryForList("SELECT b.well_id FROM drilling_wellbore b JOIN drilling_well w ON w.well_id=b.well_id WHERE b.wellbore_id=? AND w.well_group_id=?", wellboreId, wellGroupId);
    if (bore.isEmpty()) throw new IllegalArgumentException("井眼不属于当前井组");
    String name = required(body, "name", 128), type = required(body, "type", 16);
    if (!Set.of("CIRCLE","SPHERE","BOX","POINT","RECTANGLE","ELLIPSE").contains(type)) throw new IllegalArgumentException("靶区类型无效");
    Object geometry = body.get("geometry"), tolerance = body.get("tolerance");
    if (geometry == null) throw new IllegalArgumentException("几何参数不能为空");
    TargetRegions.validate(type,SourceRegistryController.obj(geometry),SourceRegistryController.obj(tolerance));
    db.update("INSERT INTO drilling_target(well_group_id,well_id,target_name,target_type,geometry_json,tolerance_json,status,create_by) VALUES(?,?,?,?,?,?,'ACTIVE',?)", wellGroupId, id(bore.get(0).get("well_id")), name, type, JSON.toJSONString(geometry), tolerance == null ? "{}" : JSON.toJSONString(tolerance), ShiroUtils.getLoginName());
    Long targetId = db.queryForObject("SELECT LAST_INSERT_ID()", Long.class);
    return db.queryForMap("SELECT * FROM drilling_target WHERE target_id=?", targetId);
  }

  @Transactional public Map<String,Object> updateTarget(Long wellGroupId, Long targetId, Map<String,Object> body) {
    access(wellGroupId, true);
    var current = db.queryForList("SELECT * FROM drilling_target WHERE target_id=? AND well_group_id=? AND status='ACTIVE'", targetId, wellGroupId);
    if (current.isEmpty()) throw new IllegalArgumentException("靶区不存在");
    String name = required(body, "name", 128), type = required(body, "type", 16);
    if(!Set.of("CIRCLE","SPHERE","BOX","POINT","RECTANGLE","ELLIPSE").contains(type))throw new IllegalArgumentException("靶区类型无效");
    TargetRegions.validate(type,SourceRegistryController.obj(body.get("geometry")),SourceRegistryController.obj(body.get("tolerance")));
    db.update("UPDATE drilling_target SET target_name=?,target_type=?,geometry_json=?,tolerance_json=?,update_time=NOW() WHERE target_id=? AND well_group_id=?", name, type, JSON.toJSONString(body.get("geometry")), JSON.toJSONString(body.getOrDefault("tolerance", Map.of())), targetId, wellGroupId);
    return db.queryForMap("SELECT * FROM drilling_target WHERE target_id=?", targetId);
  }

  @Transactional public void archiveTarget(Long wellGroupId, Long targetId) {
    access(wellGroupId, true);
    int updated=db.update("UPDATE drilling_target SET status='ARCHIVED',update_time=NOW() WHERE target_id=? AND well_group_id=? AND status='ACTIVE'", targetId, wellGroupId);
    if(updated==0&&!db.queryForList("SELECT target_id FROM drilling_target WHERE target_id=? AND well_group_id=? AND status='ARCHIVED'",targetId,wellGroupId).isEmpty())return;
    if(updated!=1)throw new org.springframework.web.server.ResponseStatusException(org.springframework.http.HttpStatus.NOT_FOUND,"靶区不存在，请刷新靶区列表");
  }

  /** Return the structured target points attached to the selected actual survey version. */
  public List<Map<String,Object>> trajectoryTargetPoints(Long wellGroupId, Long wellboreId, Long versionId) {
    access(wellGroupId, false);
    var bore = db.queryForList("SELECT b.well_id FROM drilling_wellbore b JOIN drilling_well_group_wellbore x ON x.wellbore_id=b.wellbore_id WHERE x.well_group_id=? AND b.wellbore_id=?", wellGroupId, wellboreId);
    if (bore.isEmpty()) throw new IllegalArgumentException("井眼不属于当前工程");
    Long selected = versionId;
    if (selected == null) {
      var current = db.queryForList("SELECT h.survey_version_id FROM drilling_trajectory_head h JOIN drilling_trajectory_version v ON v.survey_version_id=h.survey_version_id WHERE h.wellbore_id=? AND h.trajectory_kind='ACTUAL' ORDER BY h.survey_version_id DESC LIMIT 1", wellboreId);
      if (!current.isEmpty()) selected = id(current.get(0).get("survey_version_id"));
    }
    if (selected == null) return List.of();
    var points=db.queryForList("SELECT target_point_id,well_group_id,wellbore_id,survey_version_id,target_no,md,north,east,tvd,inclination,azimuth,tolerance,remark,status,metrics_json FROM drilling_trajectory_target_point WHERE well_group_id=? AND wellbore_id=? AND survey_version_id=? AND status='ACTIVE' ORDER BY md,target_no", wellGroupId,wellboreId,selected);
    if(!points.isEmpty()){
      enrichTargetPointRows(points);
      return points;
    }
    return List.of();
  }

  private void enrichTargetPointRows(List<Map<String,Object>> rows){
    for(var row:rows){
      row.putAll(obj(row.remove("metrics_json")));
      Double north=numberOrNull(row.get("north")), east=numberOrNull(row.get("east"));
      if(north!=null&&east!=null){
        row.putIfAbsent("closure_distance",Math.hypot(north,east));
        row.putIfAbsent("closure_azimuth",(Math.toDegrees(Math.atan2(east,north))+360)%360);
      }

    }
  }
  private static Double numberOrNull(Object value){try{return value==null?null:Double.valueOf(value.toString());}catch(Exception e){return null;}}
  private static Double number(Object value,String label){Double n=numberOrNull(value);if(n==null||!Double.isFinite(n))throw new IllegalArgumentException(label+"必须为有效数值");return n;}

  @Transactional public Map<String,Object> updateTrajectoryTargetPoint(Long wellGroupId,Long wellboreId,Long targetPointId,Map<String,Object> body){
    access(wellGroupId,true);
    var bore=db.queryForList("SELECT b.well_id FROM drilling_wellbore b JOIN drilling_well_group_wellbore x ON x.wellbore_id=b.wellbore_id WHERE x.well_group_id=? AND b.wellbore_id=?",wellGroupId,wellboreId);
    if(bore.isEmpty())throw new IllegalArgumentException("井眼不属于当前工程");
    Long version=id(body.get("versionId"));
    var point=db.queryForList("SELECT * FROM drilling_trajectory_target_point WHERE target_point_id=? AND well_group_id=? AND wellbore_id=? AND status='ACTIVE'",targetPointId,wellGroupId,wellboreId);
    requireActualEditable(wellGroupId,wellboreId,version);
    if(point.isEmpty())throw new IllegalArgumentException("入靶数据不存在");
    double md=number(body.get("md"),"井深");double maxMd=db.queryForObject("SELECT max_md FROM drilling_trajectory_version WHERE survey_version_id=?",Double.class,version);
    if(md<0||md>maxMd)throw new IllegalArgumentException("入靶井深必须位于所选实测井段内");
    if(!Objects.equals(id(point.get(0).get("survey_version_id")),version))throw new IllegalArgumentException("入靶记录不属于所选版本");
    db.update("UPDATE drilling_trajectory_target_point SET target_no=?,md=?,north=?,east=?,tvd=?,inclination=?,azimuth=?,remark=?,metrics_json=?,update_time=NOW() WHERE target_point_id=? AND well_group_id=? AND wellbore_id=?",required(body,"targetNo",64),number(body.get("md"),"井深"),numberOrNull(body.get("north")),numberOrNull(body.get("east")),numberOrNull(body.get("tvd")),numberOrNull(body.get("inclination")),numberOrNull(body.get("azimuth")),Objects.toString(body.getOrDefault("remark","")),targetMetrics(body),targetPointId,wellGroupId,wellboreId);
    return db.queryForMap("SELECT * FROM drilling_trajectory_target_point WHERE target_point_id=?",targetPointId);
  }
  @Transactional public void archiveTrajectoryTargetPoint(Long wellGroupId,Long wellboreId,Long targetPointId,Long versionId){
    access(wellGroupId,true);
    requireActualEditable(wellGroupId,wellboreId,versionId);
    if(db.update("UPDATE drilling_trajectory_target_point SET status='ARCHIVED',update_time=NOW() WHERE target_point_id=? AND well_group_id=? AND wellbore_id=? AND survey_version_id=? AND status='ACTIVE'",targetPointId,wellGroupId,wellboreId,versionId)!=1)throw new IllegalArgumentException("入靶数据不存在或为来源靶区转换记录，请先编辑保存");
  }
  private void requireActualEditable(Long wellGroup,Long bore,Long version){
    if(version==null)throw new IllegalArgumentException("请选择实测测斜版本");
    if(db.queryForObject("SELECT COUNT(*) FROM drilling_trajectory_version t JOIN drilling_wellbore b ON b.wellbore_id=t.wellbore_id JOIN drilling_well_group_wellbore x ON x.wellbore_id=b.wellbore_id WHERE x.well_group_id=? AND b.wellbore_id=? AND t.survey_version_id=? AND t.trajectory_kind='ACTUAL' AND b.engineering_status IN ('DRILLING','SUSPENDED')",Integer.class,wellGroup,bore,version)!=1)throw new IllegalArgumentException("所选版本或施工状态不允许修改实钻入靶数据");
  }
  private String targetMetrics(Map<String,Object> body){var metrics=new LinkedHashMap<String,Object>();for(String key:List.of("offset","longitudinal_offset","lateral_offset","closure_distance","closure_azimuth"))if(body.get(key)!=null)metrics.put(key,number(body.get(key),key));return JSON.toJSONString(metrics);}
  @Transactional public Map<String,Object> createTrajectoryTargetPoint(Long wellGroup,Long bore,Map<String,Object> body){
    access(wellGroup,true);Long version=id(body.get("versionId"));requireActualEditable(wellGroup,bore,version);
    double md=number(body.get("md"),"井深");if(md<0)throw new IllegalArgumentException("井深不能为负数");
    double drilled=db.queryForObject("SELECT max_md FROM drilling_trajectory_version WHERE survey_version_id=?",Double.class,version);if(md>drilled)throw new IllegalArgumentException("入靶井深不能超过当前实测井深");
    db.update("INSERT INTO drilling_trajectory_target_point(well_group_id,wellbore_id,survey_version_id,target_no,md,north,east,tvd,inclination,azimuth,remark,metrics_json,status,create_by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'ACTIVE',?)",wellGroup,bore,version,required(body,"targetNo",64),md,numberOrNull(body.get("north")),numberOrNull(body.get("east")),numberOrNull(body.get("tvd")),numberOrNull(body.get("inclination")),numberOrNull(body.get("azimuth")),Objects.toString(body.get("remark"),""),targetMetrics(body),ShiroUtils.getLoginName());
    return db.queryForMap("SELECT * FROM drilling_trajectory_target_point WHERE target_point_id=LAST_INSERT_ID()");
  }

  @Transactional public Map<String,Object> createNode(Map<String,Object>b){
    Long wellGroupId=id(b.get("wellGroupId")),parentId=id(b.get("parentId"));
    if(wellGroupId==null||wellGroupId<=0)throw new IllegalArgumentException("请先选择所属井组");
    access(wellGroupId,true);
    String type=required(b,"nodeType",16),name=required(b,"name",255),code=str(b,"code","");
    if(code.isBlank())code=name;
    if(code.length()>128)throw new IllegalArgumentException("节点编码最长128字");
    Map<String,Object> parent=parentId==null?null:nodeInWellGroup(wellGroupId,parentId,true);
    Long storedParent=EngineeringNodeHierarchy.creationParent(type,wellGroupId,parent);
    String boreStatus="WELLBORE".equals(type)?EngineeringNodeHierarchy.engineeringStatus(b.get("engineeringStatus"),"UNKNOWN"):"UNKNOWN";
    Long well=null,bore=null;
    if("WELL".equals(type)){
      well=id(b.get("wellId"));
      if(well==null){
        var registered=db.queryForList("SELECT c.well_id FROM drilling_well c WHERE c.well_group_id=? AND c.well_code=?",wellGroupId,code);
        if(!registered.isEmpty())throw new IllegalArgumentException("同一井组已有该井，请在目录中选择，不能重复创建");
        db.update("INSERT INTO drilling_well(well_group_id,well_code,well_name,status,metadata_json,create_by) VALUES(?,?,?,'UNKNOWN',?,?)",wellGroupId,code,name,JSON.toJSONString(Map.of("source","ENGINEERING_LIBRARY")),ShiroUtils.getLoginName());
        well=db.queryForObject("SELECT well_id FROM drilling_well WHERE well_group_id=? AND well_code=?",Long.class,wellGroupId,code);
      }else{
        Long owner=db.queryForObject("SELECT well_group_id FROM drilling_well WHERE well_id=?",Long.class,well);
        if(!wellGroupId.equals(owner))throw new IllegalArgumentException("井不属于所选井组");
        if(db.queryForObject("SELECT COUNT(*) FROM "+FileSql.DIRECTORIES+" drilling_engineering_node WHERE well_group_id=? AND node_type='WELL' AND well_id=? AND status='ACTIVE'",Integer.class,wellGroupId,well)>0)throw new IllegalArgumentException("目录中已有该井，请直接选择");
      }
    }else if("WELLBORE".equals(type)){
      well=id(parent.get("well_id"));Long parentBore=id(b.get("parentWellboreId"));
      if(db.queryForObject("SELECT COUNT(*) FROM drilling_wellbore WHERE well_id=? AND wellbore_code=?",Integer.class,well,code)>0)throw new IllegalArgumentException("该井下已有同编码井眼，请使用已有井眼");
      if(parentBore!=null&&db.queryForObject("SELECT COUNT(*) FROM drilling_wellbore WHERE wellbore_id=? AND well_id=?",Integer.class,parentBore,well)!=1)throw new IllegalArgumentException("父井眼必须属于同一口井");
      db.update("INSERT INTO drilling_wellbore(well_id,parent_wellbore_id,wellbore_code,wellbore_name,engineering_status) VALUES(?,?,?,?,?)",well,parentBore,code,name,boreStatus);
      bore=db.queryForObject("SELECT wellbore_id FROM drilling_wellbore WHERE well_id=? AND wellbore_code=?",Long.class,well,code);
      db.update("INSERT IGNORE INTO drilling_well_group_wellbore(well_group_id,wellbore_id) VALUES(?,?)",wellGroupId,bore);
    }else if(parent!=null){well=id(parent.get("well_id"));bore=id(parent.get("wellbore_id"));}
    if(!Set.of("WELL","WELLBORE").contains(type))throw new IllegalArgumentException("仅可创建井或井眼，文件直接归属实际工程层级");
    Long result="WELL".equals(type)?well*10+1:bore*10+2;logOperation(wellGroupId,"CREATE_ENGINEERING_NODE",Map.of("nodeId",result,"request",b));return node(result,false);
  }
  @Transactional public Map<String,Object> updateNode(Long nodeId,Map<String,Object>b){
    var old=node(nodeId,true);db.queryForList("SELECT node_id FROM "+FileSql.DIRECTORIES+" drilling_engineering_node WHERE node_id=? FOR UPDATE",nodeId);
    old=node(nodeId,true);
    Long wellGroupId=id(old.get("well_group_id"));
    Long requestedParent=b.containsKey("parentId")?id(b.get("parentId")):id(old.get("parent_id"));
    // Wells are stored at the wellGroup root (NULL parent_id). The tree uses a
    // synthetic wellGroup id; both forms represent the same, valid ownership.
    if(requestedParent==null&&Set.of("WELL","INBOX").contains(old.get("node_type")))requestedParent=scopeId(WELL_GROUP_SCOPE,wellGroupId);
    var parentNode=requestedParent==null?null:nodeInWellGroup(wellGroupId,requestedParent,true);
    Long parent=EngineeringNodeHierarchy.updateParent(old,parentNode);
    String name=b.containsKey("name")?required(b,"name",255):old.get("node_name").toString();
    String code=b.containsKey("code")?required(b,"code",128):Objects.toString(old.get("node_code"),name);
    String status=str(b,"status",old.get("status").toString());
    if(!Set.of("ACTIVE","ARCHIVED").contains(status))throw new IllegalArgumentException("资料状态无效");
    if(id(b.get("expectedVersion"))==null)throw new IllegalArgumentException("请刷新后重新保存");
    if(Boolean.TRUE.equals(obj(old.get("properties_json")).get("reference_only")))throw new IllegalArgumentException("请在所属井组编辑该井眼");
    String boreStatus=EngineeringNodeHierarchy.engineeringStatus(b.get("engineeringStatus"),Objects.toString(old.get("engineering_status"),"UNKNOWN"));
    if("ARCHIVED".equals(status)||("ABANDONED".equals(boreStatus)&&!"ABANDONED".equals(old.get("engineering_status")))){
      var bores=db.queryForList("SELECT DISTINCT wellbore_id FROM "+FileSql.DIRECTORIES+" drilling_engineering_node WHERE (node_id=? OR well_id=?) AND wellbore_id IS NOT NULL",Long.class,nodeId,old.get("well_id"));
      for(Long bore:bores)EngineeringUsageGuard.requireBoreAvailable(db,bore);
    }
    if("WELLBORE".equals(old.get("node_type")))EngineeringUsageGuard.requireStatusChange(db,id(old.get("wellbore_id")),Objects.toString(old.get("engineering_status"),"UNKNOWN"),boreStatus);
    if(b.containsKey("engineeringStatus")&&!"WELLBORE".equals(old.get("node_type")))throw new IllegalArgumentException("仅井眼可以设置施工状态");
    if("ARCHIVED".equals(b.get("status"))&&db.queryForObject("SELECT COUNT(*) FROM "+FileSql.DIRECTORIES+" drilling_engineering_node WHERE parent_id=? AND status='ACTIVE'",Integer.class,nodeId)>0)throw new IllegalArgumentException("请先归档下级节点");
    var props=obj(old.get("properties_json"));props.putAll(obj(b.get("properties")));
    int changed="WELL".equals(old.get("node_type"))?db.update("UPDATE drilling_well SET well_name=?,well_code=?,catalog_row_version=catalog_row_version+1,update_time=NOW() WHERE well_id=? AND catalog_row_version=?",name,code,old.get("well_id"),id(b.get("expectedVersion"))):db.update("UPDATE drilling_wellbore SET wellbore_name=?,wellbore_code=?,catalog_status=?,catalog_row_version=catalog_row_version+1,update_time=NOW() WHERE wellbore_id=? AND catalog_row_version=?",name,code,status,old.get("wellbore_id"),id(b.get("expectedVersion")));
    if(changed!=1)throw new ResponseStatusException(HttpStatus.CONFLICT,"节点已被他人修改，请刷新");
    if("WELL".equals(old.get("node_type"))){
      Long owner=db.queryForObject("SELECT well_group_id FROM drilling_well WHERE well_id=?",Long.class,old.get("well_id"));access(owner,true);
      var metadata=obj(old.getOrDefault("well_metadata",old.get("well_metadata_json")));
      var incoming=obj(b.get("wellMetadata"));for(String key:List.of("project_name","engineer","well_category","formation","design_depth_m","actual_depth_m"))if(incoming.containsKey(key)){
        Object value=incoming.get(key);if(value==null){metadata.remove(key);continue;}
        if(key.endsWith("_m")){double depth;try{depth=Double.parseDouble(value.toString());}catch(Exception e){throw new IllegalArgumentException("井深必须是有效数字");}if(!Double.isFinite(depth)||depth<0)throw new IllegalArgumentException("井深不能为负数或无效数值");value=depth;}
        else if(value.toString().length()>255)throw new IllegalArgumentException("基本信息最多255字");metadata.put(key,value);
      }
      for(String key:List.of("province","coordinateSystem","horizontalDatum")){Object value=b.get(key);if(value!=null){String metadataKey="province".equals(key)?"province":"coordinateSystem".equals(key)?"coordinate_system":"horizontal_datum";metadata.put(metadataKey,value);}}
      db.update("UPDATE drilling_well SET well_name=?,well_type=COALESCE(?,well_type),location=COALESCE(?,location),operator_name=COALESCE(?,operator_name),structural_position=COALESCE(?,structural_position),wellhead_n=COALESCE(?,wellhead_n),wellhead_e=COALESCE(?,wellhead_e),wellhead_tvd=COALESCE(?,wellhead_tvd),magnetic_declination=COALESCE(?,magnetic_declination),meridian_convergence=COALESCE(?,meridian_convergence),remark=COALESCE(?,remark),source_reference=COALESCE(?,source_reference),metadata_json=?,update_time=NOW() WHERE well_id=?",name,b.get("wellType"),b.get("location"),b.get("operatorName"),b.get("structuralPosition"),b.get("wellheadN"),b.get("wellheadE"),b.get("wellheadTvd"),b.get("magneticDeclination"),b.get("meridianConvergence"),b.get("remark"),b.get("sourceReference"),JSON.toJSONString(metadata),old.get("well_id"));
    }else if("WELLBORE".equals(old.get("node_type"))){
      Long owner=db.queryForObject("SELECT w.well_group_id FROM drilling_well w JOIN drilling_wellbore wb ON wb.well_id=w.well_id WHERE wb.wellbore_id=?",Long.class,old.get("wellbore_id"));access(owner,true);
      db.update("UPDATE drilling_wellbore SET wellbore_name=?,wellbore_code=?,engineering_status=?,update_time=NOW() WHERE wellbore_id=?",name,code,boreStatus,old.get("wellbore_id"));
    }
    logOperation(id(old.get("well_group_id")),"UPDATE_ENGINEERING_NODE",Map.of("before",old,"request",b));return node(nodeId,false);
  }
  /** Soft-delete an engineering node after its descendants have been removed.
   * Source files and trajectory versions are retained for audit; deleting a
   * directory only removes its active engineering association. */
  @Transactional public void archiveNode(Long nodeId){
    var old=node(nodeId,true);var impact=deletionImpact(id(old.get("well_group_id")),nodeId);
    if(Boolean.TRUE.equals(impact.get("blocked")))throw new IllegalArgumentException(Objects.toString(impact.get("blockReason")));
    if("WELL".equals(old.get("node_type"))){db.update("UPDATE drilling_wellbore SET catalog_status='ARCHIVED' WHERE well_id=?",old.get("well_id"));db.update("UPDATE drilling_well SET status='ARCHIVED',update_time=NOW() WHERE well_id=?",old.get("well_id"));}
    else db.update("UPDATE drilling_wellbore SET catalog_status='ARCHIVED',update_time=NOW() WHERE wellbore_id=?",old.get("wellbore_id"));
    logOperation(id(old.get("well_group_id")),"ARCHIVE_ENGINEERING_NODE",Map.of("nodeId",nodeId));
  }
  public Map<String,Object> deletionImpact(Long wellGroupId,Long nodeId){
    var n=nodeInWellGroup(wellGroupId,nodeId,false);
    var ids=db.queryForList("WITH RECURSIVE scope AS (SELECT node_id FROM "+FileSql.DIRECTORIES+" drilling_engineering_node WHERE node_id=? UNION ALL SELECT n.node_id FROM "+FileSql.DIRECTORIES+" n JOIN scope s ON n.parent_id=s.node_id) SELECT node_id FROM scope",Long.class,nodeId);
    String marks=String.join(",",Collections.nCopies(Math.max(ids.size(),1),"?"));
    var args=ids.isEmpty()?new Object[]{-1L}:ids.toArray();
    Integer wells=db.queryForObject("SELECT COUNT(DISTINCT well_id) FROM "+FileSql.DIRECTORIES+" drilling_engineering_node WHERE node_id IN ("+marks+") AND well_id IS NOT NULL",Integer.class,args);
    Integer drilled=db.queryForObject("SELECT COUNT(DISTINCT w.well_id) FROM drilling_well w LEFT JOIN drilling_wellbore b ON b.well_id=w.well_id WHERE (w.status='COMPLETED' OR b.engineering_status='COMPLETED' OR (b.engineering_status='ABANDONED' AND NOT EXISTS(SELECT 1 FROM "+FileSql.DIRECTORIES+" hidden WHERE hidden.wellbore_id=b.wellbore_id AND hidden.node_type='WELLBORE' AND hidden.status='ARCHIVED'))) AND w.well_id IN (SELECT DISTINCT well_id FROM "+FileSql.DIRECTORIES+" drilling_engineering_node WHERE node_id IN ("+marks+") AND well_id IS NOT NULL)",Integer.class,args);
    Integer risky=db.queryForObject("SELECT COUNT(*) FROM anti_collision_result r JOIN anti_collision_task t ON t.task_id=r.task_id WHERE r.sf<=1.5 AND (t.reference_well_id IN (SELECT DISTINCT well_id FROM "+FileSql.DIRECTORIES+" drilling_engineering_node WHERE node_id IN ("+marks+") AND well_id IS NOT NULL) OR r.neighbor_well_id IN (SELECT DISTINCT well_id FROM "+FileSql.DIRECTORIES+" drilling_engineering_node WHERE node_id IN ("+marks+") AND well_id IS NOT NULL))",Integer.class,Stream.concat(Arrays.stream(args),Arrays.stream(args)).toArray());
    var bores=db.queryForList("SELECT DISTINCT wellbore_id FROM "+FileSql.DIRECTORIES+" drilling_engineering_node WHERE node_id IN ("+marks+") AND wellbore_id IS NOT NULL",Long.class,args);
    String dependencyReason="";for(Long bore:bores){try{EngineeringUsageGuard.requireBoreAvailable(db,bore);}catch(ResponseStatusException e){dependencyReason=e.getReason();break;}}
    boolean blocked=(drilled!=null&&drilled>0)||(risky!=null&&risky>0)||!dependencyReason.isBlank();
    String reason=drilled!=null&&drilled>0?"下辖已有已钻井，禁止删除":risky!=null&&risky>0?"下辖井参与了分离系数≤1.5的防碰关系，禁止删除":dependencyReason;
    return Map.of("node",n,"descendantCount",ids.size(),"wellCount",Objects.requireNonNullElse(wells,0),"drilledWellCount",Objects.requireNonNullElse(drilled,0),"riskRelationCount",Objects.requireNonNullElse(risky,0),"blocked",blocked,"blockReason",reason);
  }


  @Transactional public void registerImportedTrajectory(Long wellGroupId,Long wellId,Long wellboreId,Long versionId,Long sourceId,String kind,String sourceLabel,String businessRevision,String sourceRole){
    if(sourceId!=null){
      var version=db.queryForMap("SELECT source_locator FROM drilling_trajectory_version WHERE survey_version_id=?",versionId);
      FileDataSources.link(db,sourceId,"drilling_trajectory_version",versionId,Objects.toString(version.get("source_locator"),""));
    }
  }

  @Transactional public void registerWellboreReference(Long wellGroupId,Long wellboreId){
    access(wellGroupId,true);
    if(db.queryForObject("SELECT COUNT(*) FROM drilling_wellbore b JOIN drilling_well_group_wellbore x ON x.wellbore_id=b.wellbore_id WHERE x.well_group_id=? AND b.wellbore_id=?",Integer.class,wellGroupId,wellboreId)!=1)throw new IllegalArgumentException("井眼不属于所选井组的可用范围");
  }

  @Transactional public Map<String,Object> attachFile(Long nodeId,Long sourceId,Map<String,Object>b){
    var n=node(nodeId,true);var files=db.queryForList("SELECT file_id,system_name,edition_no FROM "+FileSql.FILES+" data_file WHERE file_id=? FOR UPDATE",sourceId);
    if(files.isEmpty())throw new IllegalArgumentException("文件不存在");
    String role=required(b,"documentRole",32);var purposes=FilePurposes.normalize(b.get("documentRoles"),role);
    int edition=((Number)files.get(0).get("edition_no")).intValue();
    boolean assigned=db.queryForObject("SELECT COUNT(*) FROM drilling_file_purpose WHERE file_id=?",Integer.class,sourceId)>0;
    if(!assigned)for(String purpose:purposes)edition=Math.max(edition,FileMetadata.nextEdition(db,nodeId,purpose));
    String name=Objects.toString(files.get(0).get("system_name"),"");if(!assigned)name=FileMetadata.defaultName(FileMetadata.ownerName(n),role,edition);
    FileMetadata.lock(db,nodeId);FileMetadata.check(db,nodeId,role,edition,name,sourceId);FilePurposes.check(db,nodeId,edition,sourceId,purposes);
    FileMetadata.assign(db,sourceId,n);
    db.update("UPDATE data_file SET system_name=?,edition_no=?,updated_at=NOW() WHERE file_id=?",name,edition,sourceId);
    for(String purpose:purposes)db.update("INSERT IGNORE INTO drilling_file_purpose(file_id,purpose_code) VALUES(?,?)",sourceId,purpose);
    return Map.of("documentId",sourceId,"sourceId",sourceId,"editionNo",edition,"alreadyLinked",assigned);
  }
  public List<Map<String,Object>> documentHistory(Long wellGroupId,Long fileId){
    var file=documentContext(wellGroupId,fileId,false);
    var rows=db.queryForList("SELECT f.*,f.file_id document_file_id,f.file_id source_id,f.file_status usage_state,f.file_format representation_format FROM "+FileSql.FILES+" f WHERE f.node_id=? AND EXISTS(SELECT 1 FROM drilling_file_purpose a JOIN drilling_file_purpose b ON b.purpose_code=a.purpose_code WHERE a.file_id=f.file_id AND b.file_id=?) AND f.status='ACTIVE' ORDER BY f.edition_no DESC",file.get("node_id"),fileId);
    return rows;
  }

  public Map<String,Object> fileProposal(Long wellGroupId,Long nodeId,Map<String,Object> body){
    var scope=nodeInWellGroup(wellGroupId,nodeId,false);String role=required(body,"documentRole",32);
    if(!FileMetadata.ROLES.containsKey(role))throw new IllegalArgumentException("文件用途无效");
    Long resolved=nodeId>0?nodeId:null;
    String well=str(body,"well",""),bore=str(body,"wellbore",""),wellGroup=str(body,"well_group","");
    Long targetWellGroup=wellGroupId;
    if("BLOCK".equals(scope.get("node_type"))&&!wellGroup.isBlank()){
      var wellGroups=db.queryForList("SELECT well_group_id FROM drilling_well_group WHERE block_id=? AND (well_group_name=? OR well_group_code=?) AND status='0' ORDER BY well_group_id LIMIT 1",scope.get("block_id"),wellGroup,wellGroup);
      targetWellGroup=wellGroups.isEmpty()?null:id(wellGroups.get(0).get("well_group_id"));
    }
    if(targetWellGroup!=null&&!well.isBlank()&&!"WELLBORE".equals(scope.get("node_type"))){
      var matching=db.queryForList("SELECT n.node_id FROM "+FileSql.DIRECTORIES+" n JOIN drilling_well w ON w.well_id=n.well_id LEFT JOIN drilling_wellbore b ON b.wellbore_id=n.wellbore_id WHERE n.well_group_id=? AND n.status='ACTIVE' AND (w.well_name=? OR w.well_code=?) AND ((?='' AND n.node_type='WELL') OR (?<>'' AND n.node_type='WELLBORE' AND (b.wellbore_name=? OR b.wellbore_code=?))) ORDER BY n.node_id LIMIT 1",targetWellGroup,well,well,bore,bore,bore,bore);
      resolved=matching.isEmpty()?null:id(matching.get(0).get("node_id"));
    }
    int edition=1;if(resolved!=null)for(String purpose:FilePurposes.normalize(body.get("documentRoles"),role))edition=Math.max(edition,FileMetadata.nextEdition(db,resolved,purpose,id(body.get("sourceId"))));
    String asset="WELLBORE".equals(scope.get("node_type"))?FileMetadata.ownerName(scope):!bore.isBlank()?FileMetadata.ownerName(Map.of("node_type","WELLBORE","node_name",bore,"well_name",well)):!well.isBlank()?well:FileMetadata.ownerName(scope);
    var result=new LinkedHashMap<String,Object>();result.put("file_name",FileMetadata.defaultName(asset,role,edition));result.put("file_edition_no",edition);result.put("file_usage_state","ACTIVE");result.put("file_revision_reason",edition==1?"首次导入":"");result.put("resolved_node_id",resolved);result.put("file_unchanged",false);
    if(resolved!=null&&body.get("sourceId")!=null){
      var existing=db.queryForList("SELECT i.*,df.usage_state,df.properties_json FROM "+FileSql.FILE_CONSTRAINTS+" i JOIN "+FileSql.DOCUMENT_FILES+" df ON df.document_file_id=i.document_file_id WHERE i.node_id=? AND i.document_role=? AND EXISTS(SELECT 1 FROM data_file accepted WHERE accepted.file_id=i.document_file_id AND accepted.confirmed_at IS NOT NULL) AND BINARY i.content_sha256=BINARY (SELECT f.sha256 FROM "+FileSql.SOURCES+" s JOIN "+FileSql.FILES+" f ON f.file_id=s.file_id WHERE s.source_id=?)",resolved,role,body.get("sourceId"));
      if(!existing.isEmpty()){var row=existing.get(0);result.put("file_name",row.get("file_name"));result.put("file_edition_no",row.get("edition_no"));result.put("file_usage_state",row.get("usage_state"));result.put("file_revision_reason",Objects.toString(obj(row.get("properties_json")).get("revision_reason"),""));result.put("file_unchanged",true);}
    }
    return result;
  }

  public void applyFileMetadata(Long documentId,Long sourceId,Map<String,Object> body){
    var file=db.queryForMap("SELECT confirmed_at,file_status FROM data_file WHERE file_id=?",sourceId);
    FileMetadata.requireConfirmedForActivation(file,Objects.toString(body.getOrDefault("file_usage_state",file.get("file_status"))));
    FileMetadata.metadata(db,sourceId,body);
  }

  @Transactional public void updateFileStatus(Long wellGroupId,Long documentId,String usageState){updateFileStatus(wellGroupId,documentId,usageState,null);}
  @Transactional public void updateFileStatus(Long wellGroupId,Long documentId,String usageState,Long documentFileId){
    documentContext(wellGroupId,documentId,true);
    if(!Set.of("ACTIVE","DRAFT","FORBIDDEN").contains(usageState))throw new IllegalArgumentException("文件状态无效");
    FileMetadata.requireConfirmedForActivation(db.queryForMap("SELECT confirmed_at FROM data_file WHERE file_id=?",documentId),usageState);
    if(!usageState.equals("ACTIVE"))EngineeringUsageGuard.requireFileUnused(db,documentId);
    db.update("UPDATE data_file SET file_status=?,updated_at=NOW() WHERE file_id=?",usageState,documentId);
  }
  private Map<String,Object> selectedFile(Long documentId,Long documentFileId){return Map.of("file_id",documentId,"document_file_id",documentId);}
  public Map<String,Object> fileImpact(Long wellGroupId,Long documentId){return fileImpact(wellGroupId,documentId,null);}
  public Map<String,Object> fileImpact(Long wellGroupId,Long documentId,Long documentFileId){
    documentContext(wellGroupId,documentId,false);return EngineeringUsageGuard.file(db,id(selectedFile(documentId,documentFileId).get("file_id")));
  }
  @Transactional public void deleteDocument(Long wellGroupId,Long documentId){deleteDocument(wellGroupId,documentId,null);}
  @Transactional public void deleteDocument(Long wellGroupId,Long documentId,Long documentFileId){
    var file=documentContext(wellGroupId,documentId,true);EngineeringUsageGuard.requireFileUnused(db,documentId);
    if(file.get("confirmed_at")==null){
      discardStagedDocument(wellGroupId,documentId,false);
      logOperation(wellGroupId,"DELETE_FILE",Map.of("fileId",documentId));return;
    }
    db.update("DELETE FROM drilling_file_parse_cache WHERE file_id=?",documentId);db.update("DELETE FROM drilling_file_purpose WHERE file_id=?",documentId);
    db.update("UPDATE data_file SET status='ARCHIVED',updated_at=NOW() WHERE file_id=?",documentId);
    logOperation(wellGroupId,"DELETE_FILE",Map.of("fileId",documentId));
  }

  public void discardStagedDocument(Long wellGroupId,Long fileId,boolean ownUpload){
    access(wellGroupId,true);
    // A lost response may lead the upload dialog to retry a completed discard.
    if(db.queryForList("SELECT file_id FROM data_file WHERE file_id=?",fileId).isEmpty())return;
    documentContext(wellGroupId,fileId,true);
    try{stagedSources.discard(fileId,ownUpload?ShiroUtils.getLoginName():null);}
    catch(java.io.IOException error){throw new IllegalStateException("未能移除上传原件，请重试",error);}
  }

  /** Return each distinct immutable source object below an engineering node. */
  public List<Map<String,Object>> sourceFilesForExport(Long wellGroupId,Long nodeId){
    var n=nodeInWellGroup(wellGroupId,nodeId,false);String field=switch(Objects.toString(n.get("node_type"))){case "BLOCK"->"block_id";case "WELL_GROUP"->"well_group_id";case "WELL"->"well_id";default->"wellbore_id";};
    String permission="BLOCK".equals(n.get("node_type"))?" AND "+FileSql.accessible("f"):"";
    var rows=db.queryForList("SELECT f.*,f.file_id source_id,f.well_group_id storage_well_group_id,f.original_name source_path FROM "+FileSql.FILES+" f WHERE f."+field+"=? AND f.status='ACTIVE'"+permission+" ORDER BY file_id",n.get(field));
    for(var row:rows)if(row.get("direct_block_id")!=null)row.put("storage_well_group_id",FileSql.readGroup(db,row,wellGroupId));
    return rows;
  }
}
