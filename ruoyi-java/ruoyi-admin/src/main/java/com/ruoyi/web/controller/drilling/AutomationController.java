package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import java.util.*;
import org.apache.shiro.authz.annotation.RequiresAuthentication;
import org.apache.shiro.authz.annotation.RequiresPermissions;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;
import com.ruoyi.framework.security.DrillingDataScope;

/** Result delivery and per-user read receipts. Browsers never own computation. */
@RestController
@RequestMapping("/api/drilling/well-groups/{wellGroupId}/automation")
@RequiresAuthentication
public class AutomationController {
  private final JdbcTemplate db;
  private final AutomationInputs inputs;private final EngineeringConfigService configs;
  private final AutomationEventStream stream;
  public AutomationController(JdbcTemplate db,AutomationInputs inputs,EngineeringConfigService configs,AutomationEventStream stream){this.db=db;this.inputs=inputs;this.configs=configs;this.stream=stream;}
  @org.springframework.beans.factory.annotation.Autowired private AutomationCoordinator coordinator;
  @org.springframework.beans.factory.annotation.Autowired private BuiltinAttitudeService builtin;
  @PostMapping("/ensure-collision") @RequiresPermissions("drilling:well:list")
  public Map<String,Object> ensureCollision(@PathVariable Long wellGroupId,@RequestParam Long wellboreId){
    DrillingDataScope.current().requireAccess(wellGroupId);
    return coordinator.ensureCollision(wellGroupId,wellboreId);
  }
  @GetMapping("/status") @RequiresPermissions("drilling:well:list")
  public List<Map<String,Object>> status(@PathVariable Long wellGroupId){
    DrillingDataScope.current().requireAccess(wellGroupId);
    return db.queryForList("SELECT j.job_id,j.stage,j.status,j.attempts,j.error_message,j.result_json,j.created_at,j.finished_at,b.wellbore_name,w.well_name FROM drilling_automation_job j JOIN drilling_wellbore b ON b.wellbore_id=j.wellbore_id JOIN drilling_well w ON w.well_id=b.well_id WHERE j.well_group_id=? ORDER BY j.job_id DESC LIMIT 40",wellGroupId);
  }
  @GetMapping("/latest") @RequiresPermissions("drilling:well:list")
  public Map<String,Object> latest(@PathVariable Long wellGroupId,@RequestParam Long wellboreId,
      @RequestParam(required=false) Long knownTaskId,@RequestParam(defaultValue="true") boolean includePredicted,
      @RequestParam(defaultValue="true") boolean includeProfiles){
    DrillingDataScope.current().requireAccess(wellGroupId);
    if(db.queryForObject("SELECT COUNT(*) FROM drilling_well_group_wellbore WHERE well_group_id=? AND wellbore_id=?",Integer.class,wellGroupId,wellboreId)!=1)throw new IllegalArgumentException("井眼不属于当前工程范围");
    var out=new LinkedHashMap<String,Object>();
    var heads=db.queryForList("SELECT survey_version_id FROM drilling_trajectory_head WHERE wellbore_id=? ORDER BY trajectory_kind LIMIT 1",wellboreId);
    if(heads.isEmpty())return Map.of("jobs",List.of());
    Object version=heads.get(0).get("survey_version_id");out.put("survey_version_id",version);
    var currentConfig=configs.current();var currentDefaults=DrillingAlgorithmDefaults.merged(currentConfig.get("algorithm_defaults_json"));
    String relations=inputs.relationsHash(wellGroupId);
    var jobs=db.queryForList("SELECT job_id,event_id,stage,status,input_json,result_json,error_message,attempts,created_at,started_at,finished_at FROM drilling_automation_job WHERE well_group_id=? AND wellbore_id=? ORDER BY job_id DESC LIMIT 200",wellGroupId,wellboreId);
    var selected=new LinkedHashMap<String,Map<String,Object>>();
    for(var job:jobs){
      var sealed=AutomationInputs.obj(job.get("input_json"));job.remove("input_json");
      String stage="REPLANNING_ASSESSMENT".equals(job.get("stage"))?"PREDICTED_COLLISION":job.get("stage").toString();selected.putIfAbsent(stage,job);
      if(!Set.of("COLLISION","PREDICTED_COLLISION","PREDICTION").contains(stage))continue;
      if(!includePredicted&&!"COLLISION".equals(stage))continue;
      String resultKey=stage.equals("COLLISION")?"network":stage.equals("PREDICTED_COLLISION")?"predicted_network":"prediction";
      if(out.containsKey(resultKey))continue;
      boolean compatible=sealed.get("defaults") instanceof Map<?,?>&&EngineeringComputationConfig.matches(AutomationInputs.obj(sealed.get("defaults")),currentDefaults,stage);
      if(!compatible||!Objects.equals(relations,sealed.get("relations_hash")))continue;
      var result=AutomationInputs.obj(job.get("result_json"));
      if(!Set.of("SUCCEEDED","INCOMPLETE","LAGGING").contains(String.valueOf(job.get("status"))))continue;
      // One relationship digest serves this response. Rehashing all original
      // design documents for every historical job used to exceed the timeout.
      boolean fresh=inputs.matchesHeads(sealed,false,relations);
      if(!fresh&&!inputs.matchesHeads(sealed,true,relations))continue;
      if((stage.equals("COLLISION")&&!out.containsKey("network"))||(stage.equals("PREDICTED_COLLISION")&&fresh&&!out.containsKey("predicted_network"))){
        String key=Objects.toString(result.get("record_key"),"");if(!key.startsWith("COLLISION:"))continue;
        Long task=Long.valueOf(key.substring(10));var tasks=db.queryForList("SELECT result_summary_json FROM anti_collision_task WHERE task_id=? AND well_group_id=?",task,wellGroupId);
        if(tasks.isEmpty())continue;var network=AutomationInputs.obj(tasks.get(0).get("result_summary_json"));CollisionTiming.recover(db,network);
        if(!CollisionEvaluationContext.POLICY.equals(AutomationInputs.obj(network.get("evaluation_context")).get("policy_version")))continue;
        if(stage.equals("COLLISION")&&task.equals(knownTaskId)){network.remove("results");network.put("results_unchanged",true);}
        else {var pairs=new ArrayList<Map<String,Object>>();for(var row:db.queryForList("SELECT result_json FROM anti_collision_result WHERE task_id=? ORDER BY result_id",task)){var pair=AutomationInputs.obj(row.get("result_json"));pairs.add(includeProfiles?CollisionProfileBlocks.expand(db,pair):pair);}network.put("results",pairs);}
        network.put("task_id",task);network.put("input_is_current",fresh);network.put("data_pending",!fresh);network.put("covered_through_md",sealed.get("maximum_md"));network.put("covered_survey_version_id",sealed.get("survey_version_id"));
        if(!fresh){network.put("last_completed_risk_level",network.get("operational_risk_level"));network.put("operational_risk_level","UNKNOWN");network.put("risk_level","UNKNOWN");}
        out.put(stage.equals("COLLISION")?"network":"predicted_network",network);
        if(stage.equals("COLLISION")){out.put("network_is_current",fresh);out.put("waiting_for_latest",!fresh);}
      }
      if(stage.equals("PREDICTION")&&!out.containsKey("prediction")){
        var tasks=db.queryForList("SELECT result_json FROM prediction_task WHERE task_id=? AND well_group_id=?",result.get("prediction_task_id"),wellGroupId);
        if(!tasks.isEmpty()){var prediction=AutomationInputs.obj(tasks.get(0).get("result_json"));prediction.put("input_is_current",fresh);out.put("prediction",prediction);}
      }
    }
    boolean newerStored=!out.containsKey("network");
    if(!newerStored){
      var latestStored=db.queryForList("SELECT t.task_id FROM anti_collision_task t JOIN drilling_trajectory_version v ON v.survey_version_id=t.reference_survey_version_id WHERE t.well_group_id=? AND v.wellbore_id=? AND t.trajectory_scope IN ('ACTUAL','DESIGN') AND t.trajectory_scope=(SELECT h.trajectory_kind FROM drilling_trajectory_head h WHERE h.wellbore_id=v.wellbore_id ORDER BY h.trajectory_kind LIMIT 1) AND t.status IN ('SUCCESS','INCOMPLETE') ORDER BY t.task_id DESC LIMIT 1",wellGroupId,wellboreId);
      newerStored=!latestStored.isEmpty()&&AutomationInputs.id(latestStored.get(0).get("task_id"))>AutomationInputs.id(AutomationInputs.obj(out.get("network")).get("task_id"));
    }
    if(newerStored){
      var saved=lastStoredNetwork(db,wellGroupId,wellboreId,knownTaskId,includeProfiles);
      if(!saved.isEmpty()){
        boolean current=false;
        try{current=CollisionEvaluationContext.matches(AutomationInputs.obj(saved.get("evaluation_context")),inputs.collisionContext(wellGroupId,wellboreId,currentConfig));}
        catch(IllegalArgumentException unavailable){saved.put("validation_message",unavailable.getMessage());}
        saved.put("input_is_current",current);
        if(current){saved.put("operational_risk_level",saved.get("last_completed_risk_level"));saved.put("risk_level",saved.get("last_completed_risk_level"));}
        out.put("network",saved);out.put("network_is_current",current);
      }
    }
    if(includePredicted){
      // A manual forecast is also an official result. Accept only the exact
      // measured version and current prediction settings, never a test draft.
      var predictionSettings=AutomationInputs.obj(currentDefaults.get("prediction"));
      Object activeModel=predictionSettings.get("modelVersionId");
      if(BuiltinAttitudeService.selected(predictionSettings)){
        try{activeModel=builtin.versions().get("active_version");}catch(RuntimeException unavailable){activeModel=null;}
      }
      var previousPrediction=AutomationInputs.obj(out.get("prediction"));
      if(activeModel==null||!String.valueOf(activeModel).equals(String.valueOf(previousPrediction.get("model_version"))))out.remove("prediction");
      for(var row:db.queryForList("SELECT task_id,model_version,input_summary_json,result_json FROM prediction_task WHERE well_group_id=? AND survey_version_id=? AND status='SUCCEEDED' ORDER BY prediction_id DESC LIMIT 10",wellGroupId,version)){
        var summary=AutomationInputs.obj(row.get("input_summary_json"));
        Object settings=summary.getOrDefault("prediction_configuration",AutomationInputs.obj(summary.get("defaults")).get("prediction"));
        if(!SurveyVersionMetadata.canonical(currentDefaults.get("prediction")).equals(SurveyVersionMetadata.canonical(settings)))continue;
        if(activeModel==null||!String.valueOf(activeModel).equals(String.valueOf(row.get("model_version"))))continue;
        var prediction=AutomationInputs.obj(row.get("result_json"));
        prediction.put("input_is_current",true);out.put("prediction",prediction);break;
      }
    }
    var collision=selected.get("COLLISION");var prepare=selected.get("PREPARE");
    if(prepare!=null&&Set.of("QUEUED","RUNNING","RETRY").contains(String.valueOf(prepare.get("status")))
        &&(collision==null||AutomationInputs.id(prepare.get("job_id"))>AutomationInputs.id(collision.get("job_id"))))collision=prepare;
    applyEvaluationState(out,collision);
    out.put("jobs",new ArrayList<>(selected.values()));return out;
  }

  static void applyEvaluationState(Map<String,Object> out,Map<String,Object> collisionJob){
    var network=AutomationInputs.obj(out.get("network"));

    String jobState=collisionJob==null?"":Objects.toString(collisionJob.get("status"),"");
    boolean complete="COMPLETED".equals(network.get("status"))&&AutomationInputs.rows(network.get("failed_pairs")).isEmpty();
    out.put("evaluation_complete",complete);
    String state=Boolean.TRUE.equals(out.get("network_is_current"))&&complete?"CURRENT":
      Set.of("RUNNING","DISPATCHED").contains(jobState)?"RUNNING":
      Set.of("QUEUED","PENDING","RETRY").contains(jobState)?"QUEUED":
      "NO_NEIGHBORS".equals(jobState)?"NO_NEIGHBORS":
      "INCOMPLETE".equals(network.get("status"))?"FAILED":
      Set.of("FAILED","INCOMPLETE","WAITING_CONFIGURATION","WAITING_INPUT","WAITING_APPROVAL","WAITING_NEIGHBORS").contains(jobState)?"FAILED":
      network.isEmpty()?"NOT_SCHEDULED":"REVIEW_REQUIRED";
    boolean pending=Set.of("RUNNING","QUEUED").contains(state);
    out.put("evaluation_state",state);out.put("waiting_for_latest",pending);
    boolean missingProfiles=AutomationInputs.rows(network.get("failed_pairs")).stream()
      .anyMatch(pair->Objects.toString(pair.get("reason"),"").contains("防碰明细块缺失"));
    out.put("repair_recommended","FAILED".equals(state)&&missingProfiles);
    if(!network.isEmpty()){
      network.put("evaluation_state",state);network.put("data_pending",pending);
      if(!complete){
        network.put("operating_risk_level","UNKNOWN");network.put("operational_risk_level","UNKNOWN");network.put("risk_level","UNKNOWN");
      }
      if(!Boolean.TRUE.equals(out.get("network_is_current"))){
        network.put("risk_segments",List.of());network.put("nearest_pair",null);network.put("minimum_sf",null);network.put("min_distance",null);
        network.put("results",List.of());network.put("results_unchanged",false);network.put("operating_risk_level","UNKNOWN");
        network.put("operational_risk_level","UNKNOWN");network.put("risk_level","UNKNOWN");
      }
    }
    if(!network.isEmpty())out.put("network",network);
  }

  /** Detailed curves are read for the selected pair, independently of live status delivery. */
  @GetMapping("/collision-profile") @RequiresPermissions("drilling:well:list")
  public Map<String,Object> profile(@PathVariable Long wellGroupId,@RequestParam Long taskId,@RequestParam Long surveyVersionId,
      @RequestParam(defaultValue="false") boolean chart){
    DrillingDataScope.current().requireAccess(wellGroupId);
    var rows=db.queryForList("SELECT r.result_json FROM anti_collision_result r JOIN anti_collision_task t ON t.task_id=r.task_id WHERE t.well_group_id=? AND t.task_id=?",wellGroupId,taskId);
    for(var row:rows){
      var pair=AutomationInputs.obj(row.get("result_json"));
      if(!surveyVersionId.equals(SourceRegistryController.id(pair.get("neighbor_survey_version_id"))))continue;
      var expanded=CollisionProfileBlocks.expand(db,pair);
      if(!chart)return expanded;
      return chartProfile(AutomationInputs.rows(expanded.get("profile")));
    }
    throw new IllegalArgumentException("所选井对不属于当前防碰任务");
  }

  // Chart transport preserves every station and null gap. The default detail
  // response continues to expose all evaluation fields to reports and callers.
  private static final List<String> CHART_PROFILE_FIELDS=List.of("md","neighbor_md","center_distance","sf","operating_sf",
      "distance_method","risk_level","reference_point","neighbor_point");
  static Map<String,Object> chartProfile(List<Map<String,Object>> rows){
    var values=new ArrayList<Object[]>(rows.size());
    for(var row:rows){
      var columns=new Object[CHART_PROFILE_FIELDS.size()];
      for(int i=0;i<columns.length;i++)columns[i]=row.get(CHART_PROFILE_FIELDS.get(i));
      values.add(columns);
    }
    return Map.of("profile_columns",CHART_PROFILE_FIELDS,"profile_values",values);
  }

  static Map<String,Object> lastStoredNetwork(JdbcTemplate db,Long field,Long bore){
    return lastStoredNetwork(db,field,bore,null);
  }
  static Map<String,Object> lastStoredNetwork(JdbcTemplate db,Long field,Long bore,Long knownTaskId){
    return lastStoredNetwork(db,field,bore,knownTaskId,true);
  }
  static Map<String,Object> lastStoredNetwork(JdbcTemplate db,Long field,Long bore,Long knownTaskId,boolean includeProfiles){
    var tasks=db.queryForList("SELECT t.task_id,t.reference_survey_version_id FROM anti_collision_task t JOIN drilling_trajectory_version v ON v.survey_version_id=t.reference_survey_version_id WHERE t.well_group_id=? AND v.wellbore_id=? AND t.trajectory_scope IN ('ACTUAL','DESIGN') AND t.trajectory_scope=(SELECT h.trajectory_kind FROM drilling_trajectory_head h WHERE h.wellbore_id=v.wellbore_id ORDER BY h.trajectory_kind LIMIT 1) AND t.status IN ('SUCCESS','INCOMPLETE') ORDER BY t.task_id DESC LIMIT 1",field,bore);
    if(tasks.isEmpty())return Map.of();
    var task=tasks.get(0);boolean unchanged=Objects.equals(AutomationInputs.id(task.get("task_id")),knownTaskId);
    var results=unchanged?List.<Map<String,Object>>of():db.queryForList("SELECT result_json FROM anti_collision_result WHERE task_id=? ORDER BY result_id",task.get("task_id"));
    // Keep large JSON out of ORDER BY filesort buffers. Fetch it by primary
    // key only after selecting the newest task identity.
    var summaries=db.queryForList("SELECT result_summary_json FROM anti_collision_task WHERE task_id=? AND well_group_id=?",task.get("task_id"),field);
    if(summaries.isEmpty())return Map.of();
    var summary=AutomationInputs.obj(summaries.get(0).get("result_summary_json"));
    // Network rows from older releases can lack the split-profile marker.
    // Persisted pair records are authoritative and preserve every wellbore.
    if(!results.isEmpty()){summary.putIfAbsent("results",List.of());summary.put("profiles_stored_separately",true);}
    var network=includeProfiles?CollisionResultStorage.restore(db,summary,results):CollisionResultStorage.restore(summary,results);
    CollisionTiming.recover(db,network);
    if(unchanged){network.remove("results");network.put("results_unchanged",true);}
    network.put("task_id",task.get("task_id"));network.put("covered_survey_version_id",task.get("reference_survey_version_id"));
    network.put("input_is_current",false);network.put("data_pending",false);network.put("history_restored",true);
    network.put("last_completed_risk_level",network.get("operational_risk_level"));
    network.put("operational_risk_level","UNKNOWN");network.put("risk_level","UNKNOWN");
    return network;
  }

  public Map<String,Object> scanRows(Long wellGroupId,Long taskId,int page,int limit){
    return scanRows(wellGroupId,taskId,page,limit,false,false,null,null);
  }

  @GetMapping("/collision-rows") @RequiresPermissions("drilling:well:list")
  public Map<String,Object> scanRows(@PathVariable Long wellGroupId,@RequestParam Long taskId,
      @RequestParam(defaultValue="1") int page,@RequestParam(defaultValue="20") int limit,
      @RequestParam(defaultValue="false") boolean all,@RequestParam(defaultValue="false") boolean daily,
      @RequestParam(required=false) Double fromMd,@RequestParam(required=false) Double toMd){
    DrillingDataScope.current().requireAccess(wellGroupId);
    if(page<1||limit<1||limit>100||all&&page!=1||daily&&((fromMd==null)!=(toMd==null)))throw new IllegalArgumentException("防碰明细分页参数无效");
    var task=db.queryForList("SELECT threshold_json FROM anti_collision_task WHERE well_group_id=? AND task_id=?",wellGroupId,taskId);
    if(task.isEmpty())throw new IllegalArgumentException("所选防碰任务不存在于当前工程");
    var thresholds=AutomationInputs.obj(task.get(0).get("threshold_json"));
    long start=(long)(page-1)*limit,total=0;var selected=new ArrayList<Map<String,Object>>();
    for(var raw:db.queryForList("SELECT r.result_json FROM anti_collision_result r JOIN anti_collision_task t ON t.task_id=r.task_id WHERE t.well_group_id=? AND t.task_id=? ORDER BY r.result_id",wellGroupId,taskId)){
      var pair=CollisionProfileBlocks.expand(db,AutomationInputs.obj(raw.get("result_json")));var profile=AutomationInputs.rows(pair.get("profile"));
      if(daily){
        if(fromMd==null||toMd==null)profile=List.of();
        else profile=profile.stream().filter(r->{double md=AlarmEvaluationRange.number(r.get("md"),Double.NaN);return Double.isFinite(md)&&md>=fromMd&&md<=toMd;}).toList();
      }
      var points=new LinkedHashMap<String,Map<String,Object>>();
      var center=profile.stream().filter(r->AlarmEvaluationRange.number(r.get("center_distance"),Double.POSITIVE_INFINITY)<=AlarmEvaluationRange.number(thresholds.get("redDistance"),5)).toList();
      var sf=profile.stream().filter(r->AlarmEvaluationRange.number(r.get("sf"),Double.POSITIVE_INFINITY)<=AlarmEvaluationRange.number(thresholds.get("yellowSf"),2.5)).toList();
      var candidates=new ArrayList<Map<String,Object>>();candidates.addAll(center);candidates.addAll(sf);
      if(center.isEmpty())profile.stream().min(Comparator.comparingDouble(r->AlarmEvaluationRange.number(r.get("center_distance"),Double.POSITIVE_INFINITY))).ifPresent(candidates::add);
      if(sf.isEmpty())profile.stream().filter(r->r.get("sf") instanceof Number).min(Comparator.comparingDouble(r->AlarmEvaluationRange.number(r.get("sf"),Double.POSITIVE_INFINITY))).ifPresent(candidates::add);
      for(var row:candidates)points.putIfAbsent(row.get("md")+"|"+row.get("neighbor_md")+"|"+row.get("distance_method"),row);
      for(var row:points.values()){
        if(all||total>=start&&selected.size()<limit){
          if(all&&selected.size()>=200_000)throw new IllegalArgumentException("防碰扫描表导出记录超过 200000 条");
          var item=new LinkedHashMap<>(row);item.put("neighbor_well_id",pair.get("neighbor_well_id"));item.put("neighbor_survey_version_id",pair.get("neighbor_survey_version_id"));selected.add(item);
        }
        total++;
      }
    }
    return Map.of("rows",selected,"total",total,"page",page,"limit",all?selected.size():limit);
  }

  @GetMapping(value="/events",produces="text/event-stream") @RequiresPermissions("drilling:well:list")
  public SseEmitter events(@PathVariable Long wellGroupId,@RequestParam(defaultValue="0") long afterId,@RequestParam(defaultValue="false") boolean allFields,jakarta.servlet.http.HttpServletRequest request){
    DrillingDataScope.current().requireAccess(wellGroupId);
    if(afterId<0)throw new IllegalArgumentException("报警游标不能为负数");
    request.setAttribute(AutomationStreamSecurityContext.SUBJECT_ATTRIBUTE,org.apache.shiro.SecurityUtils.getSubject());
    return stream.subscribe(wellGroupId,afterId,com.ruoyi.common.utils.ShiroUtils.getUserId(),allFields?DrillingDataScope.current().predicate("n.well_group_id"):"n.well_group_id="+wellGroupId);
  }
  /** A rotating or disconnected event stream must not attempt a JSON response. */
  @ExceptionHandler({org.springframework.web.context.request.async.AsyncRequestTimeoutException.class,org.springframework.web.context.request.async.AsyncRequestNotUsableException.class})
  public void streamTimeout(){}
  @GetMapping("/notifications") @RequiresPermissions("drilling:well:list")
  @org.springframework.transaction.annotation.Transactional(readOnly=true)
  public Map<String,Object> notifications(@PathVariable Long wellGroupId,@RequestParam(defaultValue="100") int limit,@RequestParam(defaultValue="0") Long afterId,@RequestParam(defaultValue="0") Long throughEventId,@RequestParam(defaultValue="false") boolean allFields){
    DrillingDataScope.current().requireAccess(wellGroupId);
    if(limit<1||limit>200)throw new IllegalArgumentException("通知分页数量应为1～200");
    return AlarmNotifications.unreadScope(db,wellGroupId,com.ruoyi.common.utils.ShiroUtils.getUserId(),limit,afterId,throughEventId,allFields?DrillingDataScope.current().predicate("n.well_group_id"):"n.well_group_id="+wellGroupId);
  }
  @PostMapping("/notifications/read-batch") @RequiresPermissions("drilling:well:list")
  @org.springframework.transaction.annotation.Transactional
  public Map<String,Object> readNotifications(@PathVariable Long wellGroupId,@RequestBody Map<String,Object> body){
    DrillingDataScope.current().requireAccess(wellGroupId);
    if(!(body.get("ids") instanceof List<?> ids)||ids.isEmpty()||ids.size()>200)throw new IllegalArgumentException("请选择1～200条通知");
    for(Object raw:ids)AlarmNotifications.read(db,wellGroupId,com.ruoyi.common.utils.ShiroUtils.getUserId(),AutomationInputs.id(raw));
    return Map.of("read",true);
  }
  @PostMapping("/notifications/{notificationId}/read") @RequiresPermissions("drilling:well:list")
  public Map<String,Object> readNotification(@PathVariable Long wellGroupId,@PathVariable Long notificationId){
    DrillingDataScope.current().requireAccess(wellGroupId);
    AlarmNotifications.read(db,wellGroupId,com.ruoyi.common.utils.ShiroUtils.getUserId(),notificationId);
    return Map.of("read",true);
  }
}
