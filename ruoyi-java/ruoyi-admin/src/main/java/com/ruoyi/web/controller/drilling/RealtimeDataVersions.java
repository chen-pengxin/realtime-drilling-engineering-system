package com.ruoyi.web.controller.drilling;

import java.util.*;

/** A continuous acquisition has one business version and immutable calculation snapshots. */
final class RealtimeDataVersions {
  private RealtimeDataVersions() {}

  static Map<String,Object> summary(Object value) {
    Object parsed=value instanceof String text?com.alibaba.fastjson.JSON.parse(text):value;
    return parsed instanceof Map<?,?>?SourceRegistryController.obj(parsed):new LinkedHashMap<>();
  }

  static Map<String,Object> metadata(Map<String,Object> previous, String source, int count) {
    var prior=summary(previous.get("quality_summary_json"));
    var out=new LinkedHashMap<String,Object>();
    out.put("source",source);out.put("appended_stations",count);out.put("ingest_events",count);
    boolean continuing="REALTIME".equals(previous.get("source_format")) && "INCREMENTAL".equals(previous.get("import_mode")) && source.equals(prior.get("source"))
        && prior.get("realtime_series_key")!=null;
    out.put("realtime_series_key",continuing?prior.get("realtime_series_key"):UUID.randomUUID().toString());
    if(continuing && prior.get("data_version_no")!=null)out.put("data_version_no",prior.get("data_version_no"));
    return out;
  }

  static List<Map<String,Object>> businessVersions(List<Map<String,Object>> snapshots) {
    var versions=new LinkedHashMap<String,Map<String,Object>>();
    for(var original:snapshots) {
      var row=new LinkedHashMap<>(original);
      decorate(row);
      Object series=row.get("realtime_series_key");
      if(series==null) {
        versions.put("SNAPSHOT:"+row.get("survey_version_id"),row);continue;
      }
      String key=Objects.toString(row.get("wellbore_id"))+":"+series;
      var prior=versions.get(key);
      if(prior==null || current(row)>current(prior) || (current(row)==current(prior)
          && Long.parseLong(row.get("survey_version_id").toString())>Long.parseLong(prior.get("survey_version_id").toString())))versions.put(key,row);
    }
    return new ArrayList<>(versions.values());
  }

  static Map<String,Object> decorate(Map<String,Object> row) {
    var meta=summary(row.remove("realtime_quality_summary"));
    if(meta.isEmpty())meta=summary(row.get("quality_summary_json"));
    if(!"INCREMENTAL".equals(row.get("import_mode")) || !"REALTIME".equals(row.get("source_format"))
        || (row.get("trajectory_kind")!=null && !"ACTUAL".equals(row.get("trajectory_kind")))
        || meta.get("realtime_series_key")==null || meta.get("data_version_no")==null)return row;
    row.putIfAbsent("snapshot_no",row.get("version_no"));
    row.put("version_no",meta.get("data_version_no"));
    row.put("trajectory_version_no",meta.get("data_version_no"));
    row.put("label","实钻 v"+meta.get("data_version_no"));
    row.put("realtime_series_key",meta.get("realtime_series_key"));
    return row;
  }

  private static int current(Map<String,Object> row) {
    Object value=row.getOrDefault("is_current",row.get("is_active"));
    return Boolean.TRUE.equals(value)||"1".equals(Objects.toString(value))?1:0;
  }
}
