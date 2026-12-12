-- Keep per-source inbox transitions from scanning other receivers' rows.
SET @realtime_source_index_sql = IF(
  (SELECT COUNT(*) FROM information_schema.STATISTICS
   WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='drilling_realtime_ingest_event'
     AND INDEX_NAME='ix_realtime_source_event')=0,
  'CREATE INDEX ix_realtime_source_event ON drilling_realtime_ingest_event(well_group_id,well_id,source_name,event_key)',
  'SELECT 1');
PREPARE realtime_source_index_stmt FROM @realtime_source_index_sql;
EXECUTE realtime_source_index_stmt;
DEALLOCATE PREPARE realtime_source_index_stmt;

INSERT IGNORE INTO drilling_schema_version(version_code,script_name,status,applied_by,notes)
VALUES('V81','V81__realtime_source_event_index.sql','APPLIED','migration','实时接入按来源及事件键定位，缩小并发更新锁范围');
