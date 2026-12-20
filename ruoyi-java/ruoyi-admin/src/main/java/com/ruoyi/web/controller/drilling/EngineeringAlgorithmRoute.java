package com.ruoyi.web.controller.drilling;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;

/** Fixed method URLs enter the same authorized task pipeline as the generic URLs. */
record EngineeringAlgorithmRoute(String path, String field, String choice) {
    private static final String SCAN = "/anti-collision/network-scan";
    private static final String SOLVE = "/trajectory-plan/solve";
    private static final Set<String> SCANS = Set.of("closest", "normal_plane", "horizontal_plane");
    private static final Set<String> METHODS = Set.of("traditional", "center_vector", "pedal_curve", "oriented", "ellipsoid_scaling", "ellipsoid_distance");
    private static final Set<String> SOLVERS = Set.of("SLSQP", "trust-constr", "COBYLA", "COBYQA", "SLSQP_ECI", "SLSQP_D2ECI");
    private static final Set<String> FORMULAS = Set.of("sfs", "sfe", "sfwpts");

    static EngineeringAlgorithmRoute of(String path) {
        String[] parts = path.split("/", -1);
        if (parts.length == 5 && parts[1].equals("anti-collision") && parts[4].equals("network-scan")) {
            if (parts[2].equals("scan-method") && SCANS.contains(parts[3]))
                return new EngineeringAlgorithmRoute(SCAN, "distance_method", parts[3]);
            if (parts[2].equals("sf-method") && METHODS.contains(parts[3]))
                return new EngineeringAlgorithmRoute(SCAN, "sf_calculation_method", parts[3]);
        }
        if (parts.length == 4 && parts[1].equals("trajectory-plan") && parts[2].equals("solve") && SOLVERS.contains(parts[3]))
            return new EngineeringAlgorithmRoute(SOLVE, "solver", parts[3]);
        return new EngineeringAlgorithmRoute(path, null, null);
    }

    static boolean formula(String path) {
        String prefix = "/anti-collision/formula/";
        return path.startsWith(prefix) && FORMULAS.contains(path.substring(prefix.length()));
    }

    static boolean planningSolve(String path) {
        return SOLVE.equals(of(path).path());
    }

    void bind(Map<String, Object> payload) {
        if (field == null) return;
        if ("solver".equals(field)) payload.put(field, choice);
        else {
            var model = new LinkedHashMap<>(SourceRegistryController.obj(payload.get("error_model")));
            model.put(field, choice);
            payload.put("error_model", model);
        }
    }
}
