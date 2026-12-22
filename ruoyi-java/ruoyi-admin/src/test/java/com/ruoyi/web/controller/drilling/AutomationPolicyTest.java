package com.ruoyi.web.controller.drilling;
import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;
class AutomationPolicyTest {
 @Test void predictionModelRevisionsDoNotInvalidateActualCollisionResults(){
   var before=Map.<String,Object>of("scanStep",1,"thresholds",Map.of("redSf",1),"prediction",Map.of("modelVersionId",1));
   var after=new HashMap<String,Object>(before);after.put("prediction",Map.of("modelVersionId",2));
   assertTrue(AutomationPolicy.collisionConfigurationMatches(before,after));
   after.put("thresholds",Map.of("redSf",1.5));
   assertFalse(AutomationPolicy.collisionConfigurationMatches(before,after));
   assertTrue(AutomationPolicy.eventEnabled(AutomationPolicy.defaults(),"MODEL_CHANGED"));
   var policy=AutomationPolicy.defaults();policy.put("triggerEvents",List.of("VERSION_CHANGED"));
   assertFalse(AutomationPolicy.eventEnabled(policy,"MODEL_CHANGED"));
 }
 @Test void notificationTransitionsAndSourcesAreConfigurable(){
   var p=AutomationPolicy.defaults();var display=Map.<String,Object>of("alertMinimumLevel","YELLOW");
   assertTrue(AutomationPolicy.notify(p,display,"ACTUAL",null,"YELLOW"));
   assertTrue(AutomationPolicy.notify(p,display,"ACTUAL","YELLOW","RED"));
   assertFalse(AutomationPolicy.notify(p,display,"ACTUAL","RED","ORANGE"));
   p.put("alarmTransitions",List.of("DOWNGRADE","RESOLVED"));
   assertTrue(AutomationPolicy.notify(p,display,"ACTUAL","RED","ORANGE"));
   assertTrue(AutomationPolicy.notify(p,display,"PREDICTED","RED","BLUE"));
   p.put("alarmSources",List.of("ACTUAL"));
   assertFalse(AutomationPolicy.notify(p,display,"PREDICTED","RED","BLUE"));
   assertEquals("UNCHANGED",AutomationPolicy.transition("RED","RED"));
 }
 @Test void disabledStagesCannotRunQueuedAutomaticActions(){
   var p=AutomationPolicy.defaults();p.put("trainingEnabled",false);assertFalse(AutomationPolicy.stageEnabled(p,"LEARNING"));assertTrue(AutomationPolicy.stageEnabled(p,"COLLISION"));
   p.put("replanningEnabled",false);assertFalse(AutomationPolicy.stageEnabled(p,"REPLANNING"));
   p.put("enabled",false);for(var stage:List.of("COLLISION","PREDICTION","LEARNING","REPLANNING"))assertFalse(AutomationPolicy.stageEnabled(p,stage));
 }
 @Test void invalidTriggerConfigurationCannotReachWorkers(){
   for(var bad:List.of(Map.of("triggerEvents",List.of("SQL")),Map.of("alarmTransitions",List.of("UPGRADE","UPGRADE")),Map.of("collisionMinimumNewSamples",0),Map.of("maxRetries","3"),Map.of("predictionMinimumAdvanceM",Double.NaN),Map.of("maximumResultAgeSeconds",61),Map.of("replanningConsecutiveResults",0),Map.of("replanningTriggerMode","ANYTHING"),Map.of("replanningSfThreshold",Double.NaN),Map.of("replanningNpSfThreshold",Double.NaN),Map.of("alarmNpSfThreshold",Double.NaN),Map.of("replanningCenterDistanceM",0)))
     assertThrows(IllegalArgumentException.class,()->AutomationPolicy.from(Map.of("automation",bad)));
   assertEquals(List.of(),AutomationPolicy.from(Map.of("automation",Map.of("triggerEvents",List.of()))).get("triggerEvents"));
 }
 @Test void defaultsAreExplicitAndInvalidLimitsFailClosed(){
   var p=AutomationPolicy.defaults();assertTrue(AutomationPolicy.enabled(p,"enabled"));
   assertEquals(1.8,p.get("replanningSfThreshold"));
   assertEquals(1.9,p.get("replanningNpSfThreshold"));
   assertEquals(1.5,p.get("alarmNpSfThreshold"));
   assertEquals(1,AutomationPolicy.rank(p.get("alarmMinimumLevel")));
   assertFalse(p.containsKey("replanningMinimumLevel"));
   var migrated=AutomationPolicy.from(Map.of("automation",Map.of("replanningMinimumLevel","RED")));
   assertFalse(migrated.containsKey("replanningMinimumLevel"));
   assertFalse(AutomationPolicy.from(Map.of("automation",Map.of("replanningCollisionPosition","NC"))).containsKey("replanningCollisionPosition"));
   assertEquals("RED",migrated.get("alarmMinimumLevel"));
   assertThrows(IllegalArgumentException.class,()->AutomationPolicy.from(Map.of("automation",Map.of("maxRetries",21))));
   assertThrows(IllegalArgumentException.class,()->AutomationPolicy.from(Map.of("automation",Map.of("enabled","true"))));
   assertThrows(IllegalArgumentException.class,()->AutomationPolicy.from(Map.of("automation",Map.of("replanningCooldownSeconds",Double.NaN))));
 }
 @Test void predictedInputsCannotBeConfusedWithActualSurveyAlarms(){
   assertFalse(AlgorithmResultStore.hasPredictedStations(Map.of("reference",Map.of("stations",List.of(Map.of("md",100))))));
   assertTrue(AlgorithmResultStore.hasPredictedStations(Map.of("reference",Map.of("stations",List.of(Map.of("md",109,"source","PREDICTED_TRAINED_MODEL"))))));
 }
 @Test void processSuccessAloneCannotActivateWeights(){
   var p=Map.<String,Object>of("maximumValidationLoss",.5,"maximumRegressionRatio",1.05);
   assertNotNull(ModelValidationGate.rejection(Map.of("loss",.1),null,p));
   assertNotNull(ModelValidationGate.rejection(Map.of("val_loss",Double.NaN),null,p));
   assertNotNull(ModelValidationGate.rejection(Map.of("val_loss",.6),null,p));
   assertNotNull(ModelValidationGate.rejection(List.of(Map.of("val_loss",.3)),Map.of("val_loss",.2),p));
   assertNull(ModelValidationGate.rejection(List.of(Map.of("val_loss",.1,"validation_samples",20,"baseline_validation_loss",.2)),Map.of("val_loss",.2),p));
   assertNotNull(ModelValidationGate.rejection(List.of(Map.of("val_loss",.1,"validation_samples",20,"baseline_validation_loss",.2),Map.of("val_loss",Double.NaN,"validation_samples",20,"baseline_validation_loss",.2)),null,p));
 }
 @Test void rolesHaveSeparateLanRoutes(){
   assertEquals("parsing",AlgorithmServiceRoutes.role("/survey/reduce"));
   assertEquals("connector",AlgorithmServiceRoutes.role("/internal/connectors/read"));
   assertEquals("prediction",AlgorithmServiceRoutes.role("/infer"));
   assertEquals("training",AlgorithmServiceRoutes.role("/train/start"));
   assertEquals("planning",AlgorithmServiceRoutes.role("/trajectory-plan/solve"));
   assertEquals("collision",AlgorithmServiceRoutes.role("/anti-collision/network-scan"));
 }
 @Test void segmentEditorRowsBecomeNumericalConstraints(){
   var row=Map.<String,Object>of("segment",1,"minLength",10,"maxLength",100,"minDls",1,"maxDls",3);
   var input=Map.<String,Object>of("constraintMode","PER_SEGMENT","nativeOptions",Map.of("trajectory_mode","straight-arc","n_segments",2),"segmentBounds",List.of(row,row));
   var result=AutomationInputs.planningBounds(input);
   assertEquals(List.of(0,0),result.get(0).get("dls_deg_per_30m"));
   assertEquals(List.of(1,3),result.get(1).get("dls_deg_per_30m"));
   assertEquals(Set.of("length_m","dls_deg_per_30m"),result.get(0).keySet());
   assertEquals(List.of(),AutomationInputs.planningBounds(Map.of("constraintMode","GLOBAL","segmentBounds",List.of(row))));
 }

}
