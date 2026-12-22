package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import com.alibaba.fastjson.JSON;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class ActualCollisionCoverageTest {
  static Map<String,Object> station(double md){return new LinkedHashMap<>(Map.of("md",md,"inclination",20.,"azimuth",30.,"north",md/3,"east",md/4,"tvd",md*.9));}
  static Map<String,Object> request(long version,double last) {
    return new LinkedHashMap<>(Map.of("reference_survey_version_id",version,"reference",Map.of("stations",List.of(station(0),station(10),station(last)),"branch_topology",Map.of("source_version_id",version,"bore_id",1)),"neighbors",List.of(Map.of("survey_version_id",22L,"well_id",2L,"stations",List.of(station(0),station(50)))),"known_profile_blocks",List.of(),"step",1.));
  }
  static Map<String,Object> sealed(){return Map.of("well_group_id",1L,"wellbore_id",10L,"trajectory_kind","ACTUAL");}
  static class Database extends JdbcTemplate {
    Map<String,Object> saved;boolean ancestor=true;List<Map<String,Object>> pairs=List.of();
    @Override public List<Map<String,Object>> queryForList(String sql,Object... args) {
      if(sql.startsWith("SELECT t.task_id")) {assertTrue(sql.contains("t.status='SUCCESS'"));assertTrue(sql.contains("t.trajectory_scope='ACTUAL'"));return saved==null?List.of():List.of(Map.of("task_id",7L,"reference_survey_version_id",11L));}
      if(sql.startsWith("SELECT result_id,result_json"))return pairs.stream().map(p->Map.<String,Object>of("result_id",9L,"result_json",JSON.toJSONString(p))).toList();
      throw new AssertionError(sql);
    }
    @Override public <T>T queryForObject(String sql,Class<T> type,Object... args){return type.cast(sql.startsWith("WITH RECURSIVE")?(ancestor?1:0):JSON.toJSONString(saved));}
  }
  private static void completedBaseline(Database db) {
    var initial=request(11,20);ActualCollisionCoverage.bind(db,sealed(),initial);
    var output=new LinkedHashMap<String,Object>(Map.of("status","COMPLETED","results",List.of(Map.of("neighbor_survey_version_id",22L,"profile_blocks",List.of(Map.of("from_md",0.,"to_md",20.))))));
    ActualCollisionCoverage.certify(initial,output);db.saved=output;
  }
  @Test void coalescedBatchesStartAtLastCommittedSuccessAndIdenticalInputDoesNoWork() {
    var db=new Database();completedBaseline(db);
    var next=request(14,35);next.put("reference",Map.of("stations",List.of(station(0),station(10),station(20),station(25),station(35)),"branch_topology",Map.of("source_version_id",14,"bore_id",1)));
    ActualCollisionCoverage.bind(db,sealed(),next);
    assertEquals(20.,next.get("evaluation_from_md"));assertEquals(35.,next.get("incremental_to_md"));
    assertEquals("DELTA",AutomationInputs.obj(next.get("_actual_coverage")).get("mode"));
    var same=request(11,20);ActualCollisionCoverage.bind(db,sealed(),same);
    assertEquals("UNCHANGED",AutomationInputs.obj(same.get("_actual_coverage")).get("mode"));
  }
  @Test void historyRevisionNeighborChangeAndParameterChangeRebuildBaseline() {
    var db=new Database();completedBaseline(db);
    var change=request(12,30);change.put("reference",Map.of("stations",List.of(station(0),station(10),station(20),station(30)),"branch_topology",Map.of("source_version_id",12,"bore_id",1)));
    for(String kind:List.of("history","neighbor","parameter","ancestry")) {
      var x=JSON.parseObject(JSON.toJSONString(change),Map.class);db.ancestor=true;
      if("history".equals(kind))AutomationInputs.rows(AutomationInputs.obj(x.get("reference")).get("stations")).get(1).put("azimuth",31.);
      if("neighbor".equals(kind))AutomationInputs.rows(x.get("neighbors")).get(0).put("survey_version_id",23);
      if("parameter".equals(kind))x.put("step",2.);
      if("ancestry".equals(kind))db.ancestor=false;
      ActualCollisionCoverage.bind(db,sealed(),x);
      assertFalse(x.containsKey("evaluation_from_md"),kind);
      assertEquals("BASELINE",AutomationInputs.obj(x.get("_actual_coverage")).get("mode"));
    }
  }
  @Test void failedAndIncompleteResultsCannotCertifyCoverageAndMissingPairsAreRejected() {
    var db=new Database();var x=request(11,20);ActualCollisionCoverage.bind(db,sealed(),x);
    var failed=new LinkedHashMap<String,Object>(Map.of("status","INCOMPLETE","failed_pairs",List.of(Map.of("reason","timeout"))));
    ActualCollisionCoverage.certify(x,failed);assertEquals(false,AutomationInputs.obj(failed.get("actual_coverage")).get("complete"));
    var falseSuccess=new LinkedHashMap<String,Object>(Map.of("status","COMPLETED","results",List.of()));
    assertThrows(IllegalArgumentException.class,()->ActualCollisionCoverage.certify(x,falseSuccess));
    db.saved=failed;var next=request(12,30);ActualCollisionCoverage.bind(db,sealed(),next);
    assertFalse(next.containsKey("evaluation_from_md"));
  }
  @Test void currentPrefixHashNormalizesJdbcNumbersButDetectsAnInsertedHistoricPoint() {
    var a=new ArrayList<>(List.of(station(0),station(20)));String hash=ActualCollisionCoverage.prefixHash(a,20);
    var b=JSON.parseArray(JSON.toJSONString(a),Map.class);assertEquals(hash,ActualCollisionCoverage.prefixHash((List)b,20));
    a.add(1,station(10));assertNotEquals(hash,ActualCollisionCoverage.prefixHash(a,20));
  }
  @Test void successfulLabelCannotHideAMissingBridgeOrAnUncomputedTail() {
    var db=new Database();var x=request(11,20);ActualCollisionCoverage.bind(db,sealed(),x);
    for(var blocks:List.of(List.of(Map.of("from_md",0.,"to_md",10.)),List.of(Map.of("from_md",0.,"to_md",10.),Map.of("from_md",11.,"to_md",20.)))) {
      var result=new LinkedHashMap<String,Object>(Map.of("status","COMPLETED","results",List.of(Map.of("neighbor_survey_version_id",22L,"profile_blocks",blocks))));
      assertThrows(IllegalArgumentException.class,()->ActualCollisionCoverage.certify(x,result));
    }
  }
}
