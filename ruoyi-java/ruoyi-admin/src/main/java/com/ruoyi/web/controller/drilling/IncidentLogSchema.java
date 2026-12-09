package com.ruoyi.web.controller.drilling;

import org.springframework.jdbc.core.JdbcTemplate;

/** Separate engineering risk records from connector and input-data diagnostics. */
final class IncidentLogSchema {
  static void migrate(JdbcTemplate db) {
    if(db.queryForObject("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name='drilling_data_quality_issue'",Integer.class)==0)return;
    add(db,"drilling_data_quality_issue","issue_category","VARCHAR(16) NOT NULL DEFAULT 'DATA'");
    add(db,"drilling_data_quality_issue","issue_message","VARCHAR(1000) NULL");
    add(db,"drilling_data_quality_issue","issue_detail","TEXT NULL");
    add(db,"drilling_data_quality_issue","processing_action","VARCHAR(1000) NULL");
    add(db,"drilling_data_quality_issue","wellbore_id","BIGINT NULL");
    add(db,"drilling_data_quality_issue","connector_id","BIGINT NULL");
    add(db,"drilling_alarm","popup_requested","BOOLEAN NOT NULL DEFAULT FALSE");
    add(db,"drilling_alarm","sound_requested","BOOLEAN NOT NULL DEFAULT FALSE");
    add(db,"drilling_alarm","replanning_job_id","BIGINT NULL");
    add(db,"drilling_alarm","data_source","VARCHAR(1000) NULL");
    if(db.queryForObject("SELECT COUNT(*) FROM drilling_schema_version WHERE version_code='V102_INCIDENT_LOGS' AND status='APPLIED'",Integer.class)>0)return;
    db.update("UPDATE drilling_data_quality_issue i LEFT JOIN drilling_trajectory_version v ON v.survey_version_id=i.survey_version_id SET i.wellbore_id=v.wellbore_id,i.issue_message=CONCAT('数据异常：',i.issue_type),i.issue_detail=COALESCE(JSON_UNQUOTE(JSON_EXTRACT(i.raw_json,'$.reason')),i.issue_type) WHERE i.issue_message IS NULL");
    // A quality alarm referring to an existing issue is only a duplicate. Connector-only
    // history becomes an issue record, preserving its timestamp and status.
    for(var alarm:db.queryForList("SELECT * FROM drilling_alarm WHERE alarm_code IN ('DATA_QUALITY','CONNECTION_FAILURE') ORDER BY alarm_id")){
      var rule=SourceRegistryController.obj(alarm.get("rule_snapshot_json"));Object issue=rule.get("issue_id");
      boolean exists=issue!=null&&db.queryForObject("SELECT COUNT(*) FROM drilling_data_quality_issue WHERE issue_id=?",Integer.class,issue)>0;
      if(!exists){boolean connector="CONNECTION_FAILURE".equals(alarm.get("alarm_code"));
        db.update("INSERT INTO drilling_data_quality_issue(well_group_id,well_id,wellbore_id,connector_id,issue_category,issue_type,issue_message,issue_detail,severity,status,raw_json,create_by,create_time,resolved_by,resolved_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",alarm.get("well_group_id"),alarm.get("well_id"),alarm.get("reference_wellbore_id"),rule.get("connector_id"),connector?"CONNECTOR":"DATA",alarm.get("alarm_code"),alarm.get("message"),alarm.get("message"),"WARNING","RESOLVED".equals(alarm.get("status"))?"RESOLVED":"ISOLATED",alarm.get("rule_snapshot_json"),alarm.get("create_by"),alarm.get("create_time"),alarm.get("resolved_by"),alarm.get("resolved_at"));
      }
      db.update("DELETE r FROM drilling_alarm_notification_read r JOIN drilling_alarm_notification n ON n.notification_id=r.notification_id WHERE n.alarm_id=?",alarm.get("alarm_id"));
      db.update("DELETE FROM drilling_alarm_notification WHERE alarm_id=?",alarm.get("alarm_id"));
      db.update("DELETE FROM drilling_center_origin WHERE origin_type='ALARM' AND resource_id=?",alarm.get("alarm_id"));
      db.update("DELETE FROM drilling_alarm WHERE alarm_id=?",alarm.get("alarm_id"));
    }
    // Historical actions are unknown: do not claim that a particular repair was performed.
    db.update("INSERT INTO drilling_schema_version(version_code,script_name,status,applied_by,notes) VALUES('V102_INCIDENT_LOGS','IncidentLogSchema','APPLIED','application','工程风险与接入异常分离；记录系统处理措施和触发动作')");
  }
  private static void add(JdbcTemplate db,String table,String column,String ddl){
    if(db.queryForObject("SELECT COUNT(*) FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name=? AND column_name=?",Integer.class,table,column)==0)db.execute("ALTER TABLE "+table+" ADD COLUMN "+column+" "+ddl);
  }
}
