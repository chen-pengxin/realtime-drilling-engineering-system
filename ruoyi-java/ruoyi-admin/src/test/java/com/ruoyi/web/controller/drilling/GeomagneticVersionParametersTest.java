package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;

class GeomagneticVersionParametersTest {
  @Test void sourceReferenceUpdatesOnlyTheExistingParameterSchema() {
    var defaults=Map.<String,Object>of("uncertainty_model",Map.of("type","iscwsa_rev0","parameters",Map.of("b_total_nt",48000.,"dip_deg",58.,"declination_deg",2.)));
    var reference=Map.<String,Object>of("magnetic_field_strength",50520.,"magnetic_dip",71.62,"magnetic_declination",-1.14);
    var result=SurveyVersionMetadata.withGeomagneticReference(defaults,reference);
    var spec=(Map<?,?>)result.get("uncertainty_model");var parameters=(Map<?,?>)spec.get("parameters");
    assertEquals("iscwsa_rev0",spec.get("type"));assertEquals(50520.,parameters.get("b_total_nt"));
    assertEquals(48000.,((Map<?,?>)((Map<?,?>)defaults.get("uncertainty_model")).get("parameters")).get("b_total_nt"));
  }

  @Test void incompleteReferenceDoesNotInventMissingValues() {
    var defaults=Map.<String,Object>of("uncertainty_model",Map.of("type","iscwsa"),"header",Map.of("b_total",48000.));
    var result=SurveyVersionMetadata.withGeomagneticReference(defaults,Map.of("magnetic_field_strength",50520.));
    assertEquals(48000.,((Number)((Map<?,?>)result.get("header")).get("b_total")).doubleValue());
  }

  @Test void sourceToolProgramAndBudgetParticipateInVersionIdentity(){
    var a=Map.<String,Object>of("survey_tool_program",List.of(Map.of("from_md",0,"to_md",100,"tool_name","工具A")),"source_tool_error_terms",List.of(Map.of("term_name","ABXY","c_value",.004)));
    var b=Map.<String,Object>of("survey_tool_program",List.of(Map.of("from_md",0,"to_md",100,"tool_name","工具B")),"source_tool_error_terms",List.of(Map.of("term_name","ABXY","c_value",.004)));
    assertNotEquals(SurveyVersionMetadata.canonical(SurveyVersionMetadata.identity(a)),SurveyVersionMetadata.canonical(SurveyVersionMetadata.identity(b)));
  }
}
