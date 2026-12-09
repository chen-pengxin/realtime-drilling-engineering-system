package com.ruoyi.web.controller.drilling;
import com.alibaba.fastjson.JSON;
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

/** Delivery is a worker, never a controller requiring a thread-bound Subject. */
@Service
@org.springframework.context.annotation.DependsOn("runtimeParameters")
public class AutomationEventStream {
  private static final org.slf4j.Logger log=org.slf4j.LoggerFactory.getLogger(AutomationEventStream.class);
  private final JdbcTemplate db;
  private final Map<String,Subscription> subscriptions=new ConcurrentHashMap<>();
  private final java.util.concurrent.ThreadPoolExecutor delivery=new java.util.concurrent.ThreadPoolExecutor(
      4,4,0,java.util.concurrent.TimeUnit.SECONDS,new java.util.concurrent.ArrayBlockingQueue<>(RuntimeParameters.integer("events.queueCapacity")),r->{var t=new Thread(r,"drilling-event-delivery");t.setDaemon(true);return t;});
  public AutomationEventStream(JdbcTemplate db){this.db=db;applyRuntimeConfiguration();}
  public void applyRuntimeConfiguration(){RuntimeParameters.resize(delivery,RuntimeParameters.integer("events.workers"));}
  SseEmitter subscribe(Long wellGroupId,long afterId,Long user){
    var emitter=new SseEmitter(RuntimeParameters.integer("events.sseSeconds")*1000L);String key=UUID.randomUUID().toString();
    var sub=new Subscription(wellGroupId,afterId,user,emitter);subscriptions.put(key,sub);
    Runnable remove=()->subscriptions.remove(key);emitter.onCompletion(remove);emitter.onTimeout(()->{remove.run();emitter.complete();});emitter.onError(e->remove.run());
    return emitter;
  }
  @Scheduled(fixedDelayString="#{@runtimeParameters.integer('events.pollMs')}",initialDelay=20000) public void deliver(){
    var fieldSnapshots=new HashMap<Long,Map<String,Object>>();
    for(var entry:subscriptions.entrySet()){
      var sub=entry.getValue();
      if(!sub.delivering.compareAndSet(false,true))continue;
      final Map<String,Object> snapshot;
      try{snapshot=fieldSnapshots.computeIfAbsent(sub.field,this::snapshot);}
      catch(Exception e){sub.delivering.set(false);log.warn("事件状态读取失败，将在下一轮恢复: {}",e.getClass().getSimpleName());continue;}
      try{delivery.execute(()->deliver(entry.getKey(),sub,snapshot));}
      catch(java.util.concurrent.RejectedExecutionException full){sub.delivering.set(false);}
    }
  }
  private void deliver(String key,Subscription sub,Map<String,Object> snapshot){
      try{
        if(subscriptions.get(key)!=sub)return;
        for(var row:db.queryForList("SELECT n.notification_id,n.payload_json FROM drilling_alarm_notification n "
          +"JOIN drilling_alarm a ON a.alarm_id=n.alarm_id LEFT JOIN drilling_alarm_notification_read r "
          +"ON r.notification_id=n.notification_id AND r.user_id=? WHERE n.well_group_id=? AND a.alarm_code NOT IN ('TASK_FAILURE','MODEL_FAILURE') AND n.notification_id>? AND n.eligible=TRUE AND r.notification_id IS NULL ORDER BY n.notification_id LIMIT 100",sub.user,sub.field,sub.cursor)){
          var alarm=AutomationInputs.obj(row.get("payload_json"));alarm.put("notification_id",row.get("notification_id"));
          sub.emitter.send(SseEmitter.event().id(row.get("notification_id").toString()).name("alarm").data(JSON.toJSONString(alarm)));
          sub.cursor=AutomationInputs.id(row.get("notification_id"));
        }
        String identity=JSON.toJSONString(snapshot);
        if(!identity.equals(sub.snapshot)){sub.emitter.send(SseEmitter.event().name("snapshot").data(identity));sub.snapshot=identity;}
        if(System.currentTimeMillis()-sub.heartbeat>15000){sub.emitter.send(SseEmitter.event().comment("heartbeat"));sub.heartbeat=System.currentTimeMillis();}
      }catch(Exception e){
        subscriptions.remove(key);
        if(!org.springframework.web.util.DisconnectedClientHelper.isClientDisconnectedException(e))log.warn("报警事件连接中断，将从持久化通知恢复",e);
        sub.emitter.complete();
      }finally{sub.delivering.set(false);}
  }
  Map<String,Object> snapshot(Long field){
    // Only small identities cross this boundary. Geometry and model values
    // are fetched after a revision changes, including while jobs are running
    // or automation is disabled. Each field is read once per delivery pass.
    var heads=db.queryForList("SELECT b.wellbore_id,b.engineering_status,w.status AS well_status,b.update_time AS bore_updated,w.update_time AS well_updated,h.trajectory_kind,h.survey_version_id "
      +"FROM drilling_well_group_wellbore x JOIN drilling_wellbore b ON b.wellbore_id=x.wellbore_id JOIN drilling_well w ON w.well_id=b.well_id "
      +"LEFT JOIN drilling_trajectory_head h ON h.wellbore_id=b.wellbore_id WHERE x.well_group_id=? ORDER BY b.wellbore_id,h.trajectory_kind",field);
    var selections=db.queryForList("SELECT reference_wellbore_id,neighbor_wellbore_id,included,version_policy,pinned_version_id FROM drilling_neighbor_selection WHERE well_group_id=? ORDER BY reference_wellbore_id,neighbor_wellbore_id",field);
    var events=db.queryForMap("SELECT COALESCE(MAX(event_id),0) AS event FROM drilling_automation_event WHERE well_group_id=?",field);
    String config=db.queryForObject("SELECT COALESCE(MAX(config_version),0) FROM drilling_engineering_config",String.class);
    var jobs=db.queryForList("SELECT stage,status,COUNT(*) AS count,MAX(job_id) AS job,MAX(finished_at) AS finished FROM drilling_automation_job WHERE well_group_id=? GROUP BY stage,status ORDER BY stage,status",field);
    var results=db.queryForMap("SELECT (SELECT COALESCE(MAX(prediction_id),0) FROM prediction_task WHERE well_group_id=?) AS prediction,(SELECT COALESCE(MAX(plan_id),0) FROM trajectory_plan WHERE well_group_id=?) AS plan,(SELECT COALESCE(MAX(task_id),0) FROM anti_collision_task WHERE well_group_id=?) AS collision",field,field,field);
    return Map.of("input_revision",NativeEngineSupport.hash(SurveyVersionMetadata.canonical(Map.of("heads",heads,"selections",selections,"events",events))),
      "result_revision",NativeEngineSupport.hash(SurveyVersionMetadata.canonical(Map.of("jobs",jobs,"results",results))),"config_version",Objects.toString(config,"0"));
  }
  @org.springframework.context.event.EventListener(org.springframework.context.event.ContextClosedEvent.class)
  public void close(){delivery.shutdownNow();for(var sub:subscriptions.values())sub.emitter.complete();subscriptions.clear();}
  private static final class Subscription{
    final java.util.concurrent.atomic.AtomicBoolean delivering=new java.util.concurrent.atomic.AtomicBoolean();
    final Long field,user;long cursor;final SseEmitter emitter;String snapshot="";long heartbeat=0;
    Subscription(Long f,long c,Long u,SseEmitter e){field=f;cursor=c;user=u;emitter=e;}
  }
}
