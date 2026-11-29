package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import static org.junit.jupiter.api.Assertions.*;

/** Isolated storage-contract regression; no business database connection. */
class SavedPlanCollisionReviewTest {
  static class MemoryDb extends JdbcTemplate {
    Map<String,Object> row;int writes;
    @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
      assertTrue(sql.contains("plan_id=? AND field_id=?"));
      assertArrayEquals(new Object[]{45L,13L},args);
      return row==null?List.of():List.of(row);
    }
    @Override public int update(String sql,Object... args){
      assertTrue(sql.contains("ON DUPLICATE KEY UPDATE"),"并发补算必须复用方案唯一键");
      assertEquals(45L,args[0]);assertEquals(13L,args[1]);
      writes++;row=Map.of("status",args[4],"result_json",args[5]);return 1;
    }
  }
  @Test void aValidSavedAuditIsReadWithoutReplacingItsOriginalEvaluation(){
    var db=new MemoryDb();var result=Map.of("status","COMPLETED","minimum_sf",1.8);
    db.row=Map.of("status","COMPLETED","result_json",JSON.toJSONString(result));
    assertEquals(1.8,((Number)AlgorithmGatewayController.savedPlanCollision(db,13L,45L).get("minimum_sf")).doubleValue());
    assertEquals(0,db.writes);
  }
  @Test void missingAuditCanBeFilledRepeatedlyAgainstOnePlanKey(){
    var db=new MemoryDb();db.row=Map.of("status","NO_EVALUATION","result_json","{}");
    assertTrue(AlgorithmGatewayController.savedPlanCollision(db,13L,45L).isEmpty());
    var result=Map.<String,Object>of("collision_evaluation",Map.of("status","COMPLETED","minimum_sf",1.4));
    AlgorithmGatewayController.storePlanCollision(db,13L,68L,123L,45L,result,"isolated-test");
    AlgorithmGatewayController.storePlanCollision(db,13L,68L,123L,45L,result,"isolated-test");
    assertEquals(2,db.writes);assertEquals(1.4,((Number)AlgorithmGatewayController.savedPlanCollision(db,13L,45L).get("minimum_sf")).doubleValue());
  }
}
