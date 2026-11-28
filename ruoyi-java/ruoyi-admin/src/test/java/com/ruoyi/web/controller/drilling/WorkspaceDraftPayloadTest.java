package com.ruoyi.web.controller.drilling;
import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;

class WorkspaceDraftPayloadTest {
 @Test void renameAndPartialEditsKeepPreviouslySavedInputs(){
  var previous=Map.of("wellboreId",1,"params",Map.of("solver","ALL","north",20),"segmentConstraints",List.of(Map.of("length",100)));
  assertEquals(previous,WorkspaceDraftPayload.merge(previous,Map.of()));
  var merged=WorkspaceDraftPayload.merge(previous,Map.of("params",Map.of("north",30)));
  assertEquals(Map.of("solver","ALL","north",30),merged.get("params"));
  assertEquals(previous.get("segmentConstraints"),merged.get("segmentConstraints"));
  assertEquals(20,((Map<?,?>)previous.get("params")).get("north"));
 }
 @Test void changingBoreDoesNotCopyAnotherBoresDraft(){
  assertEquals(Map.of("wellboreId",2),WorkspaceDraftPayload.merge(Map.of("wellboreId",1,"params",Map.of("north",20)),Map.of("wellboreId",2)));
 }
}
