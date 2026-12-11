package com.ruoyi.web.controller.drilling;

import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class TaskCalculationSettingsTest {
 @Test void taskMaySelectEachScanMethodWithoutReplacingUncertaintyBudgets(){
  var engineering=Map.<String,Object>of("distance_method","closest","k",2.,"model_version","ISCWSA_MWD_REV5");
  for(String method:List.of("closest","normal_plane","horizontal_plane")){
   var effective=TaskCalculationSettings.errorModel(engineering,Map.of("error_model",Map.of("distance_method",method,"k",999.)));
   assertEquals(method,effective.get("distance_method"));assertEquals(2.,effective.get("k"));
   assertEquals(engineering.get("model_version"),effective.get("model_version"));
  }
  assertEquals(engineering,TaskCalculationSettings.errorModel(engineering,Map.of()));
  assertThrows(IllegalArgumentException.class,()->TaskCalculationSettings.errorModel(engineering,Map.of("error_model",Map.of("distance_method","invalid"))));
 }
 @Test void thresholdsRejectNonfiniteZeroNegativeAndText(){
  assertEquals(2.5,TaskCalculationSettings.positive(2.5,"SF"));
  for(Object raw:List.of(0,-1,Double.NaN,Double.POSITIVE_INFINITY,"2.5"))assertThrows(IllegalArgumentException.class,()->TaskCalculationSettings.positive(raw,"SF"));
 }
 @Test void independentPredictionWindowsCannotChangeModelOrTrainingPolicy(){
  var defaults=Map.<String,Object>of("modelSource","ATTITUDE_V1","minimumNewSamples",10000,"sensorOffsetM",10.,"trajectoryAssessment",PredictionAssessmentPolicy.defaults());
  var windows=new LinkedHashMap<>(PredictionAssessmentPolicy.defaults());windows.put("controlMode","METRES");windows.put("controlLengthM",12.);windows.put("trendMode","METRES");windows.put("trendLengthM",45.);
  var effective=TaskCalculationSettings.prediction(defaults,Map.of("trajectoryAssessment",windows,"modelSource","other","minimumNewSamples",2));
  assertEquals(45.,PredictionAssessmentPolicy.trendLength(effective));assertEquals("ATTITUDE_V1",effective.get("modelSource"));assertEquals(10000,effective.get("minimumNewSamples"));
  assertEquals(27.,PredictionAssessmentPolicy.trendLength(defaults));
  windows.put("enabledWindows",List.of("ZERO"));windows.put("displayWindows",List.of("ZERO"));
  assertEquals(0.,PredictionAssessmentPolicy.trendLength(TaskCalculationSettings.prediction(defaults,Map.of("trajectoryAssessment",windows))));
  windows.put("controlLengthM",100.);
  assertThrows(IllegalArgumentException.class,()->TaskCalculationSettings.prediction(defaults,Map.of("trajectoryAssessment",windows)));
 }
}
