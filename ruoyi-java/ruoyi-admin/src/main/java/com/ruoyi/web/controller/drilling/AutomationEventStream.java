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
public class AutomationEventStream {
  private static final org.slf4j.Logger log=org.slf4j.LoggerFactory.getLogger(AutomationEventStream.class);
  private final JdbcTemplate db;
  private final Map<String,Subscription> subscriptions=new ConcurrentHashMap<>();
  public AutomationEventStream(JdbcTemplate db){this.db=db;}
  SseEmitter subscribe(Long fieldId,long afterId,Long user){
    var emitter=new SseEmitter(300000L);String key=UUID.randomUUID().toString();
    var sub=new Subscription(fieldId,afterId,user,emitter);subscriptions.put(key,sub);
    Runnable remove=()->subscriptions.remove(key);emitter.onCompletion(remove);emitter.onTimeout(()->{remove.run();emitter.complete();});emitter.onError(e->remove.run());
    return emitter;
  }
  @Scheduled(fixedDelay=200,initialDelay=20000) public void deliver(){
    for(var entry:subscriptions.entrySet()){
      var sub=entry.getValue();
      try{
        for(var row:db.queryForList("SELECT n.notification_id,n.payload_json FROM drilling_alarm_notification n "
          +"JOIN drilling_alarm a ON a.alarm_id=n.alarm_id LEFT JOIN drilling_alarm_notification_read r "
          +"ON r.notification_id=n.notification_id AND r.user_id=? WHERE n.field_id=? AND a.alarm_code NOT IN ('TASK_FAILURE','MODEL_FAILURE') AND n.notification_id>? AND n.eligible=TRUE AND r.notification_id IS NULL ORDER BY n.notification_id LIMIT 100",sub.user,sub.field,sub.cursor)){
          var alarm=AutomationInputs.obj(row.get("payload_json"));alarm.put("notification_id",row.get("notification_id"));
          sub.emitter.send(SseEmitter.event().id(row.get("notification_id").toString()).name("alarm").data(JSON.toJSONString(alarm)));
          sub.cursor=AutomationInputs.id(row.get("notification_id"));
        }
        var snapshot=db.queryForMap("SELECT COUNT(*) AS finished,COALESCE(MAX(job_id),0) AS job FROM drilling_automation_job WHERE field_id=? AND finished_at IS NOT NULL",sub.field).toString();
        if(!snapshot.equals(sub.snapshot)){sub.emitter.send(SseEmitter.event().name("snapshot").data("{}"));sub.snapshot=snapshot;}
        if(System.currentTimeMillis()-sub.heartbeat>15000){sub.emitter.send(SseEmitter.event().comment("heartbeat"));sub.heartbeat=System.currentTimeMillis();}
      }catch(Exception e){
        subscriptions.remove(entry.getKey());
        if(!org.springframework.web.util.DisconnectedClientHelper.isClientDisconnectedException(e))log.warn("报警事件连接中断，将从持久化通知恢复",e);
        sub.emitter.complete();
      }
    }
  }
  @org.springframework.context.event.EventListener(org.springframework.context.event.ContextClosedEvent.class)
  public void close(){for(var sub:subscriptions.values())sub.emitter.complete();subscriptions.clear();}
  private static final class Subscription{
    final Long field,user;long cursor;final SseEmitter emitter;String snapshot="";long heartbeat=0;
    Subscription(Long f,long c,Long u,SseEmitter e){field=f;cursor=c;user=u;emitter=e;}
  }
}
