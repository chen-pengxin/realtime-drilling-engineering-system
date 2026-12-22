package com.ruoyi.web.controller.drilling;

import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class ReplanningCollisionGateTest {
  @Test void planningResultRetainsItsTriggerInsteadOfReevaluatingTheSafeProposal(){
    var evidence=Map.<String,Object>of("status","COMPLETED","position","NP","minimum_sf",1.89,"sf_threshold",1.9,"requires_replanning",true);
    var audit=ReplanningCollisionGate.evaluate("REPLANNING",Map.of("replanning_collision_audit",evidence),scan(point(137,3.,20.)),Map.of());
    assertEquals(evidence,audit);
    audit.put("minimum_sf",3.);
    assertEquals(1.89,evidence.get("minimum_sf"));
  }
  Map<String,Object> input(){return Map.of("maximum_md",100.,"prediction_result",Map.of("bit_md",110.,"prediction_window",Map.of("bit_md",110.,"control_end_md",119.,"trend_end_md",137.)));}
  Map<String,Object> point(double md,double sf,double distance){return Map.of("md",md,"sf",sf,"center_distance",distance,"operating_risk_level","BLUE");}
  Map<String,Object> scan(Map<String,Object>... points){return Map.of("status","COMPLETED","results",List.of(Map.of("profile",List.of(points))));}
  @Test void predictedNpUsesItsOwnSfThresholdIndependentOfMeasuredAndPopupSettings(){
    var policy=new HashMap<String,Object>(Map.of("replanningSfThreshold",1.8,"replanningNpSfThreshold",1.5,"alarmMinimumLevel","RED","alarmPositions",List.of(),"alarmRules",List.of()));
    var safe=ReplanningCollisionGate.evaluate("REPLANNING_ASSESSMENT",input(),scan(point(137,1.5001,50)),policy);
    assertEquals(false,safe.get("requires_replanning"));
    var hit=ReplanningCollisionGate.evaluate("REPLANNING_ASSESSMENT",input(),scan(point(137,1.5,50)),policy);
    assertEquals(true,hit.get("requires_replanning"));assertEquals("SF",hit.get("trigger_reason"));
    assertEquals(1.5,hit.get("sf_threshold"));assertEquals("<=",hit.get("sf_comparison"));
    policy.put("replanningNpSfThreshold",1.7);
    var configured=ReplanningCollisionGate.evaluate("REPLANNING_ASSESSMENT",input(),scan(point(137,1.6,50)),policy);
    assertEquals(true,configured.get("requires_replanning"));assertEquals(1.7,configured.get("sf_threshold"));
  }
  @Test void predictedNpTriggersAtThresholdEqualityAndRecordsTheFirstCrossing(){
    var policy=Map.<String,Object>of("replanningNpSfThreshold",1.9);
    var hit=ReplanningCollisionGate.evaluate("REPLANNING_ASSESSMENT",input(),
        scan(point(119,2.1,20),point(121,1.9,18),point(122,1.8,16),point(137,2.2,20)),policy);
    assertEquals(true,hit.get("requires_replanning"));
    assertEquals("<=",hit.get("sf_comparison"));
    assertEquals(121.,hit.get("first_sf_hit_md"));
    assertEquals(1.9,hit.get("first_sf_hit"));
  }
  @Test void npThresholdCanTriggerWithMoreThanTenMetersOfCenterlineClearance(){
    var input=Map.<String,Object>of("maximum_md",510.,"prediction_result",Map.of("bit_md",520.,
        "prediction_window",Map.of("bit_md",520.,"control_end_md",529.,"trend_end_md",547.)));
    var audit=ReplanningCollisionGate.evaluate("REPLANNING_ASSESSMENT",input,
        scan(point(520,2.1,12.),point(546,1.8956,10.072),point(547,2.0,10.2)),
        Map.of("replanningNpSfThreshold",1.9,"replanningCenterDistanceM",5.));
    assertEquals(true,audit.get("requires_replanning"));
    assertEquals("SF",audit.get("trigger_reason"));
    assertEquals(546.,audit.get("first_sf_hit_md"));
    assertEquals(10.072,audit.get("minimum_center_distance_m"));
    assertEquals(false,audit.get("center_distance_exceeded"));
  }
  @Test void measuredReplanningRetainsItsExistingStrictSfComparison(){
    var hit=ReplanningCollisionGate.evaluate("COLLISION",Map.<String,Object>of("maximum_md",100.),
        Map.<String,Object>of("status","COMPLETED","results",List.<Map<String,Object>>of(
            Map.<String,Object>of("profile",List.<Map<String,Object>>of(point(100,1.8,20))))),
        Map.of("replanningSfThreshold",1.8));
    assertEquals(false,hit.get("requires_replanning"));
    assertEquals("<",hit.get("sf_comparison"));
  }
  @Test void centerDistanceIsIndependentAndZeroLengthOrHistoryCannotTriggerNp(){
    var audit=ReplanningCollisionGate.evaluate("REPLANNING_ASSESSMENT",input(),scan(point(105,.2,1),point(137,3,4.9)),Map.of());
    assertEquals(false,audit.get("sf_exceeded"));assertEquals(true,audit.get("center_distance_exceeded"));
    audit=ReplanningCollisionGate.evaluate("REPLANNING_ASSESSMENT",input(),scan(point(105,.2,1),point(137,3,50)),Map.of());
    assertEquals(false,audit.get("requires_replanning"));assertEquals(110.,audit.get("from_md"));
  }
  @Test void measuredReplanningKeepsItsCenterDistanceCondition(){
    var actualPolicy=Map.<String,Object>of("replanningCollisionPosition","MEASURED","replanningSfThreshold",1.5,"replanningCenterDistanceM",5.);
    var audit=ReplanningCollisionGate.evaluate("COLLISION",Map.<String,Object>of("maximum_md",100.),
        Map.<String,Object>of("status","COMPLETED","results",List.<Map<String,Object>>of(
            Map.<String,Object>of("profile",List.<Map<String,Object>>of(point(100,3,4.9))))),actualPolicy);
    assertEquals(true,audit.get("requires_replanning"));assertEquals("CENTER_DISTANCE",audit.get("trigger_reason"));
  }
  @Test void incompleteEvidenceNeverBecomesASafeOrTriggeredState(){
    assertEquals("NOT_EVALUATED",ReplanningCollisionGate.evaluate("REPLANNING_ASSESSMENT",input(),scan(point(136,.1,1)),Map.of()).get("status"));
    var failed=new HashMap<>(scan(point(137,.1,1)));failed.put("failed_pairs",List.of(Map.of("neighbor",4)));
    assertEquals("NOT_EVALUATED",ReplanningCollisionGate.evaluate("REPLANNING_ASSESSMENT",input(),failed,Map.of()).get("status"));
    assertEquals("NOT_EVALUATED",ReplanningCollisionGate.evaluate("COLLISION",input(),scan(point(99,.1,1)),Map.of()).get("status"));
  }
  @Test void intersectingEnvelopesTriggerEvenWhenDistanceSfIsUndefined(){
    var overlap=Map.<String,Object>of("md",137.,"center_distance",20.,"sf_status","ELLIPSOIDS_OVERLAP");
    var audit=ReplanningCollisionGate.evaluate("REPLANNING_ASSESSMENT",input(),scan(point(125,3.,25.),overlap),Map.of());
    assertEquals("COMPLETED",audit.get("status"));assertEquals(true,audit.get("requires_replanning"));
    assertEquals("ELLIPSOIDS_OVERLAP",audit.get("trigger_reason"));assertNull(audit.get("minimum_sf"));
  }
  @Test void aKnownUnboundedSfStillEvaluatesCenterDistance(){
    var unbounded=Map.<String,Object>of("md",100.,"center_distance",4.,"sf_status","UNBOUNDED");
    var audit=ReplanningCollisionGate.evaluate("COLLISION",Map.of("maximum_md",100.),scan(unbounded),Map.of());
    assertEquals("CENTER_DISTANCE",audit.get("trigger_reason"));assertNull(audit.get("minimum_sf"));
  }
}
