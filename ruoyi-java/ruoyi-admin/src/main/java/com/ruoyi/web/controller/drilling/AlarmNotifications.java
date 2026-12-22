package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;

/** Immutable transitions plus per-user read receipts; browser storage is not the inbox. */
final class AlarmNotifications {
  private AlarmNotifications() {}
  private static final java.util.Set<java.util.function.Consumer<Long>> listeners=new java.util.concurrent.CopyOnWriteArraySet<>();
  static void listen(java.util.function.Consumer<Long> listener){listeners.add(listener);}
  static void unlisten(java.util.function.Consumer<Long> listener){listeners.remove(listener);}
  private static void committed(Long field){
    Runnable deliver=()->listeners.forEach(listener->listener.accept(field));
    if(org.springframework.transaction.support.TransactionSynchronizationManager.isSynchronizationActive())
      org.springframework.transaction.support.TransactionSynchronizationManager.registerSynchronization(new org.springframework.transaction.support.TransactionSynchronization(){@Override public void afterCommit(){deliver.run();}});
    else deliver.run();
  }
  static void record(JdbcTemplate db,Long field,Long alarm,Object previous,String next,String source){
    var raw=db.queryForObject("SELECT algorithm_defaults_json FROM drilling_engineering_config ORDER BY config_version DESC LIMIT 1",String.class);
    var defaults=DrillingAlgorithmDefaults.merged(raw);var policy=AutomationPolicy.from(defaults);
    var payload=db.queryForMap("SELECT alarm_id,well_id,alarm_code,status,message,reference_wellbore_id,neighbor_wellbore_id,neighbor_trajectory_kind,rule_snapshot_json FROM drilling_alarm WHERE alarm_id=?",alarm);
    if(!Set.of("ANTI_COLLISION_RISK","ANTI_COLLISION_RED","PREDICTED_COLLISION","DESIGN_COLLISION_NOTICE","DEVIATION_REPLANNING").contains(String.valueOf(payload.get("alarm_code")))) return;
    var rules=SourceRegistryController.obj(payload.get("rule_snapshot_json"));payload.put("alarm_position",rules.get("alarm_position"));payload.put("alarm_end_md",rules.get("alarm_end_md"));payload.put("alarm_positions",rules.get("alarm_positions"));
    if("PREDICTED_COLLISION".equals(payload.get("alarm_code"))&&!"BLUE".equals(next))
      for(String key:List.of("measured_md","bit_md","risk_md","avoidance_md","min_sf","min_distance"))
        if(rules.get(key)!=null)payload.put(key,rules.get(key));
    payload.put("well_group_id",field);
    payload.put("evaluation_scope",source);payload.put("notification_kind","ACTUAL".equals(source)?"ALARM":"NOTICE");
    payload.put("previous_level",previous);payload.put("current_level",next);
    String transition=AutomationPolicy.transition(previous,next);payload.put("transition_type",transition);
    var prediction=SourceRegistryController.obj(defaults.get("prediction"));
    String position=Objects.toString(rules.get("alarm_position"),"MEASURED");
    String notifiedLevel=Set.of("DOWNGRADE","RESOLVED").contains(transition)?Objects.toString(previous,"BLUE"):next;
    var alarmRule=AutomationPolicy.alarmRule(policy,position,notifiedLevel);
    boolean eligible=AutomationPolicy.notify(policy,prediction,source,previous,next,position);
    boolean popup=popupRequested(eligible,alarmRule),sound=soundRequested(String.valueOf(payload.get("alarm_code")),eligible,alarmRule);
    String customMessage=Objects.toString(alarmRule.get("message"),"").trim();if(!customMessage.isEmpty())payload.put("message",customMessage);
    payload.put("alarm_rule",alarmRule);payload.put("popup_requested",popup);payload.put("sound_requested",sound);
    if(!"BLUE".equals(next))db.update("UPDATE drilling_alarm SET popup_requested=(popup_requested OR ?),sound_requested=(sound_requested OR ?) WHERE alarm_id=?",popup,sound,alarm);
    db.update("INSERT INTO drilling_alarm_notification(alarm_id,well_group_id,transition_type,eligible,payload_json) VALUES(?,?,?,?,?)",alarm,field,transition,eligible,JSON.toJSONString(payload));
    committed(field);
  }
  static boolean popupRequested(boolean eligible,Map<String,Object> alarmRule){
    return eligible&&Boolean.TRUE.equals(alarmRule.get("popup"));
  }
  static boolean soundRequested(String alarmCode,boolean eligible,Map<String,Object> alarmRule){
    return eligible&&!"DEVIATION_REPLANNING".equals(alarmCode)&&Boolean.TRUE.equals(alarmRule.get("sound"));
  }
  static Map<String,Object> unread(JdbcTemplate db,Long field,Long user,int limit){return unread(db,field,user,limit,0L);}
  static Map<String,Object> unread(JdbcTemplate db,Long field,Long user,int limit,Long after){
    return unread(db,field,user,limit,after,0L);
  }
  static Map<String,Object> unread(JdbcTemplate db,Long field,Long user,int limit,Long after,Long throughEvent){
    return unreadScope(db,field,user,limit,after,throughEvent,"n.well_group_id="+field);
  }
  static Map<String,Object> unreadScope(JdbcTemplate db,Long field,Long user,int limit,Long after,Long throughEvent,String scope){
    Long event=throughEvent!=null&&throughEvent>0?throughEvent:db.queryForObject("SELECT COALESCE(MAX(event_id),0) FROM drilling_automation_event WHERE well_group_id=?",Long.class,field);
    var rows=db.queryForList("SELECT n.notification_id,n.well_group_id,n.payload_json,n.created_at,f.well_group_name,a.status AS latest_status,a.current_level AS latest_level,rb.wellbore_name AS reference_name,nb.wellbore_name AS neighbor_name FROM drilling_alarm_notification n JOIN drilling_alarm a ON a.alarm_id=n.alarm_id JOIN drilling_well_group f ON f.well_group_id=n.well_group_id LEFT JOIN drilling_wellbore rb ON rb.wellbore_id=a.reference_wellbore_id LEFT JOIN drilling_wellbore nb ON nb.wellbore_id=a.neighbor_wellbore_id LEFT JOIN drilling_alarm_notification_read r ON r.notification_id=n.notification_id AND r.user_id=? WHERE ("+scope+") AND a.alarm_code IN ('ANTI_COLLISION_RISK','ANTI_COLLISION_RED','PREDICTED_COLLISION','DESIGN_COLLISION_NOTICE','DEVIATION_REPLANNING') AND n.eligible=TRUE AND r.notification_id IS NULL AND n.notification_id>? ORDER BY n.notification_id LIMIT ?",user,after,limit);
    var items=new ArrayList<Map<String,Object>>();
    for(var row:rows){var item=SourceRegistryController.obj(row.get("payload_json"));item.put("well_group_id",row.get("well_group_id"));item.put("well_group_name",row.get("well_group_name"));item.put("reference_name",row.get("reference_name"));item.put("neighbor_name",row.get("neighbor_name"));item.put("notification_id",row.get("notification_id"));item.put("create_time",row.get("created_at"));item.put("latest_status",row.get("latest_status"));item.put("latest_level",row.get("latest_level"));items.add(item);}
    Integer total=db.queryForObject("SELECT COUNT(*) FROM drilling_alarm_notification n JOIN drilling_alarm a ON a.alarm_id=n.alarm_id JOIN drilling_well_group f ON f.well_group_id=n.well_group_id LEFT JOIN drilling_wellbore rb ON rb.wellbore_id=a.reference_wellbore_id LEFT JOIN drilling_wellbore nb ON nb.wellbore_id=a.neighbor_wellbore_id LEFT JOIN drilling_alarm_notification_read r ON r.notification_id=n.notification_id AND r.user_id=? WHERE ("+scope+") AND a.alarm_code IN ('ANTI_COLLISION_RISK','ANTI_COLLISION_RED','PREDICTED_COLLISION','DESIGN_COLLISION_NOTICE','DEVIATION_REPLANNING') AND n.eligible=TRUE AND r.notification_id IS NULL",Integer.class,user);
    Integer pending=db.queryForObject("SELECT (SELECT COUNT(*) FROM drilling_automation_event WHERE well_group_id=? AND event_id<=? AND dispatched=FALSE)+(SELECT COUNT(*) FROM drilling_automation_job WHERE well_group_id=? AND event_id<=? AND stage IN ('PREPARE','COLLISION','PREDICTION','PREDICTED_COLLISION','REPLANNING_ASSESSMENT') AND status IN ('QUEUED','RUNNING','RETRY'))",Integer.class,field,event,field,event);
    return Map.of("items",items,"total",total,"risk_batch_event_id",event,"pending_risk_evaluations",pending);
  }
  static void read(JdbcTemplate db,Long field,Long user,Long notification){
    if(db.queryForObject("SELECT COUNT(*) FROM drilling_alarm_notification WHERE notification_id=? AND well_group_id=?",Integer.class,notification,field)!=1)throw new IllegalArgumentException("报警通知不属于当前工程范围");
    db.update("INSERT IGNORE INTO drilling_alarm_notification_read(notification_id,user_id) VALUES(?,?)",notification,user);
  }
}
