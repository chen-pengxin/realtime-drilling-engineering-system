-- Durable connector quality/performance ledger.  The bootstrap resource also
-- carries this DDL for installations that initialize from ruoyi resources.
SET @connector_timing_ddl = IF((SELECT COUNT(*) FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='drilling_connector_run' AND column_name='timings_json')=0,
 'ALTER TABLE drilling_connector_run ADD COLUMN timings_json JSON NULL', 'SELECT 1');
PREPARE connector_timing_stmt FROM @connector_timing_ddl;
EXECUTE connector_timing_stmt;
DEALLOCATE PREPARE connector_timing_stmt;

SET @connector_quality_ddl = IF((SELECT COUNT(*) FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='drilling_connector_run' AND column_name='received_count')=0,
 'ALTER TABLE drilling_connector_run ADD COLUMN received_count INT NOT NULL DEFAULT 0, ADD COLUMN sent_count INT NOT NULL DEFAULT 0, ADD COLUMN acknowledged_count INT NOT NULL DEFAULT 0, ADD COLUMN parsed_count INT NOT NULL DEFAULT 0, ADD COLUMN invalid_count INT NOT NULL DEFAULT 0, ADD COLUMN duplicate_count INT NOT NULL DEFAULT 0, ADD COLUMN isolated_count INT NOT NULL DEFAULT 0, ADD COLUMN backfill_count INT NOT NULL DEFAULT 0, ADD COLUMN completeness_ratio DECIMAL(8,6) NULL DEFAULT NULL, ADD COLUMN parse_success_ratio DECIMAL(8,6) NULL DEFAULT NULL, ADD COLUMN latency_avg_ms DECIMAL(14,3) NULL, ADD COLUMN latency_p50_ms DECIMAL(14,3) NULL, ADD COLUMN latency_p95_ms DECIMAL(14,3) NULL, ADD COLUMN reconnect_count INT NOT NULL DEFAULT 0, ADD COLUMN source_time_skew_ms DECIMAL(14,3) NULL, ADD COLUMN memory_start_bytes BIGINT NULL, ADD COLUMN memory_end_bytes BIGINT NULL, ADD COLUMN memory_growth_ratio DECIMAL(12,8) NULL, ADD COLUMN retention_until DATETIME NULL', 'SELECT 1');
PREPARE connector_quality_stmt FROM @connector_quality_ddl;
EXECUTE connector_quality_stmt;
DEALLOCATE PREPARE connector_quality_stmt;

SET @connector_avg_latency_ddl = IF((SELECT COUNT(*) FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='drilling_connector_run' AND column_name='latency_avg_ms')=0,'ALTER TABLE drilling_connector_run ADD COLUMN latency_avg_ms DECIMAL(14,3) NULL','SELECT 1');
PREPARE connector_avg_latency_stmt FROM @connector_avg_latency_ddl;
EXECUTE connector_avg_latency_stmt;
DEALLOCATE PREPARE connector_avg_latency_stmt;
ALTER TABLE drilling_connector_run MODIFY COLUMN completeness_ratio DECIMAL(8,6) NULL DEFAULT NULL, MODIFY COLUMN parse_success_ratio DECIMAL(8,6) NULL DEFAULT NULL;
UPDATE drilling_connector_run SET completeness_ratio=NULL,parse_success_ratio=NULL WHERE received_count=0 AND sent_count=0 AND acknowledged_count=0 AND parsed_count=0;

INSERT INTO sys_config(config_name,config_key,config_value,config_type,create_by,create_time,remark)
SELECT '连接器运行日志保留天数','drilling.connector.logRetentionDays','90','Y','system',NOW(),'运行记录至少保留90天'
WHERE NOT EXISTS(SELECT 1 FROM sys_config WHERE config_key='drilling.connector.logRetentionDays');

INSERT IGNORE INTO drilling_schema_version(version_code,script_name,status,applied_by,notes)
VALUES('V70','V70__connector_quality_metrics.sql','APPLIED','application','连接器对账、解析率、时延、重连、内存和日志保留指标');
