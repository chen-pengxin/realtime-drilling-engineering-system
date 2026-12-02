package com.ruoyi.web.controller.drilling;

import java.util.Map;

/** Selection uses whole-trajectory bounds in one horizontal coordinate frame. */
final class NeighborSelectionPolicy {
  private NeighborSelectionPolicy() { }

  static double automaticMargin(Map<String, Object> defaults) {
    return distanceSetting(defaults, "neighborSearchMarginM", 500.0);
  }

  static double manualRadius(Map<String, Object> defaults) {
    return distanceSetting(defaults, "neighborManualSearchRadiusM", 3000.0);
  }

  static Map<String,Object> screeningSettings(Map<String,Object> defaults) {
    String method=String.valueOf(defaults.getOrDefault("neighborScreeningMethod","aabb2d"));
    if(!java.util.Set.of("aabb2d","aabb3d","obb3d","capsule3d").contains(method))
      throw new IllegalArgumentException("未知邻井自动初筛方法");
    double segment=distanceSetting(defaults,"neighborScreeningSegmentLengthM",100.0);
    if(segment<1||segment>1000)throw new IllegalArgumentException("测深分段长度须在1～1000m之间");
    return Map.of("method",method,"range_m",automaticMargin(defaults),"segment_length_m",segment);
  }

  static Decision evaluate(boolean automatic,Double distance,double radius,Boolean manualSelection,boolean versionUsable) {
    if(distance==null||!Double.isFinite(distance))return new Decision(false,manualSelection!=null,false,false,null,manualSelection!=null);
    boolean inRange=automatic||distance<=radius;
    boolean confirmed=manualSelection!=null||automatic;
    boolean included=versionUsable&&inRange&&(manualSelection!=null?manualSelection:automatic);
    return new Decision(automatic,confirmed,included,inRange,distance,inRange||manualSelection!=null);
  }

  private static double distanceSetting(Map<String, Object> defaults, String key, double fallback) {
    double value;
    try { value = Double.parseDouble(String.valueOf(defaults.getOrDefault(key, fallback))); }
    catch (RuntimeException ex) { throw new IllegalArgumentException("邻井搜索距离必须为非负有限数"); }
    if (!Double.isFinite(value) || value < 0)
      throw new IllegalArgumentException("邻井搜索距离必须为非负有限数");
    return value;
  }

  static Decision evaluate(Double[] reference, Double[] neighbor, double margin,
                           double radius, Boolean manualSelection, boolean versionUsable) {
    if (reference == null || neighbor == null)
      return new Decision(false, manualSelection != null, false, false, null, manualSelection != null);
    double northGap = Math.max(0, Math.max(reference[0] - neighbor[1], neighbor[0] - reference[1]));
    double eastGap = Math.max(0, Math.max(reference[2] - neighbor[3], neighbor[2] - reference[3]));
    double distance = Math.hypot(northGap, eastGap);
    boolean automatic = northGap <= margin && eastGap <= margin;
    boolean inRange = automatic || distance <= radius;
    boolean confirmed = manualSelection != null || automatic;
    boolean included = versionUsable && inRange && (manualSelection != null ? manualSelection : automatic);
    return new Decision(automatic, confirmed, included, inRange, distance, inRange || manualSelection != null);
  }

  record Decision(boolean automatic, boolean confirmed, boolean included, boolean inRange,
                  Double distance, boolean visible) { }
}
