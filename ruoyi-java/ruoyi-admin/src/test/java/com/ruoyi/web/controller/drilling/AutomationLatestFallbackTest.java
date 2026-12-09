package com.ruoyi.web.controller.drilling;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import static org.junit.jupiter.api.Assertions.*;
class AutomationLatestFallbackTest {
 @Test void historyWithoutAnActiveJobDoesNotClaimProcessingOrColorCurrentTrajectories(){
  var out=new LinkedHashMap<String,Object>(Map.of("network_is_current",false,"network",Map.of("operational_risk_level","RED","operating_risk_level","RED","risk_segments",List.of(Map.of("start_md",109)),"results",List.of(Map.of("risk_level","RED")),"nearest_pair",Map.of("min_distance",0))));
  AutomationController.applyEvaluationState(out,null);
  assertEquals("REVIEW_REQUIRED",out.get("evaluation_state"));assertEquals(false,out.get("waiting_for_latest"));
  var network=AutomationInputs.obj(out.get("network"));
  assertEquals("UNKNOWN",network.get("operating_risk_level"));assertEquals(List.of(),network.get("risk_segments"));
  assertEquals(List.of(),network.get("results"));assertNull(network.get("nearest_pair"));
 }
 @Test void queuedRunningFailedAndCurrentEvaluationsHaveDifferentStates(){
  for(var entry:Map.of("QUEUED","QUEUED","RUNNING","RUNNING","FAILED","FAILED").entrySet()){
   var out=new LinkedHashMap<String,Object>(Map.of("network_is_current",false));
   AutomationController.applyEvaluationState(out,Map.of("status",entry.getKey()));assertEquals(entry.getValue(),out.get("evaluation_state"));
   assertEquals(!entry.getKey().equals("FAILED"),out.get("waiting_for_latest"));
  }
  var out=new LinkedHashMap<String,Object>(Map.of("network_is_current",true,"network",Map.of("status","COMPLETED","risk_segments",List.of(Map.of("risk_level","RED")))));
  AutomationController.applyEvaluationState(out,null);assertEquals("CURRENT",out.get("evaluation_state"));
  assertFalse(AutomationInputs.rows(AutomationInputs.obj(out.get("network")).get("risk_segments")).isEmpty());
 }
 @Test void currentInputsDoNotTurnAnIncompleteScanIntoACompletedEvaluation(){
  var network=Map.<String,Object>of("status","INCOMPLETE","failed_pairs",List.of(Map.of("reason","防碰明细块缺失，不能发布不完整结果")),"risk_segments",List.of(Map.of("risk_level","RED")));
  var out=new LinkedHashMap<String,Object>(Map.of("network_is_current",true,"network",network));
  AutomationController.applyEvaluationState(out,Map.of("status","INCOMPLETE"));
  assertEquals("FAILED",out.get("evaluation_state"));assertEquals(true,out.get("repair_recommended"));
  assertEquals("UNKNOWN",AutomationInputs.obj(out.get("network")).get("operational_risk_level"));
  assertFalse(AutomationInputs.rows(AutomationInputs.obj(out.get("network")).get("risk_segments")).isEmpty());
  AutomationController.applyEvaluationState(out,Map.of("status","QUEUED"));
  assertEquals("QUEUED",out.get("evaluation_state"));assertEquals(false,out.get("repair_recommended"));
 }
 @Test void noNeighborsDoesNotPretendToBeUnscheduledOrSafe(){
  var out=new LinkedHashMap<String,Object>();AutomationController.applyEvaluationState(out,Map.of("status","NO_NEIGHBORS"));
  assertEquals("NO_NEIGHBORS",out.get("evaluation_state"));assertEquals(false,out.get("evaluation_complete"));assertEquals(false,out.get("waiting_for_latest"));
 }
 @Test void aCurrentCompletedScanSupersedesAnOldFailedJobWithoutConcealingInvalidInput(){
  var out=new LinkedHashMap<String,Object>(Map.of("network_is_current",true,"network",Map.of("status","COMPLETED","failed_pairs",List.of())));
  AutomationController.applyEvaluationState(out,Map.of("status","INCOMPLETE"));
  assertEquals("CURRENT",out.get("evaluation_state"));assertEquals(false,out.get("repair_recommended"));
  out.put("network",Map.of("status","INCOMPLETE","failed_pairs",List.of(Map.of("reason","测点数据无效"))));
  AutomationController.applyEvaluationState(out,Map.of("status","INCOMPLETE"));
  assertEquals("FAILED",out.get("evaluation_state"));assertEquals(false,out.get("repair_recommended"));
 }
 @Test void pollingTheSamePersistedTaskDoesNotReadOrTransferItsProfilesAgain(){
  var db=new JdbcTemplate(){
   @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
    if(sql.contains("FROM anti_collision_task t"))return List.of(Map.of("task_id",9L,"reference_survey_version_id",123L));
    if(sql.startsWith("SELECT result_summary_json"))return List.of(Map.of("result_summary_json","{\"profiles_stored_separately\":true,\"operational_risk_level\":\"RED\",\"results\":[]}"));
    throw new AssertionError("重复轮询不应读取明细："+sql);
   }
  };
  var restored=AutomationController.lastStoredNetwork(db,13L,71L,9L);
  assertEquals(true,restored.get("results_unchanged"));assertFalse(restored.containsKey("results"));
 }
 @Test void aNewControllerCanRestorePersistedScanWithoutAnAutomationJob(){
  var db=new JdbcTemplate(){
   @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
    if(sql.contains("FROM anti_collision_task t")){
     assertFalse(sql.substring(0,sql.indexOf("FROM")).contains("result_summary_json"));
     assertTrue(sql.contains("v.wellbore_id=?"));assertArrayEquals(new Object[]{13L,71L},args);
     assertTrue(sql.contains("t.trajectory_scope IN ('ACTUAL','DESIGN')"),"预测井段结果不能覆盖实钻或设计防碰详情");
     assertTrue(sql.contains("ORDER BY h.trajectory_kind LIMIT 1"),"仅恢复当前参考轨迹类型的扫描");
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
