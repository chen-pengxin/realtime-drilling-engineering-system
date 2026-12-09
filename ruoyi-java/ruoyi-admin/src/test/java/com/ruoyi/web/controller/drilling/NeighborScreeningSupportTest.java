package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class NeighborScreeningSupportTest {
  @Test void immutableDescriptorsAreCachedButMethodAndRangeAlwaysReachEngine() {
    var engine=new RecordingEngine();
    var inputs=new TrajectoryInputSupport(new JdbcTemplate(),engine){
      @Override public Map<String,Object> prepareNeighbor(Map<String,Object> v,Map<String,Object> target,Map<String,Object> defaults){return Map.of("identity",v.get("survey_version_id"));}
    };
    var support=new NeighborScreeningSupport(inputs,engine);
    var config=DrillingAlgorithmDefaults.create();
    var a=Map.<String,Object>of("survey_version_id",1L);var b=Map.<String,Object>of("survey_version_id",2L);
    var result=support.evaluate(List.of(a),List.of(b),Map.of(),config);
    assertTrue(NeighborScreeningSupport.decision(result.get(2L),config,null,true).included());
    assertEquals(2,engine.descriptions);
    config.put("neighborScreeningMethod","obb3d");config.put("neighborSearchMarginM",250.);
    support.evaluate(List.of(a),List.of(b),Map.of(),config);
    assertEquals(2,engine.descriptions);assertEquals(2,engine.queries);
    assertEquals("obb3d",engine.lastConfig.get("method"));assertEquals(250.,engine.lastConfig.get("range_m"));
    config.put("neighborScreeningSegmentLengthM",50.);
    support.evaluate(List.of(a),List.of(b),Map.of(),config);assertEquals(4,engine.descriptions);
    config.put("errorModel",new LinkedHashMap<>((Map<String,Object>)config.get("errorModel")));
    ((Map<String,Object>)config.get("errorModel")).put("curveToleranceM",.001);
    support.evaluate(List.of(a),List.of(b),Map.of(),config);assertEquals(6,engine.descriptions);
  }
  @Test void missingScreeningDecisionsCannotBecomeSafeNeighbors() {
    var support=new NeighborScreeningSupport(null,null);
    assertThrows(IllegalArgumentException.class,()->NeighborScreeningSupport.decision(null,Map.of(),null,true));
    assertTrue(support.evaluate(List.of(),List.of(),Map.of(),Map.of()).isEmpty());
  }
  static class RecordingEngine extends NativeEngineSupport {
    int descriptions,queries;Map<?,?> lastConfig;
    RecordingEngine(){super(new JdbcTemplate());}
    @Override public Map<String,Object> json(String path,Object body){
      var request=(Map<?,?>)body;
      if(path.endsWith("/describe")){descriptions++;assertTrue(request.containsKey("error_model"));return Map.of("descriptor",descriptions);}
      assertEquals("/anti-collision/screening/candidates",path);queries++;lastConfig=(Map<?,?>)request.get("screening");
      return Map.of("decisions",List.of(Map.of("id",2L,"automatic",true,"horizontal_box_distance_m",10.)));
    }
  }
}
