-- 运行故障不属于业务报警，不进入报警记录。
-- 清理历史上由任务/模型失败同步生成的报警及其通知；防碰风险、连接异常和数据质量记录保留。
DELETE r
  FROM drilling_alarm_notification_read r
  JOIN drilling_alarm_notification n ON n.notification_id=r.notification_id
  JOIN drilling_alarm a ON a.alarm_id=n.alarm_id
 WHERE a.alarm_code IN ('TASK_FAILURE','MODEL_FAILURE');

DELETE n
  FROM drilling_alarm_notification n
  JOIN drilling_alarm a ON a.alarm_id=n.alarm_id
 WHERE a.alarm_code IN ('TASK_FAILURE','MODEL_FAILURE');

DELETE o
  FROM drilling_center_origin o
 WHERE o.origin_type='ALARM'
   AND EXISTS (
       SELECT 1 FROM drilling_alarm a
        WHERE a.alarm_id=o.resource_id
          AND a.alarm_code IN ('TASK_FAILURE','MODEL_FAILURE'));

DELETE FROM drilling_alarm
 WHERE alarm_code IN ('TASK_FAILURE','MODEL_FAILURE');

INSERT IGNORE INTO drilling_schema_version(version_code,script_name,status,applied_by,notes)
VALUES('V75','V75__drop_runtime_fault_alarms.sql','APPLIED','application','运行故障不保存为报警；清理历史任务/模型失败报警及通知');
