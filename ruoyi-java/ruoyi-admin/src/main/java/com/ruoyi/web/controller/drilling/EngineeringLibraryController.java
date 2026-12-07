package com.ruoyi.web.controller.drilling;

import com.ruoyi.framework.security.DrillingDataScope;
import java.util.*;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;
import org.apache.shiro.authz.annotation.RequiresPermissions;
import org.springframework.http.HttpStatus;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

@RestController
@RequestMapping("/api/drilling/well-groups/{wellGroupId}/library")
public class EngineeringLibraryController {
  private final EngineeringLibraryService library;
  private final DrillingFileController files;
  private final EngineeringTableService tables;
  private final EngineeringTrainingDataService trainingData;
  @org.springframework.beans.factory.annotation.Autowired
  public EngineeringLibraryController(EngineeringLibraryService library, DrillingFileController files,EngineeringTableService tables,EngineeringTrainingDataService trainingData){this.library=library;this.files=files;this.tables=tables;this.trainingData=trainingData;}
  /** Keeps the narrow controller fixture constructor source-compatible with existing file tests. */
  public EngineeringLibraryController(EngineeringLibraryService library, DrillingFileController files,EngineeringTableService tables){this(library,files,tables,null);}

  @GetMapping("/wellbores/{wellboreId}/engineering-data") @RequiresPermissions("drilling:well:list")
  public Map<String,Object> engineeringData(@PathVariable Long wellGroupId,@PathVariable Long wellboreId,@RequestParam(required=false) Long versionId){return tables.data(wellGroupId,wellboreId,versionId);}
  @GetMapping("/wellbores/{wellboreId}/training-dataset") @RequiresPermissions("drilling:well:list")
  public Map<String,Object> trainingDataset(@PathVariable Long wellGroupId,@PathVariable Long wellboreId){return trainingData.generate(wellGroupId,wellboreId);}
  @PostMapping("/wellbores/{wellboreId}/training-dataset") @RequiresPermissions("drilling:well:list")
  public Map<String,Object> saveTrainingDataset(@PathVariable Long wellGroupId,@PathVariable Long wellboreId){return trainingData.generateAndStore(wellGroupId,wellboreId);}
  @PutMapping("/wellbores/{wellboreId}/engineering-data/{group}") @RequiresPermissions("drilling:well:edit")
  public Map<String,Object> saveEquipment(@PathVariable Long wellGroupId,@PathVariable Long wellboreId,@PathVariable String group,@RequestBody Map<String,Object> body){return tables.saveEquipment(wellGroupId,wellboreId,group,body);}
  @PutMapping("/wellbores/{wellboreId}/basic-data") @RequiresPermissions("drilling:well:edit")
  public void saveBasic(@PathVariable Long wellGroupId,@PathVariable Long wellboreId,@RequestBody Map<String,Object> body){tables.saveBasic(wellGroupId,wellboreId,body);}

  @GetMapping("/documents/{documentId}") @RequiresPermissions("drilling:file:list")
  public Map<String,Object> document(@PathVariable Long wellGroupId,@PathVariable Long documentId){return library.documentContext(wellGroupId,documentId,false);}

  @ExceptionHandler(ResponseStatusException.class)
  public org.springframework.http.ResponseEntity<Map<String,Object>> conflict(ResponseStatusException e){return org.springframework.http.ResponseEntity.status(e.getStatusCode()).body(Map.of("code",e.getStatusCode().value(),"msg",Objects.requireNonNullElse(e.getReason(),"请求被拒绝")));}

  @ExceptionHandler(org.springframework.dao.DuplicateKeyException.class)
  public org.springframework.http.ResponseEntity<Map<String,Object>> duplicate(org.springframework.dao.DuplicateKeyException e){return org.springframework.http.ResponseEntity.status(HttpStatus.CONFLICT).body(Map.of("code",409,"msg","名称、编码或所选版本中的靶点名称已存在，请修改后保存"));}

  @ExceptionHandler(org.springframework.dao.DataAccessException.class)
  public org.springframework.http.ResponseEntity<Map<String,Object>> storageError(org.springframework.dao.DataAccessException error){
    org.slf4j.LoggerFactory.getLogger(getClass()).error("工程资料数据库操作失败",error);
    return org.springframework.http.ResponseEntity.status(503).body(Map.of("code",503,"msg","工程资料读取或保存失败，请刷新后重试"));
  }

  @ExceptionHandler(IllegalArgumentException.class)
  public org.springframework.http.ResponseEntity<Map<String,Object>> invalid(IllegalArgumentException e){return org.springframework.http.ResponseEntity.badRequest().body(Map.of("code",400,"msg",Objects.requireNonNullElse(e.getMessage(),"请检查工程资料信息")));}

  @GetMapping("/tree") @RequiresPermissions("drilling:well:list")
  public List<Map<String,Object>> tree(@PathVariable Long wellGroupId){
    DrillingDataScope.current().requireAccess(wellGroupId);
    return library.tree(wellGroupId);
  }
  @GetMapping("/nodes/{nodeId}") @RequiresPermissions("drilling:well:list")
  public Map<String,Object> contents(@PathVariable Long wellGroupId,@PathVariable Long nodeId,
      @RequestParam(defaultValue="")String keyword,@RequestParam(defaultValue="")String role,
      @RequestParam(defaultValue="")String trajectoryKind,
      @RequestParam(defaultValue="1")int pageNum,@RequestParam(defaultValue="20")int pageSize,
      @RequestParam(defaultValue="date")String sort,@RequestParam(defaultValue="desc")String order){
    if(!trajectoryKind.isEmpty()&&!Set.of("DESIGN","ACTUAL").contains(trajectoryKind))throw new IllegalArgumentException("轨迹类别无效");
    var node=library.nodeInWellGroup(wellGroupId,nodeId,false);
    var result=new LinkedHashMap<String,Object>(library.scopedContents(wellGroupId,nodeId,keyword,role,trajectoryKind,pageNum,pageSize,sort,order));result.put("tree",library.tree(wellGroupId));return result;
  }
  @PostMapping("/nodes") @RequiresPermissions("drilling:well:add") @Transactional
  @ResponseStatus(HttpStatus.CREATED)
  public Map<String,Object> createNode(@PathVariable Long wellGroupId,@RequestBody Map<String,Object>b){if(!wellGroupId.equals(EngineeringLibraryService.id(b.get("wellGroupId"))))throw new IllegalArgumentException("wellGroupId与路径不一致");return library.createNode(b);}
  @PutMapping("/nodes/{nodeId}") @RequiresPermissions("drilling:well:edit") @Transactional
  public Map<String,Object> updateNode(@PathVariable Long wellGroupId,@PathVariable Long nodeId,@RequestBody Map<String,Object>b){var old=library.nodeInWellGroup(wellGroupId,nodeId,true);if(nodeId<0)throw new IllegalArgumentException("区块和井场请在当前目录中直接管理");return library.updateNode(nodeId,b);}
  @DeleteMapping("/nodes/{nodeId}") @RequiresPermissions("drilling:well:remove") @Transactional
  @ResponseStatus(HttpStatus.NO_CONTENT)
  public void archiveNode(@PathVariable Long wellGroupId,@PathVariable Long nodeId){library.nodeInWellGroup(wellGroupId,nodeId,true);library.archiveNode(nodeId);}
  @GetMapping("/nodes/{nodeId}/delete-impact") @RequiresPermissions("drilling:well:remove")
  public Map<String,Object> deleteImpact(@PathVariable Long wellGroupId,@PathVariable Long nodeId){return library.deletionImpact(wellGroupId,nodeId);}
  @GetMapping("/wellbores/{wellboreId}/targets") @RequiresPermissions("drilling:well:list")
  public List<Map<String,Object>> targets(@PathVariable Long wellGroupId,@PathVariable Long wellboreId){ return library.targets(wellGroupId,wellboreId); }
  @PostMapping("/wellbores/{wellboreId}/targets") @RequiresPermissions("drilling:well:edit") @Transactional
  @ResponseStatus(HttpStatus.CREATED)
  public Map<String,Object> createTarget(@PathVariable Long wellGroupId,@PathVariable Long wellboreId,@RequestBody Map<String,Object> body){ return library.createTarget(wellGroupId,wellboreId,body); }
  @PutMapping("/targets/{targetId}") @RequiresPermissions("drilling:well:edit") @Transactional
  public Map<String,Object> updateTarget(@PathVariable Long wellGroupId,@PathVariable Long targetId,@RequestBody Map<String,Object> body){ return library.updateTarget(wellGroupId,targetId,body); }
  @DeleteMapping("/targets/{targetId}") @RequiresPermissions("drilling:well:edit") @Transactional
  @ResponseStatus(HttpStatus.NO_CONTENT)
  public void archiveTarget(@PathVariable Long wellGroupId,@PathVariable Long targetId){ library.archiveTarget(wellGroupId,targetId); }
  @GetMapping("/wellbores/{wellboreId}/trajectory-target-points") @RequiresPermissions("drilling:well:list")
  public List<Map<String,Object>> trajectoryTargetPoints(@PathVariable Long wellGroupId,@PathVariable Long wellboreId,@RequestParam(required=false) Long versionId){ return library.trajectoryTargetPoints(wellGroupId,wellboreId,versionId); }
  @PostMapping("/wellbores/{wellboreId}/trajectory-target-points") @RequiresPermissions("drilling:well:edit")
  public Map<String,Object> createTrajectoryTargetPoint(@PathVariable Long wellGroupId,@PathVariable Long wellboreId,@RequestBody Map<String,Object> body){return library.createTrajectoryTargetPoint(wellGroupId,wellboreId,body);}
  @PutMapping("/wellbores/{wellboreId}/trajectory-target-points/{targetPointId}") @RequiresPermissions("drilling:well:edit") @Transactional
  public Map<String,Object> updateTrajectoryTargetPoint(@PathVariable Long wellGroupId,@PathVariable Long wellboreId,@PathVariable Long targetPointId,@RequestBody Map<String,Object> body){ return library.updateTrajectoryTargetPoint(wellGroupId,wellboreId,targetPointId,body); }
  @DeleteMapping("/wellbores/{wellboreId}/trajectory-target-points/{targetPointId}") @RequiresPermissions("drilling:well:edit") @Transactional
  @ResponseStatus(HttpStatus.NO_CONTENT)
  public void archiveTrajectoryTargetPoint(@PathVariable Long wellGroupId,@PathVariable Long wellboreId,@PathVariable Long targetPointId,@RequestParam(required=false) Long versionId){ library.archiveTrajectoryTargetPoint(wellGroupId,wellboreId,targetPointId,versionId); }
  @PostMapping("/nodes/{nodeId}/documents") @RequiresPermissions("drilling:file:add") @Transactional
  @ResponseStatus(HttpStatus.CREATED)
  public Map<String,Object> attachDocument(@PathVariable Long wellGroupId,@PathVariable Long nodeId,@RequestBody Map<String,Object>b){var n=library.fileTarget(wellGroupId,nodeId);return library.attachFile(EngineeringLibraryService.id(n.get("node_id")),EngineeringLibraryService.id(b.get("sourceId")),b);}
  @PostMapping("/nodes/{nodeId}/file-proposal") @RequiresPermissions("drilling:file:list")
  public Map<String,Object> fileProposal(@PathVariable Long wellGroupId,@PathVariable Long nodeId,@RequestBody Map<String,Object> body){return library.fileProposal(wellGroupId,nodeId,body);}
  @PostMapping("/nodes/{nodeId}/revisions") @RequiresPermissions("drilling:well:survey:import") @Transactional
  @ResponseStatus(HttpStatus.CREATED)
  public Map<String,Object> createRevision(@PathVariable Long wellGroupId,@PathVariable Long nodeId,@RequestBody Map<String,Object>b){var n=library.nodeInWellGroup(wellGroupId,nodeId,true);if(nodeId<0)throw new IllegalArgumentException("请先选择设计或实测成果节点");return library.createRevision(nodeId,b);}
  @PostMapping("/revisions/{revisionId}/data") @RequiresPermissions("drilling:well:survey:import") @Transactional
  public Map<String,Object> attachData(@PathVariable Long wellGroupId,@PathVariable Long revisionId,@RequestBody Map<String,Object>b){var r=library.revision(revisionId,true);var n=library.node(EngineeringLibraryService.id(r.get("node_id")),true);if(!wellGroupId.equals(EngineeringLibraryService.id(n.get("well_group_id"))))throw new IllegalArgumentException("成果不属于当前工程");library.attachData(revisionId,EngineeringLibraryService.id(b.get("surveyVersionId")),Objects.toString(b.get("label"),"轨迹数据"));return library.detail(revisionId);}
  @GetMapping("/revisions/{revisionId}") @RequiresPermissions("drilling:well:list")
  public Map<String,Object> revision(@PathVariable Long wellGroupId,@PathVariable Long revisionId){var r=library.revision(revisionId,false);var n=library.node(EngineeringLibraryService.id(r.get("node_id")),false);if(!wellGroupId.equals(EngineeringLibraryService.id(n.get("well_group_id"))))throw new IllegalArgumentException("成果不属于当前工程");return library.detail(revisionId);}
  @PutMapping("/revisions/{revisionId}/activate") @RequiresPermissions("drilling:well:survey:import") @Transactional
  public Map<String,Object> activate(@PathVariable Long wellGroupId,@PathVariable Long revisionId,@RequestBody Map<String,Object>b){var r=library.revision(revisionId,true);var n=library.node(EngineeringLibraryService.id(r.get("node_id")),true);if(!wellGroupId.equals(EngineeringLibraryService.id(n.get("well_group_id"))))throw new IllegalArgumentException("成果不属于当前工程");return library.activate(revisionId,b);}
  @GetMapping("/documents/{documentId}/history") @RequiresPermissions("drilling:file:list")
  public List<Map<String,Object>> documentHistory(@PathVariable Long wellGroupId,@PathVariable Long documentId){
    library.documentContext(wellGroupId,documentId,false);
    return library.documentHistory(documentId);
  }

  @PostMapping("/nodes/{nodeId}/files/export")
  @RequiresPermissions("drilling:file:list")
  public org.springframework.http.ResponseEntity<byte[]> exportFiles(@PathVariable Long wellGroupId,
      @PathVariable Long nodeId, @RequestBody Map<String,Object> body) throws IOException {
    // Resolve the selected directory once so the archive name always reflects
    // the level from which the user started the export.  The same endpoint is
    // used for synthetic block/field nodes and persisted well/wellbore nodes.
    var selectedNode = library.nodeInWellGroup(wellGroupId, nodeId, false);
    var available=library.sourceFilesForExport(wellGroupId,nodeId);
    var byId=new LinkedHashMap<Long,Map<String,Object>>();
    for(var row:available) byId.put(EngineeringLibraryService.id(row.get("source_id")),row);
    var requested=new ArrayList<Long>();
    Object ids=body==null?null:body.get("sourceIds");
    if(ids instanceof Collection<?> values) for(Object value:values){Long source=EngineeringLibraryService.id(value);if(source!=null&&!requested.contains(source))requested.add(source);}
    if(requested.size()<2) throw new IllegalArgumentException("批量导出至少选择两个文件");
    for(Long source:requested) if(!byId.containsKey(source)) throw new IllegalArgumentException("所选文件不属于当前工程层级");
    var bytes=new ByteArrayOutputStream();var used=new HashSet<String>();
    try(var zip=new ZipOutputStream(bytes)) {
      for(Long source:requested){var row=byId.get(source);String name=DrillingFileController.safeName(Objects.toString(row.get("original_name"),"工程资料"));String entry=name;int suffix=2;while(!used.add(entry))entry=name+" ("+(suffix++)+")";zip.putNextEntry(new ZipEntry(entry));zip.write(files.readBytes(EngineeringLibraryService.id(row.get("storage_well_group_id")),EngineeringLibraryService.id(row.get("file_id"))));zip.closeEntry();}
    }
    String nodeName = archiveNamePart(selectedNode.get("node_name"));
    String archiveName = nodeName + "_工程资料.zip";
    return org.springframework.http.ResponseEntity.ok().header(org.springframework.http.HttpHeaders.CONTENT_DISPOSITION,
        org.springframework.http.ContentDisposition.attachment().filename(archiveName,java.nio.charset.StandardCharsets.UTF_8).build().toString())
        .contentType(org.springframework.http.MediaType.parseMediaType("application/zip")).contentLength(bytes.size()).body(bytes.toByteArray());
  }

  /** Make a filesystem-safe archive name while retaining the complete level name. */
  private static String archiveNamePart(Object raw) {
    String value = Objects.toString(raw, "工程项目").trim();
    StringBuilder safe = new StringBuilder(value.length());
    for (int i = 0; i < value.length(); i++) {
      char c = value.charAt(i);
      safe.append("\\/:*?\"<>|".indexOf(c) >= 0 ? '_' : c);
    }
    String result = safe.toString().trim();
    if (result.isBlank()) result = "工程项目";
    return result.length() > 180 ? result.substring(0, 180).trim() : result;
  }
  @PutMapping("/documents/{documentId}/status") @RequiresPermissions("drilling:file:upload") @Transactional
  public void updateFileStatus(@PathVariable Long wellGroupId,@PathVariable Long documentId,@RequestBody Map<String,Object> body){
    library.updateFileStatus(wellGroupId,documentId,Objects.toString(body.get("usageState"),""),EngineeringLibraryService.id(body.get("documentFileId")));
  }

  @GetMapping("/documents/{documentId}/impact") @RequiresPermissions("drilling:file:list")
  public Map<String,Object> fileImpact(@PathVariable Long wellGroupId,@PathVariable Long documentId,@RequestParam(required=false) Long documentFileId){return library.fileImpact(wellGroupId,documentId,documentFileId);}
  @DeleteMapping("/documents/{documentId}") @RequiresPermissions("drilling:file:remove")
  public void deleteDocument(@PathVariable Long wellGroupId,@PathVariable Long documentId,@RequestParam(required=false) Long documentFileId){library.deleteDocument(wellGroupId,documentId,documentFileId);}


}
