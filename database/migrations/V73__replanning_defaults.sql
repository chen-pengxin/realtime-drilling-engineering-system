-- Publish corrected project-wide replanning defaults while retaining the
-- previous immutable engineering snapshots for rollback.
INSERT INTO drilling_engineering_config(algorithm_defaults_json,create_by)
SELECT JSON_SET(c.algorithm_defaults_json,
  '$.planning.solver','ALL',
  '$.planning.nativeOptions.trajectory_mode','arc-straight',
  '$.planning.nativeOptions.n_segments',3,
  '$.planning.nativeOptions.arc_segment_model','minimum_curvature',
  '$.planning.scenarios.BUILD.solver','ALL',
  '$.planning.scenarios.BUILD.nativeOptions.trajectory_mode','arc-straight',
  '$.planning.scenarios.BUILD.nativeOptions.n_segments',3,
  '$.planning.scenarios.BUILD.nativeOptions.arc_segment_model','minimum_curvature',
  '$.planning.scenarios.DROP.solver','ALL',
  '$.planning.scenarios.DROP.nativeOptions.trajectory_mode','arc-straight',
  '$.planning.scenarios.DROP.nativeOptions.n_segments',3,
  '$.planning.scenarios.DROP.nativeOptions.arc_segment_model','minimum_curvature',
  '$.planning.scenarios.TURN.solver','ALL',
  '$.planning.scenarios.TURN.nativeOptions.trajectory_mode','arc-straight',
  '$.planning.scenarios.TURN.nativeOptions.n_segments',3,
  '$.planning.scenarios.TURN.nativeOptions.arc_segment_model','minimum_curvature',
  '$.planning.scenarios.HOLD.solver','ALL',
  '$.planning.scenarios.HOLD.nativeOptions.trajectory_mode','arc-straight',
  '$.planning.scenarios.HOLD.nativeOptions.n_segments',3,
  '$.planning.scenarios.HOLD.nativeOptions.arc_segment_model','minimum_curvature',
  '$.planning.scenarios.OBSTACLE.solver','ALL',
  '$.planning.scenarios.OBSTACLE.nativeOptions.trajectory_mode','arc-straight',
  '$.planning.scenarios.OBSTACLE.nativeOptions.n_segments',3,
  '$.planning.scenarios.OBSTACLE.nativeOptions.arc_segment_model','minimum_curvature'),
  'replanning-defaults-v73'
FROM (SELECT algorithm_defaults_json FROM drilling_engineering_config ORDER BY config_version DESC LIMIT 1) c
WHERE NOT EXISTS (SELECT 1 FROM drilling_schema_version WHERE version_code='V73');

INSERT IGNORE INTO drilling_schema_version(version_code,script_name,status,applied_by,notes)
VALUES('V73','V73__replanning_defaults.sql','APPLIED','application','当前默认全部并行、圆弧—直线三段式、最小曲率法');
