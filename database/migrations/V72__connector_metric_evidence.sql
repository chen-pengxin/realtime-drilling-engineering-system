-- Keep unobserved quality ratios unknown and persist average latency evidence.
SET @connector_avg_latency_ddl = IF(
 (SELECT COUNT(*) FROM information_schema.columns WHERE table_schema=DATABASE()
   AND table_name='drilling_connector_run' AND column_name='latency_avg_ms')=0,
 'ALTER TABLE drilling_connector_run ADD COLUMN latency_avg_ms DECIMAL(14,3) NULL',
 'SELECT 1');
PREPARE connector_avg_latency_stmt FROM @connector_avg_latency_ddl;
EXECUTE connector_avg_latency_stmt;
DEALLOCATE PREPARE connector_avg_latency_stmt;

ALTER TABLE drilling_connector_run
 MODIFY COLUMN completeness_ratio DECIMAL(8,6) NULL DEFAULT NULL,
 MODIFY COLUMN parse_success_ratio DECIMAL(8,6) NULL DEFAULT NULL;

UPDATE drilling_connector_run
 SET completeness_ratio=NULL, parse_success_ratio=NULL
 WHERE received_count=0 AND sent_count=0 AND acknowledged_count=0 AND parsed_count=0;

INSERT IGNORE INTO drilling_schema_version(version_code,script_name,status,applied_by,notes)
VALUES('V72','V72__connector_metric_evidence.sql','APPLIED','application','未采样质量比例保持未知，并保存连接器平均延迟');
