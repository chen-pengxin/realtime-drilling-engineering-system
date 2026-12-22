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
  @Test void chartTransportKeepsEveryMethodAtTheSameDepthAndPreservesMissingValues() {
    var point=List.of(12.25,8.0,99.0);
    var rows=List.of(Map.<String,Object>of("md",0,"neighbor_md",2,"center_distance",4,"sf",1.25,"distance_method","closest",
            "risk_level","RED","reference_point",point,"engineering_evidence","retained by full endpoint"),
        Map.<String,Object>of("md",0,"distance_method","normal_plane","operating_sf",1.5,"neighbor_point",point),
        Map.<String,Object>of("md",0,"distance_method","horizontal_plane"));
    var series=AutomationController.chartProfile(rows);
    assertEquals(List.of("md","neighbor_md","center_distance","sf","operating_sf","distance_method","risk_level","reference_point","neighbor_point"),series.get("profile_columns"));
    var values=(List<?>)series.get("profile_values");
    assertEquals(3,values.size());
    assertArrayEquals(new Object[]{0,2,4,1.25,null,"closest","RED",point,null},(Object[])values.get(0));
    assertArrayEquals(new Object[]{0,null,null,null,1.5,"normal_plane",null,null,point},(Object[])values.get(1));
    assertArrayEquals(new Object[]{0,null,null,null,null,"horizontal_plane",null,null,null},(Object[])values.get(2));
    assertEquals("retained by full endpoint",rows.get(0).get("engineering_evidence"));
  }
  @Test void missingOrCrossNeighborParentIsReportedAsMissingEvidence() {
    var missing=new JdbcTemplate(){@Override public List<Map<String,Object>> queryForList(String sql,Object... args){return List.of();}};
    assertThrows(IllegalArgumentException.class,()->CollisionProfileBlocks.expand(missing,pair(1)));
    var other=new JdbcTemplate(){@Override public List<Map<String,Object>> queryForList(String sql,Object... args){return List.of(Map.of("result_id",0L,"result_json",JSON.toJSONString(Map.of("neighbor_survey_version_id",23L))));}};
    assertThrows(IllegalArgumentException.class,()->CollisionProfileBlocks.expand(other,pair(1)));
  }
}
