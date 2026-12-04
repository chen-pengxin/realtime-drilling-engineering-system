package com.ruoyi.web.controller.drilling;
import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class BranchTopologyTest {
 @Test void onlySourceDocumentMetadataSuppliesTheBranchBoundary(){
  var version=new LinkedHashMap<String,Object>(Map.of("well_id",20L,"wellbore_id",59L,"wellbore_name","15/9-19 A","survey_version_id",143L,
    "reference",Map.of("metadata",Map.of("Drilled From","15/9-19 SR","Kick Off Depth","2182.95m"))));
  var topology=TrajectoryInputSupport.branchTopology(version);
  assertEquals(2182.95,topology.get("kickoff_md"));assertEquals("15/9-19 SR",topology.get("parent_name"));
  version.put("reference",Map.of("metadata",Map.of("Kick Off Depth","2182.95ft")));
  assertFalse(TrajectoryInputSupport.branchTopology(version).containsKey("kickoff_md"));
 }
 @Test void legacyResultsOrChangedVersionsSelectionsAndRulesCannotBeCurrent(){
  var current=new LinkedHashMap<String,Object>(Map.of("policy_version",CollisionEvaluationContext.POLICY,"scope_hash","scope-1","reference_version",143L,"neighbor_versions",List.of(46L,79L),"defaults",Map.of("redSf",1)));
  assertTrue(CollisionEvaluationContext.matches(current,new LinkedHashMap<>(current)));
  assertFalse(CollisionEvaluationContext.matches(Map.of(),current));
  for(String key:List.of("policy_version","scope_hash","reference_version","neighbor_versions","defaults")){
   var changed=new LinkedHashMap<>(current);changed.put(key,"changed");assertFalse(CollisionEvaluationContext.matches(changed,current),key);
  }
 }
}
