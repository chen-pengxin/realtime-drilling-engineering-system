package com.ruoyi.web.controller.drilling;

import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class EngineeringFieldNamesTest {
  @Test void canonicalFieldIsTheOnlyPersistedIdentity() {
    var input=Map.<String,Object>of("well_group","井组A","site","井组A","field","井组A","site_name","井组A");
    assertEquals(Map.of("well_group","井组A"),EngineeringFieldNames.normalize(input));
    assertEquals(4,input.size());
    assertEquals(Map.of("well_group","井组A"),EngineeringFieldNames.normalize(Map.of("well_group"," ","site","井组A")));
  }
  @Test void conflictsArePreservedAndExplicitConfirmationRejectsContradictions() {
    var input=Map.<String,Object>of("well_group","井场A","field","井场B");
    var output=EngineeringFieldNames.normalize(input);
    assertEquals("井场A",output.get("well_group"));assertFalse(output.containsKey("field"));
    assertEquals(1,((List<?>)output.get("field_alias_conflicts")).size());
    assertEquals(output,EngineeringFieldNames.normalize(output));
    assertThrows(IllegalArgumentException.class,()->EngineeringFieldNames.normalize(input,true));
  }
  @Test void nestedIdentitiesChangeWithoutChangingRawDataAndSurveyFrames() {
    var source=Map.<String,Object>of(
      "engineering",Map.of("site","Volve F"),
      "source_namespace",Map.of("FIELD","SLEIPNER","site","original"),
      "rows",List.of(List.of("site","A")),
      "reference",Map.of("northing",100.0,"offset_north",3.0,"ground_elevation_m",8.0,"kelly_bushing_elevation_m",16.0));
    var result=EngineeringFieldNames.normalize(source);
    assertEquals(Map.of("well_group","Volve F"),result.get("engineering"));
    for(String key:List.of("source_namespace","rows","reference"))assertEquals(source.get(key),result.get(key));
  }
  @Test void registryAndDisplayReadersUseTheSameAliasContract() {
    var result=SourceRegistryController.obj("{\"engineering\":{\"site\":\"A\",\"well_group\":\"A\"}}");
    assertEquals(Map.of("well_group","A"),result.get("engineering"));
  }
  @Test void measurementAliasesDoNotMergePhysicalQuantities() {
    var input=Map.<String,Object>of("observed_at","2026-12-03T10:00:00+08:00","flow",25,
      "toolface_deg",60,"northing",6478000,"north",100,"offset_n",3,"pressure",20,"standpipe_pressure",10);
    var result=EngineeringFieldNames.normalizeMeasurements(input);
    assertEquals("2026-12-03T10:00:00+08:00",result.get("timestamp"));
    assertEquals(25,result.get("flow_rate"));assertEquals(60,result.get("toolface"));
    assertEquals(6478000,result.get("northing"));assertEquals(100,result.get("north"));
    assertEquals(3,result.get("offset_north"));assertEquals(20,result.get("pressure"));assertEquals(10,result.get("standpipe_pressure"));
    for(String alias:List.of("observed_at","flow","toolface_deg","offset_n"))assertFalse(result.containsKey(alias));
    assertEquals(result,EngineeringFieldNames.normalizeMeasurements(result));
  }
  @Test void historicDoglegAngleIsNotDisplayedAsSeverityAndRecordIsNotRewritten() {
    var input=Map.<String,Object>of("dogleg",6.,"curvature",Math.toRadians(6)/60);
    var result=EngineeringFieldNames.normalizeMeasurements(input);
    assertEquals(3.,((Number)result.get("dogleg")).doubleValue(),1e-9);
    assertFalse(result.containsKey("dogleg_angle"));assertEquals(6.,input.get("dogleg"));
  }
  @org.junit.jupiter.api.Test void nullJsonObjectsNormalizeToEmptyMaps(){
    org.junit.jupiter.api.Assertions.assertTrue(EngineeringFieldNames.normalize(null).isEmpty());
    org.junit.jupiter.api.Assertions.assertTrue(EngineeringFieldNames.normalizeMeasurements(null).isEmpty());
    org.junit.jupiter.api.Assertions.assertTrue(SourceRegistryController.obj("null").isEmpty());
  }
}
