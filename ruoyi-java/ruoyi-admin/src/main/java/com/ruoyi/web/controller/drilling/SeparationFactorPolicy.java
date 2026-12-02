package com.ruoyi.web.controller.drilling;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;

/** Model-controlled radii use one fixed linear-combination SF rule. */
final class SeparationFactorPolicy {
    private SeparationFactorPolicy() {}

    static Map<String,Object> effective(Map<?,?> source) {
        var result = new LinkedHashMap<String,Object>();
        source.forEach((key,value) -> result.put(String.valueOf(key),value));
        Object selected = source.get("radiusMethod");
        if (selected != null && !"auto".equals(selected.toString())) return result;
        Object kind = source.get("modelVersion");
        if (source.get("settings") instanceof Map<?,?> settings
                && settings.get("uncertainty_model") instanceof Map<?,?> spec
                && spec.get("type") != null) kind = spec.get("type");
        String model = kind == null ? "iscwsa_rev0" : kind.toString();
        result.put("sfMethod",Set.of("iscwsa_rev0","md_scalar_radius").contains(model)
                ? "major_axis_sum" : "directional_sum");
        return result;
    }
}
