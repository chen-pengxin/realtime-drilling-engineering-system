package com.ruoyi.web.controller.drilling;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import static org.junit.jupiter.api.Assertions.*;
class AutomationTriggersTest {
 @Test void repairDoesNotReuseTheUnchangedDataCursor(){
   var db=new JdbcTemplate(){@Override public List<Map<String,Object>> queryForList(String sql,Object... args){throw new AssertionError("Repair must not reuse the data gate");}};
   assertTrue(new AutomationTriggers(db).data(Map.of("event_type","COLLISION_REPAIR"),"COLLISION",AutomationPolicy.defaults()).ready());
   assertTrue(AutomationPolicy.eventEnabled(AutomationPolicy.defaults(),"COLLISION_REPAIR"));
   var disabled=AutomationPolicy.defaults();disabled.put("triggerEvents",List.of("VERSION_CHANGED"));
   assertFalse(AutomationPolicy.eventEnabled(disabled,"COLLISION_REPAIR"));
 }
 static class RecordingDb extends JdbcTemplate {
   final List<String> writes=new ArrayList<>();
   @Override public int update(String sql,Object... args){writes.add(sql);return 1;}
   @Override public Map<String,Object> queryForMap(String sql,Object... args){throw new AssertionError("Safe state must not create or lock a risk task");}
 }
 @Test void safeAndUnknownNeverEnqueueEvenWithAlarmReplanningEnabled(){
   for(String level:List.of("BLUE","UNKNOWN")){
     var db=new RecordingDb();var policy=AutomationPolicy.defaults();
     assertFalse(new AutomationTriggers(db).replan(Map.of("well_group_id",1,"wellbore_id",2),"ACTUAL",level,policy));
     assertEquals(level.equals("UNKNOWN")?0:1,db.writes.size());
     if(!db.writes.isEmpty())assertTrue(db.writes.get(0).startsWith("UPDATE "));
     assertFalse(db.writes.stream().anyMatch(s->s.startsWith("INSERT")));
   }
 }
 @Test void styleRevisionsPreserveDataCursorAndRiskConsecutiveCount(){
   var cursor=Map.<String,Object>of("survey_version_id",1L,"last_md",100.,"scope_hash","scope","config_version",25L,"high_count",1,"triggered",true);
   var db=new JdbcTemplate(){
     @Override public List<Map<String,Object>> queryForList(String sql,Object... args){return List.of(cursor);}
     @Override public Map<String,Object> queryForMap(String sql,Object... args){return cursor;}
     @Override public int update(String sql,Object... args){return 1;}
   };
   var configs=new EngineeringConfigService(db){@Override boolean computationMatches(Object before,Object after,String stage){assertEquals(25L,before);assertEquals(26L,after);return true;}};
   var triggers=new AutomationTriggers(db,configs);var input=Map.<String,Object>of("well_group_id",13L,"wellbore_id",208L,"survey_version_id",1L,"maximum_md",100.,"scope_hash","scope","engineering_config_version",26L);
   assertFalse(triggers.data(input,"COLLISION",AutomationPolicy.defaults()).ready());
   var policy=AutomationPolicy.defaults();policy.put("replanningTriggerMode","UPGRADE");
   assertFalse(triggers.replan(input,"ACTUAL","RED",policy));
   assertFalse(triggers.deviation(input,true,policy));
 }
 @Test void anEscalationAboveALatchedOrangeRiskStillTriggersUpgradeMode(){
   var cursor=Map.<String,Object>of("survey_version_id",1L,"config_version",26L,"high_count",2,"triggered",true,"last_level","ORANGE");
   var db=new JdbcTemplate(){@Override public Map<String,Object> queryForMap(String sql,Object... args){return cursor;}@Override public int update(String sql,Object... args){return 1;}};
   var configs=new EngineeringConfigService(db){@Override boolean computationMatches(Object a,Object b,String stage){return true;}};
   var p=AutomationPolicy.defaults();p.put("replanningTriggerMode","UPGRADE");
   var input=Map.<String,Object>of("well_group_id",1L,"wellbore_id",2L,"survey_version_id",2L,"engineering_config_version",26L);
   assertFalse(new AutomationTriggers(db,configs).replan(input,"ACTUAL","ORANGE",p));
   assertTrue(new AutomationTriggers(db,configs).replan(input,"ACTUAL","RED",p));
 }

 @Test void automatic_replanning_respects_the_minimum_alarm_level(){
   var cursor=Map.<String,Object>of("survey_version_id",1L,"config_version",26L,"high_count",0,"triggered",false,"last_level","BLUE");
   var db=new JdbcTemplate(){@Override public Map<String,Object> queryForMap(String sql,Object... args){return cursor;}@Override public int update(String sql,Object... args){return 1;}};
   var configs=new EngineeringConfigService(db){@Override boolean computationMatches(Object a,Object b,String stage){return true;}};
   var p=AutomationPolicy.defaults();p.put("alarmMinimumLevel","ORANGE");
   var input=Map.<String,Object>of("well_group_id",1L,"wellbore_id",2L,"survey_version_id",2L,"engineering_config_version",26L,"alarm_position","NP");
   assertFalse(new AutomationTriggers(db,configs).replan(input,"ACTUAL","YELLOW",p));
   assertTrue(new AutomationTriggers(db,configs).replan(input,"ACTUAL","ORANGE",p));
 }

}
