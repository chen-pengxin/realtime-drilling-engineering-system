package com.ruoyi.web.controller.drilling;

import java.util.Objects;
import java.util.Set;

final class WellboreEngineeringStatus {
  private WellboreEngineeringStatus() {}

  static String classification(Object value) {
    return switch (Objects.toString(value, "UNKNOWN")) {
      case "UNPLANNED" -> "PLANNED";
      case "SUSPENDED" -> "DRILLING";
      case "ABANDONED" -> "COMPLETED";
      default -> Objects.toString(value, "UNKNOWN");
    };
  }

  static String require(Object value) {
    String status = Objects.toString(value, "");
    if (!Set.of("PLANNED", "DRILLING", "COMPLETED").contains(status))
      throw new IllegalArgumentException("请选择井眼状态：设计井、正钻井或已钻井");
    return status;
  }
}
