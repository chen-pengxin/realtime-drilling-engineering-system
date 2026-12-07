package com.ruoyi.web.controller.drilling;

import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;

/** Alarm state belongs to a directed bore pair and neighbor trajectory category. */
final class CollisionAlarmWriter {
  private CollisionAlarmWriter() {}

  static void initialize(JdbcTemplate db){
    db.execute("CREATE TABLE IF NOT EXISTS drilling_alarm_reference_guard (well_group_id BIGINT NOT NULL,wellbore_id BIGINT NOT NULL,PRIMARY KEY(well_group_id,wellbore_id),FOREIGN KEY(well_group_id) REFERENCES drilling_well_group(well_group_id) ON DELETE CASCADE,FOREIGN KEY(wellbore_id) REFERENCES drilling_wellbore(wellbore_id) ON DELETE CASCADE) ENGINE=InnoDB");
  }
  static void lockReference(JdbcTemplate db,Object field,Object bore){
    // Directed alarm transitions share only their reference guard. Never
    // upgrade trajectory read locks on every well in the engineering field.
    db.update("INSERT INTO drilling_alarm_reference_guard(well_group_id,wellbore_id) VALUES(?,?) ON DUPLICATE KEY UPDATE wellbore_id=VALUES(wellbore_id)",field,bore);
  }

  static void resolveScreened(
      JdbcTemplate db,
      Long field,
      Long task,
      Long neighborSurveyVersion,
      String code,
      String rules,
      double safeDistanceLowerBound) {
    var scopes = db.queryForList(
        "SELECT t.reference_well_id,ref.wellbore_id AS reference_bore,other.wellbore_id AS neighbor_bore,other.trajectory_kind AS neighbor_kind "
            + "FROM anti_collision_task t JOIN drilling_trajectory_version ref ON ref.survey_version_id=t.reference_survey_version_id "
            + "JOIN drilling_trajectory_version other ON other.survey_version_id=? WHERE t.task_id=? AND t.well_group_id=?",
        neighborSurveyVersion, task, field);
    if (scopes.isEmpty()) return;
    var scope = scopes.get(0);
    Object referenceBore = scope.get("reference_bore"), neighborBore = scope.get("neighbor_bore");
    Object neighborKind = scope.get("neighbor_kind");
    code = notificationCode(code, neighborKind);
    lockReference(db,field,referenceBore);
    var active = db.queryForList(
        "SELECT alarm_id,current_level FROM drilling_alarm WHERE well_group_id=? AND reference_wellbore_id=? AND neighbor_wellbore_id=? AND neighbor_trajectory_kind=? AND (alarm_code=? OR (?='ANTI_COLLISION_RISK' AND alarm_code='ANTI_COLLISION_RED')) AND status IN ('OPEN','ACKNOWLEDGED') ORDER BY alarm_id DESC LIMIT 1 FOR UPDATE",
        field, referenceBore, neighborBore, neighborKind, code, code);
    if (active.isEmpty()) return;

    Long alarmId = AutomationInputs.id(active.get(0).get("alarm_id"));
    Object previous = active.get(0).get("current_level");
    String message = ("DESIGN_COLLISION_NOTICE".equals(code)?"设计井眼 ":"PREDICTED_COLLISION".equals(code)?"预测井眼 ":"实钻井眼 ") + referenceBore + " 与邻井眼 " + neighborBore
        + " 已通过安全粗筛，中心距下界 " + safeDistanceLowerBound + " m，原风险已解除";
    db.update(
        "UPDATE drilling_alarm SET previous_level=current_level,current_level='BLUE',status='RESOLVED',task_id=?,message=?,rule_snapshot_json=?,resolved_by='system',resolved_at=CURRENT_TIMESTAMP WHERE alarm_id=?",
        task, message, rules, alarmId);
    AlarmNotifications.record(db, field, alarmId, previous, "BLUE",
        "DESIGN_COLLISION_NOTICE".equals(code)?"DESIGN":"PREDICTED_COLLISION".equals(code) ? "PREDICTED" : "ACTUAL");
  }

  static void write(JdbcTemplate db,Long field,Long task,Long result,Long well,Long neighbor,
      String risk,double distance,String rules,String code,String actor,boolean escalateOnly){
    var scope=db.queryForMap("SELECT ref.wellbore_id AS reference_bore,other.wellbore_id AS neighbor_bore,other.trajectory_kind AS neighbor_kind "
      +"FROM anti_collision_task t JOIN anti_collision_result r ON r.task_id=t.task_id "
      +"JOIN drilling_trajectory_version ref ON ref.survey_version_id=t.reference_survey_version_id "
      +"JOIN drilling_trajectory_version other ON other.survey_version_id=CAST(JSON_UNQUOTE(JSON_EXTRACT(r.result_json,'$.neighbor_survey_version_id')) AS UNSIGNED) "
      +"WHERE t.task_id=? AND r.result_id=? AND t.well_group_id=?",task,result,field);
    Object refBore=scope.get("reference_bore"),otherBore=scope.get("neighbor_bore"),kind=scope.get("neighbor_kind");
    code=notificationCode(code,kind);
    lockReference(db,field,refBore);
    var latest=db.queryForList("SELECT alarm_id,current_level,status FROM drilling_alarm WHERE well_group_id=? AND reference_wellbore_id=? AND neighbor_wellbore_id=? AND neighbor_trajectory_kind=? AND (alarm_code=? OR (?='ANTI_COLLISION_RISK' AND alarm_code='ANTI_COLLISION_RED')) ORDER BY alarm_id DESC LIMIT 1 FOR UPDATE",field,refBore,otherBore,kind,code,code);
    var active=db.queryForList("SELECT alarm_id,current_level,status FROM drilling_alarm WHERE well_group_id=? AND reference_wellbore_id=? AND neighbor_wellbore_id=? AND neighbor_trajectory_kind=? AND (alarm_code=? OR (?='ANTI_COLLISION_RISK' AND alarm_code='ANTI_COLLISION_RED')) AND status IN ('OPEN','ACKNOWLEDGED') ORDER BY alarm_id DESC LIMIT 1 FOR UPDATE",field,refBore,otherBore,kind,code,code);
    Object previous=latest.isEmpty()?null:latest.get(0).get("current_level");
    String source=code.equals("DESIGN_COLLISION_NOTICE")?"DESIGN":code.equals("PREDICTED_COLLISION")?"PREDICTED":"ACTUAL";
    String message=description(code,distance);
    var interval=SourceRegistryController.obj(rules);
    if(source.equals("PREDICTED")&&interval.get("alarm_position")!=null)message+="；评价范围："+switch(interval.get("alarm_position").toString()){case "BIT"->"延拓钻头位置";case "NC"->"未来 Nc 位置";case "NP"->"未来 Np 位置";default->"测点位置";};
    if(escalateOnly&&AutomationPolicy.rank(risk)<=AutomationPolicy.rank(previous))return;
    if("BLUE".equals(risk)){
      if(!active.isEmpty()){
        Long id=AutomationInputs.id(active.get(0).get("alarm_id"));Object old=active.get(0).get("current_level");
        db.update("UPDATE drilling_alarm SET previous_level=current_level,current_level='BLUE',status='RESOLVED',task_id=?,result_id=?,message=?,rule_snapshot_json=?,resolved_by='system',resolved_at=CURRENT_TIMESTAMP WHERE alarm_id=?",task,result,message+"；风险已解除",rules,id);
        AlarmNotifications.record(db,field,id,old,"BLUE",source);
      }return;
    }
    if(!active.isEmpty()&&risk.equals(active.get(0).get("current_level"))){
      db.update("UPDATE drilling_alarm SET task_id=?,result_id=?,message=?,rule_snapshot_json=? WHERE alarm_id=?",task,result,message,rules,active.get(0).get("alarm_id"));return;
    }
    if(!active.isEmpty()){
      previous=active.get(0).get("current_level");
      db.update("UPDATE drilling_alarm SET status='RESOLVED',resolved_by='system',resolved_at=CURRENT_TIMESTAMP WHERE alarm_id=?",active.get(0).get("alarm_id"));
    }
    db.update("INSERT INTO drilling_alarm(well_group_id,task_id,result_id,well_id,alarm_code,previous_level,current_level,status,message,rule_snapshot_json,create_by,reference_wellbore_id,neighbor_wellbore_id,neighbor_trajectory_kind) VALUES(?,?,?,?,?,?,?,'OPEN',?,?,?,?,?,?)",field,task,result,well,code,previous,risk,message,rules,actor,refBore,otherBore,kind);
    Long id=db.queryForObject("SELECT LAST_INSERT_ID()",Long.class);
    AlarmNotifications.record(db,field,id,previous,risk,source);
  }

  static String description(String code,double distance){
    return ("DESIGN_COLLISION_NOTICE".equals(code)?"设计轨迹防碰提示":"PREDICTED_COLLISION".equals(code)?"预测轨迹防碰提示":"实钻轨迹防碰报警")+"；最小中心距 "+String.format(Locale.ROOT,"%.2f",distance)+" m";
  }

  static String notificationCode(String code,Object neighborKind){
    return Set.of("ANTI_COLLISION_RISK","ANTI_COLLISION_RED").contains(code)
        && !"ACTUAL".equals(String.valueOf(neighborKind)) ? "DESIGN_COLLISION_NOTICE" : code;
  }
}
