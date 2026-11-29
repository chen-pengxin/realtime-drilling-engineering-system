package com.ruoyi.web.controller.drilling;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import static org.junit.jupiter.api.Assertions.*;
class AutomationTriggersTest {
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
