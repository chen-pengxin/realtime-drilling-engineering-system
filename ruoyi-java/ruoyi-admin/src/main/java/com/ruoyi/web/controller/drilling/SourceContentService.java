package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** Expiring import and original-preview buffer; formal business rows are stored independently. */
@Service
public class SourceContentService {
  private final JdbcTemplate db;
  @org.springframework.beans.factory.annotation.Autowired @org.springframework.context.annotation.Lazy private NativeEngineSupport engine;
  @org.springframework.beans.factory.annotation.Autowired @org.springframework.context.annotation.Lazy private DrillingFileController files;
  @org.springframework.beans.factory.annotation.Autowired private org.springframework.transaction.PlatformTransactionManager transactions;
  private final Object[] locks=java.util.stream.IntStream.range(0,32).mapToObj(i->new Object()).toArray();

  public SourceContentService(SourceRegistrySupport schema) { this.db = schema.jdbc; }

  public boolean exists(Long sourceId){return db.queryForObject("SELECT COUNT(*) FROM "+FileSql.MANIFEST+" drilling_import_manifest WHERE source_id=? AND parse_status IN ('PARSED','PARTIAL')",Integer.class,sourceId)>0;}

  @SuppressWarnings("unchecked")
  private static Map<String,Object> object(Object value) {
    return value instanceof Map<?,?> ? new LinkedHashMap<>((Map<String,Object>)value)
        : JSON.parseObject(Objects.toString(value,"{}"),Map.class);
  }

  static String digest(String value) {
    try { return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8))); }
    catch (Exception error) { throw new IllegalStateException(error); }
  }

  @Transactional
  public Long save(Long sourceId, Long referenceId, Map<String,Object> inspected) {
    if(sourceId==null)throw new IllegalArgumentException("请选择文件");
    FileRecordStore.cache(db,sourceId);
    var trajectories = normalizeTrajectories(inspected.getOrDefault("trajectories",List.of()), object(inspected.get("metadata")));
    db.update("UPDATE drilling_file_parse_cache SET parse_result_json=JSON_SET(parse_result_json,'$.document',CAST(? AS JSON),'$.trajectories',CAST(? AS JSON)),expires_at=DATE_ADD(NOW(),INTERVAL ? MINUTE) WHERE file_id=?",JSON.toJSONString(inspected.getOrDefault("document",Map.of())),JSON.toJSONString(trajectories),RuntimeParameters.integer("parsing.cacheMinutes"),sourceId);
    return sourceId;
  }

  private static List<Map<String,Object>> normalizeTrajectories(Object raw, Map<String,Object> sourceMetadata) {
    var result = new ArrayList<Map<String,Object>>();
    if (raw instanceof List<?> values) for (Object value : values) {
      var payload = object(value);
      WellheadStation.normalizeReference(payload, sourceMetadata);
      result.add(payload);
    }
    return result;
  }


  public void ensureFile(Long fileId){if(fileId==null)return;var rows=db.queryForList("SELECT source_id FROM "+FileSql.SOURCES+" drilling_file_source WHERE file_id=? ORDER BY source_id DESC LIMIT 1",fileId);if(!rows.isEmpty())ensure(((Number)rows.get(0).get("source_id")).longValue());}
  public void ensure(Long sourceId){
    if(sourceId==null)return;
    synchronized(locks[Math.floorMod(sourceId.hashCode(),locks.length)]){
      var rows=db.queryForList("SELECT s.*,f.original_name,COALESCE(original.well_id,(SELECT well_id FROM drilling_wellbore WHERE wellbore_id=original.wellbore_id)) well_id FROM "+FileSql.SOURCES+" s JOIN "+FileSql.FILES+" f ON f.file_id=s.file_id JOIN data_file original ON original.file_id=f.file_id WHERE s.source_id=? AND f.status='ACTIVE'",sourceId);
      if(rows.isEmpty())throw new IllegalArgumentException("来源文件不存在");
      var file=rows.get(0);var confirmed=object(file.get("confirmed_json"));
      Object unitWell=file.get("well_id");
      if(unitWell==null){
        String wellName=Objects.toString(confirmed.get("well"),Objects.toString(object(object(file.get("metadata_json")).get("engineering")).get("well"),""));
        var matches=db.queryForList("SELECT well_id FROM drilling_well WHERE well_group_id=? AND (well_code=? OR well_name=?)",file.get("well_group_id"),wellName,wellName);
        if(matches.size()==1)unitWell=matches.get(0).get("well_id");
      }
      var evidence=SourceUnitEvidence.forWell(db,unitWell,sourceId);
      String evidenceDigest=digest(JSON.toJSONString(evidence));
      var existingMetadata=object(file.get("metadata_json"));
      if(exists(sourceId)&&SourceImportPolicy.currentParser(existingMetadata)&&evidenceDigest.equals(existingMetadata.get("unit_context_digest")))return;
      Long readGroup=((Number)file.get("well_group_id")).longValue();
      if(file.get("direct_block_id")!=null){
        var groups=db.queryForList("SELECT g.well_group_id FROM drilling_well_group g WHERE g.block_id=? AND ("+com.ruoyi.framework.security.DrillingDataScope.current().predicate("g.well_group_id")+") ORDER BY g.well_group_id LIMIT 1",Long.class,file.get("direct_block_id"));
        if(groups.isEmpty())throw new org.apache.shiro.authz.UnauthorizedException("文件超出数据权限范围");
        readGroup=groups.get(0);
      }
      try{
        var parsed=engine.inspect(Objects.toString(file.get("source_path"),Objects.toString(file.get("original_name"))),files.readBytes(readGroup,((Number)file.get("file_id")).longValue()),Objects.toString(confirmed.get("well"),""),Objects.toString(confirmed.get("wellbore"),""),evidence);
        var metadata=object(file.get("metadata_json"));metadata.putAll(object(parsed.get("metadata")));
        metadata.put("unit_context_digest",evidenceDigest);
        if(parsed.get("engineering")!=null)metadata.put("engineering",parsed.get("engineering"));
        FileRecordStore.parsed(db,sourceId,JSON.toJSONString(metadata),JSON.toJSONString(parsed.getOrDefault("diagnostics",List.of())),parsed.getOrDefault("status","PARSED"));
        save(sourceId,null,parsed);
        Object recipes=metadata.get("mapping_selections");
        if(!(recipes instanceof List<?>)){
          var selections=new ArrayList<Object>();
          for(var audit:db.queryForList("SELECT JSON_EXTRACT(detail_json,'$.mapping') mapping FROM drilling_operation_log WHERE action='MAP_SOURCE_FIELDS' AND JSON_UNQUOTE(JSON_EXTRACT(detail_json,'$.sourceId'))=? ORDER BY log_id",sourceId.toString())){
            var selection=SourceRegistryController.obj(audit.get("mapping"));if(!selection.isEmpty())selections.add(selection);
          }
          recipes=selections;
        }
        if(recipes instanceof List<?> selections)for(Object selection:selections){
          var request=new LinkedHashMap<String,Object>();
          request.put("original_base64",Base64.getEncoder().encodeToString(files.readBytes(readGroup,((Number)file.get("file_id")).longValue())));
          request.put("original_name",file.get("original_name"));request.put("selection",selection);
          var mapped=engine.json("/source/map",request);
          if(mapped.get("extraction") instanceof Map<?,?>)candidate(sourceId,object(mapped.get("extraction")));
        }
      }catch(java.io.IOException error){throw new IllegalArgumentException("无法读取文件原件",error);}
    }
  }
  public void rememberMapping(Long source,Map<String,Object> selection){
    var metadata=object(db.queryForObject("SELECT metadata_json FROM "+FileSql.SOURCES+" drilling_file_source WHERE source_id=? FOR UPDATE",String.class,source));
    var selections=new ArrayList<Object>();if(metadata.get("mapping_selections") instanceof List<?> list)selections.addAll(list);
    if(selections.stream().noneMatch(item->SurveyVersionMetadata.canonical(item).equals(SurveyVersionMetadata.canonical(selection))))selections.add(new LinkedHashMap<>(selection));
    metadata.put("mapping_selections",selections);FileRecordStore.metadata(db,source,metadata);
  }
  public void candidate(Long sourceId,Map<String,Object> table){
    var rows=db.queryForList("SELECT JSON_EXTRACT(parse_result_json,'$.trajectories') trajectories_json FROM drilling_file_parse_cache WHERE file_id=? FOR UPDATE",sourceId);
    if(rows.isEmpty())throw new IllegalArgumentException("解析结果已过期，请重新打开文件");
    var items=new ArrayList<Object>(JSON.parseArray(rows.get(0).get("trajectories_json").toString()));
    if(items.stream().map(SourceRegistryController::obj).anyMatch(x->Objects.equals(x.get("locator"),table.get("locator"))))return;
    if(items.size()>=99999)throw new IllegalArgumentException("文件数据表数量超出限制");
    items.add(table);db.update("UPDATE drilling_file_parse_cache SET parse_result_json=JSON_SET(parse_result_json,'$.trajectories',CAST(? AS JSON)) WHERE file_id=?",JSON.toJSONString(items),sourceId);
  }
  public void imported(Object extractionId,Object version){
    long value=Long.parseLong(extractionId.toString()),source=value/100000,index=value%100000-1;
    if(index<0)throw new IllegalArgumentException("数据表编号无效");
    String path="$.trajectories["+index+"]";
    db.update("UPDATE drilling_file_parse_cache SET parse_result_json=JSON_SET(parse_result_json,?, 'IMPORTED',?,CAST(? AS UNSIGNED)) WHERE file_id=?",path+"._import_status",path+"._survey_version_id",version,source);
  }
  public void discardAfterCommit(Long source){
    if(org.springframework.transaction.support.TransactionSynchronizationManager.isSynchronizationActive())
      org.springframework.transaction.support.TransactionSynchronizationManager.registerSynchronization(new org.springframework.transaction.support.TransactionSynchronization(){
        @Override public void afterCommit(){var tx=new org.springframework.transaction.support.TransactionTemplate(transactions);tx.setPropagationBehavior(org.springframework.transaction.TransactionDefinition.PROPAGATION_REQUIRES_NEW);tx.executeWithoutResult(status->discard(source));}
      });else discard(source);
  }
  public void discard(Long source){
    db.update("DELETE FROM drilling_file_parse_cache WHERE file_id=?",source);
  }
  @org.springframework.scheduling.annotation.Scheduled(fixedDelayString="#{@runtimeParameters.integer('parsing.cleanupMs')}")
  public void expire(){
    var rows=db.queryForList("SELECT file_id source_id FROM drilling_file_parse_cache WHERE expires_at<=NOW()");
    for(var row:rows)discard(((Number)row.get("source_id")).longValue());
  }

  private Map<String,Object> parse(Long sourceId,Long referenceId,Long parseId) {
    ensure(sourceId);
    String scope=sourceId!=null?"source_id":"reference_id";Long owner=sourceId!=null?sourceId:referenceId;
    var rows=parseId==null
        ?db.queryForList("SELECT * FROM "+FileSql.MANIFEST+" drilling_import_manifest WHERE parse_id=(SELECT MAX(parse_id) FROM "+FileSql.MANIFEST+" drilling_import_manifest WHERE "+scope+"=?)",owner)
        :db.queryForList("SELECT * FROM "+FileSql.MANIFEST+" drilling_import_manifest WHERE "+scope+"=? AND parse_id=?",owner,parseId);
    if(rows.isEmpty())throw new IllegalArgumentException("该文件尚未生成文档内容，请重新解析");
    return rows.get(0);
  }

  public Map<String,Object> manifest(Long sourceId,Long referenceId,Long parseId) {
    var parsed=parse(sourceId,referenceId,parseId);
    Long id=((Number)parsed.get("parse_id")).longValue();
    var result=object(parsed.get("manifest_json"));
    result.put("parse_id",id); result.put("parsed_at",Objects.toString(parsed.get("create_time"),""));
    result.put("sections",db.queryForList("SELECT section_id,locator,section_order,title,content_type,semantic_type,"
        +"JSON_EXTRACT(payload_json,'$.row_count') AS row_count,JSON_EXTRACT(payload_json,'$.column_count') AS column_count,"
        +"JSON_EXTRACT(payload_json,'$.page') AS page_number,JSON_UNQUOTE(JSON_EXTRACT(payload_json,'$.sheet')) AS sheet_name "
        +"FROM "+FileSql.SECTIONS+" drilling_import_section WHERE parse_id=? ORDER BY section_order",id));
    String scope=sourceId!=null?"source_id":"reference_id";Long owner=sourceId!=null?sourceId:referenceId;
    result.put("versions",db.queryForList("SELECT parse_id,parser_version,parse_status,create_time FROM "+FileSql.MANIFEST+" drilling_import_manifest WHERE "+scope+"=? ORDER BY parse_id DESC",owner));
    return result;
  }

  public Map<String,Object> section(Long sourceId,Long referenceId,Long parseId,Long sectionId,int page,int size,String keyword) {
    var parsed=parse(sourceId,referenceId,parseId);
    var rows=db.queryForList("SELECT payload_json FROM "+FileSql.SECTIONS+" drilling_import_section WHERE parse_id=? AND section_id=?",parsed.get("parse_id"),sectionId);
    if(rows.isEmpty())throw new IllegalArgumentException("该章节不属于所选文件及解析版次");
    var content=object(rows.get(0).get("payload_json"));
    page=Math.max(1,page);size=Math.max(1,Math.min(200,size));
    if(content.get("rows") instanceof List<?> cells){
      int header=Math.min(cells.size(),((Number)content.getOrDefault("header_rows",0)).intValue());
      if(content.get("merges") instanceof List<?> merges){
        List<Object> enriched=new ArrayList<>();
        for(Object value:merges){var merge=object(value);int r=((Number)merge.get("row")).intValue(),c=((Number)merge.get("column")).intValue();
          if(r>=0&&r<cells.size()&&cells.get(r) instanceof List<?> row&&c>=0&&c<row.size())merge.put("value",row.get(c));enriched.add(merge);}
        content.put("merges",enriched);
      }
      List<Object> selected=new ArrayList<>();List<Integer> indexes=new ArrayList<>();
      String term=Objects.toString(keyword,"").toLowerCase(Locale.ROOT);
      for(int i=header;i<cells.size();i++)if(term.isBlank()||JSON.toJSONString(cells.get(i)).toLowerCase(Locale.ROOT).contains(term))indexes.add(i);
      int from=(int)Math.min(indexes.size(),(long)(page-1)*size),to=Math.min(indexes.size(),from+size);
      var provenance=content.get("source_rows") instanceof List<?> list?list:List.of();
      for(int i=from;i<to;i++){
        int index=indexes.get(i);var row=new LinkedHashMap<String,Object>();row.put("index",index);row.put("cells",cells.get(index));
        if(index-header<provenance.size())row.put("source",provenance.get(index-header));
        selected.add(row);
      }
      content.put("headers",cells.subList(0,header));content.remove("rows");content.remove("records");content.remove("source_rows");
      content.put("data",selected);content.put("total",indexes.size());content.put("pageNum",page);content.put("pageSize",size);
    } else if(content.get("text") instanceof String text){
      int chunk=20000;int from=(int)Math.min(text.length(),(long)(page-1)*chunk);
      content.put("text",text.substring(from,Math.min(text.length(),from+chunk)));
      content.put("total",text.length());content.put("pageSize",chunk);content.put("pageNum",page);
      content.remove("paragraphs");
    }
    return content;
  }

  public Map<String,Object> asset(Long sourceId,Long referenceId,Long parseId,Long sectionId) {
    var parsed=parse(sourceId,referenceId,parseId);
    var rows=db.queryForList("SELECT payload_json FROM "+FileSql.SECTIONS+" drilling_import_section WHERE parse_id=? AND section_id=?",parsed.get("parse_id"),sectionId);
    if(rows.isEmpty())throw new IllegalArgumentException("插图不属于所选文件及解析版次");
    var asset=object(rows.get(0).get("payload_json")).get("asset");
    if(!(asset instanceof Map<?,?>))throw new IllegalArgumentException("所选章节没有原件图像");
    return object(asset);
  }
}
