package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;

class ReplanningProcessingTest {
  @Test void newerManualResultDoesNotDisplayTheOldAutomaticFailure(){
    var out=new LinkedHashMap<String,Object>(Map.of("processing_message","计算已保存，但未得到可用方案","processing_record_key","REPLANNING:70","processing_result",Map.of("status","NOT_REQUIRED"),"processing_finished_at","old","scene_audit",Map.of("scene","COLLISION")));
    ReplanningProcessing.applyManual(out,Map.of("status","LINKED","source_id",71,"finish_time","new"));
    assertEquals("DONE",out.get("processing_state"));
    assertEquals("REPLANNING:71",out.get("processing_record_key"));
    assertEquals("new",out.get("processing_finished_at"));
    assertFalse(out.containsKey("processing_message"));assertFalse(out.containsKey("processing_result"));
    assertEquals(Map.of("scene","COLLISION"),out.get("scene_audit"));
    ReplanningProcessing.applyManual(out,Map.of("status","RUNNING"));
    assertEquals("PROCESSING",out.get("processing_state"));
    assertFalse(out.containsKey("processing_finished_at"));assertFalse(out.containsKey("processing_record_key"));
    ReplanningProcessing.applyManual(out,Map.of("status","NOT_REQUIRED","finish_time","later"));
    assertEquals(Map.of("status","NOT_REQUIRED"),out.get("processing_result"));
  }
  @Test void manualSolveOnlyReusesTheTriggerForItsExactMeasuredVersion(){
    var state=Map.<String,Object>of("trigger_survey_version_id",12L);
    assertTrue(ReplanningProcessing.sameTriggerVersion(state,Map.of("current_survey_version_id",12)));
    assertFalse(ReplanningProcessing.sameTriggerVersion(state,Map.of("current_survey_version_id",13)));
    assertFalse(ReplanningProcessing.sameTriggerVersion(Map.of(),Map.of("current_survey_version_id",12)));
  }
  @Test void refreshKeepsNumericCollisionEvidenceButUsesFreshGeometryAndConfiguration(){
    var evidence=Map.<String,Object>of("position","NP","sf_threshold",1.9,"requires_replanning",true,"sf",1.89);
    var before=Map.<String,Object>of("replanning_collision_audit",evidence,"collision_triggered",true,"trigger_scene","COLLISION","defaults",Map.of("version",1),"survey_version_id",10);
    var refreshed=new LinkedHashMap<String,Object>(Map.of("defaults",Map.of("version",2),"survey_version_id",11));
    ReplanningProcessing.preserveTrigger(refreshed,before);
    assertEquals(evidence,ReplanningProcessing.sceneAudit(refreshed).get("collision_trigger"));
    assertEquals(11,refreshed.get("survey_version_id"));
    assertEquals(Map.of("version",2),refreshed.get("defaults"));
  }
  @Test void sceneComesFromTriggerAndDoesNotMutateDeviationEvidence(){
    var original=new LinkedHashMap<String,Object>(Map.of("scene","DEVIATION","requires_adjustment",true,"reason","法平面超限","planes",Map.of("normal",Map.of("exceeded",true))));
    var input=new LinkedHashMap<String,Object>(Map.of("deviation_triggered",true,"deviation_assessment",original));
    var audit=ReplanningProcessing.sceneAudit(input);
    assertEquals("DEVIATION",audit.get("scene"));assertEquals("法平面超限",audit.get("reason"));
    input.put("collision_triggered",true);assertEquals("COLLISION",ReplanningProcessing.sceneAudit(input).get("scene"));
    assertEquals("DEVIATION",original.get("scene"));
    var request=new LinkedHashMap<String,Object>();ReplanningProcessing.attachScene(request,input);
    assertEquals("COLLISION",AutomationInputs.obj(AutomationInputs.obj(request.get("native_options")).get("trigger_scene_audit")).get("scene"));
  }
  @Test void finishedStateNeverPretendsAnUnsuccessfulJobHasAStoredPlan(){
    assertEquals("PROCESSING",ReplanningProcessing.processingState("QUEUED",false));
    assertEquals("PROCESSING",ReplanningProcessing.processingState("RETRY",false));
    assertEquals("PROCESSING",ReplanningProcessing.processingState("RUNNING",false));
    assertEquals("DONE",ReplanningProcessing.processingState("NO_SOLUTION",true));
    assertEquals("DONE",ReplanningProcessing.processingState("NOT_REQUIRED",false));
    assertEquals("PENDING",ReplanningProcessing.processingState("FAILED",false));
    assertEquals("PENDING",ReplanningProcessing.processingState("SUCCEEDED",false));
  }
}
