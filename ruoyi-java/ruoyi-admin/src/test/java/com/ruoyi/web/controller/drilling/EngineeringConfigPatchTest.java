package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class EngineeringConfigPatchTest {
  @Test void aSinglePlanningEditPreservesEveryOtherStoredValueAndMissingDefaults(){
    String stored="{\"planning\":{\"solver\":\"ALL\",\"scenarios\":{\"DEVIATION\":{\"maxInclinationRateDegPer30m\":6,\"maxIterations\":90}}},\"errorModel\":{\"k\":1},\"prediction\":{\"modelVersionId\":null},\"future\":{\"unchanged\":true}}";
    var before=com.alibaba.fastjson.JSON.parseObject(stored,Map.class);
    var after=EngineeringConfigPatch.apply(stored,"planning",Map.of("planning",Map.of("scenarios",Map.of("DEVIATION",Map.of("maxIterations",100)))));
    for(String key:List.of("errorModel","prediction","future"))assertEquals(before.get(key),after.get(key),key);
    assertFalse(after.containsKey("quantityUnits"));
    var scene=AutomationInputs.obj(AutomationInputs.obj(AutomationInputs.obj(after.get("planning")).get("scenarios")).get("DEVIATION"));
    assertEquals(6,scene.get("maxInclinationRateDegPer30m"));assertEquals(100,scene.get("maxIterations"));
  }
  @Test void nextControlConfigurationHasItsOwnSectionAndPreservesOtherSections(){
    var defaults=DrillingAlgorithmDefaults.merged(null);
    var next=AutomationInputs.obj(defaults.get("nextControl"));
    assertEquals(9.0,((Number)next.get("singleLengthM")).doubleValue());
    assertEquals(18.0,((Number)next.get("maxContinuousSlideM")).doubleValue());
    var patch=EngineeringConfigPatch.apply("{\"planning\":{\"maxIterations\":90},\"nextControl\":{\"singleLengthM\":9}}","nextControl",Map.of("nextControl",Map.of("maxContinuousSlideM",12.0)));
    assertEquals(90,AutomationInputs.obj(patch.get("planning")).get("maxIterations"));
    assertEquals(12.0,((Number)AutomationInputs.obj(patch.get("nextControl")).get("maxContinuousSlideM")).doubleValue());
    assertThrows(IllegalArgumentException.class,()->EngineeringConfigPatch.apply("{}","nextControl",Map.of("planning",Map.of())));
  }
  @Test void sectionBoundariesAndExplicitModelClearingAreEnforced(){
    assertThrows(IllegalArgumentException.class,()->EngineeringConfigPatch.apply("{}","planning",Map.of("errorModel",Map.of("k",2))));
    assertThrows(IllegalArgumentException.class,()->EngineeringConfigPatch.apply("{}","unknown",Map.of()));
    var clear=new LinkedHashMap<String,Object>();clear.put("modelVersionId",null);
    var after=EngineeringConfigPatch.apply("{\"prediction\":{\"modelVersionId\":22,\"device\":\"cpu\"}}","prediction",Map.of("prediction",clear));
    assertNull(AutomationInputs.obj(after.get("prediction")).get("modelVersionId"));
    assertEquals("cpu",AutomationInputs.obj(after.get("prediction")).get("device"));
    var settings=EngineeringConfigPatch.apply("{\"errorModel\":{\"settings\":{\"oldSource\":1}}}","1",Map.of("errorModel",Map.of("settings",Map.of("newSource",2))));
    assertEquals(Map.of("oldSource",1,"newSource",2),AutomationInputs.obj(settings.get("errorModel")).get("settings"));
  }
  @Test void deletionsAreScopedAndDistinctFromExplicitNullAndModelEditsPreserveSiblings(){
    String original="{\"quantityUnits\":{\"fieldUnits\":{\"md\":\"ft\",\"tvd\":\"m\"}},\"planning\":{\"target\":{\"north\":1},\"maxIterations\":90},\"errorModel\":{\"settings\":{\"parameters\":{\"sag_deg\":0.1,\"gravity\":9.81}}}}";
    var units=EngineeringConfigPatch.apply(original,"units",Map.of("$remove",List.of(List.of("quantityUnits","fieldUnits","md"))));
    assertEquals(Map.of("tvd","m"),AutomationInputs.obj(AutomationInputs.obj(units.get("quantityUnits")).get("fieldUnits")));
    var model=EngineeringConfigPatch.apply(original,"1",Map.of("errorModel",Map.of("settings",Map.of("parameters",Map.of("sag_deg",0.2)))));
    var parameters=AutomationInputs.obj(AutomationInputs.obj(AutomationInputs.obj(model.get("errorModel")).get("settings")).get("parameters"));
    assertEquals(0.2,((Number)parameters.get("sag_deg")).doubleValue());
    assertEquals(9.81,((Number)parameters.get("gravity")).doubleValue());
    var restored=EngineeringConfigPatch.apply(original,"planning",Map.of("$remove",List.of(List.of("planning")),"planning",Map.of("maxIterations",30)));
    assertEquals(Map.of("maxIterations",30),restored.get("planning"));
    assertEquals(units.get("errorModel"),restored.get("errorModel"));
    assertThrows(IllegalArgumentException.class,()->EngineeringConfigPatch.apply(original,"units",Map.of("$remove",List.of(List.of("planning","target")))));
    assertThrows(IllegalArgumentException.class,()->EngineeringConfigPatch.apply(original,"units",Map.of("$remove",List.of(List.of()))));
    assertThrows(IllegalArgumentException.class,()->EngineeringConfigPatch.apply(original,"units",Map.of("$remove","quantityUnits")));
    assertThrows(IllegalArgumentException.class,()->EngineeringConfigPatch.apply(original,"units",Map.of("$remove",List.of(List.of("quantityUnits",1)))));
    var replaced=EngineeringConfigPatch.apply("{\"errorModel\":{\"settings\":{\"uncertainty_model\":{\"type\":\"iscwsa_rev0\",\"parameters\":{\"sag_deg\":0.1}},\"header\":{\"latitude\":35}}},\"planning\":{\"maxIterations\":9}}","1",Map.of("$remove",List.of(List.of("errorModel","settings","uncertainty_model","parameters"),List.of("errorModel","settings","header")),"errorModel",Map.of("settings",Map.of("uncertainty_model",Map.of("type","constant_isotropic","sigma_m",0.5)))));
    assertFalse(AutomationInputs.obj(AutomationInputs.obj(replaced.get("errorModel")).get("settings")).containsKey("header"));
    assertFalse(AutomationInputs.obj(AutomationInputs.obj(AutomationInputs.obj(replaced.get("errorModel")).get("settings")).get("uncertainty_model")).containsKey("parameters"));
    assertEquals(Map.of("maxIterations",9),replaced.get("planning"));
  }
  @Test void patchDoesNotPublishEventsOrRewriteUnrelatedConfigurationAndRejectsStaleSaves(){
    var writes=new ArrayList<Object>();
    var db=new JdbcTemplate(){
      @Override public Map<String,Object> queryForMap(String sql,Object... args){return Map.of("config_version",7L,"algorithm_defaults_json","{\"planning\":{\"maxIterations\":9},\"prediction\":{\"custom\":true}}");}
      @Override public Map<String,Object> queryForMap(String sql){return queryForMap(sql,new Object[0]);}
      @Override public <T>T queryForObject(String sql,Class<T> type){return type.cast(7L);}
      @Override public int update(String sql,Object... args){assertTrue(sql.startsWith("INSERT INTO drilling_engineering_config"));writes.add(args[0]);return 1;}
    };
    var service=new EngineeringConfigService(db);
    service.savePatch("planning",Map.of("planning",Map.of("maxIterations",10)),7L,"operator");
    assertEquals(1,writes.size());var saved=com.alibaba.fastjson.JSON.parseObject(writes.get(0).toString(),Map.class);
    assertEquals(Map.of("custom",true),saved.get("prediction"));assertEquals(2,saved.size());
    service.savePatch("planning",Map.of("planning",Map.of("maxIterations",9)),7L,"operator");assertEquals(1,writes.size());
    assertThrows(org.springframework.web.server.ResponseStatusException.class,()->service.savePatch("planning",Map.of(),6L,"operator"));
  }
}
