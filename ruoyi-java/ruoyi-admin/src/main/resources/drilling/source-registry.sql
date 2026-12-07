-- Formal source links and business records. Parsed candidates use the expiring import buffer.
CREATE TABLE IF NOT EXISTS drilling_mwd_measurement (
 measurement_id BIGINT AUTO_INCREMENT PRIMARY KEY,source_id BIGINT NULL,source_name VARCHAR(255) NULL,
 well_group_id BIGINT NOT NULL,wellbore_id BIGINT NOT NULL,survey_version_id BIGINT NULL,
 locator VARCHAR(255) NOT NULL,source_row INT NOT NULL,record_sha256 CHAR(64) NOT NULL,
 md DOUBLE NULL,observed_at VARCHAR(64) NULL,values_json JSON NOT NULL,units_json JSON NOT NULL,
 create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE KEY uk_source_measurement(source_id,wellbore_id,record_sha256),UNIQUE KEY uk_stream_measurement(wellbore_id,source_name,record_sha256),KEY idx_measurement_bore(wellbore_id,md)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS drilling_wellbore (
 wellbore_id BIGINT AUTO_INCREMENT PRIMARY KEY, well_id BIGINT NOT NULL, parent_wellbore_id BIGINT NULL,
 wellbore_code VARCHAR(128) NOT NULL, wellbore_name VARCHAR(200) NOT NULL,
 engineering_status VARCHAR(32) NOT NULL DEFAULT 'UNPLANNED', reference_json JSON NULL,
 create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, update_time DATETIME NULL,
 UNIQUE KEY uk_wellbore(well_id,wellbore_code), FOREIGN KEY(well_id) REFERENCES drilling_well(well_id),
 FOREIGN KEY(parent_wellbore_id) REFERENCES drilling_wellbore(wellbore_id),
 CHECK(engineering_status IN ('UNPLANNED','PLANNED','DRILLING','SUSPENDED','COMPLETED','ABANDONED','UNKNOWN'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS drilling_well_group_wellbore (
 well_group_id BIGINT NOT NULL,wellbore_id BIGINT NOT NULL,purpose VARCHAR(16) NOT NULL DEFAULT 'SUBJECT',
 create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(well_group_id,wellbore_id),FOREIGN KEY(well_group_id) REFERENCES drilling_well_group(well_group_id),
 FOREIGN KEY(wellbore_id) REFERENCES drilling_wellbore(wellbore_id), CHECK(purpose IN ('SUBJECT','NEIGHBOR','REFERENCE'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS drilling_trajectory_head (
 wellbore_id BIGINT NOT NULL,trajectory_kind VARCHAR(16) NOT NULL,survey_version_id BIGINT NOT NULL,
 PRIMARY KEY(wellbore_id,trajectory_kind),FOREIGN KEY(wellbore_id) REFERENCES drilling_wellbore(wellbore_id),
 FOREIGN KEY(survey_version_id) REFERENCES drilling_trajectory_version(survey_version_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS drilling_neighbor_selection (
 well_group_id BIGINT NOT NULL,reference_wellbore_id BIGINT NOT NULL,neighbor_wellbore_id BIGINT NOT NULL,
 included BOOLEAN NOT NULL DEFAULT TRUE,version_policy VARCHAR(16) NOT NULL DEFAULT 'CURRENT_ACTUAL',pinned_version_id BIGINT NULL,
 PRIMARY KEY(well_group_id,reference_wellbore_id,neighbor_wellbore_id),
 FOREIGN KEY(well_group_id) REFERENCES drilling_well_group(well_group_id),
 FOREIGN KEY(reference_wellbore_id) REFERENCES drilling_wellbore(wellbore_id),
 FOREIGN KEY(neighbor_wellbore_id) REFERENCES drilling_wellbore(wellbore_id),
 FOREIGN KEY(pinned_version_id) REFERENCES drilling_trajectory_version(survey_version_id),
 CHECK(reference_wellbore_id<>neighbor_wellbore_id),CHECK(version_policy IN ('CURRENT_ACTUAL','CURRENT_DESIGN','PINNED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS drilling_file_source (
 source_id BIGINT AUTO_INCREMENT PRIMARY KEY,file_id BIGINT NOT NULL,well_group_id BIGINT NOT NULL,
 source_path VARCHAR(1024) NOT NULL,source_key CHAR(64) NOT NULL,source_format VARCHAR(32) NOT NULL,
 parse_status VARCHAR(32) NOT NULL,status VARCHAR(24) NOT NULL DEFAULT 'PENDING',confirmed_json JSON NULL,reviewed_by VARCHAR(64) NULL,reviewed_at DATETIME NULL,review_note VARCHAR(500) NULL,metadata_json JSON NULL,diagnostics_json JSON NULL,
 create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE KEY uk_source(well_group_id,source_key),FOREIGN KEY(file_id) REFERENCES data_file(file_id),FOREIGN KEY(well_group_id) REFERENCES drilling_well_group(well_group_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS drilling_trajectory_revision (
 survey_version_id BIGINT PRIMARY KEY,revision_type VARCHAR(16) NOT NULL,parent_version_id BIGINT NULL,
 changed_from_md DECIMAL(16,6) NULL,changed_to_md DECIMAL(16,6) NULL,summary_json JSON NULL,
 FOREIGN KEY(survey_version_id) REFERENCES drilling_trajectory_version(survey_version_id),
 FOREIGN KEY(parent_version_id) REFERENCES drilling_trajectory_version(survey_version_id),
 CHECK(revision_type IN ('FULL','INCREMENTAL','RESURVEY'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS drilling_workspace_draft (
 well_group_id BIGINT NOT NULL,user_id BIGINT NOT NULL,task_type VARCHAR(32) NOT NULL,title VARCHAR(128) NOT NULL,
 payload_json JSON NOT NULL,update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(well_group_id,user_id,task_type),FOREIGN KEY(well_group_id) REFERENCES drilling_well_group(well_group_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
