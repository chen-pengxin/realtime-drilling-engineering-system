-- First release schema. No engineering data, file originals, credentials or historical migrations.

SET NAMES utf8mb4;

SET FOREIGN_KEY_CHECKS=0;

CREATE TABLE `anti_collision_result` (
  `result_id` bigint NOT NULL AUTO_INCREMENT,
  `task_id` bigint NOT NULL,
  `neighbor_well_id` bigint NOT NULL,
  `min_distance` decimal(16,6) NOT NULL,
  `horizontal_distance` decimal(16,6) DEFAULT NULL,
  `normal_distance` decimal(16,6) DEFAULT NULL,
  `reference_md` decimal(16,6) DEFAULT NULL,
  `neighbor_md` decimal(16,6) DEFAULT NULL,
  `sf` decimal(16,6) DEFAULT NULL,
  `risk_level` varchar(16) NOT NULL,
  `result_json` json DEFAULT NULL,
  PRIMARY KEY (`result_id`),
  KEY `idx_collision_result_task` (`task_id`),
  CONSTRAINT `fk_collision_result_task` FOREIGN KEY (`task_id`) REFERENCES `anti_collision_task` (`task_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='防碰结果';

CREATE TABLE `anti_collision_task` (
  `task_id` bigint NOT NULL AUTO_INCREMENT,
  `reference_well_id` bigint NOT NULL,
  `reference_survey_version_id` bigint NOT NULL,
  `evaluation_mode` varchar(32) NOT NULL DEFAULT 'BOTH',
  `scan_step` decimal(10,3) NOT NULL DEFAULT '1.000',
  `sf_k` decimal(8,3) NOT NULL DEFAULT '1.000',
  `threshold_json` json NOT NULL,
  `error_model` varchar(32) NOT NULL DEFAULT 'ISCWSA',
  `status` varchar(16) NOT NULL DEFAULT 'QUEUED',
  `result_summary_json` json DEFAULT NULL,
  `create_by` varchar(64) DEFAULT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `finish_time` datetime DEFAULT NULL,
  `well_group_id` bigint DEFAULT NULL,
  `trajectory_scope` varchar(16) NOT NULL DEFAULT 'ACTUAL',
  PRIMARY KEY (`task_id`),
  KEY `fk_collision_ref_well` (`reference_well_id`),
  KEY `fk_collision_ref_survey` (`reference_survey_version_id`),
  KEY `idx_collision_field_status` (`well_group_id`,`status`),
  KEY `ix_collision_reference_scope` (`well_group_id`,`reference_survey_version_id`,`trajectory_scope`,`task_id`),
  CONSTRAINT `fk_collision_ref_survey` FOREIGN KEY (`reference_survey_version_id`) REFERENCES `drilling_trajectory_version` (`survey_version_id`),
  CONSTRAINT `fk_collision_ref_well` FOREIGN KEY (`reference_well_id`) REFERENCES `drilling_well` (`well_id`),
  CONSTRAINT `chk_collision_mode` CHECK ((`evaluation_mode` = _utf8mb4'BOTH'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='防碰扫描任务';

CREATE TABLE `anti_collision_task_well` (
  `task_id` bigint NOT NULL,
  `well_id` bigint NOT NULL,
  `survey_version_id` bigint NOT NULL,
  `role` varchar(16) NOT NULL DEFAULT 'NEIGHBOR',
  PRIMARY KEY (`task_id`,`well_id`,`survey_version_id`),
  KEY `fk_collision_well_well` (`well_id`),
  KEY `fk_collision_well_survey` (`survey_version_id`),
  CONSTRAINT `fk_collision_well_survey` FOREIGN KEY (`survey_version_id`) REFERENCES `drilling_trajectory_version` (`survey_version_id`),
  CONSTRAINT `fk_collision_well_task` FOREIGN KEY (`task_id`) REFERENCES `anti_collision_task` (`task_id`),
  CONSTRAINT `fk_collision_well_well` FOREIGN KEY (`well_id`) REFERENCES `drilling_well` (`well_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='防碰任务井集合';

CREATE TABLE `data_file` (
  `file_id` bigint NOT NULL AUTO_INCREMENT,
  `owner_user_id` bigint DEFAULT NULL,
  `file_category` varchar(32) NOT NULL,
  `business_type` varchar(64) DEFAULT NULL,
  `original_name` varchar(255) NOT NULL,
  `display_name` varchar(255) DEFAULT NULL,
  `object_key` varchar(512) NOT NULL,
  `content_type` varchar(128) DEFAULT NULL,
  `file_size` bigint NOT NULL,
  `sha256` char(64) NOT NULL,
  `version_no` int NOT NULL DEFAULT '1',
  `parent_file_id` bigint DEFAULT NULL,
  `is_template` char(1) NOT NULL DEFAULT '0',
  `status` varchar(16) NOT NULL DEFAULT 'ACTIVE',
  `create_by` varchar(64) DEFAULT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `well_group_id` bigint DEFAULT NULL,
  PRIMARY KEY (`file_id`),
  UNIQUE KEY `uk_file_object` (`object_key`),
  KEY `idx_file_parent` (`parent_file_id`),
  KEY `idx_file_field_category` (`well_group_id`,`file_category`),
  CONSTRAINT `fk_file_parent_file` FOREIGN KEY (`parent_file_id`) REFERENCES `data_file` (`file_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='文件及文件版本';

CREATE TABLE `drilling_account_identifier` (
  `identifier` varchar(30) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `user_id` bigint NOT NULL,
  PRIMARY KEY (`identifier`),
  KEY `idx_account_identifier_user` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `drilling_account_lock` (
  `user_id` bigint NOT NULL,
  `locked_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `locked_by` bigint NOT NULL,
  PRIMARY KEY (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `drilling_account_policy` (
  `user_id` bigint NOT NULL,
  `account_tier` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'ENGINEER',
  `must_change_password` tinyint(1) NOT NULL DEFAULT '0',
  `valid_from` datetime DEFAULT NULL,
  `valid_until` datetime DEFAULT NULL,
  `modules_json` json NOT NULL,
  `update_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `drilling_alarm` (
  `alarm_id` bigint NOT NULL AUTO_INCREMENT,
  `task_id` bigint DEFAULT NULL,
  `result_id` bigint DEFAULT NULL,
  `well_id` bigint DEFAULT NULL,
  `alarm_code` varchar(64) NOT NULL,
  `previous_level` varchar(16) DEFAULT NULL,
  `current_level` varchar(16) NOT NULL,
  `status` varchar(16) NOT NULL DEFAULT 'OPEN',
  `message` varchar(1000) NOT NULL,
  `acknowledged_by` varchar(64) DEFAULT NULL,
  `acknowledged_at` datetime DEFAULT NULL,
  `resolved_by` varchar(64) DEFAULT NULL,
  `resolved_at` datetime DEFAULT NULL,
  `rule_snapshot_json` json DEFAULT NULL,
  `create_by` varchar(64) DEFAULT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `well_group_id` bigint DEFAULT NULL,
  `reference_wellbore_id` bigint DEFAULT NULL,
  `neighbor_wellbore_id` bigint DEFAULT NULL,
  `neighbor_trajectory_kind` varchar(16) DEFAULT NULL,
  PRIMARY KEY (`alarm_id`),
  KEY `idx_alarm_task_result` (`task_id`,`result_id`),
  KEY `fk_alarm_result` (`result_id`),
  KEY `fk_alarm_well` (`well_id`),
  KEY `idx_alarm_field_status` (`well_group_id`,`status`,`create_time`),
  KEY `ix_alarm_bore_pair` (`well_group_id`,`reference_wellbore_id`,`neighbor_wellbore_id`,`neighbor_trajectory_kind`,`alarm_code`,`alarm_id`),
  CONSTRAINT `fk_alarm_result` FOREIGN KEY (`result_id`) REFERENCES `anti_collision_result` (`result_id`),
  CONSTRAINT `fk_alarm_task` FOREIGN KEY (`task_id`) REFERENCES `anti_collision_task` (`task_id`),
  CONSTRAINT `fk_alarm_well` FOREIGN KEY (`well_id`) REFERENCES `drilling_well` (`well_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='防碰风险报警';

CREATE TABLE `drilling_alarm_notification` (
  `notification_id` bigint NOT NULL AUTO_INCREMENT,
  `alarm_id` bigint NOT NULL,
  `well_group_id` bigint NOT NULL,
  `transition_type` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `eligible` tinyint(1) NOT NULL DEFAULT '1',
  `payload_json` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `created_at` timestamp(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`notification_id`),
  KEY `ix_alarm_notification_field` (`well_group_id`,`notification_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `drilling_alarm_notification_read` (
  `notification_id` bigint NOT NULL,
  `user_id` bigint NOT NULL,
  `read_at` timestamp(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`user_id`,`notification_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `drilling_alarm_reference_guard` (
  `well_group_id` bigint NOT NULL,
  `wellbore_id` bigint NOT NULL,
  PRIMARY KEY (`well_group_id`,`wellbore_id`),
  KEY `wellbore_id` (`wellbore_id`),
  CONSTRAINT `drilling_alarm_reference_guard_ibfk_1` FOREIGN KEY (`well_group_id`) REFERENCES `drilling_well_group` (`well_group_id`) ON DELETE CASCADE,
  CONSTRAINT `drilling_alarm_reference_guard_ibfk_2` FOREIGN KEY (`wellbore_id`) REFERENCES `drilling_wellbore` (`wellbore_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `drilling_automation_event` (
  `event_id` bigint NOT NULL AUTO_INCREMENT,
  `well_group_id` bigint NOT NULL,
  `wellbore_id` bigint NOT NULL,
  `survey_version_id` bigint NOT NULL,
  `trajectory_kind` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `event_key` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `dispatched` tinyint(1) NOT NULL DEFAULT '0',
  `created_at` timestamp(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `event_type` varchar(24) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'VERSION_CHANGED',
  `timing_json` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci,
  PRIMARY KEY (`event_id`),
  UNIQUE KEY `uq_automation_event` (`event_key`,`well_group_id`),
  KEY `ix_automation_event_field` (`well_group_id`,`event_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `drilling_automation_job` (
  `job_id` bigint NOT NULL AUTO_INCREMENT,
  `event_id` bigint NOT NULL,
  `well_group_id` bigint NOT NULL,
  `wellbore_id` bigint NOT NULL,
  `stage` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `status` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'QUEUED',
  `attempts` int NOT NULL DEFAULT '0',
  `owner` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `lease_until` timestamp(3) NULL DEFAULT NULL,
  `available_at` timestamp(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `input_json` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci,
  `result_json` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci,
  `error_message` varchar(2000) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `created_at` timestamp(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `started_at` timestamp(3) NULL DEFAULT NULL,
  `finished_at` timestamp(3) NULL DEFAULT NULL,
  PRIMARY KEY (`job_id`),
  UNIQUE KEY `uq_automation_job` (`event_id`,`wellbore_id`,`stage`),
  KEY `ix_automation_claim` (`status`,`available_at`,`job_id`),
  KEY `ix_automation_lease` (`status`,`lease_until`),
  KEY `ix_automation_bore_history` (`well_group_id`,`wellbore_id`,`job_id`),
  KEY `ix_automation_stage_event` (`well_group_id`,`wellbore_id`,`stage`,`event_id`,`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `drilling_automation_pending` (
  `well_group_id` bigint NOT NULL,
  `wellbore_id` bigint NOT NULL,
  `event_id` bigint NOT NULL,
  `event_type` varchar(24) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `first_seen_at` timestamp(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`well_group_id`,`wellbore_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `drilling_automation_scope` (
  `well_group_id` bigint NOT NULL,
  `scope_hash` char(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `updated_at` timestamp(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  `relations_hash` char(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT '',
  PRIMARY KEY (`well_group_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `drilling_automation_trigger_state` (
  `well_group_id` bigint NOT NULL,
  `wellbore_id` bigint NOT NULL,
  `stage` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `source_key` varchar(24) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT '',
  `survey_version_id` bigint DEFAULT NULL,
  `last_md` double DEFAULT NULL,
  `station_count` int NOT NULL DEFAULT '0',
  `last_fired_at` timestamp(3) NULL DEFAULT NULL,
  `high_count` int NOT NULL DEFAULT '0',
  `last_level` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `config_version` bigint DEFAULT NULL,
  `triggered` tinyint(1) NOT NULL DEFAULT '0',
  `scope_hash` char(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  PRIMARY KEY (`well_group_id`,`wellbore_id`,`stage`,`source_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `drilling_bha_run` (
  `record_id` bigint NOT NULL AUTO_INCREMENT,
  `wellbore_id` bigint NOT NULL,
  `row_order` int NOT NULL,
  `record_json` json NOT NULL,
  PRIMARY KEY (`record_id`),
  UNIQUE KEY `uk_business_order` (`wellbore_id`,`row_order`),
  CONSTRAINT `drilling_bha_run_ibfk_1` FOREIGN KEY (`wellbore_id`) REFERENCES `drilling_wellbore` (`wellbore_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_bit` (
  `record_id` bigint NOT NULL AUTO_INCREMENT,
  `wellbore_id` bigint NOT NULL,
  `row_order` int NOT NULL,
  `record_json` json NOT NULL,
  PRIMARY KEY (`record_id`),
  UNIQUE KEY `uk_business_order` (`wellbore_id`,`row_order`),
  CONSTRAINT `drilling_bit_ibfk_1` FOREIGN KEY (`wellbore_id`) REFERENCES `drilling_wellbore` (`wellbore_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_block` (
  `block_id` bigint NOT NULL AUTO_INCREMENT,
  `block_code` varchar(64) NOT NULL,
  `block_name` varchar(128) NOT NULL,
  `basin` varchar(128) DEFAULT NULL,
  `description` varchar(500) DEFAULT NULL,
  `status` char(1) NOT NULL DEFAULT '0',
  `create_by` varchar(64) DEFAULT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `update_by` varchar(64) DEFAULT NULL,
  `update_time` datetime DEFAULT NULL,
  `location` varchar(255) DEFAULT NULL,
  `operator_name` varchar(128) DEFAULT NULL,
  `structural_position` varchar(255) DEFAULT NULL,
  `province` varchar(64) DEFAULT NULL,
  `authorized_user` varchar(128) DEFAULT NULL,
  `coordinate_system` varchar(128) DEFAULT NULL,
  `magnetic_declination` decimal(10,6) DEFAULT NULL,
  `meridian_convergence` decimal(10,6) DEFAULT NULL,
  `construction_status` varchar(32) NOT NULL DEFAULT 'UNPLANNED',
  `enabled` char(1) NOT NULL DEFAULT '1',
  PRIMARY KEY (`block_id`),
  UNIQUE KEY `uk_block_code` (`block_code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='井区/区块';

CREATE TABLE `drilling_center_origin` (
  `origin_type` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `origin_key` varchar(190) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `resource_id` bigint NOT NULL,
  `well_group_id` bigint DEFAULT NULL,
  PRIMARY KEY (`origin_type`,`origin_key`),
  KEY `idx_center_origin_field` (`well_group_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `drilling_center_report` (
  `report_id` bigint NOT NULL AUTO_INCREMENT,
  `title` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `report_type` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `source_key` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `format` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `status` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'READY',
  `object_key` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `content_type` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `file_size` bigint NOT NULL,
  `sha256` char(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `snapshot_json` json NOT NULL,
  `create_by` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `archived_by` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `archived_at` datetime DEFAULT NULL,
  `well_group_id` bigint DEFAULT NULL,
  PRIMARY KEY (`report_id`),
  KEY `idx_center_report_field` (`well_group_id`,`status`,`create_time`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `drilling_collision_profile_block` (
  `block_key` char(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  `payload` longblob NOT NULL,
  `created_at` timestamp(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`block_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `drilling_connector_run` (
  `run_id` bigint NOT NULL AUTO_INCREMENT,
  `connector_id` bigint NOT NULL,
  `outcome` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `record_count` int NOT NULL DEFAULT '0',
  `survey_version_id` bigint DEFAULT NULL,
  `message` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `create_by` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `timings_json` json DEFAULT NULL,
  `well_group_id` bigint NOT NULL,
  `received_count` int NOT NULL DEFAULT '0',
  `sent_count` int NOT NULL DEFAULT '0',
  `acknowledged_count` int NOT NULL DEFAULT '0',
  `parsed_count` int NOT NULL DEFAULT '0',
  `invalid_count` int NOT NULL DEFAULT '0',
  `duplicate_count` int NOT NULL DEFAULT '0',
  `isolated_count` int NOT NULL DEFAULT '0',
  `backfill_count` int NOT NULL DEFAULT '0',
  `completeness_ratio` decimal(8,6) DEFAULT NULL,
  `parse_success_ratio` decimal(8,6) DEFAULT NULL,
  `latency_p50_ms` decimal(14,3) DEFAULT NULL,
  `latency_p95_ms` decimal(14,3) DEFAULT NULL,
  `reconnect_count` int NOT NULL DEFAULT '0',
  `source_time_skew_ms` decimal(14,3) DEFAULT NULL,
  `memory_start_bytes` bigint DEFAULT NULL,
  `memory_end_bytes` bigint DEFAULT NULL,
  `memory_growth_ratio` decimal(12,8) DEFAULT NULL,
  `retention_until` datetime DEFAULT NULL,
  `latency_avg_ms` decimal(14,3) DEFAULT NULL,
  PRIMARY KEY (`run_id`),
  KEY `idx_connector_run` (`connector_id`,`create_time`),
  CONSTRAINT `fk_connector_run` FOREIGN KEY (`connector_id`) REFERENCES `drilling_realtime_connector` (`connector_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `drilling_daily_log` (
  `record_id` bigint NOT NULL AUTO_INCREMENT,
  `wellbore_id` bigint NOT NULL,
  `row_order` int NOT NULL,
  `record_json` json NOT NULL,
  PRIMARY KEY (`record_id`),
  UNIQUE KEY `uk_business_order` (`wellbore_id`,`row_order`),
  CONSTRAINT `drilling_daily_log_ibfk_1` FOREIGN KEY (`wellbore_id`) REFERENCES `drilling_wellbore` (`wellbore_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_data_quality_issue` (
  `issue_id` bigint NOT NULL AUTO_INCREMENT,
  `well_id` bigint DEFAULT NULL,
  `survey_version_id` bigint DEFAULT NULL,
  `station_id` bigint DEFAULT NULL,
  `source_file_id` bigint DEFAULT NULL,
  `issue_type` varchar(64) NOT NULL,
  `severity` varchar(16) NOT NULL DEFAULT 'WARNING',
  `status` varchar(16) NOT NULL DEFAULT 'ISOLATED',
  `md` decimal(16,6) DEFAULT NULL,
  `raw_json` json DEFAULT NULL,
  `resolution_note` varchar(500) DEFAULT NULL,
  `resolved_by` varchar(64) DEFAULT NULL,
  `resolved_at` datetime DEFAULT NULL,
  `create_by` varchar(64) DEFAULT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `well_group_id` bigint DEFAULT NULL,
  PRIMARY KEY (`issue_id`),
  KEY `idx_quality_well_md` (`well_id`,`md`),
  KEY `fk_quality_survey` (`survey_version_id`),
  KEY `fk_quality_station` (`station_id`),
  KEY `fk_quality_file` (`source_file_id`),
  KEY `idx_quality_field_status` (`well_group_id`,`status`),
  CONSTRAINT `fk_quality_file` FOREIGN KEY (`source_file_id`) REFERENCES `data_file` (`file_id`),
  CONSTRAINT `fk_quality_station` FOREIGN KEY (`station_id`) REFERENCES `drilling_trajectory_station` (`station_id`),
  CONSTRAINT `fk_quality_survey` FOREIGN KEY (`survey_version_id`) REFERENCES `drilling_trajectory_version` (`survey_version_id`),
  CONSTRAINT `fk_quality_well` FOREIGN KEY (`well_id`) REFERENCES `drilling_well` (`well_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='测斜质量问题隔离区';

CREATE TABLE `drilling_design_node` (
  `node_id` bigint NOT NULL AUTO_INCREMENT,
  `survey_version_id` bigint NOT NULL,
  `node_order` int NOT NULL,
  `md` double NOT NULL,
  `record_json` json NOT NULL,
  PRIMARY KEY (`node_id`),
  UNIQUE KEY `uk_design_node` (`survey_version_id`,`node_order`),
  CONSTRAINT `drilling_design_node_ibfk_1` FOREIGN KEY (`survey_version_id`) REFERENCES `drilling_trajectory_version` (`survey_version_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_engineering_config` (
  `config_version` bigint NOT NULL AUTO_INCREMENT,
  `algorithm_defaults_json` json NOT NULL,
  `create_by` varchar(64) NOT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`config_version`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_engineering_document` (
  `document_id` bigint NOT NULL AUTO_INCREMENT,
  `document_key` char(64) NOT NULL,
  `node_id` bigint NOT NULL,
  `revision_id` bigint DEFAULT NULL,
  `document_role` varchar(32) NOT NULL,
  `document_title` varchar(255) NOT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`document_id`),
  UNIQUE KEY `document_key` (`document_key`),
  KEY `node_id` (`node_id`),
  KEY `revision_id` (`revision_id`),
  CONSTRAINT `drilling_engineering_document_ibfk_1` FOREIGN KEY (`node_id`) REFERENCES `drilling_engineering_node` (`node_id`),
  CONSTRAINT `drilling_engineering_document_ibfk_2` FOREIGN KEY (`revision_id`) REFERENCES `drilling_engineering_revision` (`revision_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_engineering_document_file` (
  `document_file_id` bigint NOT NULL AUTO_INCREMENT,
  `document_id` bigint NOT NULL,
  `source_id` bigint NOT NULL,
  `edition_no` int NOT NULL,
  `representation_format` varchar(32) NOT NULL,
  `file_label` varchar(255) NOT NULL,
  `source_date` date DEFAULT NULL,
  `usage_state` varchar(24) NOT NULL DEFAULT 'HISTORICAL',
  `properties_json` json DEFAULT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`document_file_id`),
  UNIQUE KEY `uk_eng_document_source` (`document_id`,`source_id`),
  KEY `source_id` (`source_id`),
  CONSTRAINT `drilling_engineering_document_file_ibfk_1` FOREIGN KEY (`document_id`) REFERENCES `drilling_engineering_document` (`document_id`),
  CONSTRAINT `drilling_engineering_document_file_ibfk_2` FOREIGN KEY (`source_id`) REFERENCES `drilling_file_source` (`source_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_engineering_file_identity` (
  `document_file_id` bigint NOT NULL,
  `node_id` bigint NOT NULL,
  `document_role` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `edition_no` int NOT NULL,
  `file_name` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `content_sha256` char(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  PRIMARY KEY (`document_file_id`),
  UNIQUE KEY `uk_file_level_name` (`node_id`,`file_name`),
  UNIQUE KEY `uk_file_level_edition` (`node_id`,`document_role`,`edition_no`),
  UNIQUE KEY `uk_file_level_content` (`node_id`,`document_role`,`content_sha256`),
  CONSTRAINT `drilling_engineering_file_identity_ibfk_1` FOREIGN KEY (`document_file_id`) REFERENCES `drilling_engineering_document_file` (`document_file_id`) ON DELETE CASCADE,
  CONSTRAINT `drilling_engineering_file_identity_ibfk_2` FOREIGN KEY (`node_id`) REFERENCES `drilling_engineering_node` (`node_id`),
  CONSTRAINT `drilling_engineering_file_identity_chk_1` CHECK ((`edition_no` > 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `drilling_engineering_head` (
  `node_id` bigint NOT NULL,
  `revision_id` bigint NOT NULL,
  `survey_version_id` bigint DEFAULT NULL,
  `activated_by` varchar(64) DEFAULT NULL,
  `activated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`node_id`),
  KEY `revision_id` (`revision_id`),
  KEY `survey_version_id` (`survey_version_id`),
  CONSTRAINT `drilling_engineering_head_ibfk_1` FOREIGN KEY (`node_id`) REFERENCES `drilling_engineering_node` (`node_id`),
  CONSTRAINT `drilling_engineering_head_ibfk_2` FOREIGN KEY (`revision_id`) REFERENCES `drilling_engineering_revision` (`revision_id`),
  CONSTRAINT `drilling_engineering_head_ibfk_3` FOREIGN KEY (`survey_version_id`) REFERENCES `drilling_trajectory_version` (`survey_version_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_engineering_node` (
  `node_id` bigint NOT NULL AUTO_INCREMENT,
  `node_key` char(64) NOT NULL,
  `parent_id` bigint DEFAULT NULL,
  `node_type` varchar(16) NOT NULL,
  `node_name` varchar(255) NOT NULL,
  `node_code` varchar(128) DEFAULT NULL,
  `well_id` bigint DEFAULT NULL,
  `wellbore_id` bigint DEFAULT NULL,
  `entity_kind` varchar(24) NOT NULL DEFAULT 'UNKNOWN',
  `properties_json` json DEFAULT NULL,
  `status` varchar(16) NOT NULL DEFAULT 'ACTIVE',
  `row_version` int NOT NULL DEFAULT '1',
  `create_by` varchar(64) DEFAULT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `update_time` datetime DEFAULT NULL,
  `well_group_id` bigint DEFAULT NULL,
  PRIMARY KEY (`node_id`),
  UNIQUE KEY `node_key` (`node_key`),
  KEY `well_id` (`well_id`),
  KEY `wellbore_id` (`wellbore_id`),
  KEY `idx_eng_parent` (`parent_id`),
  KEY `idx_engineering_node_field_type` (`well_group_id`,`node_type`,`status`),
  CONSTRAINT `drilling_engineering_node_ibfk_2` FOREIGN KEY (`parent_id`) REFERENCES `drilling_engineering_node` (`node_id`),
  CONSTRAINT `drilling_engineering_node_ibfk_3` FOREIGN KEY (`well_id`) REFERENCES `drilling_well` (`well_id`),
  CONSTRAINT `drilling_engineering_node_ibfk_4` FOREIGN KEY (`wellbore_id`) REFERENCES `drilling_wellbore` (`wellbore_id`),
  CONSTRAINT `chk_engineering_node_type` CHECK ((`node_type` in (_utf8mb4'BLOCK',_utf8mb4'FIELD',_utf8mb4'WELL',_utf8mb4'WELLBORE',_utf8mb4'PLAN',_utf8mb4'SURVEY',_utf8mb4'INBOX'))),
  CONSTRAINT `drilling_engineering_node_chk_2` CHECK ((`entity_kind` in (_utf8mb4'WELL',_utf8mb4'PLANNED_RELIEF',_utf8mb4'UNKNOWN'))),
  CONSTRAINT `drilling_engineering_node_chk_3` CHECK ((`status` in (_utf8mb4'ACTIVE',_utf8mb4'ARCHIVED')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_engineering_revision` (
  `revision_id` bigint NOT NULL AUTO_INCREMENT,
  `node_id` bigint NOT NULL,
  `revision_key` char(64) NOT NULL,
  `business_revision` varchar(128) NOT NULL,
  `outcome_name` varchar(255) NOT NULL,
  `phase` varchar(24) NOT NULL,
  `usage_state` varchar(24) NOT NULL DEFAULT 'HISTORICAL',
  `parent_revision_id` bigint DEFAULT NULL,
  `revision_note` varchar(1000) DEFAULT NULL,
  `source_date` date DEFAULT NULL,
  `properties_json` json DEFAULT NULL,
  `row_version` int NOT NULL DEFAULT '1',
  `create_by` varchar(64) DEFAULT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `update_time` datetime DEFAULT NULL,
  PRIMARY KEY (`revision_id`),
  UNIQUE KEY `uk_eng_revision` (`node_id`,`revision_key`),
  KEY `parent_revision_id` (`parent_revision_id`),
  CONSTRAINT `drilling_engineering_revision_ibfk_1` FOREIGN KEY (`node_id`) REFERENCES `drilling_engineering_node` (`node_id`),
  CONSTRAINT `drilling_engineering_revision_ibfk_2` FOREIGN KEY (`parent_revision_id`) REFERENCES `drilling_engineering_revision` (`revision_id`),
  CONSTRAINT `drilling_engineering_revision_chk_1` CHECK ((`usage_state` in (_utf8mb4'DRAFT',_utf8mb4'HISTORICAL',_utf8mb4'ACTIVE',_utf8mb4'WITHDRAWN',_utf8mb4'FORBIDDEN',_utf8mb4'UNASSIGNED')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_engineering_revision_data` (
  `revision_id` bigint NOT NULL,
  `survey_version_id` bigint NOT NULL,
  `data_label` varchar(255) NOT NULL,
  PRIMARY KEY (`revision_id`,`survey_version_id`),
  KEY `survey_version_id` (`survey_version_id`),
  CONSTRAINT `drilling_engineering_revision_data_ibfk_1` FOREIGN KEY (`revision_id`) REFERENCES `drilling_engineering_revision` (`revision_id`),
  CONSTRAINT `drilling_engineering_revision_data_ibfk_2` FOREIGN KEY (`survey_version_id`) REFERENCES `drilling_trajectory_version` (`survey_version_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_file_source` (
  `source_id` bigint NOT NULL AUTO_INCREMENT,
  `file_id` bigint NOT NULL,
  `source_path` varchar(1024) NOT NULL,
  `source_key` char(64) NOT NULL,
  `source_format` varchar(32) NOT NULL,
  `parse_status` varchar(32) NOT NULL,
  `metadata_json` json DEFAULT NULL,
  `diagnostics_json` json DEFAULT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `well_group_id` bigint DEFAULT NULL,
  `status` varchar(24) NOT NULL DEFAULT 'PENDING',
  `confirmed_json` json DEFAULT NULL,
  `reviewed_by` varchar(64) DEFAULT NULL,
  `reviewed_at` datetime DEFAULT NULL,
  `review_note` varchar(500) DEFAULT NULL,
  PRIMARY KEY (`source_id`),
  UNIQUE KEY `uk_source_field` (`well_group_id`,`source_key`),
  KEY `file_id` (`file_id`),
  CONSTRAINT `drilling_file_source_ibfk_1` FOREIGN KEY (`file_id`) REFERENCES `data_file` (`file_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_formation` (
  `record_id` bigint NOT NULL AUTO_INCREMENT,
  `wellbore_id` bigint NOT NULL,
  `row_order` int NOT NULL,
  `record_json` json NOT NULL,
  PRIMARY KEY (`record_id`),
  UNIQUE KEY `uk_business_order` (`wellbore_id`,`row_order`),
  CONSTRAINT `drilling_formation_ibfk_1` FOREIGN KEY (`wellbore_id`) REFERENCES `drilling_wellbore` (`wellbore_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_import_buffer` (
  `source_id` bigint NOT NULL,
  `document_json` json NOT NULL,
  `trajectories_json` json NOT NULL,
  `expires_at` datetime NOT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`source_id`),
  KEY `idx_import_buffer_expiry` (`expires_at`),
  CONSTRAINT `drilling_import_buffer_ibfk_1` FOREIGN KEY (`source_id`) REFERENCES `drilling_file_source` (`source_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='限时文件解析缓存，确认入库后删除';

CREATE TABLE `drilling_incremental_learning` (
  `policy_json` json NOT NULL,
  `state_json` json NOT NULL,
  `update_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `well_group_id` bigint NOT NULL,
  PRIMARY KEY (`well_group_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='预测模型自动增量更新策略与进度';

CREATE TABLE `drilling_maintenance_result` (
  `result_id` bigint NOT NULL AUTO_INCREMENT,
  `task_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `outcome` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `summary_json` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`result_id`),
  KEY `idx_maintenance_task` (`task_code`,`create_time`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `drilling_menu_setting` (
  `menu_id` bigint NOT NULL,
  `route_path` varchar(160) DEFAULT NULL,
  `module_key` varchar(32) DEFAULT '',
  `status` char(1) NOT NULL DEFAULT '0',
  `builtin` tinyint(1) NOT NULL DEFAULT '0',
  PRIMARY KEY (`menu_id`),
  UNIQUE KEY `route_path` (`route_path`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_motor` (
  `record_id` bigint NOT NULL AUTO_INCREMENT,
  `wellbore_id` bigint NOT NULL,
  `row_order` int NOT NULL,
  `record_json` json NOT NULL,
  PRIMARY KEY (`record_id`),
  UNIQUE KEY `uk_business_order` (`wellbore_id`,`row_order`),
  CONSTRAINT `drilling_motor_ibfk_1` FOREIGN KEY (`wellbore_id`) REFERENCES `drilling_wellbore` (`wellbore_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_mud_property` (
  `record_id` bigint NOT NULL AUTO_INCREMENT,
  `wellbore_id` bigint NOT NULL,
  `row_order` int NOT NULL,
  `record_json` json NOT NULL,
  PRIMARY KEY (`record_id`),
  UNIQUE KEY `uk_business_order` (`wellbore_id`,`row_order`),
  CONSTRAINT `drilling_mud_property_ibfk_1` FOREIGN KEY (`wellbore_id`) REFERENCES `drilling_wellbore` (`wellbore_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_mwd_measurement` (
  `measurement_id` bigint NOT NULL AUTO_INCREMENT,
  `source_id` bigint DEFAULT NULL,
  `well_group_id` bigint NOT NULL,
  `wellbore_id` bigint NOT NULL,
  `survey_version_id` bigint DEFAULT NULL,
  `locator` varchar(255) NOT NULL,
  `source_row` int NOT NULL,
  `record_sha256` char(64) NOT NULL,
  `md` double DEFAULT NULL,
  `observed_at` varchar(64) DEFAULT NULL,
  `values_json` json NOT NULL,
  `units_json` json NOT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `source_name` varchar(255) DEFAULT NULL,
  PRIMARY KEY (`measurement_id`),
  UNIQUE KEY `uk_source_measurement` (`source_id`,`wellbore_id`,`record_sha256`),
  UNIQUE KEY `uk_stream_measurement` (`wellbore_id`,`source_name`,`record_sha256`),
  KEY `idx_measurement_bore` (`wellbore_id`,`md`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_neighbor_selection` (
  `reference_wellbore_id` bigint NOT NULL,
  `neighbor_wellbore_id` bigint NOT NULL,
  `included` tinyint(1) NOT NULL DEFAULT '1',
  `version_policy` varchar(16) NOT NULL DEFAULT 'CURRENT_ACTUAL',
  `pinned_version_id` bigint DEFAULT NULL,
  `well_group_id` bigint NOT NULL,
  PRIMARY KEY (`well_group_id`,`reference_wellbore_id`,`neighbor_wellbore_id`),
  KEY `reference_wellbore_id` (`reference_wellbore_id`),
  KEY `neighbor_wellbore_id` (`neighbor_wellbore_id`),
  KEY `pinned_version_id` (`pinned_version_id`),
  CONSTRAINT `drilling_neighbor_selection_ibfk_2` FOREIGN KEY (`reference_wellbore_id`) REFERENCES `drilling_wellbore` (`wellbore_id`),
  CONSTRAINT `drilling_neighbor_selection_ibfk_3` FOREIGN KEY (`neighbor_wellbore_id`) REFERENCES `drilling_wellbore` (`wellbore_id`),
  CONSTRAINT `drilling_neighbor_selection_ibfk_4` FOREIGN KEY (`pinned_version_id`) REFERENCES `drilling_trajectory_version` (`survey_version_id`),
  CONSTRAINT `drilling_neighbor_selection_chk_1` CHECK ((`reference_wellbore_id` <> `neighbor_wellbore_id`)),
  CONSTRAINT `drilling_neighbor_selection_chk_2` CHECK ((`version_policy` in (_utf8mb4'CURRENT_ACTUAL',_utf8mb4'CURRENT_DESIGN',_utf8mb4'PINNED')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_operation_log` (
  `log_id` bigint NOT NULL AUTO_INCREMENT,
  `source` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'BUSINESS',
  `user_id` bigint DEFAULT NULL,
  `actor_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `target_id` bigint DEFAULT NULL,
  `action` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `resource_type` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `resource_id` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `well_group_id` bigint DEFAULT NULL,
  `well_id` bigint DEFAULT NULL,
  `survey_version_id` bigint DEFAULT NULL,
  `task_id` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `request_id` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `client_ip` varchar(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `duration_ms` bigint NOT NULL DEFAULT '0',
  `outcome` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'SUCCESS',
  `detail_json` json DEFAULT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `legacy_key` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  PRIMARY KEY (`log_id`),
  UNIQUE KEY `uk_operation_legacy` (`legacy_key`),
  KEY `ix_operation_time` (`create_time`,`log_id`),
  KEY `ix_operation_field` (`well_group_id`,`create_time`),
  KEY `ix_operation_user` (`user_id`,`create_time`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='操作日志';

CREATE TABLE `drilling_realtime_connector` (
  `connector_id` bigint NOT NULL AUTO_INCREMENT,
  `well_id` bigint DEFAULT NULL,
  `connector_name` varchar(128) NOT NULL,
  `connector_type` varchar(32) NOT NULL,
  `endpoint_uri` varchar(512) DEFAULT NULL,
  `credential_ref` varchar(4096) DEFAULT NULL,
  `config_json` json DEFAULT NULL,
  `cursor_json` json DEFAULT NULL,
  `status` varchar(16) NOT NULL DEFAULT 'DISABLED',
  `last_heartbeat` datetime DEFAULT NULL,
  `last_error` varchar(1000) DEFAULT NULL,
  `create_by` varchar(64) DEFAULT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `update_by` varchar(64) DEFAULT NULL,
  `update_time` datetime DEFAULT NULL,
  `well_group_id` bigint DEFAULT NULL,
  `run_owner` varchar(64) DEFAULT NULL,
  `run_lease_until` timestamp(3) NULL DEFAULT NULL,
  PRIMARY KEY (`connector_id`),
  KEY `fk_connector_well` (`well_id`),
  KEY `idx_connector_field_status` (`well_group_id`,`status`),
  CONSTRAINT `fk_connector_well` FOREIGN KEY (`well_id`) REFERENCES `drilling_well` (`well_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='WITS/WITSML/数据库实时连接器';

CREATE TABLE `drilling_realtime_event_identity` (
  `well_group_id` bigint NOT NULL,
  `well_id` bigint NOT NULL,
  `source_name` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `event_key` char(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  PRIMARY KEY (`well_group_id`,`well_id`,`source_name`,`event_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `drilling_realtime_ingest_event` (
  `event_id` bigint NOT NULL AUTO_INCREMENT,
  `well_id` bigint NOT NULL,
  `source_name` varchar(255) NOT NULL,
  `event_key` char(64) NOT NULL,
  `raw_event_json` json NOT NULL,
  `status` varchar(16) NOT NULL DEFAULT 'PENDING',
  `status_message` varchar(512) DEFAULT NULL,
  `survey_version_id` bigint DEFAULT NULL,
  `received_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `resolved_time` datetime DEFAULT NULL,
  `well_group_id` bigint DEFAULT NULL,
  PRIMARY KEY (`event_id`),
  KEY `fk_realtime_well` (`well_id`),
  KEY `fk_realtime_survey` (`survey_version_id`),
  KEY `idx_realtime_field_status` (`well_group_id`,`well_id`,`status`,`event_id`),
  CONSTRAINT `fk_realtime_survey` FOREIGN KEY (`survey_version_id`) REFERENCES `drilling_trajectory_version` (`survey_version_id`),
  CONSTRAINT `fk_realtime_well` FOREIGN KEY (`well_id`) REFERENCES `drilling_well` (`well_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='实时测斜事件幂等接入与恢复记录';

CREATE TABLE `drilling_revoked_session` (
  `session_key` char(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `revoked_by` bigint NOT NULL,
  `revoked_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `expires_at` datetime NOT NULL,
  PRIMARY KEY (`session_key`),
  KEY `idx_revoked_expiry` (`expires_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `drilling_role_module` (
  `role_id` bigint NOT NULL,
  `account_tier` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `modules_json` json NOT NULL,
  `update_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`role_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `drilling_role_node` (
  `role_id` bigint NOT NULL,
  `node_type` varchar(12) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `node_id` bigint NOT NULL,
  PRIMARY KEY (`role_id`,`node_type`,`node_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `drilling_role_policy` (
  `account_tier` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `modules_json` json NOT NULL,
  `update_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`account_tier`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `drilling_schema_version` (
  `version_code` varchar(32) NOT NULL,
  `script_name` varchar(255) NOT NULL,
  `script_sha256` char(64) DEFAULT NULL,
  `status` varchar(16) NOT NULL DEFAULT 'APPLIED',
  `applied_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `applied_by` varchar(64) DEFAULT NULL,
  `notes` varchar(500) DEFAULT NULL,
  PRIMARY KEY (`version_code`),
  KEY `idx_schema_version_time` (`applied_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='钻井领域迁移执行记录';

CREATE TABLE `drilling_stabilizer` (
  `record_id` bigint NOT NULL AUTO_INCREMENT,
  `wellbore_id` bigint NOT NULL,
  `row_order` int NOT NULL,
  `record_json` json NOT NULL,
  PRIMARY KEY (`record_id`),
  UNIQUE KEY `uk_business_order` (`wellbore_id`,`row_order`),
  CONSTRAINT `drilling_stabilizer_ibfk_1` FOREIGN KEY (`wellbore_id`) REFERENCES `drilling_wellbore` (`wellbore_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_target` (
  `target_id` bigint NOT NULL AUTO_INCREMENT,
  `target_name` varchar(128) NOT NULL,
  `target_type` varchar(16) NOT NULL,
  `geometry_json` json NOT NULL,
  `tolerance_json` json DEFAULT NULL,
  `create_by` varchar(64) DEFAULT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `update_time` datetime DEFAULT NULL,
  `well_group_id` bigint DEFAULT NULL,
  `well_id` bigint DEFAULT NULL,
  `status` varchar(16) NOT NULL DEFAULT 'ACTIVE',
  PRIMARY KEY (`target_id`),
  KEY `idx_target_field` (`well_group_id`),
  KEY `idx_target_field_well` (`well_group_id`,`well_id`,`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='点靶或靶盒';

CREATE TABLE `drilling_task_event` (
  `event_id` bigint NOT NULL AUTO_INCREMENT,
  `task_type` varchar(32) NOT NULL,
  `task_id` varchar(128) NOT NULL,
  `event_type` varchar(32) NOT NULL,
  `event_json` json NOT NULL,
  `idempotency_key` varchar(255) NOT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `well_group_id` bigint DEFAULT NULL,
  PRIMARY KEY (`event_id`),
  UNIQUE KEY `uk_task_event_idempotency` (`idempotency_key`),
  KEY `idx_task_event_task` (`task_type`,`task_id`,`create_time`),
  KEY `idx_task_event_idempotency_time` (`idempotency_key`,`create_time`),
  KEY `idx_task_event_field_time` (`well_group_id`,`create_time`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='算法/训练任务幂等事件';

CREATE TABLE `drilling_task_run` (
  `execution_id` bigint NOT NULL AUTO_INCREMENT,
  `well_id` bigint DEFAULT NULL,
  `task_type` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `source_id` bigint DEFAULT NULL,
  `status` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'RUNNING',
  `input_json` json NOT NULL,
  `config_json` json DEFAULT NULL,
  `result_json` json DEFAULT NULL,
  `error_message` varchar(1000) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci DEFAULT NULL,
  `create_by` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `create_time` datetime(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `finish_time` datetime(3) DEFAULT NULL,
  `well_group_id` bigint DEFAULT NULL,
  PRIMARY KEY (`execution_id`),
  UNIQUE KEY `uk_task_run_source` (`task_type`,`source_id`),
  KEY `idx_center_execution_field` (`well_group_id`,`source_id`,`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `drilling_time` (
  `record_id` bigint NOT NULL AUTO_INCREMENT,
  `wellbore_id` bigint NOT NULL,
  `row_order` int NOT NULL,
  `record_json` json NOT NULL,
  PRIMARY KEY (`record_id`),
  UNIQUE KEY `uk_business_order` (`wellbore_id`,`row_order`),
  CONSTRAINT `drilling_time_ibfk_1` FOREIGN KEY (`wellbore_id`) REFERENCES `drilling_wellbore` (`wellbore_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_training_generation` (
  `generation_id` bigint NOT NULL AUTO_INCREMENT,
  `wellbore_id` bigint NOT NULL,
  `survey_version_id` bigint NOT NULL,
  `content_sha256` char(64) NOT NULL,
  `row_count` int NOT NULL,
  `valid_count` int NOT NULL,
  `data_json` json NOT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`generation_id`),
  UNIQUE KEY `uk_training_generation` (`survey_version_id`,`content_sha256`),
  KEY `wellbore_id` (`wellbore_id`),
  CONSTRAINT `drilling_training_generation_ibfk_1` FOREIGN KEY (`wellbore_id`) REFERENCES `drilling_wellbore` (`wellbore_id`) ON DELETE CASCADE,
  CONSTRAINT `drilling_training_generation_ibfk_2` FOREIGN KEY (`survey_version_id`) REFERENCES `drilling_trajectory_version` (`survey_version_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_trajectory_head` (
  `wellbore_id` bigint NOT NULL,
  `trajectory_kind` varchar(16) NOT NULL,
  `survey_version_id` bigint NOT NULL,
  PRIMARY KEY (`wellbore_id`,`trajectory_kind`),
  KEY `survey_version_id` (`survey_version_id`),
  CONSTRAINT `drilling_trajectory_head_ibfk_1` FOREIGN KEY (`wellbore_id`) REFERENCES `drilling_wellbore` (`wellbore_id`),
  CONSTRAINT `drilling_trajectory_head_ibfk_2` FOREIGN KEY (`survey_version_id`) REFERENCES `drilling_trajectory_version` (`survey_version_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_trajectory_provenance` (
  `survey_version_id` bigint NOT NULL,
  `parent_version_id` bigint NOT NULL,
  `root_version_id` bigint NOT NULL,
  `provenance_kind` varchar(24) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `source_key` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `accepted_events` int NOT NULL DEFAULT '0',
  `confirmed_by` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL,
  `confirmed_at` timestamp(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (`survey_version_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `drilling_trajectory_revision` (
  `survey_version_id` bigint NOT NULL,
  `revision_type` varchar(16) NOT NULL,
  `parent_version_id` bigint DEFAULT NULL,
  `changed_from_md` decimal(16,6) DEFAULT NULL,
  `changed_to_md` decimal(16,6) DEFAULT NULL,
  `summary_json` json DEFAULT NULL,
  PRIMARY KEY (`survey_version_id`),
  KEY `parent_version_id` (`parent_version_id`),
  CONSTRAINT `drilling_trajectory_revision_ibfk_1` FOREIGN KEY (`survey_version_id`) REFERENCES `drilling_trajectory_version` (`survey_version_id`),
  CONSTRAINT `drilling_trajectory_revision_ibfk_2` FOREIGN KEY (`parent_version_id`) REFERENCES `drilling_trajectory_version` (`survey_version_id`),
  CONSTRAINT `drilling_trajectory_revision_chk_1` CHECK ((`revision_type` in (_utf8mb4'FULL',_utf8mb4'INCREMENTAL',_utf8mb4'RESURVEY')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_trajectory_station` (
  `station_id` bigint NOT NULL AUTO_INCREMENT,
  `survey_version_id` bigint NOT NULL,
  `md` decimal(16,6) NOT NULL,
  `inclination` decimal(10,6) NOT NULL,
  `azimuth` decimal(10,6) NOT NULL,
  `north` decimal(16,6) NOT NULL,
  `east` decimal(16,6) NOT NULL,
  `tvd` decimal(16,6) NOT NULL,
  `dogleg` decimal(10,6) DEFAULT NULL,
  `curvature` decimal(10,8) DEFAULT NULL,
  `source_timestamp` datetime DEFAULT NULL,
  `raw_json` json DEFAULT NULL,
  PRIMARY KEY (`station_id`),
  UNIQUE KEY `uk_station_version_md` (`survey_version_id`,`md`),
  KEY `idx_station_version_md` (`survey_version_id`,`md`),
  CONSTRAINT `fk_station_version` FOREIGN KEY (`survey_version_id`) REFERENCES `drilling_trajectory_version` (`survey_version_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='测斜站点';

CREATE TABLE `drilling_trajectory_target_point` (
  `target_point_id` bigint NOT NULL AUTO_INCREMENT,
  `well_group_id` bigint NOT NULL,
  `wellbore_id` bigint NOT NULL,
  `survey_version_id` bigint NOT NULL,
  `target_no` varchar(64) NOT NULL,
  `md` decimal(16,6) NOT NULL,
  `north` decimal(16,6) DEFAULT NULL,
  `east` decimal(16,6) DEFAULT NULL,
  `tvd` decimal(16,6) DEFAULT NULL,
  `inclination` decimal(10,6) DEFAULT NULL,
  `azimuth` decimal(10,6) DEFAULT NULL,
  `tolerance` decimal(16,6) DEFAULT NULL,
  `status` varchar(16) NOT NULL DEFAULT 'ACTIVE',
  `create_by` varchar(64) DEFAULT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `update_time` datetime DEFAULT NULL,
  `metrics_json` json DEFAULT NULL,
  `remark` varchar(500) DEFAULT NULL,
  PRIMARY KEY (`target_point_id`),
  UNIQUE KEY `uk_trajectory_target_point` (`survey_version_id`,`target_no`),
  KEY `idx_trajectory_target_point` (`well_group_id`,`wellbore_id`,`survey_version_id`,`status`),
  KEY `fk_target_point_bore` (`wellbore_id`),
  CONSTRAINT `fk_target_point_bore` FOREIGN KEY (`wellbore_id`) REFERENCES `drilling_wellbore` (`wellbore_id`),
  CONSTRAINT `fk_target_point_version` FOREIGN KEY (`survey_version_id`) REFERENCES `drilling_trajectory_version` (`survey_version_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_trajectory_version` (
  `survey_version_id` bigint NOT NULL AUTO_INCREMENT,
  `well_id` bigint DEFAULT NULL,
  `version_no` int NOT NULL DEFAULT '0',
  `parent_version_id` bigint DEFAULT NULL,
  `source_file_id` bigint DEFAULT NULL,
  `config_version` int NOT NULL DEFAULT '0',
  `import_mode` varchar(16) NOT NULL DEFAULT 'FULL',
  `source_format` varchar(32) NOT NULL DEFAULT 'UNKNOWN',
  `max_md` decimal(16,6) NOT NULL DEFAULT '0.000000',
  `is_current` char(1) NOT NULL DEFAULT '0',
  `quality_summary_json` json DEFAULT NULL,
  `config_snapshot_json` json DEFAULT NULL,
  `create_by` varchar(64) DEFAULT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `wellbore_id` bigint DEFAULT NULL,
  `trajectory_kind` varchar(16) DEFAULT NULL,
  `source_locator` varchar(255) DEFAULT NULL,
  `content_sha256` char(64) DEFAULT NULL,
  `reference_json` json DEFAULT NULL,
  `quality_status` varchar(32) DEFAULT NULL,
  `label` varchar(255) DEFAULT NULL,
  `revision_note` varchar(500) DEFAULT NULL,
  `trajectory_version_no` int DEFAULT NULL,
  PRIMARY KEY (`survey_version_id`),
  UNIQUE KEY `uk_survey_well_version` (`well_id`,`version_no`),
  UNIQUE KEY `uk_trajectory_content` (`wellbore_id`,`trajectory_kind`,`content_sha256`),
  UNIQUE KEY `uk_trajectory_number` (`wellbore_id`,`trajectory_kind`,`trajectory_version_no`),
  KEY `idx_survey_well_current` (`well_id`,`is_current`),
  KEY `fk_survey_source_file` (`source_file_id`),
  KEY `idx_survey_config` (`well_id`,`config_version`),
  CONSTRAINT `fk_survey_source_file` FOREIGN KEY (`source_file_id`) REFERENCES `data_file` (`file_id`),
  CONSTRAINT `fk_survey_well` FOREIGN KEY (`well_id`) REFERENCES `drilling_well` (`well_id`),
  CONSTRAINT `fk_trajectory_wellbore` FOREIGN KEY (`wellbore_id`) REFERENCES `drilling_wellbore` (`wellbore_id`),
  CONSTRAINT `chk_survey_import_mode` CHECK ((`import_mode` in (_utf8mb4'FULL',_utf8mb4'INCREMENTAL',_utf8mb4'REPLACE')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='测斜轨迹版本';

CREATE TABLE `drilling_ui_preference` (
  `user_id` bigint NOT NULL,
  `preferences` json NOT NULL,
  PRIMARY KEY (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE `drilling_well` (
  `well_id` bigint NOT NULL AUTO_INCREMENT,
  `well_code` varchar(64) NOT NULL,
  `well_name` varchar(128) NOT NULL,
  `well_type` varchar(32) DEFAULT NULL,
  `status` varchar(32) NOT NULL DEFAULT 'PLANNED',
  `wellhead_n` decimal(16,6) NOT NULL DEFAULT '0.000000',
  `wellhead_e` decimal(16,6) NOT NULL DEFAULT '0.000000',
  `wellhead_tvd` decimal(16,6) NOT NULL DEFAULT '0.000000',
  `magnetic_declination` decimal(10,6) NOT NULL DEFAULT '0.000000',
  `meridian_convergence` decimal(10,6) NOT NULL DEFAULT '0.000000',
  `metadata_json` json DEFAULT NULL,
  `create_by` varchar(64) DEFAULT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `update_by` varchar(64) DEFAULT NULL,
  `update_time` datetime DEFAULT NULL,
  `well_group_id` bigint DEFAULT NULL,
  `location` varchar(255) DEFAULT NULL,
  `operator_name` varchar(128) DEFAULT NULL,
  `structural_position` varchar(255) DEFAULT NULL,
  `remark` varchar(500) DEFAULT NULL,
  `source_reference` varchar(500) DEFAULT NULL,
  PRIMARY KEY (`well_id`),
  UNIQUE KEY `uk_well_field_code` (`well_group_id`,`well_code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='井';

CREATE TABLE `drilling_well_group` (
  `well_group_id` bigint NOT NULL AUTO_INCREMENT,
  `block_id` bigint NOT NULL,
  `well_group_code` varchar(64) NOT NULL,
  `well_group_name` varchar(128) NOT NULL,
  `operator_name` varchar(128) DEFAULT NULL,
  `description` varchar(500) DEFAULT NULL,
  `status` char(1) NOT NULL DEFAULT '0',
  `create_by` varchar(64) DEFAULT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `update_by` varchar(64) DEFAULT NULL,
  `update_time` datetime DEFAULT NULL,
  `coordinate_system` varchar(128) NOT NULL DEFAULT 'LOCAL_ENU',
  `location` varchar(255) DEFAULT NULL,
  `structural_position` varchar(255) DEFAULT NULL,
  `province` varchar(64) DEFAULT NULL,
  `authorized_user` varchar(128) DEFAULT NULL,
  `magnetic_declination` decimal(10,6) DEFAULT NULL,
  `meridian_convergence` decimal(10,6) DEFAULT NULL,
  `construction_status` varchar(32) NOT NULL DEFAULT 'UNPLANNED',
  `enabled` char(1) NOT NULL DEFAULT '1',
  PRIMARY KEY (`well_group_id`),
  UNIQUE KEY `uk_field_code` (`well_group_code`),
  KEY `idx_field_block` (`block_id`),
  CONSTRAINT `fk_field_block` FOREIGN KEY (`block_id`) REFERENCES `drilling_block` (`block_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='井场';

CREATE TABLE `drilling_well_group_member` (
  `well_group_id` bigint NOT NULL,
  `user_id` bigint NOT NULL,
  `role_code` varchar(24) NOT NULL DEFAULT 'VIEWER',
  `status` char(1) NOT NULL DEFAULT '0',
  `create_by` varchar(64) DEFAULT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `update_by` varchar(64) DEFAULT NULL,
  `update_time` datetime DEFAULT NULL,
  PRIMARY KEY (`well_group_id`,`user_id`),
  CONSTRAINT `fk_field_member_field` FOREIGN KEY (`well_group_id`) REFERENCES `drilling_well_group` (`well_group_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_well_group_organization` (
  `well_group_id` bigint NOT NULL,
  `dept_id` bigint DEFAULT NULL,
  `owner_user_id` bigint DEFAULT NULL,
  `update_by` varchar(64) DEFAULT '',
  `update_time` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`well_group_id`),
  KEY `idx_field_department` (`dept_id`),
  KEY `idx_field_owner` (`owner_user_id`),
  CONSTRAINT `fk_field_org_field` FOREIGN KEY (`well_group_id`) REFERENCES `drilling_well_group` (`well_group_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_well_group_wellbore` (
  `well_group_id` bigint NOT NULL,
  `wellbore_id` bigint NOT NULL,
  `purpose` varchar(16) NOT NULL DEFAULT 'SUBJECT',
  PRIMARY KEY (`well_group_id`,`wellbore_id`),
  KEY `fk_field_wellbore_bore` (`wellbore_id`),
  CONSTRAINT `fk_field_wellbore_bore` FOREIGN KEY (`wellbore_id`) REFERENCES `drilling_wellbore` (`wellbore_id`),
  CONSTRAINT `fk_field_wellbore_field` FOREIGN KEY (`well_group_id`) REFERENCES `drilling_well_group` (`well_group_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_wellbore` (
  `wellbore_id` bigint NOT NULL AUTO_INCREMENT,
  `well_id` bigint NOT NULL,
  `parent_wellbore_id` bigint DEFAULT NULL,
  `wellbore_code` varchar(128) NOT NULL,
  `wellbore_name` varchar(200) NOT NULL,
  `engineering_status` varchar(32) NOT NULL DEFAULT 'UNPLANNED',
  `reference_json` json DEFAULT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `update_time` datetime DEFAULT NULL,
  PRIMARY KEY (`wellbore_id`),
  UNIQUE KEY `uk_wellbore` (`well_id`,`wellbore_code`),
  KEY `parent_wellbore_id` (`parent_wellbore_id`),
  CONSTRAINT `drilling_wellbore_ibfk_1` FOREIGN KEY (`well_id`) REFERENCES `drilling_well` (`well_id`),
  CONSTRAINT `drilling_wellbore_ibfk_2` FOREIGN KEY (`parent_wellbore_id`) REFERENCES `drilling_wellbore` (`wellbore_id`),
  CONSTRAINT `drilling_wellbore_chk_1` CHECK ((`engineering_status` in (_utf8mb4'UNPLANNED',_utf8mb4'PLANNED',_utf8mb4'DRILLING',_utf8mb4'SUSPENDED',_utf8mb4'COMPLETED',_utf8mb4'ABANDONED',_utf8mb4'UNKNOWN')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_wellbore_basic` (
  `wellbore_id` bigint NOT NULL,
  `values_json` json NOT NULL,
  PRIMARY KEY (`wellbore_id`),
  CONSTRAINT `drilling_wellbore_basic_ibfk_1` FOREIGN KEY (`wellbore_id`) REFERENCES `drilling_wellbore` (`wellbore_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `drilling_workspace_draft` (
  `user_id` bigint NOT NULL,
  `task_type` varchar(32) NOT NULL,
  `title` varchar(128) NOT NULL,
  `payload_json` json NOT NULL,
  `update_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `well_group_id` bigint NOT NULL,
  PRIMARY KEY (`well_group_id`,`user_id`,`task_type`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `model_version` (
  `model_version_id` bigint NOT NULL AUTO_INCREMENT,
  `model_name` varchar(128) NOT NULL,
  `version_no` int NOT NULL,
  `file_id` bigint NOT NULL,
  `metrics_json` json DEFAULT NULL,
  `status` varchar(16) NOT NULL DEFAULT 'READY',
  `create_by` varchar(64) DEFAULT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `well_group_id` bigint DEFAULT NULL,
  PRIMARY KEY (`model_version_id`),
  KEY `fk_model_file` (`file_id`),
  KEY `idx_model_field_name_version` (`well_group_id`,`model_name`,`version_no`),
  CONSTRAINT `fk_model_file` FOREIGN KEY (`file_id`) REFERENCES `data_file` (`file_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='模型版本';

CREATE TABLE `prediction_task` (
  `prediction_id` bigint NOT NULL AUTO_INCREMENT,
  `task_id` varchar(128) DEFAULT NULL,
  `well_id` bigint DEFAULT NULL,
  `input_file_id` bigint DEFAULT NULL,
  `survey_version_id` bigint DEFAULT NULL,
  `prediction_step` decimal(10,3) NOT NULL DEFAULT '9.000',
  `model_version` varchar(200) DEFAULT NULL,
  `device` varchar(32) NOT NULL DEFAULT 'auto',
  `input_summary_json` json DEFAULT NULL,
  `status` varchar(32) NOT NULL DEFAULT 'MODEL_NOT_CONFIGURED',
  `result_json` json DEFAULT NULL,
  `create_by` varchar(64) DEFAULT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `update_time` datetime DEFAULT NULL,
  `well_group_id` bigint DEFAULT NULL,
  PRIMARY KEY (`prediction_id`),
  UNIQUE KEY `uk_prediction_external_task` (`task_id`),
  KEY `fk_prediction_well` (`well_id`),
  KEY `idx_prediction_survey` (`survey_version_id`),
  KEY `idx_prediction_field` (`well_group_id`),
  CONSTRAINT `fk_prediction_survey` FOREIGN KEY (`survey_version_id`) REFERENCES `drilling_trajectory_version` (`survey_version_id`),
  CONSTRAINT `fk_prediction_well` FOREIGN KEY (`well_id`) REFERENCES `drilling_well` (`well_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='钻头姿态预测业务任务';

CREATE TABLE `training_dataset` (
  `dataset_id` bigint NOT NULL AUTO_INCREMENT,
  `file_id` bigint NOT NULL,
  `runtime_path` varchar(500) DEFAULT NULL,
  `dataset_name` varchar(128) NOT NULL,
  `version_no` int NOT NULL DEFAULT '1',
  `schema_json` json DEFAULT NULL,
  `status` varchar(16) NOT NULL DEFAULT 'READY',
  `create_by` varchar(64) DEFAULT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `well_group_id` bigint DEFAULT NULL,
  PRIMARY KEY (`dataset_id`),
  KEY `fk_dataset_file` (`file_id`),
  KEY `idx_dataset_field` (`well_group_id`),
  CONSTRAINT `fk_dataset_file` FOREIGN KEY (`file_id`) REFERENCES `data_file` (`file_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='训练数据集';

CREATE TABLE `training_task` (
  `training_task_id` bigint NOT NULL AUTO_INCREMENT,
  `well_group_id` bigint DEFAULT NULL,
  `external_task_id` varchar(128) DEFAULT NULL,
  `dataset_id` bigint NOT NULL,
  `template_id` bigint NOT NULL,
  `device` varchar(32) NOT NULL DEFAULT 'cpu',
  `hyperparams_json` json NOT NULL,
  `status` varchar(16) NOT NULL DEFAULT 'QUEUED',
  `log_stream_key` varchar(255) DEFAULT NULL,
  `metrics_json` json DEFAULT NULL,
  `model_version_id` bigint DEFAULT NULL,
  `create_by` varchar(64) DEFAULT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `finish_time` datetime DEFAULT NULL,
  `update_time` datetime DEFAULT NULL,
  `error_message` varchar(1000) DEFAULT NULL,
  `model_artifact_uri` varchar(1024) DEFAULT NULL,
  `model_artifact_sha256` char(64) DEFAULT NULL,
  `model_artifact_size_bytes` bigint DEFAULT NULL,
  `last_callback_at` datetime DEFAULT NULL,
  PRIMARY KEY (`training_task_id`),
  UNIQUE KEY `uk_training_external_task` (`external_task_id`),
  KEY `idx_training_status` (`status`),
  KEY `fk_training_dataset` (`dataset_id`),
  KEY `fk_training_template` (`template_id`),
  KEY `idx_training_field_status` (`well_group_id`,`status`),
  CONSTRAINT `fk_training_dataset` FOREIGN KEY (`dataset_id`) REFERENCES `training_dataset` (`dataset_id`),
  CONSTRAINT `fk_training_template` FOREIGN KEY (`template_id`) REFERENCES `training_template` (`template_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='训练任务';

CREATE TABLE `training_template` (
  `template_id` bigint NOT NULL AUTO_INCREMENT,
  `file_id` bigint NOT NULL,
  `runtime_path` varchar(500) DEFAULT NULL,
  `template_name` varchar(128) NOT NULL,
  `framework` varchar(32) DEFAULT NULL,
  `hyperparam_schema_json` json NOT NULL,
  `status` varchar(16) NOT NULL DEFAULT 'ACTIVE',
  `create_by` varchar(64) DEFAULT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `well_group_id` bigint DEFAULT NULL,
  PRIMARY KEY (`template_id`),
  KEY `fk_template_file` (`file_id`),
  KEY `idx_template_field` (`well_group_id`),
  CONSTRAINT `fk_template_file` FOREIGN KEY (`file_id`) REFERENCES `data_file` (`file_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='训练脚本模板';

CREATE TABLE `trajectory_plan` (
  `plan_id` bigint NOT NULL AUTO_INCREMENT,
  `well_id` bigint NOT NULL,
  `current_survey_version_id` bigint NOT NULL,
  `target_id` bigint NOT NULL,
  `solver` varchar(16) NOT NULL,
  `constraint_json` json NOT NULL,
  `objective_value` decimal(16,6) DEFAULT NULL,
  `terminal_error` decimal(16,6) DEFAULT NULL,
  `status` varchar(32) NOT NULL DEFAULT 'QUEUED',
  `result_json` json DEFAULT NULL,
  `create_by` varchar(64) DEFAULT NULL,
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `finish_time` datetime DEFAULT NULL,
  `well_group_id` bigint DEFAULT NULL,
  PRIMARY KEY (`plan_id`),
  KEY `fk_plan_well` (`well_id`),
  KEY `fk_plan_survey` (`current_survey_version_id`),
  KEY `fk_plan_target` (`target_id`),
  KEY `idx_plan_field_status` (`well_group_id`,`status`),
  CONSTRAINT `fk_plan_survey` FOREIGN KEY (`current_survey_version_id`) REFERENCES `drilling_trajectory_version` (`survey_version_id`),
  CONSTRAINT `fk_plan_target` FOREIGN KEY (`target_id`) REFERENCES `drilling_target` (`target_id`),
  CONSTRAINT `fk_plan_well` FOREIGN KEY (`well_id`) REFERENCES `drilling_well` (`well_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='轨迹规划任务';

CREATE TABLE `trajectory_plan_segment` (
  `plan_id` bigint NOT NULL,
  `segment_no` int NOT NULL,
  `segment_length` decimal(16,6) NOT NULL,
  `curvature` decimal(16,8) NOT NULL,
  `toolface` decimal(10,6) NOT NULL,
  `start_md` decimal(16,6) DEFAULT NULL,
  `end_md` decimal(16,6) DEFAULT NULL,
  `start_north` decimal(16,6) DEFAULT NULL,
  `start_east` decimal(16,6) DEFAULT NULL,
  `start_tvd` decimal(16,6) DEFAULT NULL,
  `end_north` decimal(16,6) DEFAULT NULL,
  `end_east` decimal(16,6) DEFAULT NULL,
  `end_tvd` decimal(16,6) DEFAULT NULL,
  `dogleg` decimal(16,6) DEFAULT NULL,
  `sliding_ratio` decimal(8,5) DEFAULT NULL,
  PRIMARY KEY (`plan_id`,`segment_no`),
  CONSTRAINT `fk_plan_segment_plan` FOREIGN KEY (`plan_id`) REFERENCES `trajectory_plan` (`plan_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='轨迹规划分段';

CREATE ALGORITHM=UNDEFINED SQL SECURITY INVOKER VIEW `drilling_import_candidate` AS select ((`b`.`source_id` * 100000) + `j`.`number`) AS `extraction_id`,`b`.`source_id` AS `source_id`,`j`.`locator` AS `locator`,`j`.`payload` AS `payload_json`,coalesce(`j`.`import_status`,'PENDING') AS `import_status`,`j`.`survey_version_id` AS `survey_version_id` from (`drilling_import_buffer` `b` join json_table(`b`.`trajectories_json`, '$[*]' columns (`number` for ordinality, `locator` varchar(255) character set utf8mb4 path '$.locator', `payload` json path '$', `import_status` varchar(32) character set utf8mb4 path '$._import_status', `survey_version_id` bigint path '$._survey_version_id')) `j`) where (`b`.`expires_at` > now());

CREATE ALGORITHM=UNDEFINED SQL SECURITY INVOKER VIEW `drilling_import_manifest` AS select `drilling_import_buffer`.`source_id` AS `parse_id`,`drilling_import_buffer`.`source_id` AS `source_id`,NULL AS `reference_id`,json_unquote(json_extract(`drilling_import_buffer`.`document_json`,'$.parser_version')) AS `parser_version`,json_unquote(json_extract(`drilling_import_buffer`.`document_json`,'$.status')) AS `parse_status`,json_remove(`drilling_import_buffer`.`document_json`,'$.blocks') AS `manifest_json`,`drilling_import_buffer`.`create_time` AS `create_time` from `drilling_import_buffer` where (`drilling_import_buffer`.`expires_at` > now());

CREATE ALGORITHM=UNDEFINED SQL SECURITY INVOKER VIEW `drilling_import_section` AS select `b`.`source_id` AS `parse_id`,((`b`.`source_id` * 100000) + `j`.`number`) AS `section_id`,(`j`.`number` - 1) AS `section_order`,`j`.`locator` AS `locator`,`j`.`title` AS `title`,`j`.`content_type` AS `content_type`,coalesce(`j`.`semantic_type`,'TEXT') AS `semantic_type`,`j`.`payload` AS `payload_json` from (`drilling_import_buffer` `b` join json_table(`b`.`document_json`, '$.blocks[*]' columns (`number` for ordinality, `locator` varchar(500) character set utf8mb4 path '$.locator', `title` varchar(1000) character set utf8mb4 path '$.title', `content_type` varchar(16) character set utf8mb4 path '$.type', `semantic_type` varchar(40) character set utf8mb4 path '$.semantic_type', `payload` json path '$')) `j`) where (`b`.`expires_at` > now());

SET FOREIGN_KEY_CHECKS=1;

INSERT INTO drilling_schema_version(version_code,script_name,status,applied_by,notes) VALUES ('V100_CONSOLIDATION','first-release','APPLIED','bootstrap','首版基线'),('V101_FIRST_VERSION_MODEL','first-release','APPLIED','bootstrap','首版正式业务模型');

DELETE FROM sys_role_menu;

DELETE FROM sys_menu;

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1,'系统管理',0,1,'#','','M','0','1','','fa fa-gear','system','2026-11-09 01:09:31','',NULL,'系统管理目录');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2,'系统监控',0,2,'#','','M','0','1','','fa fa-video-camera','system','2026-11-09 01:09:31','',NULL,'系统监控目录');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(3,'系统工具',0,3,'#','','M','0','1','','fa fa-bars','system','2026-11-09 01:09:31','',NULL,'系统工具目录');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(4,'若依官网',0,4,'http://ruoyi.vip','menuBlank','C','0','1','','fa fa-location-arrow','system','2026-11-09 01:09:31','',NULL,'若依官网地址');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(100,'用户管理',1,1,'/system/user','','C','0','1','system:user:view','fa fa-user-o','system','2026-11-09 01:09:31','',NULL,'用户管理菜单');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(101,'角色管理',1,2,'/system/role','','C','0','1','system:role:view','fa fa-user-secret','system','2026-11-09 01:09:31','',NULL,'角色管理菜单');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(102,'菜单管理',1,3,'/system/menu','','C','0','1','system:menu:view','fa fa-th-list','system','2026-11-09 01:09:31','',NULL,'菜单管理菜单');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(103,'部门管理',1,4,'/system/dept','','C','0','1','system:dept:view','fa fa-outdent','system','2026-11-09 01:09:31','',NULL,'部门管理菜单');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(104,'岗位管理',1,5,'/system/post','','C','0','1','system:post:view','fa fa-address-card-o','system','2026-11-09 01:09:31','',NULL,'岗位管理菜单');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(105,'字典管理',1,6,'/system/dict','','C','0','1','system:dict:view','fa fa-bookmark-o','system','2026-11-09 01:09:31','',NULL,'字典管理菜单');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(106,'参数设置',1,7,'/system/config','','C','0','1','system:config:view','fa fa-sun-o','system','2026-11-09 01:09:31','',NULL,'参数设置菜单');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(107,'通知公告',1,8,'/system/notice','','C','0','1','system:notice:view','fa fa-bullhorn','system','2026-11-09 01:09:31','',NULL,'通知公告菜单');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(108,'日志管理',1,9,'#','','M','0','1','','fa fa-pencil-square-o','system','2026-11-09 01:09:31','',NULL,'日志管理菜单');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(109,'在线用户',2,1,'/monitor/online','','C','0','1','monitor:online:view','fa fa-user-circle','system','2026-11-09 01:09:31','',NULL,'在线用户菜单');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(110,'定时任务',2,2,'/monitor/job','','C','0','1','monitor:job:view','fa fa-tasks','system','2026-11-09 01:09:31','',NULL,'定时任务菜单');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(111,'数据监控',2,3,'/monitor/data','','C','0','1','monitor:data:view','fa fa-bug','system','2026-11-09 01:09:31','',NULL,'数据监控菜单');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(112,'服务监控',2,4,'/monitor/server','','C','0','1','monitor:server:view','fa fa-server','system','2026-11-09 01:09:31','',NULL,'服务监控菜单');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(113,'缓存监控',2,5,'/monitor/cache','','C','0','1','monitor:cache:view','fa fa-cube','system','2026-11-09 01:09:31','',NULL,'缓存监控菜单');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(114,'表单构建',3,1,'/tool/build','','C','0','1','tool:build:view','fa fa-wpforms','system','2026-11-09 01:09:31','',NULL,'表单构建菜单');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(115,'代码生成',3,2,'/tool/gen','','C','0','1','tool:gen:view','fa fa-code','system','2026-11-09 01:09:31','',NULL,'代码生成菜单');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(116,'系统接口',3,3,'/tool/swagger','','C','0','1','tool:swagger:view','fa fa-gg','system','2026-11-09 01:09:31','',NULL,'系统接口菜单');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(500,'操作日志',108,1,'/monitor/operlog','','C','0','1','monitor:operlog:view','fa fa-address-book','system','2026-11-09 01:09:31','',NULL,'操作日志菜单');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(501,'登录日志',108,2,'/monitor/logininfor','','C','0','1','monitor:logininfor:view','fa fa-file-image-o','system','2026-11-09 01:09:31','',NULL,'登录日志菜单');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1000,'用户查询',100,1,'#','','F','0','1','system:user:list','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1001,'用户新增',100,2,'#','','F','0','1','system:user:add','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1002,'用户修改',100,3,'#','','F','0','1','system:user:edit','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1003,'用户删除',100,4,'#','','F','0','1','system:user:remove','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1004,'用户导出',100,5,'#','','F','0','1','system:user:export','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1005,'用户导入',100,6,'#','','F','0','1','system:user:import','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1006,'重置密码',100,7,'#','','F','0','1','system:user:resetPwd','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1007,'角色查询',101,1,'#','','F','0','1','system:role:list','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1008,'角色新增',101,2,'#','','F','0','1','system:role:add','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1009,'角色修改',101,3,'#','','F','0','1','system:role:edit','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1010,'角色删除',101,4,'#','','F','0','1','system:role:remove','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1011,'角色导出',101,5,'#','','F','0','1','system:role:export','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1012,'菜单查询',102,1,'#','','F','0','1','system:menu:list','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1013,'菜单新增',102,2,'#','','F','0','1','system:menu:add','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1014,'菜单修改',102,3,'#','','F','0','1','system:menu:edit','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1015,'菜单删除',102,4,'#','','F','0','1','system:menu:remove','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1016,'部门查询',103,1,'#','','F','0','1','system:dept:list','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1017,'部门新增',103,2,'#','','F','0','1','system:dept:add','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1018,'部门修改',103,3,'#','','F','0','1','system:dept:edit','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1019,'部门删除',103,4,'#','','F','0','1','system:dept:remove','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1020,'岗位查询',104,1,'#','','F','0','1','system:post:list','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1021,'岗位新增',104,2,'#','','F','0','1','system:post:add','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1022,'岗位修改',104,3,'#','','F','0','1','system:post:edit','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1023,'岗位删除',104,4,'#','','F','0','1','system:post:remove','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1024,'岗位导出',104,5,'#','','F','0','1','system:post:export','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1025,'字典查询',105,1,'#','','F','0','1','system:dict:list','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1026,'字典新增',105,2,'#','','F','0','1','system:dict:add','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1027,'字典修改',105,3,'#','','F','0','1','system:dict:edit','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1028,'字典删除',105,4,'#','','F','0','1','system:dict:remove','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1029,'字典导出',105,5,'#','','F','0','1','system:dict:export','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1030,'参数查询',106,1,'#','','F','0','1','system:config:list','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1031,'参数新增',106,2,'#','','F','0','1','system:config:add','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1032,'参数修改',106,3,'#','','F','0','1','system:config:edit','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1033,'参数删除',106,4,'#','','F','0','1','system:config:remove','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1034,'参数导出',106,5,'#','','F','0','1','system:config:export','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1035,'公告查询',107,1,'#','','F','0','1','system:notice:list','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1036,'公告新增',107,2,'#','','F','0','1','system:notice:add','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1037,'公告修改',107,3,'#','','F','0','1','system:notice:edit','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1038,'公告删除',107,4,'#','','F','0','1','system:notice:remove','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1039,'操作查询',500,1,'#','','F','0','1','monitor:operlog:list','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1040,'操作删除',500,2,'#','','F','0','1','monitor:operlog:remove','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1041,'详细信息',500,3,'#','','F','0','1','monitor:operlog:detail','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1042,'日志导出',500,4,'#','','F','0','1','monitor:operlog:export','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1043,'登录查询',501,1,'#','','F','0','1','monitor:logininfor:list','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1044,'登录删除',501,2,'#','','F','0','1','monitor:logininfor:remove','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1045,'日志导出',501,3,'#','','F','0','1','monitor:logininfor:export','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1046,'账户解锁',501,4,'#','','F','0','1','monitor:logininfor:unlock','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1047,'在线查询',109,1,'#','','F','0','1','monitor:online:list','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1048,'批量强退',109,2,'#','','F','0','1','monitor:online:batchForceLogout','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1049,'单条强退',109,3,'#','','F','0','1','monitor:online:forceLogout','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1050,'任务查询',110,1,'#','','F','0','1','monitor:job:list','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1051,'任务新增',110,2,'#','','F','0','1','monitor:job:add','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1052,'任务修改',110,3,'#','','F','0','1','monitor:job:edit','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1053,'任务删除',110,4,'#','','F','0','1','monitor:job:remove','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1054,'状态修改',110,5,'#','','F','0','1','monitor:job:changeStatus','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1055,'任务详细',110,6,'#','','F','0','1','monitor:job:detail','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1056,'任务导出',110,7,'#','','F','0','1','monitor:job:export','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1057,'生成查询',115,1,'#','','F','0','1','tool:gen:list','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1058,'生成修改',115,2,'#','','F','0','1','tool:gen:edit','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1059,'生成删除',115,3,'#','','F','0','1','tool:gen:remove','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1060,'预览代码',115,4,'#','','F','0','1','tool:gen:preview','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(1061,'生成代码',115,5,'#','','F','0','1','tool:gen:code','#','system','2026-11-09 01:09:31','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2000,'业务操作权限',0,4,'#','','M','1','1','','fa fa-compass','system','2026-11-09 01:09:31','',NULL,'井眼轨迹工程模块');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2001,'任务中心',2000,1,'#','','M','1','1','','fa fa-tasks','system','2026-11-09 01:09:31','',NULL,'轨迹计算、防碰和规划工作台');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2009,'井管理',2000,9,'#','','F','1','1','drilling:well:list','fa fa-database','system','2026-11-09 01:09:31','',NULL,'井和测斜版本权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2010,'井新增',2000,10,'#','','F','1','1','drilling:well:add','fa fa-plus','system','2026-11-09 01:09:31','',NULL,'井新增权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2011,'井修改',2000,11,'#','','F','1','1','drilling:well:edit','fa fa-edit','system','2026-11-09 01:09:31','',NULL,'井修改权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2012,'井归档',2000,12,'#','','F','1','1','drilling:well:remove','fa fa-trash','system','2026-11-09 01:09:31','',NULL,'井归档权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2013,'测斜导入',2000,13,'#','','F','1','1','drilling:well:survey:import','fa fa-upload','system','2026-11-09 01:09:31','',NULL,'测斜版本导入权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2014,'防碰评价',2000,14,'#','','F','1','1','drilling:collision:run','form','system','2026-11-09 01:09:31','',NULL,'防碰评价权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2015,'轨迹规划',2000,15,'#','','F','1','1','drilling:plan:run','fa fa-random','system','2026-11-09 01:09:31','',NULL,'轨迹规划权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2016,'预测任务',2000,16,'#','','F','1','1','drilling:prediction:list','fa fa-line-chart','system','2026-11-09 01:09:31','',NULL,'预测业务任务权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2017,'训练任务',2000,17,'#','','F','1','1','drilling:training:list','fa fa-tasks','system','2026-11-09 01:09:31','',NULL,'训练任务权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2018,'训练任务提交',2000,18,'#','','F','1','1','drilling:training:run','fa fa-play','system','2026-11-09 01:09:31','',NULL,'训练任务提交与终止权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2019,'预测任务登记',2000,19,'#','','F','1','1','drilling:prediction:run','fa fa-play','system','2026-11-09 01:09:31','',NULL,'登记和取消姿态预测业务任务');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2020,'区块查询',2000,20,'#','','F','1','1','drilling:block:list','fa fa-map','system','2026-11-09 01:09:31','',NULL,'区块查询权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2021,'区块新增',2000,21,'#','','F','1','1','drilling:block:add','fa fa-plus','system','2026-11-09 01:09:31','',NULL,'区块新增权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2022,'区块修改',2000,22,'#','','F','1','1','drilling:block:edit','fa fa-edit','system','2026-11-09 01:09:31','',NULL,'区块修改权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2023,'区块归档',2000,23,'#','','F','1','1','drilling:block:remove','fa fa-trash','system','2026-11-09 01:09:31','',NULL,'区块归档权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2024,'井场查询',2000,24,'#','','F','1','1','drilling:wellGroup:list','fa fa-map-marker','system','2026-11-09 01:09:31','',NULL,'井场查询权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2025,'井场新增',2000,25,'#','','F','1','1','drilling:wellGroup:add','fa fa-plus','system','2026-11-09 01:09:31','',NULL,'井场新增权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2026,'井场修改',2000,26,'#','','F','1','1','drilling:wellGroup:edit','fa fa-edit','system','2026-11-09 01:09:31','',NULL,'井场修改权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2027,'井场归档',2000,27,'#','','F','1','1','drilling:wellGroup:remove','fa fa-trash','system','2026-11-09 01:09:31','',NULL,'井场归档权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2028,'工程文件查询',2000,28,'#','','F','1','1','drilling:file:list','fa fa-folder-open','system','2026-11-09 01:09:31','',NULL,'项目文件查询与下载权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2029,'工程文件上传',2000,29,'#','','F','1','1','drilling:file:upload','fa fa-upload','system','2026-11-09 01:09:31','',NULL,'项目文件上传权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2030,'工程文件归档',2000,30,'#','','F','1','1','drilling:file:remove','fa fa-trash','system','2026-11-09 01:09:31','',NULL,'项目文件归档权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2031,'训练数据集目录',2000,31,'#','','F','1','1','drilling:training:catalog','fa fa-database','system','2026-11-09 01:09:31','',NULL,'项目级训练数据集元数据');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2032,'训练模板目录',2000,32,'#','','F','1','1','drilling:training:catalog','fa fa-code','system','2026-11-09 01:09:31','',NULL,'项目级训练脚本模板元数据');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2033,'模型仓库',2000,33,'#','','F','1','1','drilling:model:list','fa fa-archive','system','2026-11-09 01:09:31','',NULL,'训练模型归档元数据查询权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2034,'防碰报警查询',2000,34,'#','','F','1','1','drilling:alarm:list','fa fa-bell','system','2026-11-09 01:09:31','',NULL,'项目防碰报警查询权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2035,'防碰报警确认',2000,35,'#','','F','1','1','drilling:alarm:ack','fa fa-check','system','2026-11-09 01:09:31','',NULL,'项目防碰报警确认权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2036,'防碰报警解除',2000,36,'#','','F','1','1','drilling:alarm:resolve','fa fa-check-circle','system','2026-11-09 01:09:31','',NULL,'项目防碰报警解除权限');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2039,'防碰评价',2001,1,'/drilling/tasks/anticollision','','C','1','1','drilling:collision:run','form','system','2026-11-09 01:09:31','',NULL,'全邻井防碰评价');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2040,'姿态预测',2001,2,'/drilling/tasks/prediction','','C','1','1','drilling:prediction:list','fa fa-line-chart','system','2026-11-09 01:09:31','',NULL,'预测任务训练任务和模型仓库');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2041,'轨迹再规划',2001,3,'/drilling/tasks/replanning','','C','1','1','drilling:plan:run','fa fa-random','system','2026-11-09 01:09:31','',NULL,'SF 约束轨迹再规划');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2042,'基础功能',2000,2,'#','','M','1','1','','fa fa-cog','system','2026-11-09 01:09:31','',NULL,'钻井基础数据和配置');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2044,'井与测斜数据',2042,2,'/drilling/basic/surveys','','C','1','1','drilling:well:list','fa fa-database','system','2026-11-09 01:09:31','',NULL,'井和测斜版本');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(2047,'文件与审计',2042,5,'/drilling/basic/files','','C','1','1','drilling:file:list','fa fa-folder-open','system','2026-11-09 01:09:31','',NULL,'工程文件、版本历史和审计记录');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7000,'钻井工程',0,1,'/drilling','','M','0','1','','chart','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7001,'实时大屏',7000,1,'/drilling/realtime','','C','0','1','','monitor','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7002,'任务中心',7000,2,'/drilling/tasks','','M','0','1','','job','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7003,'防碰评价',7002,1,'/drilling/tasks/anticollision','','C','0','1','','form','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7004,'井眼轨迹预测',7002,2,'/drilling/tasks/prediction','','M','0','1','','job','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7005,'预测展示',7004,1,'/drilling/tasks/prediction/overview','','C','0','1','','monitor','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7006,'模型仓库',7004,2,'/drilling/tasks/prediction/models','','C','0','1','','table','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7007,'轨迹再规划',7002,3,'/drilling/tasks/replanning','','C','0','1','','edit','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7008,'基础功能',7000,3,'/drilling/basic','','M','0','1','','tool','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7009,'工程项目管理',7008,1,'/drilling/basic/catalog','','C','0','1','drilling:wellGroup:view','tree','system','2026-11-14 00:12:59','',NULL,'区块、井组、井、井眼及其业务资料');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7010,'井与测斜数据',7008,2,'/drilling/basic/surveys','','C','0','1','','table','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7011,'实时数据接入',7008,3,'/drilling/basic/realtime-data','','C','0','1','','monitor','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7012,'工程参数管理',7008,4,'/drilling/basic/config','','C','0','1','drilling:wellGroup:config','edit','system','2026-11-14 00:12:59','',NULL,'系统工程统一参数');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7013,'文件与审计',7008,5,'/drilling/basic/files','','C','0','1','','documentation','system','2026-11-14 00:12:59','',NULL,'工程文件、版本历史和审计记录');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7014,'系统管理',0,2,'/access','','M','0','1','','system','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7015,'用户管理',7030,1,'/access/users','','C','0','1','','user','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7016,'角色管理',7031,2,'/access/roles','','C','0','1','','peoples','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7017,'部门管理',7030,3,'/access/departments','','C','0','1','','tree','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7018,'岗位管理',7030,4,'/access/posts','','C','0','1','','post','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7019,'数据权限',7031,5,'/access/data-scope','','C','0','1','','lock','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7020,'菜单管理',7031,6,'/access/menus','','C','0','1','','tree-table','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7021,'登录日志',7033,7,'/access/login-logs','','C','0','1','','logininfor','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7022,'在线用户',7033,8,'/access/sessions','','C','0','1','','online','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7023,'操作日志',7033,9,'/access/audit','','C','0','1','','log','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7024,'字典管理',7032,10,'/access/dictionaries','','C','0','1','','dict','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7025,'参数配置',7032,11,'/access/settings','','C','0','1','','edit','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7026,'通知公告',7032,12,'/access/notices','','C','0','1','','message','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7027,'运行维护',7014,5,'/operations','','M','0','1','','monitor','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7028,'运行监控',7027,1,'/operations/monitor','','C','0','1','','server','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7029,'后台维护任务',7027,2,'/operations/maintenance','','C','0','1','','job','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7030,'用户与组织',7014,1,'/access/organization','','M','0','1','','tree','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7031,'角色与权限',7014,2,'/access/permissions','','M','0','1','','lock','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7032,'配置与公告',7014,3,'/access/configuration','','M','0','1','','system','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7033,'日志与会话',7014,4,'/access/activity','','M','0','1','','log','system','2026-11-14 00:12:59','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7100,'业务管理',7000,4,'/drilling/centers','','M','1','1','','list','system','2026-11-14 12:02:46','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7101,'告警中心',7100,1,'/drilling/centers/alerts','','C','1','1','drilling:alerts:list','warning','system','2026-11-14 12:02:46','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7102,'任务历史',7100,2,'/drilling/centers/history','','C','1','1','drilling:history:list','job','system','2026-11-14 12:02:46','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7104,'报告中心',7100,4,'/drilling/centers/reports','','C','1','1','drilling:reports:list','documentation','system','2026-11-14 12:02:46','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7105,'连接器管理',7100,5,'/drilling/centers/connectors','','C','1','1','drilling:connectors:list','link','system','2026-11-14 12:02:46','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7106,'版本与变更记录',7100,6,'/drilling/centers/versions','','C','1','1','drilling:versions:list','time','system','2026-11-14 12:02:46','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7120,'告警确认',7101,1,'#','','F','1','1','drilling:alerts:ack','#','system','2026-11-14 12:02:46','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7121,'告警解除',7101,2,'#','','F','1','1','drilling:alerts:resolve','#','system','2026-11-14 12:02:46','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7122,'告警导出',7101,3,'#','','F','1','1','drilling:alerts:export','#','system','2026-11-14 12:02:46','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7130,'任务记录导出',7102,1,'#','','F','1','1','drilling:history:export','#','system','2026-11-14 12:02:46','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7150,'报告生成',7104,1,'#','','F','1','1','drilling:reports:create','#','system','2026-11-14 12:02:46','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7151,'报告下载',7104,2,'#','','F','1','1','drilling:reports:download','#','system','2026-11-14 12:02:46','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7152,'报告归档',7104,3,'#','','F','1','1','drilling:reports:archive','#','system','2026-11-14 12:02:46','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7160,'连接器配置',7105,1,'#','','F','1','1','drilling:connectors:save','#','system','2026-11-14 12:02:46','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7161,'连接器读取',7105,2,'#','','F','1','1','drilling:connectors:run','#','system','2026-11-14 12:02:46','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7162,'连接器导出',7105,3,'#','','F','1','1','drilling:connectors:export','#','system','2026-11-14 12:02:46','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7170,'版本记录导出',7106,1,'#','','F','1','1','drilling:versions:export','#','system','2026-11-14 12:02:46','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7901,'备份与恢复',7027,3,'/operations/backups','','C','0','1','','documentation','system','2026-11-23 01:24:21','',NULL,'');

INSERT INTO sys_menu(`menu_id`,`menu_name`,`parent_id`,`order_num`,`url`,`target`,`menu_type`,`visible`,`is_refresh`,`perms`,`icon`,`create_by`,`create_time`,`update_by`,`update_time`,`remark`) VALUES(7902,'首页',0,0,'/index','','C','0','1','','dashboard','system','2026-11-23 01:24:21','',NULL,'');

INSERT INTO sys_role_menu(role_id,menu_id) SELECT 1,menu_id FROM sys_menu;
