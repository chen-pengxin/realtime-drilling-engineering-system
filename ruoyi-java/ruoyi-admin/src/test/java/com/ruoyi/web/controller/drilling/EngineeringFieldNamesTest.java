package com.ruoyi.web.controller.drilling;

import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class EngineeringFieldNamesTest {
  @Test void canonicalFieldIsTheOnlyPersistedIdentity() {
    var input=Map.<String,Object>of("field","井组A","site","井组A","well_group","井组A","site_name","井组A");
    assertEquals(Map.of("field","井组A"),EngineeringFieldNames.normalize(input));
    assertEquals(4,input.size());
    assertEquals(Map.of("field","井组A"),EngineeringFieldNames.normalize(Map.of("field"," ","site","井组A")));
  }
  @Test void conflictsArePreservedAndExplicitConfirmationRejectsContradictions() {
    var input=Map.<String,Object>of("field","井场A","well_group","井场B");
    var output=EngineeringFieldNames.normalize(input);
    assertEquals("井场A",output.get("field"));assertFalse(output.containsKey("well_group"));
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
    assertEquals(Map.of("field","Volve F"),result.get("engineering"));
    for(String key:List.of("source_namespace","rows","reference"))assertEquals(source.get(key),result.get(key));
  }
  @Test void registryAndDisplayReadersUseTheSameAliasContract() {
    var result=SourceRegistryController.obj("{\"engineering\":{\"site\":\"A\",\"well_group\":\"A\"}}");
    assertEquals(Map.of("field","A"),result.get("engineering"));
  }
}
