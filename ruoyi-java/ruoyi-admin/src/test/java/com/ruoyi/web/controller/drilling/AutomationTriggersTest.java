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
 @Test void safeAndUnknownNeverEnqueueEvenWithBlueThreshold(){
   for(String level:List.of("BLUE","UNKNOWN")){
     var db=new RecordingDb();var policy=AutomationPolicy.defaults();policy.put("replanningMinimumLevel","BLUE");
     assertFalse(new AutomationTriggers(db).replan(Map.of("field_id",1,"wellbore_id",2),"ACTUAL",level,policy));
     assertEquals(1,db.writes.size());assertTrue(db.writes.get(0).startsWith("UPDATE "));
     assertFalse(db.writes.stream().anyMatch(s->s.startsWith("INSERT")));
   }
 }
}
