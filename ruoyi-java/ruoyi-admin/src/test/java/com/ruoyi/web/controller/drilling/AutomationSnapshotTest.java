package com.ruoyi.web.controller.drilling;

import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import static org.junit.jupiter.api.Assertions.*;

class AutomationSnapshotTest {
  static class Db extends JdbcTemplate {
    String status="DRILLING",job="RUNNING",config="3";long version=271,event=1,prediction=0;
    @Override public List<Map<String,Object>> queryForList(String sql,Object...args){
      assertFalse(sql.contains("stations"));assertFalse(sql.contains("input_json"));assertFalse(sql.contains("result_json"));
      if(sql.contains("FROM drilling_well_group_wellbore"))return List.of(Map.of("wellbore_id",208,"engineering_status",status,"survey_version_id",version));
      if(sql.contains("drilling_neighbor_selection"))return List.of();
      if(sql.contains("drilling_automation_job"))return List.of(Map.of("status",job));
      throw new AssertionError(sql);
    }
    @Override public Map<String,Object> queryForMap(String sql,Object...args){return sql.contains("MAX(event_id)")?Map.of("event",event):Map.of("prediction",prediction);}
    @Override public <T>T queryForObject(String sql,Class<T> type){return type.cast(config);}
  }
  @Test void inputCommitPushesBeforeJobCompletionAndQuiescentSnapshotsRemainStable(){
    var db=new Db();var stream=new AutomationEventStream(db);var before=stream.snapshot(13L);
    assertEquals(before,stream.snapshot(13L));
    db.version++;db.event++;var committed=stream.snapshot(13L);
    assertNotEquals(before.get("input_revision"),committed.get("input_revision"));
    assertEquals(before.get("result_revision"),committed.get("result_revision"));
    db.job="SUCCEEDED";db.prediction=1;var result=stream.snapshot(13L);
    assertEquals(committed.get("input_revision"),result.get("input_revision"));
    assertNotEquals(committed.get("result_revision"),result.get("result_revision"));
    db.status="COMPLETED";assertNotEquals(result.get("input_revision"),stream.snapshot(13L).get("input_revision"));
    db.config="4";assertEquals("4",stream.snapshot(13L).get("config_version"));
  }
}
