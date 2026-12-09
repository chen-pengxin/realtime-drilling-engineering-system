-- One operation record per business change; no passwords or full trajectory copies.
CREATE TABLE IF NOT EXISTS drilling_operation_log (
 log_id BIGINT AUTO_INCREMENT PRIMARY KEY,
 source VARCHAR(16) NOT NULL DEFAULT 'BUSINESS',
 user_id BIGINT NULL,actor_name VARCHAR(64) NULL,target_id BIGINT NULL,
 action VARCHAR(255) NOT NULL,resource_type VARCHAR(64) NULL,resource_id VARCHAR(512) NULL,
 well_group_id BIGINT NULL,well_id BIGINT NULL,survey_version_id BIGINT NULL,task_id VARCHAR(128) NULL,
 request_id VARCHAR(64) NULL,client_ip VARCHAR(128) NULL,duration_ms BIGINT NOT NULL DEFAULT 0,
 outcome VARCHAR(16) NOT NULL DEFAULT 'SUCCESS',detail_json JSON NULL,
 create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 legacy_key VARCHAR(64) NULL,UNIQUE KEY uk_operation_legacy(legacy_key),
 KEY ix_operation_time(create_time,log_id),KEY ix_operation_field(well_group_id,create_time),
 KEY ix_operation_user(user_id,create_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='操作日志';
