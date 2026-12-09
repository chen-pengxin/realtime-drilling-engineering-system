package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class EngineeringComputationConfigTest {
  @Test void presentationChangesPreserveEveryStagesNumericalIdentity(){
    var before=DrillingAlgorithmDefaults.create();var after=DrillingAlgorithmDefaults.merged(before);
    after.put("visualization",Map.of("predicted",Map.of("dash","solid","color","#345678","visible",false),"azimuth",125));
    var error=AutomationInputs.obj(after.get("errorModel"));error.put("ellipsoidColor","#123456");after.put("errorModel",error);
    var units=AutomationInputs.obj(after.get("quantityUnits"));units.putAll(Map.of("displayUnits",Map.of("length","ft"),"fieldUnits",Map.of("md","ft"),"doglegIntervalM",100));after.put("quantityUnits",units);
    for(String stage:List.of("PREPARE","COLLISION","PREDICTION","REPLANNING_ASSESSMENT","REPLANNING","LEARNING"))
      assertTrue(EngineeringComputationConfig.matches(before,after,stage),stage);
    assertTrue(EngineeringComputationConfig.matches(Map.of("scanStep",1),Map.of("scanStep",1.0),null));
  }
  @Test void genuineEngineeringAndUnknownChangesRemainSignificant(){
    var before=DrillingAlgorithmDefaults.create();
    for(var key:List.of("scanStep","thresholds","errorModel","planning","automation","geomagneticReference","unknownFutureParameter")){
      var after=new LinkedHashMap<>(before);after.put(key,Map.of("changed",true));
      assertFalse(EngineeringComputationConfig.matches(before,after,null),key);
      assertFalse(EngineeringComputationConfig.matches(before,after,"COLLISION"),key);
    }
    var after=DrillingAlgorithmDefaults.merged(before);
    var units=AutomationInputs.obj(after.get("quantityUnits"));units.put("customUnits",List.of(Map.of("symbol","custom","scale",2)));after.put("quantityUnits",units);
    assertFalse(EngineeringComputationConfig.matches(before,after,null));
    after=DrillingAlgorithmDefaults.merged(before);after.put("prediction",Map.of("modelVersionId",99));
    assertTrue(EngineeringComputationConfig.matches(before,after,"COLLISION"));
    assertFalse(EngineeringComputationConfig.matches(before,after,"PREDICTION"));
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
    after.put("scanStep",2);service.save(after,4L,"operator");assertEquals(List.of("changed"),events);
    assertThrows(org.springframework.web.server.ResponseStatusException.class,()->service.save(after,3L,"operator"));
  }
}
