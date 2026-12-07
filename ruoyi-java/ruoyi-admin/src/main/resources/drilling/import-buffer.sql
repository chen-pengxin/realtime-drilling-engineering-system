-- Temporary work data only. Formal engineering records never read this cache.
CREATE TABLE IF NOT EXISTS drilling_import_buffer (
 source_id BIGINT PRIMARY KEY,document_json JSON NOT NULL,trajectories_json JSON NOT NULL,
 expires_at DATETIME NOT NULL,create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,KEY idx_import_buffer_expiry(expires_at),
 FOREIGN KEY(source_id) REFERENCES drilling_file_source(source_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='限时文件解析缓存，确认入库后删除';
CREATE OR REPLACE VIEW drilling_import_manifest AS
 SELECT source_id AS parse_id,source_id,NULL AS reference_id,
 JSON_UNQUOTE(JSON_EXTRACT(document_json,'$.parser_version')) parser_version,
 JSON_UNQUOTE(JSON_EXTRACT(document_json,'$.status')) parse_status,
 JSON_REMOVE(document_json,'$.blocks') manifest_json,create_time
 FROM drilling_import_buffer WHERE expires_at>NOW();
CREATE OR REPLACE VIEW drilling_import_section AS
 SELECT b.source_id AS parse_id,b.source_id*100000+j.number AS section_id,j.number-1 AS section_order,
 j.locator,j.title,j.content_type,COALESCE(j.semantic_type,'TEXT') AS semantic_type,j.payload AS payload_json
 FROM drilling_import_buffer b JOIN JSON_TABLE(b.document_json,'$.blocks[*]' COLUMNS(
 number FOR ORDINALITY,locator VARCHAR(500) PATH '$.locator',title VARCHAR(1000) PATH '$.title',
 content_type VARCHAR(16) PATH '$.type',semantic_type VARCHAR(40) PATH '$.semantic_type',payload JSON PATH '$')) j
 WHERE b.expires_at>NOW();
CREATE OR REPLACE VIEW drilling_import_candidate AS
 SELECT b.source_id*100000+j.number AS extraction_id,b.source_id,j.locator,j.payload AS payload_json,
 COALESCE(j.import_status,'PENDING') AS import_status,j.survey_version_id
 FROM drilling_import_buffer b JOIN JSON_TABLE(b.trajectories_json,'$[*]' COLUMNS(
 number FOR ORDINALITY,locator VARCHAR(255) PATH '$.locator',payload JSON PATH '$',
 import_status VARCHAR(32) PATH '$._import_status',survey_version_id BIGINT PATH '$._survey_version_id')) j
 WHERE b.expires_at>NOW();
