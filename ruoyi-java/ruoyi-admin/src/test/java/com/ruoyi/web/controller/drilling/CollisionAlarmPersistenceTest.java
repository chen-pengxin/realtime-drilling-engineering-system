package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class CollisionAlarmPersistenceTest {
  @Test void completedLabelWithFailedPairsCannotBePersistedAsSuccess(){
    var states=new ArrayList<Object>();
    var db=new JdbcTemplate(){
      @Override public <T>T queryForObject(String sql,Class<T> type){return type.cast(1L);}
      @Override public int update(String sql,Object... args){if(sql.contains("INSERT INTO anti_collision_task\n"))states.add(args[7]);return 1;}
    };
    var output=new LinkedHashMap<String,Object>(Map.of("status","COMPLETED","failed_pairs",List.of(Map.of("reason","missing profile"))));
    var payload=Map.<String,Object>of("well_group_id",13L,"reference_well_id",1L,"reference_survey_version_id",101L,"neighbors",List.of(),"_publish_alarms",false);
    new AlgorithmResultStore(db,null).save("COLLISION",payload,output,"test");
    assertEquals("INCOMPLETE",output.get("status"));assertEquals(List.of("INCOMPLETE"),states);
  }

  @Test void safeScreenResolvesTheActiveBusinessAlarmAndRecordsItsTransition() {
    var updates = new ArrayList<String>();
    var db = new JdbcTemplate() {
      @Override public <T>T queryForObject(String sql,Class<T> type) { return queryForObject(sql,type,new Object[0]); }
      @Override public List<Map<String,Object>> queryForList(String sql,Object... args) {
        if(sql.startsWith("SELECT t.reference_well_id")) return List.of(Map.of("reference_bore",10L,"neighbor_bore",20L,"neighbor_kind","ACTUAL"));
        if(sql.startsWith("SELECT wellbore_id")) return List.of();
        if(sql.startsWith("SELECT alarm_id,current_level")) return List.of(Map.of("alarm_id",9L,"current_level","RED"));
        throw new AssertionError(sql);
      }
      @Override public Map<String,Object> queryForMap(String sql,Object... args) {
        return new HashMap<>(Map.of("alarm_id",9L,"alarm_code","ANTI_COLLISION_RISK","status","RESOLVED"));
      }
      @Override public <T>T queryForObject(String sql,Class<T> type,Object... args) { return type.cast("{}"); }
      @Override public int update(String sql,Object... args) { updates.add(sql);return 1; }
    };
    CollisionAlarmWriter.resolveScreened(db,13L,100L,201L,"ANTI_COLLISION_RISK","{}",500);
    assertEquals(3,updates.size());
    assertTrue(updates.get(0).startsWith("INSERT INTO drilling_alarm_reference_guard"));
    assertTrue(updates.get(1).contains("current_level='BLUE',status='RESOLVED'"));
    assertTrue(updates.get(2).startsWith("INSERT INTO drilling_alarm_notification"));
    assertTrue(updates.stream().noneMatch(sql->sql.startsWith("DELETE")),"业务风险记录必须保留");
  }

  @Test void staleSafeScreenCannotResolveCurrentRiskAndUnpublishedResultsCannotPublishAlarms() {
    for(var flags:List.of(Map.of("_escalate_only",true,"_publish_alarms",true),Map.of("_escalate_only",false,"_publish_alarms",false))) {
      var db = new JdbcTemplate() {
      @Override public <T>T queryForObject(String sql,Class<T> type) { return queryForObject(sql,type,new Object[0]); }
        @Override public <T>T queryForObject(String sql,Class<T> type,Object... args) { return type.cast(1L); }
        @Override public int update(String sql,Object... args) {
          assertFalse(sql.contains("drilling_alarm"),"过期或禁止发布的安全结论不能解除当前报警"); return 1;
        }
        @Override public List<Map<String,Object>> queryForList(String sql,Object... args) { throw new AssertionError("不应进入报警写入流程："+sql); }
      };
      var payload=new HashMap<String,Object>(flags);
      payload.putAll(Map.of("well_group_id",13L,"reference_well_id",1L,"reference_survey_version_id",101L,"neighbors",List.of(Map.of("well_id",2L,"survey_version_id",201L))));
      var output=new HashMap<String,Object>(Map.of("status","COMPLETED","screened_pairs",List.of(Map.of("neighbor_survey_version_id",201L,"lower_bound_distance",500.))));
      new AlgorithmResultStore(db,null).save("COLLISION",payload,output,"test");
      assertEquals("ACTUAL",output.get("evaluation_scope"));
    }
  }
}
