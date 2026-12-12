package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import com.alibaba.fastjson.JSON;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class CollisionProfileHistoryTest {
  static Map<String,Object> pair(int id) {
    var p=new LinkedHashMap<String,Object>(Map.of("neighbor_survey_version_id",22L,"profile_blocks",List.of(Map.of("key","b"+id))));
    if(id>0)p.put("profile_history_parent_result_id",(long)(id-1));return p;
  }
  @Test void moreThanOneThousandAppendsRestoreAllHistoryInBatchesAndDeduplicateEndpoints() {
    var batches=new ArrayList<Integer>();
    var db=new JdbcTemplate(){
      @Override public List<Map<String,Object>> queryForList(String sql,Object... args) {
        var rows=new ArrayList<Map<String,Object>>();
        if(sql.startsWith("WITH RECURSIVE history")) {
          int last=((Number)args[0]).intValue();
          for(int id=last;id>=0&&id>last-128;id--)rows.add(Map.of("result_id",(long)id,"result_json",JSON.toJSONString(pair(id)),"depth",last-id));
          batches.add(rows.size());return rows;
        }
        if(sql.startsWith("SELECT block_key")) {
          for(Object key:args) {
            int id=Integer.parseInt(key.toString().substring(1));
            rows.add(Map.of("block_key",key,"payload",JSON.toJSONString(List.of(Map.of("md",(double)id,"sf",(double)id),Map.of("md",(double)(id+1),"sf",(double)id)))));
          }
          return rows;
        }
        throw new AssertionError(sql);
      }
    };
    var expanded=CollisionProfileBlocks.expand(db,pair(1100));var profile=AutomationInputs.rows(expanded.get("profile"));
    assertEquals(1102,profile.size());assertEquals(0.,((Number)profile.get(0).get("md")).doubleValue());assertEquals(1101.,((Number)profile.get(profile.size()-1).get("md")).doubleValue());
    assertEquals(1100.,((Number)profile.get(1100).get("sf")).doubleValue(),"the newer boundary replaces its older copy");
    assertEquals(9,batches.size());assertTrue(batches.stream().allMatch(n->n<=128));
  }
  @Test void missingOrCrossNeighborParentIsReportedAsMissingEvidence() {
    var missing=new JdbcTemplate(){@Override public List<Map<String,Object>> queryForList(String sql,Object... args){return List.of();}};
    assertThrows(IllegalArgumentException.class,()->CollisionProfileBlocks.expand(missing,pair(1)));
    var other=new JdbcTemplate(){@Override public List<Map<String,Object>> queryForList(String sql,Object... args){return List.of(Map.of("result_id",0L,"result_json",JSON.toJSONString(Map.of("neighbor_survey_version_id",23L))));}};
    assertThrows(IllegalArgumentException.class,()->CollisionProfileBlocks.expand(other,pair(1)));
  }
}
