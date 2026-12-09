package com.ruoyi.web.controller.drilling.centers;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;

import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.Test;

class ConnectorLatencyMetricsTest {
  @org.junit.jupiter.api.Test void jsonNumericCountsDoNotTurnCommittedBatchesIntoFailures(){
    org.junit.jupiter.api.Assertions.assertEquals(0,ConnectorCenterController.metricCount(0.0));
    org.junit.jupiter.api.Assertions.assertEquals(97,ConnectorCenterController.metricCount(new java.math.BigDecimal("97.0")));
    org.junit.jupiter.api.Assertions.assertThrows(IllegalArgumentException.class,()->ConnectorCenterController.metricCount(.5));
    org.junit.jupiter.api.Assertions.assertThrows(IllegalArgumentException.class,()->ConnectorCenterController.metricCount(Double.NaN));
  }
  @Test
  void percentilesUseNearestRankAndDoNotInventSamplesForIdlePolls() {
    var samples = new ArrayList<>(List.of(12.0, 4.0, 9.0, 2.0, 6.0));

    assertEquals(6.0, ConnectorCenterController.percentile(samples, 0.50));
    assertEquals(12.0, ConnectorCenterController.percentile(samples, 0.95));
    assertNull(ConnectorCenterController.percentile(List.of(), 0.95));
  }
}
