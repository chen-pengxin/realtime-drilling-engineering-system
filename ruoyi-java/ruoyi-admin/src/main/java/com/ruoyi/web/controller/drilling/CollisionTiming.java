package com.ruoyi.web.controller.drilling;

import java.util.*;
import java.util.function.LongSupplier;
import org.springframework.jdbc.core.JdbcTemplate;

/** Explicit timing boundaries; durations are never inferred from algorithm time. */
public final class CollisionTiming {
  private CollisionTiming() {}
  private static final ThreadLocal<Map<String,Object>> RECEIVED=new ThreadLocal<>();
  public static final class Scope implements AutoCloseable {
    private final Map<String,Object> previous;
    private Scope(long received,String source,boolean ifAbsent){
      previous=RECEIVED.get();
      if(!ifAbsent||previous==null)RECEIVED.set(new LinkedHashMap<>(Map.of("origin",source,"started_at_epoch_ms",received)));
    }
    @Override public void close(){if(previous==null)RECEIVED.remove();else RECEIVED.set(previous);}
  }
  public static Scope received(long at,String source){return new Scope(at,source,false);}
  static Scope gatewayReceived(){return new Scope(System.currentTimeMillis(),"GATEWAY_RECEIVE",true);}
  static Map<String,Object> origin(){
    var current=RECEIVED.get();return current==null?new LinkedHashMap<>(Map.of("origin","EVENT","started_at_epoch_ms",System.currentTimeMillis())):new LinkedHashMap<>(current);
  }
  static Map<String,Object> eventContext(JdbcTemplate db,Object eventId){
    var rows=db.queryForList("SELECT created_at,timing_json FROM drilling_automation_event WHERE event_id=?",eventId);
    if(rows.isEmpty())return new LinkedHashMap<>();
    var row=rows.get(0);var context=AutomationInputs.obj(row.get("timing_json"));
    Long at=epoch(row.get("created_at"));
    if(at!=null){context.put("event_at_epoch_ms",at);context.putIfAbsent("started_at_epoch_ms",at);}
    context.putIfAbsent("origin","EVENT");return context;
  }
  static Long epoch(Object value){
    if(value instanceof Date d)return d.getTime();
    if(value instanceof Number n)return n.longValue();
    if(value instanceof java.time.Instant i)return i.toEpochMilli();
    return null;
  }
  @SuppressWarnings("unchecked") static Map<String,Object> map(Map<String,Object> output){
    if(output.get("timing") instanceof Map<?,?> current)return (Map<String,Object>)current;
    var timing=new LinkedHashMap<String,Object>();output.put("timing",timing);return timing;
  }
  static Double number(Object value){
    if(value==null)return null;
    try{double n=Double.parseDouble(value.toString());return Double.isFinite(n)&&n>=0?n:null;}catch(RuntimeException e){return null;}
  }
  static Measurement manual(Map<String,Object> output,long startNano,long startEpoch,long algorithmStart,long algorithmEnd){
    return new Measurement(output,Map.of("origin","MANUAL_REQUEST","started_at_epoch_ms",startEpoch),startNano,startEpoch,algorithmStart,algorithmEnd,System::nanoTime);
  }
  static Measurement automatic(Map<String,Object> output,Map<String,Object> context,long startNano,long startEpoch,long algorithmStart,long algorithmEnd){
    return new Measurement(output,context,startNano,startEpoch,algorithmStart,algorithmEnd,System::nanoTime);
  }
  static final class Measurement {
    final Map<String,Object> timing;
    final long startNano,startEpoch,algorithmEnd;
    final Long originEpoch,eventEpoch;
    final LongSupplier clock;
    Measurement(Map<String,Object> output,Map<String,Object> context,long startNano,long startEpoch,long algorithmStart,long algorithmEnd,LongSupplier clock){
      this.timing=map(output);this.startNano=startNano;this.startEpoch=startEpoch;this.algorithmEnd=algorithmEnd;this.clock=clock;
      originEpoch=epoch(context.get("started_at_epoch_ms"));eventEpoch=epoch(context.get("event_at_epoch_ms"));
      String origin=String.valueOf(context.getOrDefault("origin","EVENT"));
      timing.put("mode","MANUAL_REQUEST".equals(origin)?"MANUAL":"AUTOMATIC");
      timing.put("scope","MANUAL_REQUEST".equals(origin)?"REQUEST_TO_RESULT_COMMIT":"REPLANNING_TRIGGER".equals(origin)?"TRIGGER_TO_RESULT_COMMIT":Set.of("GATEWAY_RECEIVE","CONNECTOR_RECEIVE").contains(origin)?"DATA_RECEIVED_TO_RESULT_COMMIT":"EVENT_TO_RESULT_COMMIT");
      timing.put("origin",origin);if(originEpoch!=null)timing.put("started_at_epoch_ms",originEpoch);
      timing.put("job_started_at_epoch_ms",startEpoch);
      timing.put("algorithm_http_seconds",Math.max(0,(algorithmEnd-algorithmStart)/1e9));
      timing.put("algorithm_seconds",number(output.get("elapsed_seconds")));
      timing.put("input_preparation_seconds",(algorithmStart-startNano)/1e9);
      timing.put("queue_and_upstream_seconds",originEpoch!=null&&startEpoch>=originEpoch?(startEpoch-originEpoch)/1000.:null);
      timing.put("upstream_preparation_seconds",number(context.get("preparation_seconds")));
      timing.put("complete",false);
    }
    Map<String,Object> complete(){
      long now=clock.getAsLong();double run=(now-startNano)/1e9;long ended=startEpoch+Math.round(run*1000);
      timing.put("completed_at_epoch_ms",ended);timing.put("job_execution_seconds",run);
      timing.put("result_persistence_seconds",Math.max(0,(now-algorithmEnd)/1e9));
      Double total=originEpoch!=null&&startEpoch>=originEpoch?(startEpoch-originEpoch)/1000.+run:null;
      timing.put("end_to_end_seconds",total);timing.put("complete",total!=null);
      if(total==null)timing.put("unavailable_reason","计时起点缺失或接入进程时钟晚于服务端时钟，未生成端到端耗时");
      if(eventEpoch!=null&&ended>=eventEpoch)timing.put("trigger_to_result_seconds",(ended-eventEpoch)/1000.);
      return timing;
    }
  }

  /** Read-only recovery of old AUTO intervals with explicit historical scope. */
  public static Map<String,Object> recover(JdbcTemplate db,Map<String,Object> output){
    if(number(map(output).get("end_to_end_seconds"))!=null)return output;
    if(!(output.get("automation_job_id") instanceof Number id))return output;
    var rows=db.queryForList("SELECT j.started_at,j.finished_at,e.created_at AS event_created_at FROM drilling_automation_job j JOIN drilling_automation_event e ON e.event_id=j.event_id WHERE j.job_id=? AND j.stage IN ('COLLISION','PREDICTED_COLLISION','REPLANNING_ASSESSMENT')",id.longValue());
    if(rows.isEmpty())return output;
    var row=rows.get(0);Long start=epoch(row.get("event_created_at")),end=epoch(row.get("finished_at"));
    if(start==null||end==null||end<start)return output;
    var timing=map(output);timing.put("mode","AUTOMATIC");timing.put("scope","EVENT_TO_TASK_FINISH");
    timing.put("started_at_epoch_ms",start);timing.put("completed_at_epoch_ms",end);
    timing.put("end_to_end_seconds",(end-start)/1000.);timing.put("recovered_from_history",true);
    timing.put("complete",true);timing.put("algorithm_seconds",number(output.get("elapsed_seconds")));
    Long jobStart=epoch(row.get("started_at"));if(jobStart!=null&&end>=jobStart)timing.put("job_execution_seconds",(end-jobStart)/1000.);
    return output;
  }
}
