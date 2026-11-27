package com.ruoyi.web.controller.drilling;

import org.springframework.jdbc.core.JdbcTemplate;

/** Additive upgrades; original files, trajectories and alarm history remain intact. */
final class AutomationSchema {
  private AutomationSchema() {}
  static void upgrade(JdbcTemplate db) {
    db.update("INSERT IGNORE INTO drilling_realtime_event_identity(field_id,well_id,source_name,event_key) SELECT DISTINCT field_id,well_id,source_name,event_key FROM drilling_realtime_ingest_event WHERE field_id IS NOT NULL");
    column(db,"drilling_automation_event","event_type","VARCHAR(24) NOT NULL DEFAULT 'VERSION_CHANGED'");
    column(db,"drilling_automation_scope","relations_hash","CHAR(64) NOT NULL DEFAULT ''");
    column(db,"drilling_alarm","reference_wellbore_id","BIGINT NULL");
    column(db,"drilling_alarm","neighbor_wellbore_id","BIGINT NULL");
    column(db,"drilling_alarm","neighbor_trajectory_kind","VARCHAR(16) NULL");
    if(db.queryForObject("SELECT COUNT(*) FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='drilling_alarm' AND INDEX_NAME='ix_alarm_bore_pair'",Integer.class)==0)
      db.execute("CREATE INDEX ix_alarm_bore_pair ON drilling_alarm(field_id,reference_wellbore_id,neighbor_wellbore_id,neighbor_trajectory_kind,alarm_code,alarm_id)");
    db.update("UPDATE drilling_alarm a JOIN anti_collision_task task ON task.task_id=a.task_id "
      +"JOIN anti_collision_result result ON result.result_id=a.result_id "
      +"JOIN drilling_trajectory_version ref ON ref.survey_version_id=task.reference_survey_version_id "
      +"JOIN drilling_trajectory_version neighbor ON neighbor.survey_version_id=CAST(JSON_UNQUOTE(JSON_EXTRACT(result.result_json,'$.neighbor_survey_version_id')) AS UNSIGNED) "
      +"SET a.reference_wellbore_id=ref.wellbore_id,a.neighbor_wellbore_id=neighbor.wellbore_id,a.neighbor_trajectory_kind=neighbor.trajectory_kind "
      +"WHERE a.reference_wellbore_id IS NULL AND JSON_VALID(result.result_json)");
  }
  private static void column(JdbcTemplate db,String table,String name,String definition){
    if(db.queryForObject("SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=? AND COLUMN_NAME=?",Integer.class,table,name)==0)
      db.execute("ALTER TABLE "+table+" ADD COLUMN "+name+" "+definition);
  }
}
