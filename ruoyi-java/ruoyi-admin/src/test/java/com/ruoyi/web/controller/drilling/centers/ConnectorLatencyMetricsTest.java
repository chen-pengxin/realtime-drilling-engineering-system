package com.ruoyi.web.controller.drilling.centers;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;

import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.Test;

class ConnectorLatencyMetricsTest {
  @Test
  void percentilesUseNearestRankAndDoNotInventSamplesForIdlePolls() {
    var samples = new ArrayList<>(List.of(12.0, 4.0, 9.0, 2.0, 6.0));

    assertEquals(6.0, ConnectorCenterController.percentile(samples, 0.50));
    assertEquals(12.0, ConnectorCenterController.percentile(samples, 0.95));
    assertNull(ConnectorCenterController.percentile(List.of(), 0.95));
  }
}
