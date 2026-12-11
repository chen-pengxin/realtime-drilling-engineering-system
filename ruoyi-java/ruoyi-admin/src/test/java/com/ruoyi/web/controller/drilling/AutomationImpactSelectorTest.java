package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;

import java.util.List;
import org.junit.jupiter.api.Test;

class AutomationImpactSelectorTest {
  @Test void anActualVersionChangeQueuesOnlyTheChangedBoreAndKnownDependents() {
    assertEquals(
        List.of(10L, 20L, 30L),
        AutomationImpactSelector.targets(
            "VERSION_CHANGED", "ACTUAL", 10L, List.of(10L, 20L, 30L, 40L), List.of(20L, 30L, 20L)));
  }

  @Test void engineeringConfigurationAndRelationshipChangesRefreshTheWholeFieldOnce() {
    for (String event : List.of("STARTUP", "SCOPE_CHANGED"))
      assertEquals(
          List.of(10L, 20L, 30L),
          AutomationImpactSelector.targets(
              event, "ACTUAL", 10L, List.of(10L, 20L, 30L, 20L), List.of()));
  }

  @Test void designChangesRefreshTheirReferenceAndDependentsButUnknownEventsDoNot() {
    assertEquals(List.of(10L,20L),AutomationImpactSelector.targets(
                "VERSION_CHANGED", "DESIGN", 10L, List.of(10L, 20L), List.of(20L)));
    assertTrue(
        AutomationImpactSelector.targets(
                "UNSUPPORTED", "ACTUAL", 10L, List.of(10L, 20L), List.of(20L))
            .isEmpty());
  }
  @Test void configurationAndModelDefaultsNeverFanOutToHistoricalWells(){
    for(String event:List.of("CONFIG_CHANGED","MODEL_CHANGED"))assertTrue(AutomationImpactSelector.targets(event,"ACTUAL",10L,List.of(10L,20L),List.of(20L)).isEmpty());
  }

}
