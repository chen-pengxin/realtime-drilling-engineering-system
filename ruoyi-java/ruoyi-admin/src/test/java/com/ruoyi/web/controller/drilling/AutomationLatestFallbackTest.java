package com.ruoyi.web.controller.drilling;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import static org.junit.jupiter.api.Assertions.*;
class AutomationLatestFallbackTest {
 @Test void aNewControllerCanRestorePersistedScanWithoutAnAutomationJob(){
  var db=new JdbcTemplate(){
   @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
    if(sql.contains("FROM anti_collision_task t")){
     assertFalse(sql.substring(0,sql.indexOf("FROM")).contains("result_summary_json"));
     assertTrue(sql.contains("v.wellbore_id=?"));assertArrayEquals(new Object[]{13L,71L},args);
     return List.of(Map.of("task_id",9L,"reference_survey_version_id",123L,"result_summary_json","{\"profiles_stored_separately\":true,\"operational_risk_level\":\"RED\"}"));
    }
    if(sql.startsWith("SELECT result_summary_json FROM anti_collision_task"))return List.of(Map.of("result_summary_json","{\"operational_risk_level\":\"RED\"}"));
    if(sql.contains("FROM anti_collision_result"))return List.of(Map.of("result_json","{\"neighbor_well_id\":7,\"neighbor_survey_version_id\":102,\"profile\":[{\"md\":300,\"sf\":0.8}]}"),Map.of("result_json","{\"neighbor_well_id\":7,\"neighbor_survey_version_id\":103,\"profile\":[{\"md\":300,\"sf\":2.8}]}"));
    throw new AssertionError(sql);
   }
   @Override public int update(String sql,Object... args){throw new AssertionError("读取历史记录不能写库");}
  };
  var restored=AutomationController.lastStoredNetwork(db,13L,71L);
  assertEquals(9L,restored.get("task_id"));assertEquals(true,restored.get("history_restored"));
  assertEquals(false,restored.get("input_is_current"));assertEquals("RED",restored.get("last_completed_risk_level"));
  assertEquals("UNKNOWN",restored.get("operational_risk_level"));
  var pairs=(List<?>)restored.get("results");assertEquals(2,pairs.size());
  assertNotEquals(((Map<?,?>)pairs.get(0)).get("neighbor_survey_version_id"),((Map<?,?>)pairs.get(1)).get("neighbor_survey_version_id"));
 }
}
