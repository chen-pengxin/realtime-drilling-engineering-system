package com.ruoyi.web.controller.drilling;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.TransactionDefinition;
import org.springframework.transaction.support.AbstractPlatformTransactionManager;
import org.springframework.transaction.support.DefaultTransactionStatus;
import static org.junit.jupiter.api.Assertions.*;

class PredictionDeviationDispatchTest {
 static AbstractPlatformTransactionManager transactions(){return new AbstractPlatformTransactionManager(){
  protected Object doGetTransaction(){return new Object();}protected void doBegin(Object o,TransactionDefinition d){}
  protected void doCommit(DefaultTransactionStatus s){}protected void doRollback(DefaultTransactionStatus s){}
 };}
 static class Db extends JdbcTemplate {
  List<String> stages=new ArrayList<>(),statuses=new ArrayList<>();boolean auditSaved=false;
  @Override public List<Map<String,Object>> queryForList(String sql,Object... args){if(sql.startsWith("SELECT well_id FROM drilling_well"))return List.of(Map.of("well_id",1L));if(sql.startsWith("SELECT b.engineering_status"))return List.of(Map.of("engineering_status","DRILLING","well_status","ACTIVE"));if(sql.contains("trigger_state"))return List.of(Map.of("high_count",1));assertTrue(sql.startsWith("SELECT job_id"));return List.of(Map.of("job_id",7));}
  @Override public <T>T queryForObject(String sql,Class<T> type){if(sql.contains("MAX(config_version)"))return type.cast("3");return queryForObject(sql,type,new Object[0]);}
  @Override public <T>T queryForObject(String sql,Class<T> type,Object... args){
   if(sql.startsWith("SELECT COUNT(*) FROM drilling_alarm"))return type.cast(0);
   if(sql.startsWith("SELECT job_id")||sql.equals("SELECT LAST_INSERT_ID()"))return type.cast(8L);
   if(sql.startsWith("SELECT algorithm_defaults_json"))return type.cast("{}");
   throw new AssertionError(sql);
  }
  @Override public Map<String,Object> queryForMap(String sql,Object... args){if(sql.contains("FROM drilling_alarm"))return new HashMap<>(Map.of("alarm_code","DEVIATION_REPLANNING","alarm_id",8L,"status","OPEN"));assertTrue(sql.contains("trigger_state"));return Map.of("high_count",0,"triggered",false);}
  @Override public int update(String sql,Object... args){
   assertFalse(sql.contains("anti_collision_task"),"没有邻井时不伪造防碰任务");
   if(sql.startsWith("INSERT IGNORE INTO drilling_automation_job"))stages.add(args[3].toString());
   if(sql.startsWith("UPDATE drilling_automation_job SET status=?")){statuses.add(args[0].toString());auditSaved=java.util.Arrays.stream(args).anyMatch(arg->arg instanceof String text&&text.contains("scene_audit"));}
   assertFalse(sql.startsWith("UPDATE prediction_task"),"偏离评价属于再规划，不写回预测任务");
   return 1;
  }
 }
 @Test void no_neighbor_still_dispatches_deviation_replanning_and_persists_the_audit(){
  verify("COMPLETED",true,true,"SUCCEEDED");
 }
 @Test void safe_or_unavailable_deviation_does_not_dispatch(){
  verify("COMPLETED",false,false,"SUCCEEDED");verify("WAITING_INPUT",false,false,"WAITING_INPUT");
 }
 private void verify(String status,boolean exceeded,boolean enqueued,String expected){
  var db=new Db();var inputs=new AutomationInputs(db,null,null){
   @Override void lockPublication(Long field){}@Override boolean matchesHeads(Map<String,Object> input,boolean append){return true;}
  };
  var configs=new EngineeringConfigService(db){@Override public Map<String,Object> defaults(){return Map.of();}};
  var coordinator=new AutomationCoordinator(db,transactions(),null,inputs,null,configs,null,null,null);
  try{
   var policy=AutomationPolicy.defaults();var rules=new ArrayList<Map<String,Object>>();for(Object value:(List<?>)policy.get("alarmRules")){var row=new LinkedHashMap<>(SourceRegistryController.obj(value));if("NP".equals(row.get("position"))&&"YELLOW".equals(row.get("level")))row.put("autoReplan",true);rules.add(row);}policy.put("alarmRules",rules);
   var job=Map.<String,Object>of("job_id",7,"event_id",8,"well_group_id",1,"wellbore_id",2);
   var input=Map.<String,Object>of("well_group_id",1,"wellbore_id",2,"survey_version_id",10,"engineering_config_version",3,"defaults",Map.of(),"prediction_task_id","test-prediction");
   coordinator.completeDeviationOnly(job,input,Map.of("status",status,"requires_adjustment",exceeded),policy);
   assertEquals(enqueued?List.of("REPLANNING"):List.of(),db.stages);assertEquals(List.of(expected),db.statuses);assertTrue(db.auditSaved);
  }finally{coordinator.close();}
 }
}
