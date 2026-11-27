CREATE TABLE IF NOT EXISTS drilling_automation_event (
 event_id BIGINT PRIMARY KEY AUTO_INCREMENT,
 field_id BIGINT NOT NULL, wellbore_id BIGINT NOT NULL, survey_version_id BIGINT NOT NULL,
 trajectory_kind VARCHAR(16) NOT NULL, event_key VARCHAR(128) NOT NULL, dispatched BOOLEAN NOT NULL DEFAULT FALSE,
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
