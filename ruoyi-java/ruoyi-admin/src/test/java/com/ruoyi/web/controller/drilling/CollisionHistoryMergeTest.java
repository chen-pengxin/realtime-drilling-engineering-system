package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;

class CollisionHistoryMergeTest {
  static Map<String,Object> pair(String block,double from,double to,double distance,double sf,String risk) {
    var out=new LinkedHashMap<String,Object>();
    out.put("_history_result_id",99L);
    out.put("neighbor_well_id",2L);out.put("neighbor_survey_version_id",22L);out.put("min_distance",distance);out.put("reference_md",from);out.put("sf",sf);out.put("sf_reference_md",to);
    for(String key:List.of("risk_level","operating_risk_level","spacing_risk_level","separation_factor_risk_level"))out.put(key,risk);
    out.put("profile",List.of(Map.of("md",to,"risk_level",risk,"sf",sf)));
    out.put("profile_blocks",List.of(Map.of("key",block,"from_md",from,"to_md",to,"count",(long)(to-from+1))));out.put("profile_count",(long)(to-from+1));
    out.put("profile_boundary_keys",List.of(Map.of("md",from,"distance_method","closest"),Map.of("md",to,"distance_method","closest")));
    out.put("evaluations",Map.of("spacing",Map.of("min_distance",distance,"reference_md",from),"separation_factor",Map.of("sf",sf,"reference_md",to)));
    out.put("risk_segments","BLUE".equals(risk)?List.of():List.of(Map.of("start_md",from,"end_md",to,"min_sf",sf,"min_center_distance",distance,"risk_level",risk)));
    return out;
  }
  @Test void oldRiskPersistsWhileMinimumDistanceAndMinimumSfKeepTheirOwnLocations() {
    var old=pair("old",0,20,3.,1.4,"RED");var delta=pair("new",20,25,10.,.8,"ORANGE");
    var merged=CollisionHistoryMerge.pair(old,delta,1.);
    assertEquals(3.,merged.get("min_distance"));assertEquals(0.,merged.get("reference_md"));assertEquals(.8,merged.get("sf"));assertEquals(25.,merged.get("sf_reference_md"));
    assertEquals("RED",merged.get("risk_level"));assertEquals(26L,merged.get("profile_count"));
    assertEquals(1,AutomationInputs.rows(merged.get("profile_blocks")).size());assertEquals(99L,merged.get("profile_history_parent_result_id"));assertEquals(delta.get("profile"),merged.get("profile"));
    assertEquals(2,AutomationInputs.rows(merged.get("risk_segments")).size());
    assertEquals(1,AutomationInputs.rows(old.get("profile_blocks")).size(),"never mutate committed history");
  }
  @Test void safeAppendDoesNotEraseHistoricalRiskOrDuplicateStoredProfiles() {
    var old=pair("old",0,20,3.,.8,"RED");var delta=pair("new",20,25,40.,4.,"BLUE");
    var result=new LinkedHashMap<String,Object>(Map.of("status","COMPLETED","results",List.of(delta),"risk_level","BLUE","actual_coverage",Map.of("mode","DELTA")));
    var merged=CollisionHistoryMerge.cumulative(Map.of("_actual_parent_pairs",List.of(old),"step",1.),result);
    assertEquals("RED",merged.get("risk_level"));assertEquals("BLUE",result.get("risk_level"));
    assertEquals(old.get("risk_segments"),AutomationInputs.rows(merged.get("results")).get(0).get("risk_segments"));
    var summary=CollisionResultStorage.summary(merged);
    assertEquals(List.of(),summary.get("results"));
    var stored=CollisionProfileBlocks.persistedPair(AutomationInputs.rows(merged.get("results")).get(0));
    assertFalse(stored.containsKey("profile"));assertFalse(stored.containsKey("evaluation_profile"));
    assertEquals(99L,stored.get("profile_history_parent_result_id"));
    assertEquals(List.of("new"),AutomationInputs.rows(AutomationInputs.rows(merged.get("results")).get(0).get("profile_blocks")).stream().map(b->b.get("key")).toList());
  }
  @Test void contiguousRiskSegmentsMergeAcrossTheCommittedBoundary() {
    var merged=CollisionHistoryMerge.pair(pair("old",0,20,3.,1.,"RED"),pair("new",20,25,2.,.7,"RED"),1.);
    var segments=AutomationInputs.rows(merged.get("risk_segments"));assertEquals(1,segments.size());assertEquals(25.,segments.get(0).get("end_md"));assertEquals(.7,segments.get(0).get("min_sf"));
  }
  @Test void newlyScreenedPairRetainsHistoricalDetailsForReadingButNoCurrentBitAlarmProfile() {
    var old=pair("old",0,20,3.,1.,"RED");
    var result=new LinkedHashMap<String,Object>(Map.of("status","COMPLETED","results",List.of(),"risk_level","BLUE","actual_coverage",Map.of("mode","DELTA")));
    var merged=CollisionHistoryMerge.cumulative(Map.of("_actual_parent_pairs",List.of(old),"step",1.),result);
    var inherited=AutomationInputs.rows(merged.get("results")).get(0);assertEquals("RED",merged.get("risk_level"));assertTrue(AutomationInputs.rows(inherited.get("profile")).isEmpty());
    assertTrue(AutomationInputs.rows(inherited.get("profile_blocks")).isEmpty());assertEquals(99L,inherited.get("profile_history_parent_result_id"));
  }
  @Test void distanceOverlapSurvivesANumericResultInAnotherInterval() {
    var old=pair("old",0,20,9.,1.,"RED");var delta=pair("new",20,25,20.,4.,"BLUE");
    old.put("sf",null);old.put("sf_status","ELLIPSOIDS_OVERLAP");old.put("sf_contact_scale",.7);
    var result=Map.<String,Object>of("status","COMPLETED","results",List.of(delta),"risk_level","BLUE","actual_coverage",Map.of("mode","DELTA"));
    var merged=CollisionHistoryMerge.cumulative(Map.of("_actual_parent_pairs",List.of(old),"step",1.),result);
    assertNull(merged.get("minimum_sf"));assertEquals("ELLIPSOIDS_OVERLAP",merged.get("sf_status"));
    assertEquals(20.,AutomationInputs.rows(merged.get("results")).get(0).get("sf_reference_md"));
  }
}
