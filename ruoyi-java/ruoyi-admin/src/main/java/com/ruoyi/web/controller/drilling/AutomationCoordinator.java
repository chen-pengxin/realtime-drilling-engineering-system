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
@org.springframework.context.annotation.DependsOn("runtimeParameters")
public class AutomationCoordinator {
  private final JdbcTemplate db;
  private final TransactionTemplate tx;
  private final AutomationInputs inputs;
  private final NativeEngineSupport engine;
  private final EngineeringConfigService configs;
  private final AlgorithmResultStore results;
  private final IncrementalLearningService learning;
  @org.springframework.beans.factory.annotation.Autowired private PredictionAssessmentSupport predictionAssessment;
  private final AutomationTriggers triggers;
  private final com.ruoyi.web.controller.drilling.centers.TaskRunStore snapshots;

  private final ThreadPoolExecutor fastPool=pool("drilling-live-collision");
  private final ThreadPoolExecutor slowPool=pool("drilling-model-planning");
  private final AtomicInteger fastActive=new AtomicInteger(),slowActive=new AtomicInteger();
  private final ThreadPoolExecutor livePool=pool("drilling-live-priority");
  private final AtomicInteger liveActive=new AtomicInteger();
  private final ThreadPoolExecutor predictionPool=pool("drilling-live-prediction");
  private final AtomicInteger predictionActive=new AtomicInteger();
  private final Map<Long,String> running=new ConcurrentHashMap<>();
  private final Map<Long,Long> livePublished=new ConcurrentHashMap<>();
  private static ThreadPoolExecutor pool(String name){
    return new ThreadPoolExecutor(2,2,0,TimeUnit.SECONDS,new ArrayBlockingQueue<>(RuntimeParameters.integer("automation.queueCapacity")),r->{var t=new Thread(r,name);t.setDaemon(true);return t;});
  }
  public void applyRuntimeConfiguration(){
    RuntimeParameters.resize(livePool,RuntimeParameters.integer("automation.liveWorkers"));
    RuntimeParameters.resize(fastPool,RuntimeParameters.integer("automation.collisionWorkers"));
    RuntimeParameters.resize(predictionPool,RuntimeParameters.integer("automation.predictionWorkers"));
    RuntimeParameters.resize(slowPool,RuntimeParameters.integer("automation.planningWorkers"));
  }
  public AutomationCoordinator(JdbcTemplate db,PlatformTransactionManager manager,AutomationOutbox outbox,
      AutomationInputs inputs,NativeEngineSupport engine,EngineeringConfigService configs,
      AlgorithmResultStore results,IncrementalLearningService learning,
      com.ruoyi.web.controller.drilling.centers.TaskRunStore snapshots){
    applyRuntimeConfiguration();
    this.db=db;tx=new TransactionTemplate(manager);tx.setIsolationLevel(org.springframework.transaction.TransactionDefinition.ISOLATION_READ_COMMITTED);this.inputs=inputs;this.engine=engine;
    this.configs=configs;this.results=results;this.learning=learning;this.snapshots=snapshots;
    triggers=new AutomationTriggers(db,configs);
  }
  @Scheduled(fixedDelayString="#{@runtimeParameters.integer('automation.pollMs')}",initialDelay=20000)
  public synchronized void poll(){
    try{
      if(maintenance())return;
      releasePending();
      // A crashed owner loses its lease. The committed input and completed
      // preceding stages survive; only this stage is replayed.
      recoverExpired();
      while(liveActive.get()<livePool.getCorePoolSize()){var job=claim(true,true);if(job==null)break;
        if(!launch(job,liveActive,livePool))break;
      }
      while(predictionActive.get()<predictionPool.getCorePoolSize()){var job=claimPrediction();if(job==null)break;
        if(!launch(job,predictionActive,predictionPool))break;
      }
      submit(true,fastActive,fastPool);submit(false,slowActive,slowPool);
    }catch(Exception e){org.slf4j.LoggerFactory.getLogger(getClass()).warn("后台自动任务调度失败: {}",e.getMessage());}
  }
  @Scheduled(fixedDelayString="#{@runtimeParameters.integer('automation.heartbeatMs')}",initialDelay=20000) public void heartbeat(){
    for(var entry:running.entrySet())db.update("UPDATE drilling_automation_job SET lease_until=TIMESTAMPADD(SECOND,"+RuntimeParameters.integer("automation.leaseSeconds")+",CURRENT_TIMESTAMP(3)) WHERE job_id=? AND owner=? AND status='RUNNING' AND lease_until>CURRENT_TIMESTAMP(3)",entry.getKey(),entry.getValue());
  }
  /** Reconcile committed heads after restart and non-head relationship/status edits. */
  @Scheduled(fixedDelayString="#{@runtimeParameters.integer('automation.reconcileMs')}",initialDelay=21000) public void reconcile(){
    if(maintenance())return;
    for(var field:db.queryForList("SELECT DISTINCT x.well_group_id FROM drilling_well_group_wellbore x JOIN drilling_well_group f ON f.well_group_id=x.well_group_id JOIN drilling_wellbore b ON b.wellbore_id=x.wellbore_id JOIN drilling_trajectory_head h ON h.wellbore_id=b.wellbore_id AND (h.trajectory_kind='ACTUAL' OR (h.trajectory_kind='DESIGN' AND NOT EXISTS(SELECT 1 FROM drilling_trajectory_head a WHERE a.wellbore_id=h.wellbore_id AND a.trajectory_kind='ACTUAL'))) WHERE f.status='0' AND NOT EXISTS(SELECT 1 FROM "+FileSql.DIRECTORIES+" hidden WHERE hidden.wellbore_id=b.wellbore_id AND hidden.well_group_id=x.well_group_id AND hidden.node_type='WELLBORE' AND hidden.status='ARCHIVED')")){
      Long id=AutomationInputs.id(field.get("well_group_id"));String hash=inputs.scopeHash(id),relations=inputs.relationsHash(id);
      tx.executeWithoutResult(s->{
        if(maintenance())return;
        db.update("INSERT IGNORE INTO drilling_automation_scope(well_group_id,scope_hash) VALUES(?,'')",id);
        var previous=db.queryForMap("SELECT scope_hash,relations_hash FROM drilling_automation_scope WHERE well_group_id=? FOR UPDATE",id);String old=String.valueOf(previous.get("scope_hash"));
        boolean initial=old.isBlank(),scopeChanged=!Objects.equals(relations,previous.get("relations_hash"));
        db.update("UPDATE drilling_automation_scope SET scope_hash=?,relations_hash=? WHERE well_group_id=?",hash,relations,id);
        // Head changes are written to the outbox in the same transaction as
        // publication. The field hash observes them, but must not turn each
        // per-well append into a second field-wide scan event.
        if(!initial&&!scopeChanged)return;
        String type=initial?"STARTUP":"SCOPE_CHANGED";
        db.update("INSERT INTO drilling_automation_event(well_group_id,wellbore_id,survey_version_id,trajectory_kind,event_key,event_type) SELECT x.well_group_id,h.wellbore_id,h.survey_version_id,h.trajectory_kind,?,? FROM drilling_well_group_wellbore x JOIN drilling_trajectory_head h ON h.wellbore_id=x.wellbore_id AND (h.trajectory_kind='ACTUAL' OR (h.trajectory_kind='DESIGN' AND NOT EXISTS(SELECT 1 FROM drilling_trajectory_head a WHERE a.wellbore_id=h.wellbore_id AND a.trajectory_kind='ACTUAL'))) WHERE x.well_group_id=? ORDER BY h.wellbore_id LIMIT 1",UUID.randomUUID().toString(),type,id);
      });
    }
  }
  /** Repair missing/stale results once per committed scope, shared by all browsers. */
  public Map<String,Object> ensureCollision(Long field,Long bore){
    if(maintenance())return Map.of("status","MAINTENANCE");
    if(!DrillingTargetPolicy.current(db,field,bore))return Map.of("status","NOT_DRILLING");
    var policy=AutomationPolicy.from(configs.defaults());
    if(!AutomationPolicy.stageEnabled(policy,"COLLISION")||!AutomationPolicy.eventEnabled(policy,"COLLISION_REPAIR"))return Map.of("status","DISABLED");
    var heads=db.queryForList("SELECT h.survey_version_id,h.trajectory_kind FROM drilling_trajectory_head h JOIN drilling_wellbore b ON b.wellbore_id=h.wellbore_id JOIN drilling_well w ON w.well_id=b.well_id JOIN drilling_well_group_wellbore x ON x.wellbore_id=b.wellbore_id WHERE x.well_group_id=? AND b.wellbore_id=? AND h.trajectory_kind='ACTUAL' AND NOT EXISTS(SELECT 1 FROM "+FileSql.DIRECTORIES+" hidden WHERE hidden.wellbore_id=b.wellbore_id AND hidden.well_group_id=x.well_group_id AND hidden.node_type='WELLBORE' AND hidden.status='ARCHIVED') AND w.status<>'ARCHIVED' ORDER BY h.trajectory_kind",field,bore);
    if(heads.isEmpty())return Map.of("status","NO_INPUT");
    var head=heads.get(0);
    // Polling a saved result must not turn a defaults edit into a historical
    // rescan. Geometry/relationship changes still use the normal repair path.
    var saved=db.queryForList("SELECT t.result_summary_json FROM anti_collision_task t WHERE t.well_group_id=? AND t.reference_survey_version_id=? AND t.status IN ('SUCCESS','INCOMPLETE') ORDER BY t.task_id DESC LIMIT 1",field,head.get("survey_version_id"));
    if(!saved.isEmpty()){
      var context=AutomationInputs.obj(AutomationInputs.obj(saved.get(0).get("result_summary_json")).get("evaluation_context"));
      if(CollisionEvaluationContext.POLICY.equals(context.get("policy_version"))
          &&Objects.equals(context.get("scope_hash"),CollisionEvaluationContext.scope(db,field,head.get("survey_version_id")))
          &&context.get("defaults") instanceof Map<?,?>
          &&!EngineeringComputationConfig.matches(AutomationInputs.obj(context.get("defaults")),configs.defaults(),"COLLISION"))return Map.of("status","DEFAULTS_CHANGED");
    }
    String key=NativeEngineSupport.hash("collision-repair-v4:"+field+":"+bore+":"+inputs.scopeHash(field)+":"+EngineeringComputationConfig.signature(configs.defaults(),"COLLISION")+":"+CollisionEvaluationContext.POLICY);
    return tx.execute(s->{
      if(db.queryForObject("SELECT COUNT(*) FROM drilling_automation_pending WHERE well_group_id=? AND wellbore_id=?",Integer.class,field,bore)>0
          ||db.queryForObject("SELECT COUNT(*) FROM drilling_automation_job WHERE well_group_id=? AND wellbore_id=? AND stage IN ('PREPARE','COLLISION') AND status IN ('QUEUED','RUNNING','RETRY')",Integer.class,field,bore)>0)return Map.of("status","QUEUED");
      int created=db.update("INSERT IGNORE INTO drilling_automation_event(well_group_id,wellbore_id,survey_version_id,trajectory_kind,event_key,event_type,dispatched) VALUES(?,?,?,?,?,'COLLISION_REPAIR',TRUE)",field,bore,head.get("survey_version_id"),head.get("trajectory_kind"),key);
      if(created>0){
        Long event=db.queryForObject("SELECT event_id FROM drilling_automation_event WHERE well_group_id=? AND event_key=?",Long.class,field,key);
        queueCollisionRepair(field,bore,event);
      }
      return Map.of("status",created>0?"QUEUED":"ALREADY_REQUESTED");
    });
  }
  void queueCollisionRepair(Long field,Long bore,Long event){
    // A browser repair requests collision only. A concurrent committed input
    // already pending also owns prediction/training and must keep its event.
    db.update("INSERT INTO drilling_automation_pending(well_group_id,wellbore_id,event_id,event_type) VALUES(?,?,?,'COLLISION_REPAIR') ON DUPLICATE KEY UPDATE event_id=event_id",field,bore,event);
  }
  @Scheduled(fixedDelayString="#{@runtimeParameters.integer('automation.pollMs')}",initialDelay=20000)
  public void dispatchEvents(){
    try { if(!maintenance())dispatch(); }
    catch(Exception e){org.slf4j.LoggerFactory.getLogger(getClass()).warn("自动事件分发失败: {}",e.getMessage());}
  }
  @Scheduled(fixedDelayString="#{@runtimeParameters.integer('automation.pollMs')}",initialDelay=20000)
  public void dispatchLiveEvents(){
    try {
      if(maintenance())return;
      var policy=AutomationPolicy.from(configs.defaults());
      if(!AutomationPolicy.enabled(policy,"enabled")||!AutomationPolicy.eventEnabled(policy,"VERSION_CHANGED"))return;
      for(var event:db.queryForList("SELECT e.* FROM drilling_automation_event e JOIN drilling_trajectory_head h ON h.wellbore_id=e.wellbore_id AND h.survey_version_id=e.survey_version_id WHERE e.dispatched=FALSE AND e.event_type='VERSION_CHANGED' AND e.timing_json IS NOT NULL ORDER BY e.event_id DESC LIMIT 100")){
        Long bore=AutomationInputs.id(event.get("wellbore_id")),id=AutomationInputs.id(event.get("event_id"));
        if(id.equals(livePublished.get(bore)))continue;
        tx.executeWithoutResult(s->publishPending(event,List.of(bore),"VERSION_CHANGED"));
        livePublished.put(bore,id);
      }
    } catch(Exception e){org.slf4j.LoggerFactory.getLogger(getClass()).warn("实时事件分发失败: {}",e.getMessage());}
  }
  void dispatch(){
    var policy=AutomationPolicy.from(configs.defaults());
    // Discovery may transform trajectory bounds through the numerical service.
    // Do that before locking the outbox row; only publication holds row locks.
    for(var event:db.queryForList("SELECT * FROM drilling_automation_event WHERE dispatched=FALSE ORDER BY event_id DESC LIMIT 100")){
      String type=Objects.toString(event.get("event_type"),"VERSION_CHANGED");
      // Superseded commits retain their audit rows but need no geometry RPC.
      boolean obsolete="VERSION_CHANGED".equals(type)
        ? db.queryForObject("SELECT COUNT(*) FROM drilling_trajectory_head WHERE wellbore_id=? AND trajectory_kind=? AND survey_version_id=?",Integer.class,event.get("wellbore_id"),event.get("trajectory_kind"),event.get("survey_version_id"))==0
        : "NEIGHBORS_CHANGED".equals(type)
        ? db.queryForObject("SELECT COUNT(*) FROM drilling_automation_event WHERE well_group_id=? AND wellbore_id=? AND event_type=? AND event_id>? AND dispatched=FALSE",Integer.class,event.get("well_group_id"),event.get("wellbore_id"),type,event.get("event_id"))>0
        : db.queryForObject("SELECT COUNT(*) FROM drilling_automation_event WHERE well_group_id=? AND event_type=? AND event_id>? AND dispatched=FALSE",Integer.class,event.get("well_group_id"),type,event.get("event_id"))>0;
      if(obsolete){db.update("UPDATE drilling_automation_event SET dispatched=TRUE WHERE event_id=?",event.get("event_id"));continue;}
      boolean enabled=AutomationPolicy.enabled(policy,"enabled")&&AutomationPolicy.eventEnabled(policy,type);
      boolean primary=enabled&&"VERSION_CHANGED".equals(type);
      if(primary)tx.executeWithoutResult(s->publishPending(event,List.of(AutomationInputs.id(event.get("wellbore_id"))),type));
      var targets=enabled?eventTargets(event,type):List.<Long>of();
      if(primary)targets=targets.stream().filter(id->!id.equals(AutomationInputs.id(event.get("wellbore_id")))).toList();
      var dependencies=targets;
      tx.executeWithoutResult(s->{
        if(maintenance())return;
        if(db.queryForList("SELECT event_id FROM drilling_automation_event WHERE event_id=? AND dispatched=FALSE FOR UPDATE SKIP LOCKED",event.get("event_id")).isEmpty())return;
        publishPending(event,dependencies,type);
        db.update("UPDATE drilling_automation_event SET dispatched=TRUE WHERE event_id=?",event.get("event_id"));
      });
    }
  }
  private void publishPending(Map<String,Object> event,List<Long> targets,String type){
        Long field=AutomationInputs.id(event.get("well_group_id"));
        for(Long bore:targets){
          var subjects=db.queryForList("SELECT b.wellbore_id,b.engineering_status,w.status AS well_status FROM drilling_well_group_wellbore x JOIN drilling_wellbore b ON b.wellbore_id=x.wellbore_id JOIN drilling_well w ON w.well_id=b.well_id JOIN drilling_trajectory_head h ON h.wellbore_id=b.wellbore_id AND h.trajectory_kind='ACTUAL' WHERE x.well_group_id=? AND b.wellbore_id=? AND NOT EXISTS(SELECT 1 FROM "+FileSql.DIRECTORIES+" hidden WHERE hidden.wellbore_id=b.wellbore_id AND hidden.well_group_id=x.well_group_id AND hidden.node_type='WELLBORE' AND hidden.status='ARCHIVED') AND w.status<>'ARCHIVED'",field,bore);
          if(subjects.size()!=1||!DrillingTargetPolicy.eligible(subjects.get(0)))continue;
          db.update("INSERT INTO drilling_automation_pending(well_group_id,wellbore_id,event_id,event_type) VALUES(?,?,?,?) ON DUPLICATE KEY UPDATE event_type=IF(event_type<>'MODEL_CHANGED' AND VALUES(event_type)='MODEL_CHANGED',event_type,IF(VALUES(event_id)>=event_id,VALUES(event_type),event_type)),event_id=GREATEST(event_id,VALUES(event_id))",field,bore,event.get("event_id"),type);
          // A queued preparation of older inputs must not block release of
          // the latest committed relationship/version behind a field backlog.
          supersedeQueued(field,bore,"PREPARE",event.get("event_id"));
        }
  }
  private List<Long> eventTargets(Map<String,Object> event,String type){
    Long field=AutomationInputs.id(event.get("well_group_id"));
    Long changed=AutomationInputs.id(event.get("wellbore_id"));
    var fieldBores=new ArrayList<Long>();
    var dependentReferences=new LinkedHashSet<Long>();
    if(Set.of("STARTUP","CONFIG_CHANGED","SCOPE_CHANGED","MODEL_CHANGED").contains(type)){
      for(var bore:db.queryForList("SELECT b.wellbore_id FROM drilling_well_group_wellbore x JOIN drilling_wellbore b ON b.wellbore_id=x.wellbore_id JOIN drilling_well w ON w.well_id=b.well_id JOIN drilling_trajectory_head h ON h.wellbore_id=b.wellbore_id AND (h.trajectory_kind='ACTUAL' OR (h.trajectory_kind='DESIGN' AND NOT EXISTS(SELECT 1 FROM drilling_trajectory_head a WHERE a.wellbore_id=h.wellbore_id AND a.trajectory_kind='ACTUAL'))) WHERE x.well_group_id=? AND x.purpose='SUBJECT' AND NOT EXISTS(SELECT 1 FROM "+FileSql.DIRECTORIES+" hidden WHERE hidden.wellbore_id=b.wellbore_id AND hidden.well_group_id=x.well_group_id AND hidden.node_type='WELLBORE' AND hidden.status='ARCHIVED') AND "+DrillingTargetPolicy.AUTOMATIC_SQL,field))
        fieldBores.add(AutomationInputs.id(bore.get("wellbore_id")));
    }else if("VERSION_CHANGED".equals(type)){
      for(var row:db.queryForList("SELECT DISTINCT reference.wellbore_id FROM anti_collision_task t JOIN anti_collision_task_well pair ON pair.task_id=t.task_id AND pair.role='NEIGHBOR' JOIN drilling_trajectory_version neighbor ON neighbor.survey_version_id=pair.survey_version_id JOIN drilling_trajectory_version reference ON reference.survey_version_id=t.reference_survey_version_id JOIN drilling_trajectory_head current_reference ON current_reference.wellbore_id=reference.wellbore_id AND current_reference.trajectory_kind=reference.trajectory_kind AND current_reference.survey_version_id=reference.survey_version_id JOIN drilling_well_group_wellbore x ON x.wellbore_id=reference.wellbore_id AND x.well_group_id=t.well_group_id JOIN drilling_wellbore b ON b.wellbore_id=reference.wellbore_id JOIN drilling_well w ON w.well_id=b.well_id WHERE t.well_group_id=? AND neighbor.wellbore_id=? AND t.status IN ('SUCCESS','INCOMPLETE') AND NOT EXISTS(SELECT 1 FROM "+FileSql.DIRECTORIES+" hidden WHERE hidden.wellbore_id=b.wellbore_id AND hidden.well_group_id=x.well_group_id AND hidden.node_type='WELLBORE' AND hidden.status='ARCHIVED') AND "+DrillingTargetPolicy.AUTOMATIC_SQL,field,changed))
        dependentReferences.add(AutomationInputs.id(row.get("wellbore_id")));
      for(var row:db.queryForList("SELECT reference_wellbore_id FROM drilling_neighbor_selection WHERE well_group_id=? AND neighbor_wellbore_id=? AND included=1",field,changed))
        dependentReferences.add(AutomationInputs.id(row.get("reference_wellbore_id")));
      dependentReferences.addAll(inputs.newlyAffectedReferences(field,changed,dependentReferences));
    }
    return AutomationImpactSelector.targets(type,String.valueOf(event.get("trajectory_kind")),changed,fieldBores,dependentReferences);
  }
  private void releasePending(){
    var policy=AutomationPolicy.from(configs.defaults());long window=((Number)policy.get("eventBatchWindowMs")).longValue();
    tx.executeWithoutResult(s->{
      for(var pending:db.queryForList("SELECT * FROM drilling_automation_pending p WHERE first_seen_at<=TIMESTAMPADD(MICROSECOND,?,CURRENT_TIMESTAMP(3)) AND NOT EXISTS(SELECT 1 FROM drilling_automation_job j WHERE j.well_group_id=p.well_group_id AND j.wellbore_id=p.wellbore_id AND j.stage='PREPARE' AND j.status IN ('RUNNING','QUEUED','RETRY')) ORDER BY CASE WHEN EXISTS(SELECT 1 FROM drilling_automation_event e WHERE e.event_id=p.event_id AND e.wellbore_id=p.wellbore_id AND e.timing_json IS NOT NULL) THEN 0 ELSE 1 END,first_seen_at LIMIT 20 FOR UPDATE SKIP LOCKED",-window*1000)){
        if(!DrillingTargetPolicy.current(db,pending.get("well_group_id"),pending.get("wellbore_id"))){db.update("DELETE FROM drilling_automation_pending WHERE well_group_id=? AND wellbore_id=?",pending.get("well_group_id"),pending.get("wellbore_id"));continue;}
        if(Set.of("CONFIG_CHANGED","MODEL_CHANGED").contains(String.valueOf(pending.get("event_type")))||!AutomationPolicy.enabled(policy,"enabled")||!AutomationPolicy.eventEnabled(policy,pending.get("event_type"))){db.update("DELETE FROM drilling_automation_pending WHERE well_group_id=? AND wellbore_id=?",pending.get("well_group_id"),pending.get("wellbore_id"));continue;}
        enqueue(pending,pending.get("wellbore_id"),"PREPARE",new LinkedHashMap<>(Map.of("event_type",pending.get("event_type"))));
        db.update("DELETE FROM drilling_automation_pending WHERE well_group_id=? AND wellbore_id=?",pending.get("well_group_id"),pending.get("wellbore_id"));
      }
    });
  }
  private void submit(boolean fast,AtomicInteger active,ThreadPoolExecutor pool){
    while(active.get()<pool.getCorePoolSize()){var job=claim(fast);if(job==null)break;
      if(!launch(job,active,pool))break;
    }
  }
  private boolean launch(Map<String,Object> job,AtomicInteger active,ThreadPoolExecutor pool){
    Long id=AutomationInputs.id(job.get("job_id"));String token=String.valueOf(job.get("owner"));
    active.incrementAndGet();running.put(id,token);
    try{
      pool.execute(()->{try{execute(job);}finally{running.remove(id,token);active.decrementAndGet();}});return true;
    }catch(RejectedExecutionException full){
      running.remove(id,token);active.decrementAndGet();
      db.update("UPDATE drilling_automation_job SET status='QUEUED',owner=NULL,lease_until=NULL,attempts=GREATEST(0,attempts-1),available_at=TIMESTAMPADD(SECOND,1,CURRENT_TIMESTAMP(3)) WHERE job_id=? AND owner=? AND status='RUNNING' AND lease_until>CURRENT_TIMESTAMP(3)",id,token);
      return false;
    }
  }
  private void recoverExpired(){
    // Read candidates without range locks, then lock only an expired primary
    // key. A broad UPDATE used to contend with active workers' status indexes.
    for(var candidate:db.queryForList("SELECT job_id FROM drilling_automation_job WHERE status='RUNNING' AND lease_until<CURRENT_TIMESTAMP(3) ORDER BY lease_until LIMIT 20"))tx.executeWithoutResult(s->{
      var expired=db.queryForList("SELECT job_id,attempts FROM drilling_automation_job WHERE job_id=? AND status='RUNNING' AND lease_until<CURRENT_TIMESTAMP(3) FOR UPDATE SKIP LOCKED",candidate.get("job_id"));
      if(!expired.isEmpty()){
        int retries=((Number)AutomationPolicy.from(configs.defaults()).get("maxRetries")).intValue();
        if(((Number)expired.get(0).get("attempts")).intValue()>retries)db.update("UPDATE drilling_automation_job SET status='FAILED',owner=NULL,lease_until=NULL,error_message='任务租约连续失效，已达到重试上限',finished_at=CURRENT_TIMESTAMP(3) WHERE job_id=?",candidate.get("job_id"));
        else db.update("UPDATE drilling_automation_job SET status='QUEUED',owner=NULL,lease_until=NULL WHERE job_id=?",candidate.get("job_id"));
      }
    });
  }
  private Map<String,Object> claim(boolean fast){
    return claim(fast,false);
  }
  private Map<String,Object> claim(boolean fast,boolean liveOnly){
    return claim(fast,liveOnly,false);
  }
  private Map<String,Object> claimPrediction(){return claim(false,false,true);}
  private Map<String,Object> claim(boolean fast,boolean liveOnly,boolean predictionOnly){
    // The changed well is enqueued before its dependent references. Keep FIFO
    // within each stage so a large neighbor fan-out cannot reverse that order.
    // Live and dependent work have separate bounded pools. Always allow the
    // dependent pool to advance: a live pending event may itself be waiting
    // for an older dependent PREPARE to finish on the same well.
    String live="(e.wellbore_id=j.wellbore_id AND e.timing_json IS NOT NULL)";
    String stages=predictionOnly?"j.stage IN ('PREDICTION','LEARNING')":fast?"j.stage IN ('PREPARE','COLLISION')":"j.stage NOT IN ('PREPARE','COLLISION','PREDICTION','LEARNING')";
    var candidates=db.queryForList("SELECT j.job_id FROM drilling_automation_job j JOIN drilling_automation_event e ON e.event_id=j.event_id WHERE j.status IN ('QUEUED','RETRY') AND j.available_at<=CURRENT_TIMESTAMP(3) AND "+(fast?(liveOnly?live:"NOT "+live):"1=1")+" AND "+stages+" AND NOT EXISTS(SELECT 1 FROM drilling_automation_job busy WHERE busy.well_group_id=j.well_group_id AND busy.wellbore_id=j.wellbore_id AND busy.stage=j.stage AND busy.status='RUNNING') ORDER BY CASE WHEN "+live+" THEN 0 ELSE 1 END,CASE j.stage WHEN 'COLLISION' THEN 0 WHEN 'PREPARE' THEN 1 ELSE 2 END,j.job_id ASC LIMIT 64");
    for(var candidate:candidates){
      var claimed=tx.execute(s->{
        if(maintenance())return null;
        var rows=db.queryForList("SELECT * FROM drilling_automation_job WHERE job_id=? AND status IN ('QUEUED','RETRY') AND available_at<=CURRENT_TIMESTAMP(3) FOR UPDATE SKIP LOCKED",candidate.get("job_id"));
        if(rows.isEmpty())return null;var job=rows.get(0);
        if(db.queryForList("SELECT wellbore_id FROM drilling_wellbore WHERE wellbore_id=? FOR UPDATE SKIP LOCKED",job.get("wellbore_id")).isEmpty())return null;
        if("REPLANNING".equals(job.get("stage"))&&db.queryForObject("SELECT COUNT(*) FROM drilling_task_run WHERE task_type='REPLANNING' AND status='RUNNING' AND JSON_EXTRACT(input_json,'$.wellbore_id')=?",Integer.class,job.get("wellbore_id"))>0)return null;
        if(db.queryForObject("SELECT COUNT(*) FROM drilling_automation_job WHERE well_group_id=? AND wellbore_id=? AND stage=? AND status='RUNNING'",Integer.class,job.get("well_group_id"),job.get("wellbore_id"),job.get("stage"))>0)return null;
        String token=UUID.randomUUID().toString();
        db.update("UPDATE drilling_automation_job SET status='RUNNING',owner=?,attempts=attempts+1,lease_until=TIMESTAMPADD(SECOND,"+RuntimeParameters.integer("automation.leaseSeconds")+",CURRENT_TIMESTAMP(3)),started_at=COALESCE(started_at,CURRENT_TIMESTAMP(3)) WHERE job_id=?",token,job.get("job_id"));
        job.put("owner",token);
        job.put("attempts",((Number)job.get("attempts")).intValue()+1);return job;
      });
      if(claimed!=null)return claimed;
    }return null;
  }
  private boolean maintenance(){
    return Boolean.TRUE.equals(db.queryForObject("SELECT IS_USED_LOCK('drilling:experiment-cleanup') IS NOT NULL",Boolean.class,new Object[0]));
  }
  void supersedeQueued(Object field,Object bore,String stage,Object event){
    // Discover without row locks, then mutate only exact primary keys. A
    // status-index UPDATE can lock queued rows belonging to other wells
    // before MySQL checks its remaining predicates, reversing claim order.
    for(Long id:db.queryForList("SELECT job_id FROM drilling_automation_job WHERE well_group_id=? AND wellbore_id=? AND stage=? AND event_id<? AND status IN ('QUEUED','RETRY') ORDER BY job_id",Long.class,field,bore,stage,event))
      db.update("UPDATE drilling_automation_job SET status='SUPERSEDED',finished_at=CURRENT_TIMESTAMP(3),error_message='已合并到较新的输入事件' WHERE job_id=? AND status IN ('QUEUED','RETRY')",id);
  }
  private void enqueue(Map<String,Object> parent,Object bore,String stage,Map<String,Object> input){
    if("REPLANNING".equals(stage)){
      var audit=ReplanningProcessing.sceneAudit(input);if(!audit.isEmpty())input.put("trigger_scene",audit.get("scene"));
    }
    if(Set.of("PREPARE","COLLISION","PREDICTION").contains(stage))supersedeQueued(parent.get("well_group_id"),bore,stage,parent.get("event_id"));
    db.update("INSERT IGNORE INTO drilling_automation_job(event_id,well_group_id,wellbore_id,stage,input_json) VALUES(?,?,?,?,?)",
      parent.get("event_id"),parent.get("well_group_id"),bore,stage,JSON.toJSONString(input,com.alibaba.fastjson.serializer.SerializerFeature.DisableCircularReferenceDetect));
    if("REPLANNING".equals(stage)) {
      Long nextJob=db.queryForObject("SELECT job_id FROM drilling_automation_job WHERE event_id=? AND well_group_id=? AND wellbore_id=? AND stage='REPLANNING'",Long.class,parent.get("event_id"),parent.get("well_group_id"),bore);
      if(Boolean.TRUE.equals(input.get("collision_triggered")))db.update("UPDATE drilling_alarm SET replanning_job_id=? WHERE well_group_id=? AND reference_wellbore_id=? AND task_id=? AND status IN ('OPEN','ACKNOWLEDGED') AND alarm_code IN ('ANTI_COLLISION_RISK','ANTI_COLLISION_RED','PREDICTED_COLLISION','DESIGN_COLLISION_NOTICE')",nextJob,parent.get("well_group_id"),bore,input.get("risk_task_id"));
      if(Boolean.TRUE.equals(input.get("deviation_triggered")))recordDeviationAlarm(input,bore,nextJob);
    }
  }
  private void recordDeviationAlarm(Map<String,Object> input,Object bore,Long replanningJob) {
    if(db.queryForObject("SELECT COUNT(*) FROM drilling_alarm WHERE alarm_code='DEVIATION_REPLANNING' AND replanning_job_id=?",Integer.class,replanningJob)>0)return;
    var audit=AutomationInputs.obj(input.get("deviation_assessment"));
    var rule=new LinkedHashMap<String,Object>();
    for(String key:List.of("planes","prediction_window","exceeded_planes","assessment_basis","reason"))if(audit.containsKey(key))rule.put(key,audit.get(key));
    rule.put("prediction_task_id",input.get("prediction_task_id"));rule.put("survey_version_id",input.get("survey_version_id"));
    var policy=AutomationPolicy.from(AutomationInputs.obj(input.get("defaults")));rule.put("replanningConsecutiveResults",policy.get("replanningConsecutiveResults"));
    rule.put("replanningTriggerMode",policy.get("replanningTriggerMode"));rule.put("replanningCooldownSeconds",policy.get("replanningCooldownSeconds"));
    var gates=db.queryForList("SELECT high_count FROM drilling_automation_trigger_state WHERE well_group_id=? AND wellbore_id=? AND stage='RISK' AND source_key='DEVIATION'",input.get("well_group_id"),bore);
    if(!gates.isEmpty())rule.put("actual_consecutive_results",gates.get(0).get("high_count"));
    db.update("INSERT INTO drilling_alarm(well_group_id,well_id,reference_wellbore_id,alarm_code,current_level,status,message,rule_snapshot_json,replanning_job_id,data_source,create_by) VALUES(?,?,?,'DEVIATION_REPLANNING','YELLOW','OPEN',?,?,?,?, 'system')",input.get("well_group_id"),input.get("well_id"),bore,"预测轨迹偏离设计超过配置限值，已触发自动再规划",JSON.toJSONString(rule),replanningJob,"模型预测任务："+Objects.toString(input.get("prediction_task_id"),"未记录"));
    Long alarm=db.queryForObject("SELECT LAST_INSERT_ID()",Long.class);
    AlarmNotifications.record(db,AutomationInputs.id(input.get("well_group_id")),alarm,null,"YELLOW","PREDICTED");
  }
  private void execute(Map<String,Object> job){
    long started=System.nanoTime();String stage="PREDICTED_COLLISION".equals(job.get("stage"))?"REPLANNING_ASSESSMENT":job.get("stage").toString();
    long startedEpoch=System.currentTimeMillis();
    var input=AutomationInputs.obj(job.get("input_json"));
    try{
      if(Set.of("CONFIG_CHANGED","MODEL_CHANGED").contains(Objects.toString(input.get("event_type"),""))){
        complete(job,"SUPERSEDED",Map.of("message","配置修改不重算历史输入，保留已有结果"));return;
      }
      if(!DrillingTargetPolicy.current(db,job.get("well_group_id"),job.get("wellbore_id"))){
        complete(job,"SUPERSEDED",Map.of("message","自动任务主体已非正钻井；保留为防碰邻井"));return;
      }
      var policy=AutomationPolicy.from(configs.defaults());
      if(!AutomationPolicy.stageEnabled(policy,stage)){complete(job,"DISABLED",Map.of("message","当前策略已关闭本阶段自动处理"));return;}
      if("PREPARE".equals(stage)){
        if(db.queryForObject("SELECT COUNT(*) FROM drilling_automation_job WHERE well_group_id=? AND wellbore_id=? AND stage='PREPARE' AND event_id>?",Integer.class,job.get("well_group_id"),job.get("wellbore_id"),job.get("event_id"))>0){complete(job,"SUPERSEDED",Map.of("message","已合并到较新的输入事件"));return;}
        String eventType=Objects.toString(input.get("event_type"),"VERSION_CHANGED");
        var timingContext=CollisionTiming.eventContext(db,job.get("event_id"));
        input=inputs.seal(AutomationInputs.id(job.get("well_group_id")),AutomationInputs.id(job.get("wellbore_id")),configs.current());
        input.put("event_id",job.get("event_id"));input.put("event_type",eventType);
        timingContext.put("preparation_seconds",(System.nanoTime()-started)/1e9);input.put("timing_context",timingContext);
        var sealed=input;
        tx.executeWithoutResult(s->{
          if(!own(job))return;
          if(stopNonDrilling(job))return;
          if(!hasMeasuredInput(sealed)){finish(job,"WAITING_INPUT",Map.of("message","等待有效实钻测点接入；设计轨迹不参与自动扫描"));return;}
          db.update("UPDATE drilling_automation_job SET input_json=? WHERE job_id=?",JSON.toJSONString(sealed),job.get("job_id"));
          if(!"MODEL_CHANGED".equals(eventType)&&AutomationPolicy.enabled(policy,"collisionEnabled"))enqueue(job,job.get("wellbore_id"),"COLLISION",sealed);
          if(hasMeasuredInput(sealed)&&!"COLLISION_REPAIR".equals(eventType)&&DrillingTargetPolicy.current(db,job.get("well_group_id"),job.get("wellbore_id"))&&AutomationPolicy.enabled(policy,"predictionEnabled"))enqueue(job,job.get("wellbore_id"),"PREDICTION",sealed);
          if(hasMeasuredInput(sealed)&&!"COLLISION_REPAIR".equals(eventType)&&DrillingTargetPolicy.current(db,job.get("well_group_id"),job.get("wellbore_id"))&&!"MODEL_CHANGED".equals(eventType)&&AutomationPolicy.enabled(policy,"trainingEnabled"))enqueue(job,job.get("wellbore_id"),"LEARNING",sealed);
          finish(job,"SUCCEEDED",Map.of("reference_version",sealed.get("survey_version_id")));
        });return;
      }
      if(!hasMeasuredInput(input)){complete(job,"WAITING_INPUT",Map.of("message","等待有效实钻测点接入；设计轨迹不参与自动扫描"));return;}
      if("REPLANNING".equals(stage)&&Boolean.TRUE.equals(input.get("refresh_before_planning"))&&(!appendCompatible(input,stage)||("PREDICTED".equals(input.get("risk_source"))&&!current(input,stage)))){complete(job,"SUPERSEDED",Map.of("message","原触发风险的参数、工程关系或预测输入已变化，等待重新评价"));return;}
      if((Set.of("COLLISION","PREDICTION").contains(stage)&&appendCompatible(input,stage)&&!current(input,stage))||("REPLANNING".equals(stage)&&Boolean.TRUE.equals(input.get("refresh_before_planning")))){
        var before=input;input=inputs.seal(AutomationInputs.id(job.get("well_group_id")),AutomationInputs.id(job.get("wellbore_id")),configs.current());
        for(var key:List.of("event_type","event_id","risk_job_id","risk_task_id","risk_level","risk_source","collision_triggered","deviation_triggered","deviation_assessment","trigger_scene","prediction_task_id","predicted_stations","refresh_before_planning","timing_context","prediction_result"))if(before.containsKey(key))input.put(key,before.get(key));
        db.update("UPDATE drilling_automation_job SET input_json=? WHERE job_id=? AND owner=? AND status='RUNNING' AND lease_until>CURRENT_TIMESTAMP(3)",JSON.toJSONString(input),job.get("job_id"),job.get("owner"));
      }
      if(!current(input,stage)&&!appendCompatible(input,stage)){complete(job,"SUPERSEDED",Map.of("message","工程关系、参数或非增量轨迹已变化，等待新输入"));return;}
      var gate=triggers.data(input,stage,policy);
      if(!gate.ready()){
        if(gate.delayMillis()>0)db.update("UPDATE drilling_automation_job SET status='QUEUED',owner=NULL,lease_until=NULL,attempts=GREATEST(0,attempts-1),available_at=TIMESTAMPADD(MICROSECOND,?,CURRENT_TIMESTAMP(3)),result_json=? WHERE job_id=? AND owner=? AND status='RUNNING' AND lease_until>CURRENT_TIMESTAMP(3)",gate.delayMillis()*1000,JSON.toJSONString(Map.of("message",gate.message())),job.get("job_id"),job.get("owner"));
        else complete(job,"WAITING_TRIGGER",Map.of("message",gate.message()));return;
      }
      var sealedDefaults=AutomationInputs.obj(input.get("defaults"));
      if("LEARNING".equals(stage)){
        learning.dataCommitted(AutomationInputs.id(input.get("well_group_id")),AutomationInputs.id(input.get("wellbore_id")));
        complete(job,"SUCCEEDED",Map.of("message","已通知后台增量训练调度器"));return;
      }
      if("PREDICTION".equals(stage)){predict(job,input);return;}
      if("REPLANNING_ASSESSMENT".equals(stage)){
        var base=db.queryForList("SELECT status FROM drilling_automation_job WHERE well_group_id=? AND wellbore_id=? AND stage='COLLISION' AND status IN ('RUNNING','QUEUED','RETRY') LIMIT 1",job.get("well_group_id"),job.get("wellbore_id"));
        if(!base.isEmpty()){
          db.update("UPDATE drilling_automation_job SET status='QUEUED',attempts=GREATEST(0,attempts-1),owner=NULL,lease_until=NULL,available_at=TIMESTAMPADD(MICROSECOND,250000,CURRENT_TIMESTAMP(3)) WHERE job_id=? AND owner=? AND status='RUNNING' AND lease_until>CURRENT_TIMESTAMP(3)",job.get("job_id"),job.get("owner"));return;
        }
      }
      NativeEngineSupport.modelPayload(sealedDefaults);
      QuantityUnitPolicy.validate(AutomationInputs.obj(sealedDefaults.get("quantityUnits")));
      Map<String,Object> request;
      if("REPLANNING".equals(stage)){
        if(deferReplanning(job,policy))return;
        // Do not silently replace the configured geometry limits or target.
        try{request=inputs.planning(input);}catch(IllegalArgumentException e){throw new Waiting("WAITING_TARGET",e.getMessage());}
        request.put("execution_timeout_seconds",AutomationInputs.obj(sealedDefaults.get("planning")).getOrDefault("realtimeBudgetSeconds",30));
        request.remove("max_wait_seconds");
      }else request=inputs.network(input);
      if("COLLISION".equals(stage)&&AutomationInputs.rows(request.get("neighbors")).isEmpty()){
        complete(job,"NO_NEIGHBORS",Map.of("message","当前没有符合已确认关系和坐标要求的邻井"));return;
      }
      if("COLLISION".equals(stage)&&"ACTUAL".equals(input.get("trajectory_kind"))) {
        ActualCollisionCoverage.bind(db,input,request);
        var coverage=AutomationInputs.obj(request.get("_actual_coverage"));
        if("UNCHANGED".equals(coverage.get("mode"))) {
          complete(job,"SUCCEEDED",Map.of("record_key","COLLISION:"+coverage.get("parent_task_id"),"status","COMPLETED","covered_through_md",coverage.get("through_md"),"evaluation_reused",true,"message","实钻测点及评价依赖未变化，沿用已提交覆盖记录"));return;
        }
      }
      if("REPLANNING".equals(stage)&&Boolean.TRUE.equals(input.get("collision_triggered"))){
        var options=new LinkedHashMap<>(AutomationInputs.obj(request.get("native_options")));options.put("known_collision_risk",true);request.put("native_options",options);
      }
      Map<String,Object> deviationAudit=Map.of();
      if("REPLANNING".equals(stage)){
        ReplanningProcessing.attachScene(request,input);
        try{if(ReplanningProcessing.sceneAudit(input).isEmpty())predictionAssessment.attach(request,sealedDefaults,AutomationInputs.obj(input.get("prediction_result")));}
        catch(IllegalArgumentException e){if(!Boolean.TRUE.equals(AutomationInputs.obj(request.get("native_options")).get("known_collision_risk")))throw new Waiting("WAITING_PREDICTION",e.getMessage());}
      }
      if("REPLANNING_ASSESSMENT".equals(stage)){
        try{
          var planning=new LinkedHashMap<String,Object>();planning.put("well_group_id",input.get("well_group_id"));planning.put("current_survey_version_id",input.get("survey_version_id"));planning.put("history",request.get("reference"));planning.put("input_versions",request.get("input_versions"));
          var context=predictionAssessment.forecastContext(planning,sealedDefaults,AutomationInputs.obj(input.get("prediction_result")));
          var forecastWindow=engine.json("/trajectory-plan/deviation-assess",Map.of("context",context,"start_md",input.get("maximum_md")));
          PredictionAssessmentPolicy.bindForecast(request,context,forecastWindow,((Number)input.get("maximum_md")).doubleValue());
          try{
            var designContext=predictionAssessment.attach(planning,sealedDefaults,AutomationInputs.obj(input.get("prediction_result")));
            deviationAudit=engine.json("/trajectory-plan/deviation-assess",Map.of("context",designContext,"start_md",input.get("maximum_md")));
          }catch(IllegalArgumentException missingDesign){deviationAudit=Map.of("status","WAITING_DESIGN","reason",Objects.toString(missingDesign.getMessage(),"设计数据不完整"));}
          request.put("_prediction_bit_md",context.get("bit_md"));
          var forecast=new LinkedHashMap<>(AutomationInputs.obj(input.get("prediction_result")));forecast.put("predicted_stations",context.get("predicted_stations"));forecast.put("bit_md",context.get("bit_md"));forecast.put("model_version",context.get("model_version"));input.put("prediction_result",forecast);input.put("predicted_stations",context.get("predicted_stations"));
          db.update("UPDATE drilling_automation_job SET input_json=? WHERE job_id=? AND owner=? AND status='RUNNING' AND lease_until>CURRENT_TIMESTAMP(3)",JSON.toJSONString(input,com.alibaba.fastjson.serializer.SerializerFeature.DisableCircularReferenceDetect),job.get("job_id"),job.get("owner"));
        }catch(IllegalArgumentException e){throw new Waiting("WAITING_INPUT",e.getMessage());}
      }
      var finalDeviationAudit=deviationAudit;
      if("REPLANNING_ASSESSMENT".equals(stage)&&AutomationInputs.rows(request.get("neighbors")).isEmpty()){completeDeviationOnly(job,input,deviationAudit,policy);return;}
      var wire=new LinkedHashMap<>(request);wire.remove("input_versions");wire.remove("_prediction_bit_md");
      var receiveContext=AutomationInputs.obj(input.get("timing_context"));
      if("COLLISION".equals(stage)&&"ACTUAL".equals(input.get("trajectory_kind"))
          &&Set.of("CONNECTOR_RECEIVE","GATEWAY_RECEIVE").contains(Objects.toString(receiveContext.get("origin"),"")))wire.put("_realtime_collision",true);
      long algorithmStarted=System.nanoTime();
      var output=engine.json("REPLANNING".equals(stage)?"/trajectory-plan/solve":"/anti-collision/network-scan",wire);
      long algorithmFinished=System.nanoTime();
      if("REPLANNING".equals(stage)&&"NOT_REQUIRED".equals(output.get("status"))){complete(job,"NOT_REQUIRED",Map.of("message",String.valueOf(output.get("message")),"scene_audit",output.get("scene_audit")));return;}
      if(!finalDeviationAudit.isEmpty())output.put("prediction_deviation",finalDeviationAudit);
      output.put("automation_event_id",job.get("event_id"));output.put("automation_job_id",job.get("job_id"));
      output.put("engineering_config_version",input.get("engineering_config_version"));
      output.put("automatic_proposal","REPLANNING".equals(stage));
      output.put("activation_state","REPLANNING".equals(stage)?"PROPOSED":"NOT_APPLICABLE");
      output.put("closed_loop_seconds",(System.nanoTime()-started)/1e9);
      // Requests are often sealed with Map.of()/Map.copyOf() when they enter
      // the worker. Keep the published input immutable and add evaluation-only
      // fields to a private copy.
      var bound=new LinkedHashMap<String,Object>(input);
      var timingContext=bound.get("timing_context") instanceof Map<?,?>?AutomationInputs.obj(bound.get("timing_context")):CollisionTiming.eventContext(db,job.get("event_id"));
      if("REPLANNING".equals(stage))timingContext=new LinkedHashMap<>(Map.of("origin","REPLANNING_TRIGGER","started_at_epoch_ms",CollisionTiming.epoch(job.get("created_at"))));
      final CollisionTiming.Measurement measurement=CollisionTiming.automatic(output,timingContext,
          started,startedEpoch,algorithmStarted,algorithmFinished);
      tx.executeWithoutResult(s->{
        if(!own(job))return;
        inputs.lockPublication(AutomationInputs.id(bound.get("well_group_id")));
        if(stopNonDrilling(job))return;
        boolean fresh=current(bound,stage),conservative=!fresh&&"COLLISION".equals(stage)&&appendCompatible(bound,stage)&&System.currentTimeMillis()-((Number)bound.get("sealed_at_ms")).longValue()<=((Number)policy.get("maximumResultAgeSeconds")).doubleValue()*1000;
        request.put("_alarm_defaults",sealedDefaults);request.put("_publish_alarms",fresh||conservative);request.put("_escalate_only",conservative);
        output.put("input_is_current",fresh);output.put("covered_survey_version_id",bound.get("survey_version_id"));output.put("covered_through_md",bound.get("maximum_md"));
        if(!fresh)output.put("activation_state","OUTDATED");

        results.save(stage,request,output,"closed-loop");
        if("COMPLETED".equals(output.get("status"))&&AutomationInputs.rows(output.get("failed_pairs")).isEmpty())triggers.fired(bound,stage);
        if(measurement!=null)results.completeTimingAfterCommit(request,output,measurement,job);
        snapshots.capture("REPLANNING".equals(stage)?"REPLANNING":"COLLISION",AutomationInputs.id(output.get("REPLANNING".equals(stage)?"plan_id":"task_id")),AutomationInputs.id(bound.get("well_group_id")),bound,Map.of("engineering_config_version",bound.get("engineering_config_version"),"defaults",sealedDefaults),new Timestamp(System.currentTimeMillis()-(long)((System.nanoTime()-started)/1e6)),"closed-loop");
        if(!"REPLANNING".equals(stage)&&"COMPLETED".equals(output.get("status"))&&(fresh||conservative)&&AutomationPolicy.enabled(policy,"replanningEnabled")&&DrillingTargetPolicy.current(db,bound.get("well_group_id"),bound.get("wellbore_id"))){
          bound.put("alarm_position",AlarmEvaluationRange.selected(policy));
          String source="COLLISION".equals(stage)?String.valueOf(bound.getOrDefault("trajectory_kind","ACTUAL")):"PREDICTED";
          String level=riskLevel(stage,bound,output);output.put("replanning_risk_level",level);
          boolean collisionTrigger=triggers.replan(bound,source,level,policy);
          boolean deviationTrigger="REPLANNING_ASSESSMENT".equals(stage)&&"COMPLETED".equals(finalDeviationAudit.get("status"))&&triggers.deviation(bound,Boolean.TRUE.equals(finalDeviationAudit.get("requires_adjustment")),policy);
          if(collisionTrigger||deviationTrigger){
            var next=new LinkedHashMap<>(bound);next.put("risk_job_id",job.get("job_id"));next.put("risk_level",level);next.put("risk_task_id",output.get("task_id"));next.put("risk_source",source);next.put("collision_triggered",collisionTrigger);next.put("deviation_triggered",deviationTrigger);next.put("deviation_assessment",finalDeviationAudit);next.put("refresh_before_planning",true);enqueue(job,job.get("wellbore_id"),"REPLANNING",next);
          }
        }
        boolean incomplete=!"REPLANNING".equals(stage)&&!"COMPLETED".equals(output.get("status"));
        boolean noSolution="REPLANNING".equals(stage)&&Set.of("TIMEOUT","INFEASIBLE").contains(String.valueOf(output.get("status")));
        finish(job,!fresh?"LAGGING":incomplete?"INCOMPLETE":noSolution?"NO_SOLUTION":"SUCCEEDED",Map.of("record_key",output.get("history_record_key"),"status",String.valueOf(output.get("status")),"elapsed_seconds",(System.nanoTime()-started)/1e9,"input_is_current",fresh,"covered_through_md",bound.get("maximum_md"),"message",!fresh?"已保存本次评价结果，新增数据正在处理；不作为当前安全结论":incomplete?"部分井对评价失败，未将失败井对视为安全":noSolution?"计算已保存，但未得到可用方案":""));
      });
    }catch(Waiting e){complete(job,e.status,Map.of("message",e.getMessage()));}
    catch(Exception e){
      if(e instanceof NativeEngineSupport.CapacityBusy){deferCapacity(job);return;}
      var p=AutomationPolicy.from(configs.defaults());int attempt=((Number)job.get("attempts")).intValue();
      String status=e instanceof IllegalArgumentException||attempt>((Number)p.get("maxRetries")).intValue()?"FAILED":"RETRY";
      String message=Objects.toString(e.getMessage(),e.getClass().getSimpleName());
      db.update("UPDATE drilling_automation_job SET status=?,error_message=?,owner=NULL,lease_until=NULL,available_at=TIMESTAMPADD(SECOND,?,CURRENT_TIMESTAMP(3)),finished_at=IF(?='FAILED',CURRENT_TIMESTAMP(3),NULL) WHERE job_id=? AND owner=? AND status='RUNNING' AND lease_until>CURRENT_TIMESTAMP(3)",
        status,message.substring(0,Math.min(1900,message.length())),Math.min(60,1L<<Math.min(attempt,6)),status,job.get("job_id"),job.get("owner"));
    }
  }
  void deferCapacity(Map<String,Object> job){
    db.update("UPDATE drilling_automation_job SET status='QUEUED',owner=NULL,lease_until=NULL,attempts=GREATEST(0,attempts-1),available_at=TIMESTAMPADD(SECOND,1,CURRENT_TIMESTAMP(3)),error_message=NULL WHERE job_id=? AND owner=? AND status='RUNNING' AND lease_until>CURRENT_TIMESTAMP(3)",job.get("job_id"),job.get("owner"));
  }
  static boolean hasMeasuredInput(Map<String,Object> input){
    return "ACTUAL".equals(input.get("trajectory_kind")) && input.get("survey_version_id")!=null;
  }
  private void predict(Map<String,Object> job,Map<String,Object> input){
    long started=System.nanoTime(),startedEpoch=System.currentTimeMillis();
    var defaults=AutomationInputs.obj(input.get("defaults"));var p=AutomationInputs.obj(defaults.get("prediction"));
    var prepared=inputs.network(input);var canonical=AutomationInputs.rows(AutomationInputs.obj(prepared.get("reference")).get("stations"));
    if(BuiltinAttitudeService.selected(p)&&canonical.size()<4)
      throw new Waiting("WAITING_INPUT","姿态预测至少需要4个有效测点，等待新测点接入");
    long algorithmStarted=System.nanoTime();
    var prediction=predictionAssessment.predict(AutomationInputs.id(input.get("wellbore_id")),canonical,p,defaults);
    long algorithmFinished=System.nanoTime();
    var points=AutomationInputs.rows(prediction.get("predicted_stations"));if(points.isEmpty()&&prediction.get("predicted_pose") instanceof Map<?,?>)points=List.of(AutomationInputs.obj(prediction.get("predicted_pose")));
    if(points.isEmpty())throw new IllegalArgumentException("模型结果缺少有效未来测点");
    var predicted=points;String task="automation-"+job.get("job_id");
    var saved=new LinkedHashMap<String,Object>(Map.of("task_id",task,"status","SUCCEEDED","result",prediction,"model_version",prediction.get("model_version"),"survey_version_id",input.get("survey_version_id"),"well_group_id",input.get("well_group_id"),"well_id",input.get("well_id")));
    var measurement=CollisionTiming.automatic(saved,input.get("timing_context") instanceof Map<?,?>?AutomationInputs.obj(input.get("timing_context")):CollisionTiming.eventContext(db,job.get("event_id")),started,startedEpoch,algorithmStarted,algorithmFinished);
    tx.executeWithoutResult(s->{
      if(!own(job))return;inputs.lockPublication(AutomationInputs.id(input.get("well_group_id")));if(stopNonDrilling(job))return;boolean fresh=current(input,"PREDICTION");
      saved.put("input_is_current",fresh);saved.put("covered_through_md",input.get("maximum_md"));
      db.update("INSERT INTO prediction_task(task_id,well_group_id,well_id,survey_version_id,prediction_step,model_version,device,status,input_summary_json,result_json,create_by) VALUES(?,?,?,?,?,?,?,'SUCCEEDED',?,?,'closed-loop') ON DUPLICATE KEY UPDATE task_id=VALUES(task_id)",task,input.get("well_group_id"),input.get("well_id"),input.get("survey_version_id"),PredictionAssessmentPolicy.trendLength(p),prediction.get("model_version").toString(),p.getOrDefault("device","auto"),JSON.toJSONString(input),JSON.toJSONString(saved));
      Long id=db.queryForObject("SELECT prediction_id FROM prediction_task WHERE task_id=?",Long.class,task);
      saved.put("prediction_id",id);results.completeTimingAfterCommit(input,saved,measurement,job);
      snapshots.capture("PREDICTION",id,AutomationInputs.id(input.get("well_group_id")),input,"closed-loop");
      var next=new LinkedHashMap<>(input);next.put("predicted_stations",predicted);next.put("prediction_result",prediction);next.put("prediction_task_id",task);if(fresh&&AutomationPolicy.stageEnabled(AutomationPolicy.from(defaults),"REPLANNING_ASSESSMENT"))enqueue(job,job.get("wellbore_id"),"REPLANNING_ASSESSMENT",next);
      triggers.fired(input,"PREDICTION");finish(job,fresh?"SUCCEEDED":"LAGGING",Map.of("prediction_task_id",task,"model_version_id",prediction.get("model_version"),"input_is_current",fresh));
    });
  }
  void completeDeviationOnly(Map<String,Object> job,Map<String,Object> input,Map<String,Object> audit,Map<String,Object> policy){
    tx.executeWithoutResult(s->{
      if(!own(job))return;inputs.lockPublication(AutomationInputs.id(input.get("well_group_id")));if(stopNonDrilling(job))return;
      boolean fresh=current(input,"REPLANNING_ASSESSMENT"),completed="COMPLETED".equals(audit.get("status"));
      var bound=new LinkedHashMap<String,Object>(input);bound.put("alarm_position",AlarmEvaluationRange.selected(policy));
      if(fresh&&completed&&AutomationPolicy.enabled(policy,"replanningEnabled")&&triggers.deviation(bound,Boolean.TRUE.equals(audit.get("requires_adjustment")),policy)){
        var next=new LinkedHashMap<>(bound);next.put("risk_source","PREDICTED");next.put("deviation_triggered",true);next.put("deviation_assessment",audit);next.put("collision_triggered",false);next.put("risk_job_id",job.get("job_id"));next.put("refresh_before_planning",true);enqueue(job,job.get("wellbore_id"),"REPLANNING",next);
      }
      finish(job,!fresh?"LAGGING":completed?"SUCCEEDED":"WAITING_INPUT",Map.of("scene_audit",audit,"neighbor_count",0,"input_is_current",fresh,"message","当前无可评价邻井；仅记录预测终点偏离评价，不生成防碰安全结论"));
    });
  }
  private boolean deferReplanning(Map<String,Object> job,Map<String,Object> policy){
    return Boolean.TRUE.equals(tx.execute(s->{
      if(!own(job))return true;
      db.queryForList("SELECT wellbore_id FROM drilling_wellbore WHERE wellbore_id=? FOR UPDATE",job.get("wellbore_id"));
      var other=db.queryForList("SELECT status,finished_at FROM drilling_automation_job WHERE well_group_id=? AND wellbore_id=? AND stage='REPLANNING' AND job_id<>? AND status IN ('RUNNING','SUCCEEDED','NO_SOLUTION','LAGGING') ORDER BY job_id DESC LIMIT 1",job.get("well_group_id"),job.get("wellbore_id"),job.get("job_id"));
      if(other.isEmpty())return false;
      long wait=1000;
      if(!"RUNNING".equals(other.get(0).get("status")))wait=((Timestamp)other.get(0).get("finished_at")).getTime()+((Number)policy.get("replanningCooldownSeconds")).longValue()*1000-System.currentTimeMillis();
      if(wait<=0)return false;
      db.update("UPDATE drilling_automation_job SET status='QUEUED',attempts=GREATEST(0,attempts-1),owner=NULL,lease_until=NULL,available_at=TIMESTAMPADD(MICROSECOND,?,CURRENT_TIMESTAMP(3)) WHERE job_id=? AND owner=? AND status='RUNNING' AND lease_until>CURRENT_TIMESTAMP(3)",wait*1000,job.get("job_id"),job.get("owner"));return true;
    }));
  }
  private boolean configurationCurrent(Map<String,Object> input,String stage){
    return input.get("defaults") instanceof Map<?,?>&&EngineeringComputationConfig.matches(AutomationInputs.obj(input.get("defaults")),configs.defaults(),stage);
  }
  /** Legacy display-only events can already be queued when the service upgrades. */
  boolean unchangedConfigurationEvent(Map<String,Object> job){
    var rows=db.queryForList("SELECT job_id FROM drilling_automation_job WHERE well_group_id=? AND wellbore_id=? AND stage='PREPARE' AND status='SUCCEEDED' AND event_id<? ORDER BY job_id DESC LIMIT 1",job.get("well_group_id"),job.get("wellbore_id"),job.get("event_id"));
    if(rows.isEmpty())return false;
    var snapshots=db.queryForList("SELECT input_json FROM drilling_automation_job WHERE job_id=?",rows.get(0).get("job_id"));
    if(snapshots.isEmpty())return false;
    var previous=AutomationInputs.obj(snapshots.get(0).get("input_json"));
    // Compare every computational setting here, including prediction. A
    // genuine model/threshold change must still prepare its own stages.
    return configurationCurrent(previous,null)&&inputs.matchesHeads(previous,false);
  }
  private boolean current(Map<String,Object> input,String stage){return configurationCurrent(input,stage)&&inputs.matchesHeads(input,false);}
  private boolean appendCompatible(Map<String,Object> input,String stage){return configurationCurrent(input,stage)&&inputs.matchesHeads(input,true);}
  static String riskLevel(String stage,Map<String,Object> input,Map<String,Object> output){
    double measured=((Number)input.get("maximum_md")).doubleValue();String level="BLUE";
    boolean forecast="REPLANNING_ASSESSMENT".equals(stage);
    // Historical close approaches remain in the full-well evaluation. A
    // corrective trajectory can act only at the current station or ahead.
    for(var pair:AutomationInputs.rows(output.get("results"))){
      boolean evaluated=false;
      for(var point:AutomationInputs.rows(pair.get("profile")))
        if(point.get("md") instanceof Number n&&(forecast?n.doubleValue()>measured:Math.abs(n.doubleValue()-measured)<1e-6)){
          evaluated=true;var risk=point.get("operating_risk_level");
          if(AutomationPolicy.rank(risk)<0)return "UNKNOWN";
          if(AutomationPolicy.rank(risk)>AutomationPolicy.rank(level))level=String.valueOf(risk);
        }
      if(!evaluated)return "UNKNOWN";
    }
    return level;
  }
  private boolean own(Map<String,Object> job){return !db.queryForList("SELECT job_id FROM drilling_automation_job WHERE job_id=? AND owner=? AND status='RUNNING' AND lease_until>CURRENT_TIMESTAMP(3) FOR UPDATE",job.get("job_id"),job.get("owner")).isEmpty();}
  private boolean stopNonDrilling(Map<String,Object> job){
    if(DrillingTargetPolicy.current(db,job.get("well_group_id"),job.get("wellbore_id")))return false;
    finish(job,"SUPERSEDED",Map.of("message","自动任务主体已非正钻井；停止发布新的计算结果"));return true;
  }
  private void complete(Map<String,Object> job,String state,Map<String,Object> result){tx.executeWithoutResult(s->{if(own(job))finish(job,state,result);});}
  private void finish(Map<String,Object> job,String state,Map<String,Object> result){db.update("UPDATE drilling_automation_job SET status=?,result_json=?,error_message=NULL,owner=NULL,lease_until=NULL,finished_at=CURRENT_TIMESTAMP(3) WHERE job_id=? AND owner=? AND status='RUNNING' AND lease_until>CURRENT_TIMESTAMP(3)",state,JSON.toJSONString(result),job.get("job_id"),job.get("owner"));}
  @jakarta.annotation.PreDestroy public void close(){fastPool.shutdownNow();slowPool.shutdownNow();livePool.shutdownNow();predictionPool.shutdownNow();}
  private static class Waiting extends RuntimeException{final String status;Waiting(String status,String message){super(message);this.status=status;}}
}
