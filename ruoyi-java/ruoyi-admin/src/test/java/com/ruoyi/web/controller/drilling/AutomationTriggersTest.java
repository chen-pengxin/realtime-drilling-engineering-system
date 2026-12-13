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
 }
 static class MemoryDb extends JdbcTemplate {
   final Map<String,Object> cursor=new HashMap<>(Map.of("survey_version_id",0L,"config_version",25L,"high_count",0,"triggered",false));
   final List<String> writes=new ArrayList<>();
   @Override public int update(String sql,Object... args){
     writes.add(sql);
     if(sql.startsWith("UPDATE")&&sql.contains("high_count=?")){cursor.put("high_count",args[0]);cursor.put("last_level",args[1]);cursor.put("triggered",args[2]);cursor.put("survey_version_id",args[3]);cursor.put("config_version",args[4]);}
     else if(sql.startsWith("UPDATE")){cursor.put("high_count",0);cursor.put("triggered",false);}
     return 1;
   }
   @Override public Map<String,Object> queryForMap(String sql,Object... args){return cursor;}
   @Override public List<Map<String,Object>> queryForList(String sql,Object... args){return List.of(cursor);}
 }
 AutomationTriggers triggers(MemoryDb db){return new AutomationTriggers(db,new EngineeringConfigService(db){@Override boolean computationMatches(Object before,Object after,String stage){return true;}});}
 Map<String,Object> input(int version,boolean high){return new HashMap<>(Map.of("well_group_id",1L,"wellbore_id",2L,"survey_version_id",version,"maximum_md",100.,"scope_hash","scope","engineering_config_version",26L,"replanning_collision_audit",Map.of("status","COMPLETED","position","NP","requires_replanning",high,"trigger_reason",high?"SF":"SAFE")));}
 @Test void numericCrossingIgnoresAlarmColourAndRemainsLatchedUntilSafe(){
   var db=new MemoryDb();var gate=triggers(db);var p=AutomationPolicy.defaults();p.put("alarmMinimumLevel","RED");p.put("alarmPositions",List.of());p.put("alarmRules",List.of());
   assertTrue(gate.replan(input(1,true),"PREDICTED","BLUE",p));
   assertFalse(gate.replan(input(2,true),"PREDICTED","RED",p));
   var missing=input(3,true);missing.remove("replanning_collision_audit");
   assertFalse(gate.replan(missing,"PREDICTED","RED",p));
   assertEquals(true,db.cursor.get("triggered"));
   assertFalse(gate.replan(input(3,false),"PREDICTED","RED",p));
   assertTrue(gate.replan(input(4,true),"PREDICTED","UNKNOWN",p));
 }
 @Test void sameVersionCannotSatisfyTwoConsecutiveResultsAndDisabledSourcesDoNotWrite(){
   var db=new MemoryDb();var gate=triggers(db);var p=AutomationPolicy.defaults();p.put("replanningConsecutiveResults",2);
   assertFalse(gate.replan(input(1,true),"PREDICTED","RED",p));
   assertFalse(gate.replan(input(1,true),"PREDICTED","RED",p));
   assertTrue(gate.replan(input(2,true),"PREDICTED","RED",p));
   db.writes.clear();p.put("replanningSources",List.of("ACTUAL"));assertFalse(gate.replan(input(3,true),"PREDICTED","RED",p));assertTrue(db.writes.isEmpty());
 }
 @Test void deviationRetainsItsIndependentSwitchAndFirstCrossing(){
   var db=new MemoryDb();var gate=triggers(db);var p=AutomationPolicy.defaults();p.put("alarmMinimumLevel","RED");p.put("alarmRules",List.of());
   assertTrue(gate.deviation(input(1,true),true,p));assertFalse(gate.deviation(input(2,true),true,p));
   assertFalse(gate.deviation(input(3,true),false,p));assertTrue(gate.deviation(input(4,true),true,p));
   p.put("replanningDeviationEnabled",false);assertFalse(gate.deviation(input(5,true),true,p));
 }
 @Test void styleRevisionsPreserveDataCursor(){
   var db=new MemoryDb();db.cursor.putAll(Map.of("survey_version_id",1,"last_md",100.,"scope_hash","scope"));
   assertFalse(triggers(db).data(input(1,true),"COLLISION",AutomationPolicy.defaults()).ready());
 }
}
