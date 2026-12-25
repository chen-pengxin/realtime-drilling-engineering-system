package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.Map;
import org.junit.jupiter.api.Test;

class EngineeringFieldNamesTest {
  @Test void realtimeMwdFlattensRawChannelsAndPersistsTheirUnits() {
    var raw = Map.<String,Object>of(
        "gamma", 55.3,
        "temperature", 75.6,
        "source", "CONNECTOR:96:wellbore:1014",
        "_wits_raw", Map.of("0824", "55.3", "0835", "75.6", "0999", "7.5"),
        "_units", Map.of("gamma", "API", "temperature", "degC"));
    var event = Map.<String,Object>of(
        "md", 3905.0, "inclination", 60.16, "azimuth", 80.61,
        "timestamp", "2026-12-25T13:40:31Z", "raw", raw);

    var values = EngineeringFieldNames.realtimeAdditionalMeasurements(event);
    var units = EngineeringFieldNames.realtimeMeasurementUnits(event);

    assertEquals(55.3, values.get("gamma"));
    assertEquals(75.6, values.get("temperature"));
    assertEquals(Map.of("0824", "55.3", "0835", "75.6", "0999", "7.5"), values.get("_wits_raw"));
    assertFalse(values.containsKey("raw"));
    assertEquals(Map.of("gamma", "API", "temperature", "degC"), units);
  }
}
