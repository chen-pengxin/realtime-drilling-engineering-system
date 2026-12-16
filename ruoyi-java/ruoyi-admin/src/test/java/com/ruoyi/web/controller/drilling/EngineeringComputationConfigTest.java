package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class EngineeringComputationConfigTest {
  @Test void predictionWindowLengthsAreInputsButDisplayedWindowsArePresentation(){
    var before=DrillingAlgorithmDefaults.create();var after=DrillingAlgorithmDefaults.merged(before);
    var prediction=AutomationInputs.obj(after.get("prediction"));var window=AutomationInputs.obj(prediction.get("trajectoryAssessment"));
    window.put("displayWindows",List.of("ZERO"));prediction.put("trajectoryAssessment",window);after.put("prediction",prediction);
    assertTrue(EngineeringComputationConfig.matches(before,after,"PREDICTION"));
    window.put("trendRods",9);prediction.put("trajectoryAssessment",window);after.put("prediction",prediction);
    assertFalse(EngineeringComputationConfig.matches(before,after,"PREDICTION"));
    assertTrue(EngineeringComputationConfig.matches(before,after,"COLLISION"));
  }
  @Test void replanningThresholdHasIndependentIdentityFromNotifications(){
    var before=DrillingAlgorithmDefaults.create();var after=DrillingAlgorithmDefaults.merged(before);
    var policy=AutomationInputs.obj(after.get("automation"));policy.put("alarmMinimumLevel","RED");policy.put("alarmPositions",List.of());after.put("automation",policy);
    assertTrue(EngineeringComputationConfig.matches(before,after,"REPLANNING_TRIGGER"));
    policy.put("alarmNpSfThreshold",1.4);after.put("automation",policy);
    assertTrue(EngineeringComputationConfig.matches(before,after,"REPLANNING_TRIGGER"));
    policy.put("replanningSfThreshold",1.9);after.put("automation",policy);
    assertFalse(EngineeringComputationConfig.matches(before,after,"REPLANNING_TRIGGER"));
    assertTrue(EngineeringComputationConfig.matches(before,after,"COLLISION"));
    var npChanged=DrillingAlgorithmDefaults.merged(before);var npPolicy=AutomationInputs.obj(npChanged.get("automation"));
    npPolicy.put("replanningNpSfThreshold",1.6);npChanged.put("automation",npPolicy);
    assertFalse(EngineeringComputationConfig.matches(before,npChanged,"REPLANNING_TRIGGER"));
    assertTrue(EngineeringComputationConfig.matches(before,npChanged,"REPLANNING_ASSESSMENT"));
    assertTrue(EngineeringComputationConfig.matches(before,npChanged,"COLLISION"));
  }
  @Test void trainingPolicyChangesAffectLearningOnly(){
    var before=DrillingAlgorithmDefaults.create();var after=DrillingAlgorithmDefaults.merged(before);
    var prediction=AutomationInputs.obj(after.get("prediction"));prediction.put("minimumNewSamples",10001);after.put("prediction",prediction);
    assertFalse(EngineeringComputationConfig.matches(before,after,"LEARNING"));
    for(String stage:List.of("COLLISION","PREDICTION","REPLANNING_ASSESSMENT","REPLANNING"))assertTrue(EngineeringComputationConfig.matches(before,after,stage),stage);
  }
  @Test void presentationChangesPreserveEveryStagesNumericalIdentity(){
    var before=DrillingAlgorithmDefaults.create();var after=DrillingAlgorithmDefaults.merged(before);
    after.put("visualization",Map.of("predicted",Map.of("dash","solid","color","#345678","visible",false),"azimuth",125));
    var error=AutomationInputs.obj(after.get("errorModel"));error.put("ellipsoidColor","#123456");after.put("errorModel",error);
    var units=AutomationInputs.obj(after.get("quantityUnits"));units.putAll(Map.of("displayUnits",Map.of("length","ft"),"fieldUnits",Map.of("md","ft"),"doglegIntervalM",100));after.put("quantityUnits",units);
    for(String stage:List.of("PREPARE","COLLISION","PREDICTION","REPLANNING_ASSESSMENT","REPLANNING","LEARNING"))
      assertTrue(EngineeringComputationConfig.matches(before,after,stage),stage);
    assertTrue(EngineeringComputationConfig.matches(Map.of("scanStep",1),Map.of("scanStep",1.0),null));
  }
  @Test void configurationIdentityFollowsOnlyTheConsumingCalculation(){
    var before=DrillingAlgorithmDefaults.create();
    var planning=DrillingAlgorithmDefaults.merged(before);
    var planSettings=AutomationInputs.obj(planning.get("planning"));planSettings.put("maxIterations",99);planning.put("planning",planSettings);
    assertTrue(EngineeringComputationConfig.matches(before,planning,"COLLISION"));
    assertTrue(EngineeringComputationConfig.matches(before,planning,"PREDICTION"));
    assertTrue(EngineeringComputationConfig.matches(before,planning,"REPLANNING_ASSESSMENT"));
    assertFalse(EngineeringComputationConfig.matches(before,planning,"REPLANNING"));
    var threshold=DrillingAlgorithmDefaults.merged(before);threshold.put("thresholds",Map.of("redDistance",8));
    assertFalse(EngineeringComputationConfig.matches(before,threshold,"COLLISION"));
    assertTrue(EngineeringComputationConfig.matches(before,threshold,"PREDICTION"));
    var prediction=DrillingAlgorithmDefaults.merged(before);prediction.put("prediction",Map.of("modelVersionId",99));
    assertTrue(EngineeringComputationConfig.matches(before,prediction,"COLLISION"));
    assertFalse(EngineeringComputationConfig.matches(before,prediction,"PREDICTION"));
    for(String key:List.of("automation","geomagneticReference","quantityUnits","visualization","unknownFutureParameter")){
      var after=DrillingAlgorithmDefaults.merged(before);after.put(key,Map.of("changed",true));
      for(String stage:List.of("COLLISION","PREDICTION","REPLANNING_ASSESSMENT","REPLANNING"))assertTrue(EngineeringComputationConfig.matches(before,after,stage),key+":"+stage);
    }
    var deviation=DrillingAlgorithmDefaults.merged(before);
    var deviationSettings=AutomationInputs.obj(deviation.get("planning"));deviationSettings.put("deviation",Map.of("planes",Map.of("normal",Map.of("thresholdM",50))));deviation.put("planning",deviationSettings);
    assertTrue(EngineeringComputationConfig.matches(before,deviation,"COLLISION"));
    assertTrue(EngineeringComputationConfig.matches(before,deviation,"PREDICTION"));
    assertFalse(EngineeringComputationConfig.matches(before,deviation,"REPLANNING_ASSESSMENT"));
  }
  @Test void persistedContextsAcceptStyleChangesButRejectChangedVersionsAndThresholds(){
    var saved=new LinkedHashMap<String,Object>(Map.of("policy_version",CollisionEvaluationContext.POLICY,"scope_hash","scope","reference_version",1,"neighbor_versions",List.of(2),"defaults",Map.of("scanStep",1,"visualization",Map.of("dash","dash"))));
    var current=new LinkedHashMap<>(saved);current.put("defaults",Map.of("scanStep",1.0,"visualization",Map.of("dash","solid")));
    assertTrue(CollisionEvaluationContext.matches(saved,current));
    current.put("defaults",Map.of("scanStep",2));assertFalse(CollisionEvaluationContext.matches(saved,current));
    current.put("defaults","invalid");assertFalse(CollisionEvaluationContext.matches(saved,current));
  }
  @Test void savePersistsStyleRevisionWithoutPublishingComputationEvents()throws Exception{
    var events=new ArrayList<String>();var snapshots=new ArrayList<Object>();
    var before=DrillingAlgorithmDefaults.create();
    var db=new JdbcTemplate(){
      @Override public Map<String,Object> queryForMap(String sql){return queryForMap(sql,new Object[0]);}
      @Override public Map<String,Object> queryForMap(String sql,Object... args){return Map.of("config_version",4L,"algorithm_defaults_json",DrillingAlgorithmDefaults.snapshot(before));}
      @Override public <T>T queryForObject(String sql,Class<T> type){return type.cast(4L);}
      @Override public int update(String sql,Object... args){snapshots.add(args[0]);return 1;}
    };
    var service=new EngineeringConfigService(db);var outbox=new AutomationOutbox(db){@Override public void policyChanged(){events.add("changed");}};
    var field=EngineeringConfigService.class.getDeclaredField("automation");field.setAccessible(true);field.set(service,outbox);
    var after=DrillingAlgorithmDefaults.merged(before);after.put("visualization",Map.of("line","solid"));service.save(after,4L,"operator");
    assertEquals(1,snapshots.size());assertTrue(events.isEmpty());
    after.put("scanStep",2);service.save(after,4L,"operator");assertTrue(events.isEmpty(),"保存数值默认参数也不能排队重算历史井网");
    assertThrows(org.springframework.web.server.ResponseStatusException.class,()->service.save(after,3L,"operator"));
  }
}
