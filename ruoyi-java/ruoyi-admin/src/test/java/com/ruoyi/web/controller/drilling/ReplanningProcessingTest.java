package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;

class ReplanningProcessingTest {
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
