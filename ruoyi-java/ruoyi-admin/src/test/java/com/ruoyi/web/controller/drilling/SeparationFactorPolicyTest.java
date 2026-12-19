package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;

class SeparationFactorPolicyTest {
    private static Map<String,Object> error(String model,String radius,String formula) {
        return new LinkedHashMap<>(Map.of("modelVersion",model,"radiusMethod",radius,
            "sfMethod",formula,"settings",Map.of("uncertainty_model",Map.of("type",model))));
    }

    @Test void selectedFormulaIsIndependentFromUncertaintyModel() {
        for(String model:List.of("iscwsa_rev0","md_scalar_radius","iscwsa","wdw","constant_covariance")) {
            var original=error(model,"auto","project_rss");
            assertEquals("project_rss",SeparationFactorPolicy.effective(original).get("sfMethod"));
        }
    }

    @Test void explicitRadiusMethodsRetainTheSelectedCombinationFormula() {
        for(String radius:List.of("major_axis","pedal_curve","ellipsoid_distance","ecou"))
            assertEquals("project_rss",SeparationFactorPolicy.effective(error("iscwsa_rev0",radius,"project_rss")).get("sfMethod"));
    }

    @Test void effectiveReadAndSavedConfigurationPreserveTheSelectedFormula() {
        var original=error("iscwsa_rev0","auto","project_rss");
        var effective=DrillingAlgorithmDefaults.merged(Map.of("errorModel",original));
        assertEquals("project_rss",((Map<?,?>)effective.get("errorModel")).get("sfMethod"));
        var stored=DrillingAlgorithmDefaults.snapshot(Map.of("errorModel",original));
        assertEquals("project_rss",((Map<?,?>)DrillingAlgorithmDefaults.merged(stored).get("errorModel")).get("sfMethod"));
        assertEquals("project_rss",original.get("sfMethod"));
    }

    @Test void numericalGatewayForwardsSelectedFormulaAndRadiusModelIndependently() {
        var original=error("wdw","auto","project_rss");
        original.put("sfCalculationMethod","ellipsoid_scaling");
        var payload=NativeEngineSupport.modelPayload(Map.of("errorModel",original));
        assertEquals("project_rss",payload.get("sf_method"));
        assertEquals("ellipsoid_scaling",payload.get("sf_calculation_method"));
        assertEquals("auto",payload.get("radius_method"));
    }

}
