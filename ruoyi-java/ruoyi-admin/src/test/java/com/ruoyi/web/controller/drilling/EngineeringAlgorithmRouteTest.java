package com.ruoyi.web.controller.drilling;

import java.util.LinkedHashMap;
import java.util.Map;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class EngineeringAlgorithmRouteTest {
    @Test void methodUrlLocksOnlyItsChoiceAndPreservesUniformErrorSettings() {
        var payload = new LinkedHashMap<String,Object>();
        payload.put("error_model", Map.of("distance_method", "normal_plane", "sf_calculation_method", "traditional", "k", 3));
        var route = EngineeringAlgorithmRoute.of("/anti-collision/sf-method/ellipsoid_distance/network-scan");
        assertEquals("/anti-collision/network-scan", route.path());
        route.bind(payload);
        assertEquals(Map.of("distance_method", "normal_plane", "sf_calculation_method", "ellipsoid_distance", "k", 3), payload.get("error_model"));
        EngineeringAlgorithmRoute.of("/anti-collision/scan-method/horizontal_plane/network-scan").bind(payload);
        assertEquals("horizontal_plane", ((Map<?,?>) payload.get("error_model")).get("distance_method"));
    }

    @Test void solverAliasesUsePlanningTransportAndRejectUnknownNames() {
        var payload = new LinkedHashMap<String,Object>(Map.of("solver", "ALL"));
        String path = "/trajectory-plan/solve/SLSQP_D2ECI";
        assertTrue(EngineeringAlgorithmRoute.planningSolve(path));
        EngineeringAlgorithmRoute.of(path).bind(payload);
        assertEquals("SLSQP_D2ECI", payload.get("solver"));
        assertFalse(EngineeringAlgorithmRoute.planningSolve("/trajectory-plan/solve/ALL"));
        assertTrue(EngineeringAlgorithmRoute.formula("/anti-collision/formula/sfwpts"));
        assertFalse(EngineeringAlgorithmRoute.formula("/anti-collision/formula/not-a-formula"));
    }
}
