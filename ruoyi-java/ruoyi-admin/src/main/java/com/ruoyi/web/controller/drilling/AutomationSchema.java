package com.ruoyi.web.controller.drilling;

import org.springframework.jdbc.core.JdbcTemplate;

/** Additive upgrades; original files, trajectories and alarm history remain intact. */
final class AutomationSchema {
  private AutomationSchema() {}
  static void upgrade(JdbcTemplate db) {
    if(db.queryForObject("SELECT COUNT(*) FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='drilling_realtime_ingest_event' AND INDEX_NAME='ix_realtime_source_event'",Integer.class)==0)
      db.execute("CREATE INDEX ix_realtime_source_event ON drilling_realtime_ingest_event(well_group_id,well_id,source_name,event_key)");
    // The engineering-confirmation gate has been removed. Recheck waiting
    // inputs through the normal version, quality and configuration guards.
    db.update("UPDATE drilling_automation_job SET status='QUEUED',owner=NULL,lease_until=NULL,available_at=CURRENT_TIMESTAMP(3),attempts=0,error_message=NULL,finished_at=NULL WHERE status='WAITING_CONFIGURATION'");
    db.update("INSERT IGNORE INTO drilling_realtime_event_identity(well_group_id,well_id,source_name,event_key) SELECT DISTINCT well_group_id,well_id,source_name,event_key FROM drilling_realtime_ingest_event WHERE well_group_id IS NOT NULL");
    column(db,"drilling_automation_event","event_type","VARCHAR(24) NOT NULL DEFAULT 'VERSION_CHANGED'");
    column(db,"drilling_automation_event","timing_json","LONGTEXT NULL");
    column(db,"drilling_automation_scope","relations_hash","CHAR(64) NOT NULL DEFAULT ''");
    if(db.queryForObject("SELECT COUNT(*) FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='drilling_automation_job' AND INDEX_NAME='ix_automation_stage_event'",Integer.class)==0)
      db.execute("CREATE INDEX ix_automation_stage_event ON drilling_automation_job(well_group_id,wellbore_id,stage,event_id,status)");
    if(db.queryForObject("SELECT COUNT(*) FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='drilling_automation_job' AND INDEX_NAME='ix_automation_bore_history'",Integer.class)==0)
      db.execute("CREATE INDEX ix_automation_bore_history ON drilling_automation_job(well_group_id,wellbore_id,job_id)");
    if(db.queryForObject("SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='anti_collision_task' AND COLUMN_NAME='trajectory_scope'",Integer.class)==0){
      column(db,"anti_collision_task","trajectory_scope","VARCHAR(16) NOT NULL DEFAULT 'ACTUAL'");
      db.update("UPDATE anti_collision_task t JOIN drilling_automation_job j ON j.job_id=CAST(JSON_UNQUOTE(JSON_EXTRACT(t.result_summary_json,'$.automation_job_id')) AS UNSIGNED) SET t.trajectory_scope='PREDICTED' WHERE j.stage IN ('PREDICTED_COLLISION','REPLANNING_ASSESSMENT') AND JSON_VALID(t.result_summary_json)");
    }
    if(db.queryForObject("SELECT COUNT(*) FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='anti_collision_task' AND INDEX_NAME='ix_collision_reference_scope'",Integer.class)==0)
      db.execute("CREATE INDEX ix_collision_reference_scope ON anti_collision_task(well_group_id,reference_survey_version_id,trajectory_scope,task_id)");
    column(db,"drilling_alarm","reference_wellbore_id","BIGINT NULL");
    column(db,"drilling_alarm","neighbor_wellbore_id","BIGINT NULL");
    column(db,"drilling_alarm","neighbor_trajectory_kind","VARCHAR(16) NULL");
    if(db.queryForObject("SELECT COUNT(*) FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='drilling_alarm' AND INDEX_NAME='ix_alarm_bore_pair'",Integer.class)==0)
      db.execute("CREATE INDEX ix_alarm_bore_pair ON drilling_alarm(well_group_id,reference_wellbore_id,neighbor_wellbore_id,neighbor_trajectory_kind,alarm_code,alarm_id)");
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
