package com.ruoyi.web.controller.drilling;

/** Read projections only: engineering paths come from the actual entities; no duplicate directory or file rows. */
public final class FileSql {
  private FileSql(){}
  public static String inGroup(String alias){
    if(!alias.matches("[a-zA-Z_]+"))throw new IllegalArgumentException("无效的查询别名");
    return "EXISTS(SELECT 1 FROM drilling_well_group permitted_group WHERE permitted_group.well_group_id=? AND (permitted_group.well_group_id="+alias+".well_group_id OR permitted_group.block_id="+alias+".direct_block_id))";
  }
  static String accessible(String alias){
    if(!alias.matches("[a-zA-Z_]+"))throw new IllegalArgumentException("无效的查询别名");
    return "EXISTS(SELECT 1 FROM drilling_well_group allowed_group WHERE (allowed_group.well_group_id="+alias+".well_group_id OR allowed_group.block_id="+alias+".direct_block_id) AND ("+com.ruoyi.framework.security.DrillingDataScope.current().predicate("allowed_group.well_group_id")+"))";
  }
  static Long readGroup(org.springframework.jdbc.core.JdbcTemplate db,java.util.Map<String,Object> file,Long preferred){
    if(file.get("direct_block_id")==null)return SourceRegistryController.id(file.get("well_group_id"));
    var groups=db.queryForList("SELECT g.well_group_id FROM drilling_well_group g WHERE g.block_id=? AND ("+com.ruoyi.framework.security.DrillingDataScope.current().predicate("g.well_group_id")+") ORDER BY (g.well_group_id=?) DESC,g.well_group_id LIMIT 1",Long.class,file.get("direct_block_id"),preferred);
    if(groups.isEmpty())throw new org.apache.shiro.authz.UnauthorizedException("文件超出数据权限范围");
    return groups.get(0);
  }
  public static final String DIRECTORIES="""
    (SELECT w.well_id*10+1 node_id,CONCAT('WELL:',w.well_id) node_key,w.well_group_id,
      NULL parent_id,'WELL' node_type,w.well_name node_name,w.well_code node_code,w.well_id,NULL wellbore_id,
      w.engineering_category entity_kind,JSON_OBJECT() properties_json,
      IF(w.status='ARCHIVED','ARCHIVED','ACTIVE') status,w.catalog_row_version row_version,w.create_by,w.create_time,w.update_time
     FROM drilling_well w
     UNION ALL
     SELECT b.wellbore_id*10+2,CONCAT('WELLBORE:',b.wellbore_id),x.well_group_id,b.well_id*10+1,
      'WELLBORE',b.wellbore_name,b.wellbore_code,b.well_id,b.wellbore_id,w.engineering_category,
      JSON_OBJECT('reference_only',x.well_group_id<>w.well_group_id,'source_well_group_id',w.well_group_id),
      IF(w.status='ARCHIVED','ARCHIVED',b.catalog_status),b.catalog_row_version,w.create_by,b.create_time,b.update_time
     FROM drilling_wellbore b JOIN drilling_well w ON w.well_id=b.well_id
     JOIN drilling_well_group_wellbore x ON x.wellbore_id=b.wellbore_id)
    """;
  public static final String FILES="""
    (SELECT f.file_id,f.owner_user_id,f.file_category,f.business_type,f.original_name,f.system_name,f.system_name display_name,
      f.object_key,f.content_type,f.file_size,f.sha256,f.edition_no,f.edition_no version_no,NULL parent_file_id,f.is_template,
      f.status,f.create_by,f.create_time,f.updated_at,f.file_status,f.file_format,f.revision_reason,f.parse_status,f.confirmed_at,f.confirmed_by,
      COALESCE(f.well_group_id,w.well_group_id,bw.well_group_id,first_group.well_group_id) well_group_id,
      COALESCE(f.block_id,g.block_id,wg.block_id,bg.block_id) block_id,
      COALESCE(f.well_id,b.well_id) well_id,f.wellbore_id,
      f.block_id direct_block_id,f.well_group_id direct_well_group_id,f.well_id direct_well_id,f.wellbore_id direct_wellbore_id,
      CASE WHEN f.block_id IS NOT NULL THEN -1000000000000-f.block_id WHEN f.well_group_id IS NOT NULL THEN -2000000000000-f.well_group_id WHEN f.well_id IS NOT NULL THEN f.well_id*10+1 ELSE f.wellbore_id*10+2 END node_id
     FROM data_file f LEFT JOIN drilling_well_group g ON g.well_group_id=f.well_group_id
      LEFT JOIN drilling_well w ON w.well_id=f.well_id LEFT JOIN drilling_well_group wg ON wg.well_group_id=w.well_group_id
      LEFT JOIN drilling_wellbore b ON b.wellbore_id=f.wellbore_id LEFT JOIN drilling_well bw ON bw.well_id=b.well_id LEFT JOIN drilling_well_group bg ON bg.well_group_id=bw.well_group_id
      LEFT JOIN (SELECT block_id,MIN(well_group_id) well_group_id FROM drilling_well_group GROUP BY block_id) first_group ON first_group.block_id=f.block_id)
    """;
  public static final String SOURCES="(SELECT f.file_id source_id,f.file_id,f.well_group_id,f.direct_block_id,f.original_name source_path,COALESCE(JSON_UNQUOTE(JSON_EXTRACT(c.parse_result_json,'$.source_key')),SHA2(CONCAT('FILE:',f.file_id),256)) source_key,f.file_format source_format,f.parse_status,COALESCE(JSON_EXTRACT(c.parse_result_json,'$.metadata'),JSON_OBJECT()) metadata_json,JSON_EXTRACT(c.parse_result_json,'$.diagnostics') diagnostics_json,IF(f.confirmed_at IS NULL,'PENDING','CONFIRMED') status,COALESCE(JSON_EXTRACT(c.parse_result_json,'$.confirmation'),JSON_OBJECT('resolved_well_group_id',f.well_group_id,'resolved_wellbore_id',f.wellbore_id,'resolved_node_id',f.node_id,'well',w.well_name,'wellbore',b.wellbore_name,'file_name',f.system_name,'file_edition_no',f.edition_no,'file_revision_reason',f.revision_reason,'file_usage_state',f.file_status,'document_roles',purposes.document_roles)) confirmed_json,f.confirmed_by reviewed_by,f.confirmed_at reviewed_at,f.revision_reason review_note,f.create_time FROM "+FILES+" f LEFT JOIN drilling_file_parse_cache c ON c.file_id=f.file_id AND c.expires_at>NOW() LEFT JOIN drilling_well w ON w.well_id=f.well_id LEFT JOIN drilling_wellbore b ON b.wellbore_id=f.wellbore_id LEFT JOIN (SELECT file_id,JSON_ARRAYAGG(purpose_code) document_roles FROM drilling_file_purpose GROUP BY file_id) purposes ON purposes.file_id=f.file_id)";
  public static final String DOCUMENTS="(SELECT f.file_id document_id,f.node_id,NULL revision_id,COALESCE((SELECT MIN(purpose_code) FROM drilling_file_purpose p WHERE p.file_id=f.file_id),'ENGINEERING_REPORT') document_role,f.system_name document_title,f.create_time FROM "+FILES+" f)";
  public static final String DOCUMENT_FILES="(SELECT f.file_id document_file_id,f.file_id document_id,f.file_id source_id,f.edition_no,f.file_format representation_format,f.system_name file_label,NULL source_date,f.file_status usage_state,JSON_OBJECT('display_name',f.system_name,'revision_reason',f.revision_reason,'document_roles',(SELECT JSON_ARRAYAGG(purpose_code) FROM drilling_file_purpose p WHERE p.file_id=f.file_id)) properties_json,f.create_time FROM "+FILES+" f)";
  public static final String FILE_CONSTRAINTS="(SELECT f.file_id document_file_id,f.node_id,COALESCE((SELECT MIN(purpose_code) FROM drilling_file_purpose p WHERE p.file_id=f.file_id),'ENGINEERING_REPORT') document_role,f.edition_no,f.system_name file_name,f.sha256 content_sha256 FROM "+FILES+" f)";
  public static final String CANDIDATES="(SELECT c.file_id*100000+j.number extraction_id,c.file_id source_id,j.locator,j.payload payload_json,COALESCE(j.import_status,'PENDING') import_status,j.survey_version_id FROM drilling_file_parse_cache c JOIN JSON_TABLE(c.parse_result_json,'$.trajectories[*]' COLUMNS(number FOR ORDINALITY,locator VARCHAR(255) PATH '$.locator',payload JSON PATH '$',import_status VARCHAR(32) PATH '$._import_status',survey_version_id BIGINT PATH '$._survey_version_id')) j WHERE c.expires_at>NOW())";
  public static final String MANIFEST="(SELECT file_id parse_id,file_id source_id,NULL reference_id,JSON_UNQUOTE(JSON_EXTRACT(parse_result_json,'$.document.parser_version')) parser_version,JSON_UNQUOTE(JSON_EXTRACT(parse_result_json,'$.document.status')) parse_status,JSON_REMOVE(JSON_EXTRACT(parse_result_json,'$.document'),'$.blocks') manifest_json,created_at create_time FROM drilling_file_parse_cache WHERE expires_at>NOW())";
  public static final String SECTIONS="(SELECT c.file_id parse_id,c.file_id*100000+j.number section_id,j.number-1 section_order,j.locator,j.title,j.content_type,COALESCE(j.semantic_type,'TEXT') semantic_type,j.payload payload_json FROM drilling_file_parse_cache c JOIN JSON_TABLE(c.parse_result_json,'$.document.blocks[*]' COLUMNS(number FOR ORDINALITY,locator VARCHAR(500) PATH '$.locator',title VARCHAR(1000) PATH '$.title',content_type VARCHAR(16) PATH '$.type',semantic_type VARCHAR(40) PATH '$.semantic_type',payload JSON PATH '$')) j WHERE c.expires_at>NOW())";
}
