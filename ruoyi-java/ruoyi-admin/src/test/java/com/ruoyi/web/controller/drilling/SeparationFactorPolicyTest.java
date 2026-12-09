package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;

class SeparationFactorPolicyTest {
    private static Map<String,Object> error(String model,String radius,String formula) {
        return new LinkedHashMap<>(Map.of("modelVersion",model,"radiusMethod",radius,
            "sfMethod",formula,"settings",Map.of("uncertainty_model",Map.of("type",model))));
    }

    @Test void automaticFormulaIsDerivedFromTheEffectiveModelAndCannotBeOverridden() {
        for(String model:List.of("iscwsa_rev0","md_scalar_radius","iscwsa","wdw","constant_covariance")) {
            var original=error(model,"auto","project_rss");
            var normalized=SeparationFactorPolicy.effective(original);
            String expected=Set.of("iscwsa_rev0","md_scalar_radius").contains(model)?"major_axis_sum":"directional_sum";
            assertEquals(expected,normalized.get("sfMethod"));
            assertEquals("project_rss",original.get("sfMethod"),"不能修改历史配置原件");
        }
    }

    @Test void explicitRadiusMethodsRetainTheSelectedCombinationFormula() {
        for(String radius:List.of("major_axis","pedal_curve","ellipsoid_distance","ecou"))
            assertEquals("project_rss",SeparationFactorPolicy.effective(error("iscwsa_rev0",radius,"project_rss")).get("sfMethod"));
    }

    @Test void effectiveReadAndSavedConfigurationBothApplyTheAutomaticRule() {
        var original=error("iscwsa_rev0","auto","project_rss");
        var effective=DrillingAlgorithmDefaults.merged(Map.of("errorModel",original));
        assertEquals("major_axis_sum",((Map<?,?>)effective.get("errorModel")).get("sfMethod"));
        var stored=DrillingAlgorithmDefaults.snapshot(Map.of("errorModel",original));
        assertEquals("major_axis_sum",((Map<?,?>)DrillingAlgorithmDefaults.merged(stored).get("errorModel")).get("sfMethod"));
        assertEquals("project_rss",original.get("sfMethod"));
    }

    @Test void numericalGatewayCannotForwardAConflictingAutomaticFormula() {
        var original=error("wdw","auto","project_rss");
        var payload=NativeEngineSupport.modelPayload(Map.of("errorModel",original));
        assertEquals("directional_sum",payload.get("sf_method"));
        assertEquals("auto",payload.get("radius_method"));
    }
}
