package com.ruoyi.web.controller.drilling;
import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;
class AutomationPolicyTest {
 @Test void defaultsAreExplicitAndInvalidLimitsFailClosed(){
   var p=AutomationPolicy.defaults();assertTrue(AutomationPolicy.enabled(p,"enabled"));
   assertEquals(2,AutomationPolicy.rank(p.get("replanningMinimumLevel")));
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
