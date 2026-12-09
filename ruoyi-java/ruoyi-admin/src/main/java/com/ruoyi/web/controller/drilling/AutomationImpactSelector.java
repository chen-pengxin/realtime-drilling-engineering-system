package com.ruoyi.web.controller.drilling;

import java.util.*;

/** Chooses which active reference wells must be refreshed for a durable input event. */
final class AutomationImpactSelector {
  private static final Set<String> FIELD_EVENTS = Set.of("STARTUP", "CONFIG_CHANGED", "SCOPE_CHANGED", "MODEL_CHANGED");

  private AutomationImpactSelector() {}

  static List<Long> targets(
      String eventType,
      String trajectoryKind,
      Long changedWellbore,
      Collection<Long> fieldBores,
      Collection<Long> dependentReferences) {
    if (FIELD_EVENTS.contains(eventType)) return distinct(fieldBores);
    if ("NEIGHBORS_CHANGED".equals(eventType)) return changedWellbore==null?List.of():List.of(changedWellbore);
    if (!"VERSION_CHANGED".equals(eventType) || !Set.of("ACTUAL","DESIGN").contains(trajectoryKind)) return List.of();

    var result = new LinkedHashSet<Long>();
    if (changedWellbore != null) result.add(changedWellbore);
    if (dependentReferences != null) result.addAll(dependentReferences);
    return List.copyOf(result);
  }

  private static List<Long> distinct(Collection<Long> values) {
    return values == null ? List.of() : List.copyOf(new LinkedHashSet<>(values));
  }
}
