package com.ruoyi.web.controller.drilling;

import java.util.*;

/** Normalizes the editable wellhead station without changing original source rows. */
final class WellheadStation {
  static final List<String> FIELDS = List.of("md", "inclination", "azimuth", "tvd", "north", "east");

  private static final List<String> EXCLUDED_IMPORT_PATH = List.of("下步规划模拟区块", "下步规划参考算例", "下步规划参考井", "主井眼");

  private WellheadStation() {}

  static boolean isActual(Map<String, Object> payload) {
    return "ACTUAL".equalsIgnoreCase(Objects.toString(payload.get("kind"), ""));
  }

  static boolean shouldSupplement(Map<String, Object> payload, Map<String, Object> sourceMetadata) {
    if (!isActual(payload)) return false;
    Object rawPath = sourceMetadata.get("import_scope_path");
    if (rawPath == null) return true;
    List<String> path = Arrays.stream(rawPath.toString().split("/"))
        .map(String::trim).filter(part -> !part.isEmpty()).toList();
    int matched = 0;
    for (String segment : path) {
      if (segment.equals(EXCLUDED_IMPORT_PATH.get(matched)) && ++matched == EXCLUDED_IMPORT_PATH.size()) return false;
    }
    return true;
  }

  static Map<String, Object> normalizeReference(Map<String, Object> payload, Map<String, Object> sourceMetadata) {
    if (!shouldSupplement(payload, sourceMetadata)) return payload;
    var reference = new LinkedHashMap<>(SourceRegistryController.obj(payload.get("reference")));
    var existing = new LinkedHashMap<>(SourceRegistryController.obj(reference.get("wellhead_station")));
    Map<String, Object> first = firstMdZero(payload.get("rows"));
    for (String field : FIELDS) {
      Object value = existing.get(field);
      if (value == null && first != null) value = first.get(field);
      if (value == null) value = fallback(reference, field);
      existing.put(field, number(value, 0d));
    }
    reference.put("wellhead_station", existing);
    payload.put("reference", reference);
    return payload;
  }

  static List<Map<String, Object>> displayRows(Map<String, Object> payload, Map<String, Object> sourceMetadata) {
    if (!shouldSupplement(payload, sourceMetadata)) return mutableRows(payload.get("rows"));
    var normalized = normalizeReference(new LinkedHashMap<>(payload), sourceMetadata);
    var reference = SourceRegistryController.obj(normalized.get("reference"));
    var station = SourceRegistryController.obj(reference.get("wellhead_station"));
    var source = mutableRows(normalized.get("rows"));
    for (int i = 0; i < source.size(); i++) source.get(i).put("_source_index", i);
    int wellheadIndex = -1;
    for (int i = 0; i < source.size(); i++) if (isWellhead(source.get(i))) { wellheadIndex = i; break; }
    if (wellheadIndex >= 0) {
      var row = source.remove(wellheadIndex);
      for (String field : FIELDS) if (row.get(field) == null) row.put(field, number(station.get(field), 0d));
      row.put("_is_wellhead", true);
      row.putIfAbsent("remark", "井口");
      source.add(0, row);
      return source;
    }
    var row = new LinkedHashMap<String, Object>();
    for (String field : FIELDS) row.put(field, number(station.get(field), 0d));
    row.put("remark", "井口");
    row.put("_is_wellhead", true);
    row.put("_source_index", -1);
    source.add(0, row);
    return source;
  }

  static boolean isWellhead(Map<String, Object> row) {
    if (Boolean.TRUE.equals(row.get("_is_wellhead")) || Boolean.TRUE.equals(row.get("wellhead_station"))) return true;
    Object md = row.get("md");
    return md != null && Math.abs(number(md, Double.NaN)) <= 1e-9;
  }

  static void applyChanges(Map<String, Object> payload, Map<String, Object> changes, Map<String, Object> sourceMetadata) {
    normalizeReference(payload, sourceMetadata);
    var reference = new LinkedHashMap<>(SourceRegistryController.obj(payload.get("reference")));
    var station = new LinkedHashMap<>(SourceRegistryController.obj(reference.get("wellhead_station")));
    for (String field : FIELDS) if (changes.containsKey(field)) station.put(field, number(changes.get(field), 0d));
    reference.put("wellhead_station", station);
    payload.put("reference", reference);
  }

  static void syncFromRow(Map<String, Object> payload, Map<String, Object> row, Map<String, Object> sourceMetadata) {
    var changes = new LinkedHashMap<String, Object>();
    for (String field : FIELDS) if (row.get(field) != null) changes.put(field, row.get(field));
    applyChanges(payload, changes, sourceMetadata);
  }

  private static List<Map<String, Object>> mutableRows(Object value) {
    if (!(value instanceof List<?> list)) return new ArrayList<>();
    var rows = new ArrayList<Map<String, Object>>();
    for (Object item : list) rows.add(new LinkedHashMap<>(SourceRegistryController.obj(item)));
    return rows;
  }

  private static Map<String, Object> firstMdZero(Object value) {
    if (!(value instanceof List<?> list)) return null;
    for (Object item : list) {
      var row = SourceRegistryController.obj(item);
      if (isWellhead(row)) return row;
    }
    return null;
  }

  private static Object fallback(Map<String, Object> reference, String field) {
    return switch (field) {
      case "north" -> reference.getOrDefault("wellhead_north", 0d);
      case "east" -> reference.getOrDefault("wellhead_east", 0d);
      case "tvd" -> reference.getOrDefault("wellhead_tvd", 0d);
      default -> 0d;
    };
  }

  private static double number(Object value, double fallback) {
    if (value instanceof Number n && Double.isFinite(n.doubleValue())) return n.doubleValue();
    try {
      double parsed = Double.parseDouble(Objects.toString(value, ""));
      return Double.isFinite(parsed) ? parsed : fallback;
    } catch (Exception ignored) {
      return fallback;
    }
  }
}
