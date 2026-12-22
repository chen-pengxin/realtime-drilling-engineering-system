package com.ruoyi.web.controller.drilling;

import java.util.LinkedHashMap;
import java.util.Map;

/** Keep the selected SF rule independent from the selected uncertainty model. */
final class SeparationFactorPolicy {
    private SeparationFactorPolicy() {}

    static Map<String,Object> effective(Map<?,?> source) {
        var result = new LinkedHashMap<String,Object>();
        source.forEach((key,value) -> result.put(String.valueOf(key),value));
        return result;
    }
}
