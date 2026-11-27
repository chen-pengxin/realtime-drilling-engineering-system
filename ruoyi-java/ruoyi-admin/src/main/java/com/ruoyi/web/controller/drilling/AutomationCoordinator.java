package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import java.sql.Timestamp;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

/** Durable, browser-independent closed loop. RPC never runs under a row lock. */
@Service
public class AutomationCoordinator {
  private final JdbcTemplate db;
  private final TransactionTemplate tx;
  private final AutomationInputs inputs;
  private final NativeEngineSupport engine;
  private final EngineeringConfigService configs;
  private final AlgorithmResultStore results;
  private final IncrementalLearningService learning;
  private final com.ruoyi.web.controller.drilling.centers.CenterTaskSnapshots snapshots;
  private final String owner=UUID.randomUUID().toString();
  private final ExecutorService fastPool=Executors.newFixedThreadPool(2,r->{var t=new Thread(r,"drilling-live-collision");t.setDaemon(true);return t;});
  private final ExecutorService slowPool=Executors.newFixedThreadPool(2,r->{var t=new Thread(r,"drilling-model-planning");t.setDaemon(true);return t;});
  private final AtomicInteger fastActive=new AtomicInteger(),slowActive=new AtomicInteger();
  private final Map<Long,Boolean> running=new ConcurrentHashMap<>();
  public AutomationCoordinator(JdbcTemplate db,PlatformTransactionManager manager,AutomationOutbox outbox,
      AutomationInputs inputs,NativeEngineSupport engine,EngineeringConfigService configs,
      AlgorithmResultStore results,IncrementalLearningService learning,
      com.ruoyi.web.controller.drilling.centers.CenterTaskSnapshots snapshots){
    this.db=db;tx=new TransactionTemplate(manager);this.inputs=inputs;this.engine=engine;
    this.configs=configs;this.results=results;this.learning=learning;this.snapshots=snapshots;
  }
  @Scheduled(fixedDelayString="${drilling.automation.poll-ms:200}",initialDelay=20000)
  public void poll(){
    try{
      dispatch();
      // A crashed owner loses its lease. The committed input and completed
      // preceding stages survive; only this stage is replayed.
      recoverExpired();
      submit(true,fastActive,fastPool);submit(false,slowActive,slowPool);
    }catch(Exception e){org.slf4j.LoggerFactory.getLogger(getClass()).warn("后台自动任务调度失败: {}",e.getMessage());}
  }
  @Scheduled(fixedDelay=10000,initialDelay=20000) public void heartbeat(){
    for(Long id:running.keySet())db.update("UPDATE drilling_automation_job SET lease_until=TIMESTAMPADD(SECOND,60,CURRENT_TIMESTAMP(3)) WHERE job_id=? AND owner=? AND status='RUNNING'",id,owner);
  }
  /** Reconcile committed heads after restart and non-head relationship/status edits. */
  @Scheduled(fixedDelay=1000,initialDelay=21000) public void reconcile(){
    for(var field:db.queryForList("SELECT DISTINCT x.field_id FROM drilling_field_wellbore x JOIN drilling_field f ON f.field_id=x.field_id JOIN drilling_wellbore b ON b.wellbore_id=x.wellbore_id JOIN drilling_trajectory_head h ON h.wellbore_id=b.wellbore_id AND h.trajectory_kind='ACTUAL' WHERE f.status='0' AND b.engineering_status='DRILLING'")){
      Long id=AutomationInputs.id(field.get("field_id"));String hash=inputs.scopeHash(id);
      tx.executeWithoutResult(s->{
        db.update("INSERT IGNORE INTO drilling_automation_scope(field_id,scope_hash) VALUES(?,'')",id);
        String old=db.queryForObject("SELECT scope_hash FROM drilling_automation_scope WHERE field_id=? FOR UPDATE",String.class,id);
        if(hash.equals(old))return;
        db.update("UPDATE drilling_automation_scope SET scope_hash=? WHERE field_id=?",hash,id);
        db.update("INSERT INTO drilling_automation_event(field_id,wellbore_id,survey_version_id,trajectory_kind,event_key) SELECT x.field_id,h.wellbore_id,h.survey_version_id,'ACTUAL',? FROM drilling_field_wellbore x JOIN drilling_trajectory_head h ON h.wellbore_id=x.wellbore_id AND h.trajectory_kind='ACTUAL' WHERE x.field_id=? ORDER BY h.wellbore_id LIMIT 1",UUID.randomUUID().toString(),id);
      });
    }
  }
  void dispatch(){
    tx.executeWithoutResult(s->{
      var events=db.queryForList("SELECT * FROM drilling_automation_event WHERE dispatched=FALSE ORDER BY event_id LIMIT 20 FOR UPDATE SKIP LOCKED");
      for(var event:events){
        for(var bore:db.queryForList("SELECT b.wellbore_id FROM drilling_field_wellbore x JOIN drilling_wellbore b ON b.wellbore_id=x.wellbore_id "
          +"JOIN drilling_well w ON w.well_id=b.well_id JOIN drilling_trajectory_head h ON h.wellbore_id=b.wellbore_id AND h.trajectory_kind='ACTUAL' "
          +"WHERE x.field_id=? AND b.engineering_status='DRILLING' AND w.status<>'ARCHIVED'",event.get("field_id")))
          enqueue(event,bore.get("wellbore_id"),"PREPARE",new LinkedHashMap<>());
        db.update("UPDATE drilling_automation_event SET dispatched=TRUE WHERE event_id=?",event.get("event_id"));
      }
    });
  }
  private void submit(boolean fast,AtomicInteger active,ExecutorService pool){
    while(active.get()<2){var job=claim(fast);if(job==null)break;
      active.incrementAndGet();running.put(AutomationInputs.id(job.get("job_id")),true);
      pool.submit(()->{try{execute(job);}finally{running.remove(AutomationInputs.id(job.get("job_id")));active.decrementAndGet();}});
    }
  }
  private void recoverExpired(){
    // Read candidates without range locks, then lock only an expired primary
    // key. A broad UPDATE used to contend with active workers' status indexes.
    for(var candidate:db.queryForList("SELECT job_id FROM drilling_automation_job WHERE status='RUNNING' AND lease_until<CURRENT_TIMESTAMP(3) ORDER BY lease_until LIMIT 20"))tx.executeWithoutResult(s->{
      var expired=db.queryForList("SELECT job_id FROM drilling_automation_job WHERE job_id=? AND status='RUNNING' AND lease_until<CURRENT_TIMESTAMP(3) FOR UPDATE SKIP LOCKED",candidate.get("job_id"));
      if(!expired.isEmpty())db.update("UPDATE drilling_automation_job SET status='QUEUED',owner=NULL,lease_until=NULL WHERE job_id=?",candidate.get("job_id"));
    });
  }
  private Map<String,Object> claim(boolean fast){
    var candidates=db.queryForList("SELECT job_id FROM drilling_automation_job WHERE status IN ('QUEUED','RETRY') AND available_at<=CURRENT_TIMESTAMP(3) AND stage "+(fast?"IN":"NOT IN")+" ('PREPARE','COLLISION') ORDER BY CASE stage WHEN 'COLLISION' THEN 0 WHEN 'PREPARE' THEN 1 ELSE 2 END,job_id LIMIT 8");
    for(var candidate:candidates){
      var claimed=tx.execute(s->{
        var rows=db.queryForList("SELECT * FROM drilling_automation_job WHERE job_id=? AND status IN ('QUEUED','RETRY') AND available_at<=CURRENT_TIMESTAMP(3) FOR UPDATE SKIP LOCKED",candidate.get("job_id"));
        if(rows.isEmpty())return null;var job=rows.get(0);
        db.update("UPDATE drilling_automation_job SET status='RUNNING',owner=?,attempts=attempts+1,lease_until=TIMESTAMPADD(SECOND,60,CURRENT_TIMESTAMP(3)),started_at=COALESCE(started_at,CURRENT_TIMESTAMP(3)) WHERE job_id=?",owner,job.get("job_id"));
        job.put("attempts",((Number)job.get("attempts")).intValue()+1);return job;
      });
      if(claimed!=null)return claimed;
    }return null;
  }
  private void enqueue(Map<String,Object> parent,Object bore,String stage,Map<String,Object> input){
    if("PREPARE".equals(stage))db.update("UPDATE drilling_automation_job SET status='SUPERSEDED',finished_at=CURRENT_TIMESTAMP(3) WHERE field_id=? AND wellbore_id=? AND stage='PREPARE' AND event_id<? AND status IN ('QUEUED','RETRY')",parent.get("field_id"),bore,parent.get("event_id"));
    db.update("INSERT IGNORE INTO drilling_automation_job(event_id,field_id,wellbore_id,stage,input_json) VALUES(?,?,?,?,?)",
      parent.get("event_id"),parent.get("field_id"),bore,stage,JSON.toJSONString(input));
  }
  private void execute(Map<String,Object> job){
    long started=System.nanoTime();String stage=job.get("stage").toString();
    var input=AutomationInputs.obj(job.get("input_json"));
    try{
      var policy=AutomationPolicy.from(configs.defaults());
      if(!AutomationPolicy.enabled(policy,"enabled")){complete(job,"DISABLED",Map.of());return;}
      if("PREPARE".equals(stage)){
        if(db.queryForObject("SELECT COUNT(*) FROM drilling_automation_event WHERE field_id=? AND event_id>?",Integer.class,job.get("field_id"),job.get("event_id"))>0){complete(job,"SUPERSEDED",Map.of("message","较新的工程事件已接管本轮计算"));return;}
        input=inputs.seal(AutomationInputs.id(job.get("field_id")),AutomationInputs.id(job.get("wellbore_id")),configs.current());
        input.put("event_id",job.get("event_id"));
        var sealed=input;
        tx.executeWithoutResult(s->{
          if(!own(job))return;
          db.update("UPDATE drilling_automation_job SET input_json=? WHERE job_id=?",JSON.toJSONString(sealed),job.get("job_id"));
          if(AutomationPolicy.enabled(policy,"collisionEnabled"))enqueue(job,job.get("wellbore_id"),"COLLISION",sealed);
          if(AutomationPolicy.enabled(policy,"predictionEnabled"))enqueue(job,job.get("wellbore_id"),"PREDICTION",sealed);
          enqueue(job,job.get("wellbore_id"),"LEARNING",sealed);
          finish(job,"SUCCEEDED",Map.of("reference_version",sealed.get("survey_version_id")));
        });return;
      }
      if(!current(input)){complete(job,"SUPERSEDED",Map.of("message","输入已被新正式版本或新工程参数替代，保留历史但不发布过期结果"));return;}
      var sealedDefaults=AutomationInputs.obj(input.get("defaults"));
      if("LEARNING".equals(stage)){
        learning.dataCommitted(AutomationInputs.id(input.get("field_id")),AutomationInputs.id(input.get("wellbore_id")));
        complete(job,"SUCCEEDED",Map.of("message","已通知后台增量训练调度器"));return;
      }
      if("PREDICTION".equals(stage)){predict(job,input);return;}
      if("PREDICTED_COLLISION".equals(stage)){
        var base=db.queryForList("SELECT status FROM drilling_automation_job WHERE event_id=? AND wellbore_id=? AND stage='COLLISION'",job.get("event_id"),job.get("wellbore_id"));
        if(!base.isEmpty()&&Set.of("RUNNING","QUEUED","RETRY").contains(String.valueOf(base.get(0).get("status")))){
          db.update("UPDATE drilling_automation_job SET status='QUEUED',attempts=GREATEST(0,attempts-1),owner=NULL,lease_until=NULL,available_at=TIMESTAMPADD(MICROSECOND,250000,CURRENT_TIMESTAMP(3)) WHERE job_id=? AND owner=?",job.get("job_id"),owner);return;
        }
      }
      var approved=db.queryForList("SELECT policy_hash,profiles_json FROM drilling_automation_approval WHERE field_id=? AND policy_hash=?",input.get("field_id"),NativeEngineSupport.automationPolicyHash(sealedDefaults));
      if(approved.isEmpty())throw new Waiting("WAITING_CONFIGURATION","请在工程参数中确认自动防碰和再规划使用的配置");
      if(!inputs.approvedProfiles(input,approved.get(0).get("profiles_json")))throw new Waiting("WAITING_CONFIGURATION","当前轨迹使用了新的测量工具或误差参数，请人工核对后确认配置");
      Map<String,Object> request;
      if("REPLANNING".equals(stage)){
        if(deferReplanning(job,policy))return;
        // Do not silently replace the configured geometry limits or target.
        try{request=inputs.planning(input);}catch(IllegalArgumentException e){throw new Waiting("WAITING_TARGET",e.getMessage());}
        request.put("execution_timeout_seconds",AutomationInputs.obj(sealedDefaults.get("planning")).getOrDefault("realtimeBudgetSeconds",30));
        request.remove("max_wait_seconds");
      }else request=inputs.network(input);
      if(!"REPLANNING".equals(stage)&&AutomationInputs.rows(request.get("neighbors")).isEmpty()){
        complete(job,"NO_NEIGHBORS",Map.of("message","当前没有符合已确认关系和坐标要求的邻井"));return;
      }
      if("PREDICTED_COLLISION".equals(stage)){
        var ref=AutomationInputs.obj(request.get("reference"));var stations=new ArrayList<>(AutomationInputs.rows(ref.get("stations")));
        for(var p:AutomationInputs.rows(input.get("predicted_stations"))){var row=new LinkedHashMap<>(p);row.put("source","PREDICTED_TRAINED_MODEL");row.put("predicted",true);stations.add(row);}
        ref.put("stations",stations);request.put("reference",ref);
      }
      var wire=new LinkedHashMap<>(request);wire.remove("input_versions");
      var output=engine.json("REPLANNING".equals(stage)?"/trajectory-plan/solve":"/anti-collision/network-scan",wire);
      output.put("automation_event_id",job.get("event_id"));output.put("automation_job_id",job.get("job_id"));
      output.put("engineering_config_version",input.get("engineering_config_version"));
      output.put("automatic_proposal","REPLANNING".equals(stage));
      output.put("activation_state","REPLANNING".equals(stage)?"PROPOSED":"NOT_APPLICABLE");
      output.put("closed_loop_seconds",(System.nanoTime()-started)/1e9);
      var bound=input;
      tx.executeWithoutResult(s->{
        if(!own(job))return;
        inputs.lockPublication(AutomationInputs.id(bound.get("field_id")));
        if(!current(bound)){finish(job,"SUPERSEDED",Map.of());return;}
        results.save(stage,request,output,"closed-loop");
        snapshots.capture("REPLANNING".equals(stage)?"REPLANNING":"COLLISION",AutomationInputs.id(output.get("REPLANNING".equals(stage)?"plan_id":"task_id")),AutomationInputs.id(bound.get("field_id")),bound,Map.of("engineering_config_version",bound.get("engineering_config_version"),"defaults",sealedDefaults),new Timestamp(System.currentTimeMillis()-(long)((System.nanoTime()-started)/1e6)));
        if(!"REPLANNING".equals(stage)&&"COMPLETED".equals(output.get("status"))&&AutomationPolicy.enabled(policy,"replanningEnabled")&&AutomationPolicy.rank(output.get("operational_risk_level"))>=AutomationPolicy.rank(policy.get("replanningMinimumLevel"))){
          var next=new LinkedHashMap<>(bound);next.put("risk_job_id",job.get("job_id"));next.put("risk_level",output.get("operational_risk_level"));enqueue(job,job.get("wellbore_id"),"REPLANNING",next);
        }
        boolean incomplete=!"REPLANNING".equals(stage)&&!"COMPLETED".equals(output.get("status"));
        finish(job,incomplete?"INCOMPLETE":"SUCCEEDED",Map.of("record_key",output.get("history_record_key"),"status",String.valueOf(output.get("status")),"elapsed_seconds",(System.nanoTime()-started)/1e9,"message",incomplete?"部分井对评价失败，请检查明细；未将失败井对视为安全":""));
      });
    }catch(Waiting e){complete(job,e.status,Map.of("message",e.getMessage()));}
    catch(Exception e){
      var p=AutomationPolicy.from(configs.defaults());int attempt=((Number)job.get("attempts")).intValue();
      String status=e instanceof IllegalArgumentException||attempt>=((Number)p.get("maxRetries")).intValue()?"FAILED":"RETRY";
      String message=Objects.toString(e.getMessage(),e.getClass().getSimpleName());
      db.update("UPDATE drilling_automation_job SET status=?,error_message=?,owner=NULL,lease_until=NULL,available_at=TIMESTAMPADD(SECOND,?,CURRENT_TIMESTAMP(3)),finished_at=IF(?='FAILED',CURRENT_TIMESTAMP(3),NULL) WHERE job_id=? AND owner=?",
        status,message.substring(0,Math.min(1900,message.length())),Math.min(60,1L<<Math.min(attempt,6)),status,job.get("job_id"),owner);
    }
  }
  private void predict(Map<String,Object> job,Map<String,Object> input){
    var defaults=AutomationInputs.obj(input.get("defaults"));var p=AutomationInputs.obj(defaults.get("prediction"));
    if(p.get("modelVersionId")==null||Objects.toString(p.get("templateRuntimePath"),"").isBlank())throw new Waiting("WAITING_MODEL","尚未配置已训练模型与推理适配器，未生成替代预测");
    var model=db.queryForList("SELECT m.model_version_id,f.object_key FROM model_version m JOIN data_file f ON f.file_id=m.file_id WHERE m.model_version_id=? AND m.status='READY' AND f.status='ACTIVE'",p.get("modelVersionId"));
    var templates=db.queryForList("SELECT t.template_id FROM training_template t JOIN data_file f ON f.file_id=t.file_id WHERE t.runtime_path=? AND t.status='ACTIVE' AND f.status='ACTIVE' AND f.file_category='TEMPLATE' AND f.is_template='1'",p.get("templateRuntimePath"));
    if(model.size()!=1||templates.isEmpty())throw new Waiting("WAITING_MODEL","模型或推理适配器已停用");
    var v=inputs.version(AutomationInputs.id(input.get("field_id")),AutomationInputs.id(input.get("survey_version_id")));var stations=AutomationInputs.rows(v.get("stations"));
    var inference=new LinkedHashMap<String,Object>();String key=model.get(0).get("object_key").toString().replace('\\','/');inference.put("model_path",key.substring(key.lastIndexOf('/')+1));
    inference.put("script",p.get("templateRuntimePath"));inference.put("device",p.getOrDefault("device","auto"));inference.put("timeout_seconds",p.getOrDefault("timeoutSeconds",30));
    inference.put("input",Map.of("contract","drilling.pose-extrapolation.v1","stations",stations,"current_pose",new LinkedHashMap<>(stations.get(stations.size()-1)),"prediction_step",p.getOrDefault("predictionStep",9.),"prediction_steps",List.of(9,28,p.getOrDefault("predictionStep",9.))));
    var response=engine.json("/infer",inference);var prediction=AutomationInputs.obj(response.get("result"));
    var points=AutomationInputs.rows(prediction.get("predicted_stations"));if(points.isEmpty()&&prediction.get("predicted_pose") instanceof Map<?,?>)points=List.of(AutomationInputs.obj(prediction.get("predicted_pose")));
    if(points.isEmpty())throw new IllegalArgumentException("模型结果缺少有效未来测点");
    var predicted=points;String task="automation-"+job.get("job_id");
    var saved=new LinkedHashMap<String,Object>(Map.of("task_id",task,"status","SUCCEEDED","result",prediction,"model_version",p.get("modelVersionId"),"survey_version_id",input.get("survey_version_id"),"field_id",input.get("field_id"),"well_id",input.get("well_id")));
    tx.executeWithoutResult(s->{
      if(!own(job))return;inputs.lockPublication(AutomationInputs.id(input.get("field_id")));if(!current(input)){finish(job,"SUPERSEDED",Map.of());return;}
      db.update("INSERT INTO prediction_task(task_id,field_id,well_id,survey_version_id,prediction_step,model_version,device,status,input_summary_json,result_json,create_by) VALUES(?,?,?,?,?,?,?,'SUCCEEDED',?,?,'closed-loop') ON DUPLICATE KEY UPDATE task_id=VALUES(task_id)",task,input.get("field_id"),input.get("well_id"),input.get("survey_version_id"),p.getOrDefault("predictionStep",9.),p.get("modelVersionId").toString(),p.getOrDefault("device","auto"),JSON.toJSONString(input),JSON.toJSONString(saved));
      Long id=db.queryForObject("SELECT prediction_id FROM prediction_task WHERE task_id=?",Long.class,task);
      snapshots.capture("PREDICTION",id,AutomationInputs.id(input.get("field_id")),input);
      var next=new LinkedHashMap<>(input);next.put("predicted_stations",predicted);next.put("prediction_task_id",task);if(AutomationPolicy.enabled(AutomationPolicy.from(defaults),"collisionEnabled"))enqueue(job,job.get("wellbore_id"),"PREDICTED_COLLISION",next);
      finish(job,"SUCCEEDED",Map.of("prediction_task_id",task,"model_version_id",p.get("modelVersionId")));
    });
  }
  private boolean deferReplanning(Map<String,Object> job,Map<String,Object> policy){
    return Boolean.TRUE.equals(tx.execute(s->{
      if(!own(job))return true;
      db.queryForList("SELECT wellbore_id FROM drilling_wellbore WHERE wellbore_id=? FOR UPDATE",job.get("wellbore_id"));
      var other=db.queryForList("SELECT status,finished_at FROM drilling_automation_job WHERE field_id=? AND wellbore_id=? AND stage='REPLANNING' AND job_id<>? AND status IN ('RUNNING','SUCCEEDED') ORDER BY job_id DESC LIMIT 1",job.get("field_id"),job.get("wellbore_id"),job.get("job_id"));
      if(other.isEmpty())return false;
      long wait=1000;
      if(!"RUNNING".equals(other.get(0).get("status")))wait=((Timestamp)other.get(0).get("finished_at")).getTime()+((Number)policy.get("replanningCooldownSeconds")).longValue()*1000-System.currentTimeMillis();
      if(wait<=0)return false;
      db.update("UPDATE drilling_automation_job SET status='QUEUED',attempts=GREATEST(0,attempts-1),owner=NULL,lease_until=NULL,available_at=TIMESTAMPADD(MICROSECOND,?,CURRENT_TIMESTAMP(3)) WHERE job_id=? AND owner=?",wait*1000,job.get("job_id"),owner);return true;
    }));
  }
  private boolean current(Map<String,Object> input){
    Integer n=db.queryForObject("SELECT COUNT(*) FROM drilling_trajectory_head h JOIN drilling_wellbore b ON b.wellbore_id=h.wellbore_id JOIN drilling_well w ON w.well_id=b.well_id WHERE h.wellbore_id=? AND h.trajectory_kind='ACTUAL' AND h.survey_version_id=? AND b.engineering_status='DRILLING' AND w.status<>'ARCHIVED'",Integer.class,input.get("wellbore_id"),input.get("survey_version_id"));
    return n!=null&&n==1&&Objects.equals(db.queryForObject("SELECT MAX(config_version) FROM drilling_engineering_config",String.class),String.valueOf(input.get("engineering_config_version")))&&Objects.equals(input.get("scope_hash"),inputs.scopeHash(AutomationInputs.id(input.get("field_id"))));
  }
  private boolean own(Map<String,Object> job){return !db.queryForList("SELECT job_id FROM drilling_automation_job WHERE job_id=? AND owner=? AND status='RUNNING' FOR UPDATE",job.get("job_id"),owner).isEmpty();}
  private void complete(Map<String,Object> job,String state,Map<String,Object> result){tx.executeWithoutResult(s->{if(own(job))finish(job,state,result);});}
  private void finish(Map<String,Object> job,String state,Map<String,Object> result){db.update("UPDATE drilling_automation_job SET status=?,result_json=?,error_message=NULL,owner=NULL,lease_until=NULL,finished_at=CURRENT_TIMESTAMP(3) WHERE job_id=? AND owner=?",state,JSON.toJSONString(result),job.get("job_id"),owner);}
  @jakarta.annotation.PreDestroy public void close(){fastPool.shutdownNow();slowPool.shutdownNow();}
  private static class Waiting extends RuntimeException{final String status;Waiting(String status,String message){super(message);this.status=status;}}
}
