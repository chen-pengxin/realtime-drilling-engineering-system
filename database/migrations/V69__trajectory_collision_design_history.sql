-- Preserve a separate, queryable snapshot for the anti-collision design
-- produced by each replanning run. The full result remains in trajectory_plan
-- as well; this table makes history retrieval explicit and independent of the
-- current workspace.
CREATE TABLE IF NOT EXISTS trajectory_plan_collision_design (
    design_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    plan_id BIGINT NOT NULL,
    field_id BIGINT NOT NULL,
    well_id BIGINT NOT NULL,
    reference_survey_version_id BIGINT NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'NO_EVALUATION',
    result_json JSON NOT NULL,
    create_by VARCHAR(64) NULL,
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uk_plan_collision_design (plan_id),
    KEY idx_collision_design_field (field_id, create_time),
    CONSTRAINT fk_collision_design_plan FOREIGN KEY (plan_id) REFERENCES trajectory_plan(plan_id),
    CONSTRAINT fk_collision_design_field FOREIGN KEY (field_id) REFERENCES drilling_field(field_id),
    CONSTRAINT fk_collision_design_well FOREIGN KEY (well_id) REFERENCES drilling_well(well_id),
    CONSTRAINT fk_collision_design_survey FOREIGN KEY (reference_survey_version_id) REFERENCES drilling_survey_version(survey_version_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT IGNORE INTO drilling_schema_version(version_code, script_name, status, applied_by, notes)
VALUES ('V69', 'V69__trajectory_collision_design_history.sql', 'APPLIED', 'application', '保存再规划防碰设计历史快照');

