-- Publish the deterministic project-wide replanning defaults.
-- EngineeringConfigService also runs the idempotent copy embedded in
-- drilling/engineering-config.sql during application startup.
INSERT INTO drilling_engineering_config(algorithm_defaults_json,create_by)
SELECT JSON_SET(c.algorithm_defaults_json,
  '$.planning.solver','ALL',
  '$.planning.nativeOptions.trajectory_mode','arc-straight',
  '$.planning.nativeOptions.n_segments',3,
  '$.planning.nativeOptions.arc_segment_model','minimum_curvature',
  '$.planning.taskTimeoutSeconds',30,
  '$.planning.realtimeBudgetSeconds',30,
  '$.planning.realtimeExecutionTimeoutSeconds',30,
  '$.planning.scenarios.BUILD.solver','ALL',
  '$.planning.scenarios.BUILD.nativeOptions.trajectory_mode','arc-straight',
  '$.planning.scenarios.BUILD.nativeOptions.n_segments',3,
  '$.planning.scenarios.BUILD.nativeOptions.arc_segment_model','minimum_curvature',
  '$.planning.scenarios.BUILD.realtimeBudgetSeconds',30,
  '$.planning.scenarios.DROP.solver','ALL',
  '$.planning.scenarios.DROP.nativeOptions.trajectory_mode','arc-straight',
  '$.planning.scenarios.DROP.nativeOptions.n_segments',3,
  '$.planning.scenarios.DROP.nativeOptions.arc_segment_model','minimum_curvature',
  '$.planning.scenarios.DROP.realtimeBudgetSeconds',30,
  '$.planning.scenarios.TURN.solver','ALL',
  '$.planning.scenarios.TURN.nativeOptions.trajectory_mode','arc-straight',
  '$.planning.scenarios.TURN.nativeOptions.n_segments',3,
  '$.planning.scenarios.TURN.nativeOptions.arc_segment_model','minimum_curvature',
  '$.planning.scenarios.TURN.realtimeBudgetSeconds',30,
  '$.planning.scenarios.HOLD.solver','ALL',
  '$.planning.scenarios.HOLD.nativeOptions.trajectory_mode','arc-straight',
  '$.planning.scenarios.HOLD.nativeOptions.n_segments',3,
  '$.planning.scenarios.HOLD.nativeOptions.arc_segment_model','minimum_curvature',
  '$.planning.scenarios.HOLD.realtimeBudgetSeconds',30,
  '$.planning.scenarios.OBSTACLE.solver','ALL',
  '$.planning.scenarios.OBSTACLE.nativeOptions.trajectory_mode','arc-straight',
  '$.planning.scenarios.OBSTACLE.nativeOptions.n_segments',3,
  '$.planning.scenarios.OBSTACLE.nativeOptions.arc_segment_model','minimum_curvature',
  '$.planning.scenarios.OBSTACLE.realtimeBudgetSeconds',30),
  'replanning-defaults-v74'
FROM (SELECT algorithm_defaults_json FROM drilling_engineering_config ORDER BY config_version DESC LIMIT 1) c
WHERE NOT EXISTS (SELECT 1 FROM drilling_schema_version WHERE version_code='V74')
  AND (
    COALESCE(JSON_UNQUOTE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.solver')),'')<>'ALL'
    OR COALESCE(JSON_UNQUOTE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.nativeOptions.trajectory_mode')),'')<>'arc-straight'
    OR COALESCE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.nativeOptions.n_segments'),0)<>3
    OR COALESCE(JSON_UNQUOTE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.nativeOptions.arc_segment_model')),'')<>'minimum_curvature'
    OR COALESCE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.realtimeBudgetSeconds'),0)<>30
    OR COALESCE(JSON_UNQUOTE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.BUILD.nativeOptions.arc_segment_model')),'')<>'minimum_curvature'
    OR COALESCE(JSON_UNQUOTE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.DROP.nativeOptions.arc_segment_model')),'')<>'minimum_curvature'
    OR COALESCE(JSON_UNQUOTE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.TURN.nativeOptions.arc_segment_model')),'')<>'minimum_curvature'
    OR COALESCE(JSON_UNQUOTE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.HOLD.nativeOptions.arc_segment_model')),'')<>'minimum_curvature'
    OR COALESCE(JSON_UNQUOTE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.OBSTACLE.nativeOptions.arc_segment_model')),'')<>'minimum_curvature'
    OR COALESCE(JSON_UNQUOTE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.BUILD.solver')),'')<>'ALL'
    OR COALESCE(JSON_UNQUOTE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.DROP.solver')),'')<>'ALL'
    OR COALESCE(JSON_UNQUOTE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.TURN.solver')),'')<>'ALL'
    OR COALESCE(JSON_UNQUOTE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.HOLD.solver')),'')<>'ALL'
    OR COALESCE(JSON_UNQUOTE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.OBSTACLE.solver')),'')<>'ALL'
    OR COALESCE(JSON_UNQUOTE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.BUILD.nativeOptions.trajectory_mode')),'')<>'arc-straight'
    OR COALESCE(JSON_UNQUOTE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.DROP.nativeOptions.trajectory_mode')),'')<>'arc-straight'
    OR COALESCE(JSON_UNQUOTE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.TURN.nativeOptions.trajectory_mode')),'')<>'arc-straight'
    OR COALESCE(JSON_UNQUOTE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.HOLD.nativeOptions.trajectory_mode')),'')<>'arc-straight'
    OR COALESCE(JSON_UNQUOTE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.OBSTACLE.nativeOptions.trajectory_mode')),'')<>'arc-straight'
    OR COALESCE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.BUILD.nativeOptions.n_segments'),0)<>3
    OR COALESCE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.DROP.nativeOptions.n_segments'),0)<>3
    OR COALESCE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.TURN.nativeOptions.n_segments'),0)<>3
    OR COALESCE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.HOLD.nativeOptions.n_segments'),0)<>3
    OR COALESCE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.OBSTACLE.nativeOptions.n_segments'),0)<>3
    OR COALESCE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.BUILD.realtimeBudgetSeconds'),0)<>30
    OR COALESCE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.DROP.realtimeBudgetSeconds'),0)<>30
    OR COALESCE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.TURN.realtimeBudgetSeconds'),0)<>30
    OR COALESCE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.HOLD.realtimeBudgetSeconds'),0)<>30
    OR COALESCE(JSON_EXTRACT(c.algorithm_defaults_json,'$.planning.scenarios.OBSTACLE.realtimeBudgetSeconds'),0)<>30
  );

INSERT IGNORE INTO drilling_schema_version(version_code,script_name,status,applied_by,notes)
VALUES('V74','V74__repair_replanning_defaults.sql','APPLIED','application','修复当前默认全部并行、圆弧—直线三段式、最小曲率法及30秒最长等待');
