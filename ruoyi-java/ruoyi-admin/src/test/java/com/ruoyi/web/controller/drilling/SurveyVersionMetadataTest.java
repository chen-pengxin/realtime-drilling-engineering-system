package com.ruoyi.web.controller.drilling;

import java.util.Map;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class SurveyVersionMetadataTest {
  @Test void wellboreUncertaintyOverridesVersionSpecificBudgetAndKeepsToolProvenance() {
    var versionBudget=Map.<String,Object>of("model_version","iscwsa_rev0","settings",Map.of("source","version"),"confirmed",true);
    var sharedBudget=Map.<String,Object>of("model_version","iscwsa_rev0","settings",Map.of("source","wellbore"),"confirmed",true);
    var versionReference=Map.<String,Object>of("uncertainty",versionBudget,"survey_tool",Map.of("name","MWD"));
    var boreReference=Map.<String,Object>of("trajectory_uncertainty",sharedBudget);
    var effective=SurveyVersionMetadata.effectiveReference(versionReference,boreReference);
    var result=SurveyVersionMetadata.uncertainty(effective,Map.of("errorModel",Map.of(
        "modelVersion","iscwsa_rev0","settings",Map.of("uncertainty_model",Map.of("type","iscwsa_rev0")))));

    assertEquals(Map.of("source","wellbore"),result.get("settings"));
    assertEquals("WELLBORE_CONFIRMED",result.get("parameter_source"));
    assertEquals("MWD",((Map<?,?>)result.get("tool")).get("name"));
  }

  @Test void versionBudgetRemainsFallbackWhenNoWellboreBudgetIsConfigured() {
    var versionReference=Map.<String,Object>of("uncertainty",Map.of(
        "model_version","iscwsa_rev0","settings",Map.of("source","version"),"confirmed",true));
    var result=SurveyVersionMetadata.uncertainty(versionReference,Map.of("errorModel",Map.of(
        "modelVersion","iscwsa_rev0","settings",Map.of("uncertainty_model",Map.of("type","iscwsa_rev0")))));

    assertEquals(Map.of("source","version"),result.get("settings"));
    assertEquals("VERSION_CONFIRMED",result.get("parameter_source"));
  }
  @Test void confirmedWellboreCanSelectAnotherModelWithoutChangingToolHistory() {
    var defaults=DrillingAlgorithmDefaults.create();
    var shared=Map.<String,Object>of("model_version","wdw","settings",Map.of("uncertainty_model",Map.of("type","wdw")),"confirmed",true);
    assertDoesNotThrow(()->SurveyVersionMetadata.requireMatchingModel(shared));
    var result=SurveyVersionMetadata.uncertainty(Map.of("survey_tool",Map.of("name","MWD")),Map.of("trajectory_uncertainty",shared),defaults);
    assertEquals("wdw",result.get("model_version"));
    assertEquals("WELLBORE_CONFIRMED",result.get("parameter_source"));
    assertEquals(Map.of("name","MWD"),result.get("tool"));
  }
}
