CREATE TABLE IF NOT EXISTS drilling_automation_event (
 event_id BIGINT PRIMARY KEY AUTO_INCREMENT,
 field_id BIGINT NOT NULL, wellbore_id BIGINT NOT NULL, survey_version_id BIGINT NOT NULL,
 trajectory_kind VARCHAR(16) NOT NULL, event_key VARCHAR(128) NOT NULL, dispatched BOOLEAN NOT NULL DEFAULT FALSE,
 timing_json LONGTEXT NULL,
 created_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
 UNIQUE KEY uq_automation_event(event_key,field_id), KEY ix_automation_event_field(field_id,event_id)
);
CREATE TABLE IF NOT EXISTS drilling_automation_job (
 job_id BIGINT PRIMARY KEY AUTO_INCREMENT, event_id BIGINT NOT NULL,
 field_id BIGINT NOT NULL, wellbore_id BIGINT NOT NULL,
 stage VARCHAR(32) NOT NULL, status VARCHAR(32) NOT NULL DEFAULT 'QUEUED',
 attempts INT NOT NULL DEFAULT 0, owner VARCHAR(64), lease_until TIMESTAMP(3) NULL,
 available_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
 input_json LONGTEXT, result_json LONGTEXT, error_message VARCHAR(2000),
 created_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3), started_at TIMESTAMP(3) NULL,
 finished_at TIMESTAMP(3) NULL,
 UNIQUE KEY uq_automation_job(event_id,wellbore_id,stage),
 KEY ix_automation_claim(status,available_at,job_id), KEY ix_automation_lease(status,lease_until)
);
CREATE TABLE IF NOT EXISTS drilling_automation_cursor (
 consumer VARCHAR(64) PRIMARY KEY, event_id BIGINT NOT NULL DEFAULT 0
);
INSERT IGNORE INTO drilling_automation_cursor(consumer,event_id) VALUES('closed-loop',0);
CREATE TABLE IF NOT EXISTS drilling_automation_approval (
 field_id BIGINT PRIMARY KEY, policy_hash CHAR(64) NOT NULL, profiles_json LONGTEXT NOT NULL, approved_by VARCHAR(64) NOT NULL,
 approved_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
);

CREATE TABLE IF NOT EXISTS drilling_automation_scope (
 field_id BIGINT PRIMARY KEY, scope_hash CHAR(64) NOT NULL,
 updated_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3)
);

CREATE TABLE IF NOT EXISTS drilling_trajectory_provenance (
 survey_version_id BIGINT PRIMARY KEY, parent_version_id BIGINT NOT NULL, root_version_id BIGINT NOT NULL,
 provenance_kind VARCHAR(24) NOT NULL, source_key VARCHAR(255) NOT NULL,
 accepted_events INT NOT NULL DEFAULT 0, confirmed_by VARCHAR(64) NOT NULL,
 confirmed_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
);
CREATE TABLE IF NOT EXISTS drilling_realtime_event_identity (
 field_id BIGINT NOT NULL, well_id BIGINT NOT NULL, source_name VARCHAR(255) NOT NULL,
 event_key CHAR(64) NOT NULL, PRIMARY KEY(field_id,well_id,source_name,event_key)
);
CREATE TABLE IF NOT EXISTS drilling_alarm_notification (
 notification_id BIGINT PRIMARY KEY AUTO_INCREMENT, alarm_id BIGINT NOT NULL, field_id BIGINT NOT NULL,
 transition_type VARCHAR(16) NOT NULL, eligible BOOLEAN NOT NULL DEFAULT TRUE,
 payload_json LONGTEXT NOT NULL, created_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
 KEY ix_alarm_notification_field(field_id,notification_id)
);
CREATE TABLE IF NOT EXISTS drilling_alarm_notification_read (
 notification_id BIGINT NOT NULL, user_id BIGINT NOT NULL,
 read_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3), PRIMARY KEY(user_id,notification_id)
);
CREATE TABLE IF NOT EXISTS drilling_automation_trigger_state (
 field_id BIGINT NOT NULL, wellbore_id BIGINT NOT NULL, stage VARCHAR(32) NOT NULL,
 source_key VARCHAR(24) NOT NULL DEFAULT '', survey_version_id BIGINT NULL,
 last_md DOUBLE NULL, station_count INT NOT NULL DEFAULT 0, last_fired_at TIMESTAMP(3) NULL,
 high_count INT NOT NULL DEFAULT 0, last_level VARCHAR(16), config_version BIGINT NULL,
 triggered BOOLEAN NOT NULL DEFAULT FALSE, scope_hash CHAR(64),
 PRIMARY KEY(field_id,wellbore_id,stage,source_key)
);
CREATE TABLE IF NOT EXISTS drilling_automation_pending (
 field_id BIGINT NOT NULL, wellbore_id BIGINT NOT NULL, event_id BIGINT NOT NULL,
 event_type VARCHAR(24) NOT NULL, first_seen_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
 PRIMARY KEY(field_id,wellbore_id)
);
