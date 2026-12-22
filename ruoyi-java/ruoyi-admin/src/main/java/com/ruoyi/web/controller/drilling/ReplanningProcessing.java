package com.ruoyi.web.controller.drilling;

import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

/** Read processing progress from the existing job and task records. */
@Service
public class ReplanningProcessing {
  private final JdbcTemplate db;
  public ReplanningProcessing(JdbcTemplate db){this.db=db;}
  static boolean sameTriggerVersion(Map<String,Object> state,Map<String,Object> request){
    return state.get("trigger_survey_version_id")!=null&&Objects.toString(state.get("trigger_survey_version_id")).equals(Objects.toString(request.get("current_survey_version_id")));
  }
  static void preserveTrigger(Map<String,Object> refreshed,Map<String,Object> before){
    for(var key:List.of("event_type","event_id","risk_job_id","risk_task_id","risk_level","risk_source","collision_triggered","replanning_collision_audit","deviation_triggered","deviation_assessment","trigger_scene","prediction_task_id","predicted_stations","refresh_before_planning","timing_context","prediction_result"))
      if(before.containsKey(key))refreshed.put(key,before.get(key));
  }
  public static Map<String,Object> sceneAudit(Map<String,Object> input){
    String scene=Objects.toString(input.get("trigger_scene"),Boolean.TRUE.equals(input.get("collision_triggered"))?"COLLISION":Boolean.TRUE.equals(input.get("deviation_triggered"))?"DEVIATION":"");
    if(!ReplanningScenarios.SCENES.contains(scene))return Map.of();
    var audit=new LinkedHashMap<>(AutomationInputs.obj(input.get("deviation_assessment")));
    if(scene.equals("COLLISION"))audit.put("collision_trigger",AutomationInputs.obj(input.get("replanning_collision_audit")));
    audit.put("scene",scene);audit.put("selected_scene",scene);audit.put("requires_adjustment",true);
    audit.put("selection","TRIGGER");audit.put("assessment_basis",audit.getOrDefault("assessment_basis",scene.equals("COLLISION")?"CONFIRMED_COLLISION":"DESIGN_NORMAL_AND_SURFACE_PROJECTION"));
    audit.put("reason",scene.equals("COLLISION")?"触发时已确认井段存在防碰风险":audit.getOrDefault("reason","触发时预测轨迹偏离设计超过配置限值"));
    return audit;
  }
  static void attachScene(Map<String,Object> request,Map<String,Object> input){
    var audit=sceneAudit(input);if(audit.isEmpty())return;
    var options=new LinkedHashMap<>(AutomationInputs.obj(request.get("native_options")));
    options.put("trigger_scene_audit",audit);request.put("native_options",options);
  }
  public Map<String,Object> state(Long field,Long bore,Long alarm){
    Object linked=null;Map<String,Object> alarmRule=Map.of();
    if(alarm!=null){
      var rows=db.queryForList("SELECT replanning_job_id,rule_snapshot_json FROM drilling_alarm WHERE well_group_id=? AND reference_wellbore_id=? AND alarm_id=?",field,bore,alarm);
      if(rows.isEmpty())throw new IllegalArgumentException("告警不属于当前井眼");linked=rows.get(0).get("replanning_job_id");alarmRule=AutomationInputs.obj(rows.get(0).get("rule_snapshot_json"));
    }
    var jobs=alarm!=null?(linked==null?List.<Map<String,Object>>of():db.queryForList("SELECT job_id,status,result_json,error_message,created_at,finished_at,JSON_EXTRACT(input_json,'$.survey_version_id') AS survey_version_id,JSON_EXTRACT(input_json,'$.trigger_scene') AS trigger_scene,JSON_EXTRACT(input_json,'$.collision_triggered') AS collision_triggered,JSON_EXTRACT(input_json,'$.deviation_triggered') AS deviation_triggered,JSON_EXTRACT(input_json,'$.deviation_assessment') AS deviation_assessment,JSON_EXTRACT(input_json,'$.replanning_collision_audit') AS replanning_collision_audit FROM drilling_automation_job WHERE well_group_id=? AND wellbore_id=? AND stage='REPLANNING' AND job_id=?",field,bore,linked)):
      db.queryForList("SELECT job_id,status,result_json,error_message,created_at,finished_at,JSON_EXTRACT(input_json,'$.survey_version_id') AS survey_version_id,JSON_EXTRACT(input_json,'$.trigger_scene') AS trigger_scene,JSON_EXTRACT(input_json,'$.collision_triggered') AS collision_triggered,JSON_EXTRACT(input_json,'$.deviation_triggered') AS deviation_triggered,JSON_EXTRACT(input_json,'$.deviation_assessment') AS deviation_assessment,JSON_EXTRACT(input_json,'$.replanning_collision_audit') AS replanning_collision_audit FROM drilling_automation_job WHERE well_group_id=? AND wellbore_id=? AND stage='REPLANNING' ORDER BY job_id DESC LIMIT 1",field,bore);
    var manual=latestManual(field,bore,alarm,jobs.isEmpty()?null:jobs.get(0).get("created_at"));
    var out=new LinkedHashMap<String,Object>();out.put("processing_state","PENDING");out.put("can_generate",!active(db,bore));
    if(!jobs.isEmpty()){
      var job=jobs.get(0);var input=new LinkedHashMap<String,Object>();
      for(String key:List.of("trigger_scene","collision_triggered","deviation_triggered","deviation_assessment","replanning_collision_audit")){
        Object raw=job.get(key);if(raw!=null)input.put(key,com.alibaba.fastjson.JSON.parse(raw.toString()));
      }
      if(!input.containsKey("deviation_assessment")&&!alarmRule.isEmpty())input.put("deviation_assessment",alarmRule);
      out.put("scene_audit",sceneAudit(input));out.put("trigger_survey_version_id",job.get("survey_version_id"));
      out.put("job_id",job.get("job_id"));out.put("job_status",job.get("status"));
      var result=AutomationInputs.obj(job.get("result_json"));Object record=result.get("record_key");
      if(record!=null)out.put("processing_record_key",record);
      String status=Objects.toString(job.get("status"),"");
      out.put("processing_state",processingState(status,record!=null));
      if("DONE".equals(out.get("processing_state")))out.put("processing_finished_at",job.get("finished_at"));
      out.put("processing_message",Objects.toString(job.get("error_message"),Objects.toString(result.get("message"),"")));
      if("NOT_REQUIRED".equals(status))out.put("processing_result",Map.of("status","NOT_REQUIRED","scene_audit",result.getOrDefault("scene_audit",Map.of())));
    }
    // latestManual applies create_time>=job.created_at in SQL. JDBC drivers
    // may return LocalDateTime or Timestamp, so do not cast these values.
    if(!manual.isEmpty())applyManual(out,manual.get(0));
    return out;
  }
  static void applyManual(Map<String,Object> out,Map<String,Object> task){
    // Once a newer task supersedes the automatic job, none of its old result
    // messages or completion metadata may describe the new calculation.
    for(String key:List.of("processing_message","processing_result","processing_finished_at","processing_record_key"))out.remove(key);
    String status=Objects.toString(task.get("status"),"");
    out.put("processing_state",status.equals("RUNNING")?"PROCESSING":Set.of("LINKED","NOT_REQUIRED").contains(status)?"DONE":"PENDING");
    if(task.get("source_id")!=null)out.put("processing_record_key","REPLANNING:"+task.get("source_id"));
    if("DONE".equals(out.get("processing_state")))out.put("processing_finished_at",task.get("finish_time"));
    if("NOT_REQUIRED".equals(status))out.put("processing_result",Map.of("status","NOT_REQUIRED"));
  }
  public static String processingState(String status,boolean hasRecord){
    if(Set.of("QUEUED","RUNNING","RETRY").contains(status))return "PROCESSING";
    if((hasRecord&&Set.of("SUCCEEDED","NO_SOLUTION","LAGGING").contains(status))||status.equals("NOT_REQUIRED"))return "DONE";
    return "PENDING";
  }
  private List<Map<String,Object>> latestManual(Long field,Long bore,Long alarm,Object since){
    // Read indexed metadata first. Applying JSON_EXTRACT while searching all
    // historical snapshots forces MySQL to load large automatic input blobs.
    var args=new ArrayList<Object>();args.add(field);if(since!=null)args.add(since);
    var candidates=db.queryForList("SELECT execution_id,status,source_id,create_time,finish_time FROM drilling_task_run WHERE well_group_id=? AND task_type='REPLANNING' AND create_by<>'closed-loop'"+(since==null?"":" AND create_time>=?")+" ORDER BY execution_id DESC",args.toArray());
    for(var row:candidates){
      Integer matches=db.queryForObject("SELECT COUNT(*) FROM drilling_task_run WHERE execution_id=? AND "+(alarm==null?"JSON_EXTRACT(input_json,'$.wellbore_id')=?":"JSON_EXTRACT(input_json,'$.alarm_id')=?"),Integer.class,row.get("execution_id"),alarm==null?bore:alarm);
      if(matches!=null&&matches>0)return List.of(row);
    }
    return List.of();
  }
  public static boolean active(JdbcTemplate db,Object bore){
    if(db.queryForObject("SELECT COUNT(*) FROM drilling_automation_job WHERE wellbore_id=? AND stage='REPLANNING' AND status IN ('QUEUED','RUNNING','RETRY')",Integer.class,bore)>0)return true;
    for(var row:db.queryForList("SELECT execution_id FROM drilling_task_run WHERE task_type='REPLANNING' AND status='RUNNING'")){
      if(db.queryForObject("SELECT COUNT(*) FROM drilling_task_run WHERE execution_id=? AND JSON_EXTRACT(input_json,'$.wellbore_id')=?",Integer.class,row.get("execution_id"),bore)>0)return true;
    }
    return false;
  }
}
