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
  private final JdbcTemplate db;
  private final Map<String,Subscription> subscriptions=new ConcurrentHashMap<>();
  public AutomationEventStream(JdbcTemplate db){this.db=db;}
  SseEmitter subscribe(Long fieldId,long afterId){
    var emitter=new SseEmitter(300000L);String key=UUID.randomUUID().toString();
    var sub=new Subscription(fieldId,afterId,emitter);subscriptions.put(key,sub);
    Runnable remove=()->subscriptions.remove(key);emitter.onCompletion(remove);emitter.onTimeout(remove);emitter.onError(e->remove.run());
    return emitter;
  }
  @Scheduled(fixedDelay=200,initialDelay=20000) public void deliver(){
    for(var entry:subscriptions.entrySet()){
      var sub=entry.getValue();
      try{
        for(var alarm:db.queryForList("SELECT alarm_id,well_id,alarm_code,previous_level,current_level,status,message,create_time FROM drilling_alarm "
          +"WHERE field_id=? AND alarm_id>? AND alarm_code IN ('ANTI_COLLISION_RISK','ANTI_COLLISION_RED','PREDICTED_COLLISION') AND create_time>=TIMESTAMPADD(DAY,-90,CURRENT_TIMESTAMP) ORDER BY alarm_id LIMIT 100",sub.field,sub.cursor)){
          sub.emitter.send(SseEmitter.event().id(alarm.get("alarm_id").toString()).name("alarm").data(JSON.toJSONString(alarm)));
          sub.cursor=AutomationInputs.id(alarm.get("alarm_id"));
        }
        var snapshot=db.queryForMap("SELECT COUNT(*) AS finished,COALESCE(MAX(job_id),0) AS job FROM drilling_automation_job WHERE field_id=? AND finished_at IS NOT NULL",sub.field).toString();
        if(!snapshot.equals(sub.snapshot)){sub.emitter.send(SseEmitter.event().name("snapshot").data("{}"));sub.snapshot=snapshot;}
        if(System.currentTimeMillis()-sub.heartbeat>15000){sub.emitter.send(SseEmitter.event().comment("heartbeat"));sub.heartbeat=System.currentTimeMillis();}
      }catch(Exception e){subscriptions.remove(entry.getKey());sub.emitter.completeWithError(e);}
    }
  }
  @org.springframework.context.event.EventListener(org.springframework.context.event.ContextClosedEvent.class)
  public void close(){for(var sub:subscriptions.values())sub.emitter.complete();subscriptions.clear();}
  private static final class Subscription{
    final Long field;long cursor;final SseEmitter emitter;String snapshot="";long heartbeat=0;
    Subscription(Long f,long c,SseEmitter e){field=f;cursor=c;emitter=e;}
  }
}
