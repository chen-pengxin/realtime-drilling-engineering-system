package com.ruoyi.web.controller.drilling;

import java.util.*;

/** LRU constrained by both entry count and retained station count, never by versions alone. */
final class TrajectoryStationCache {
  private final int maxEntries, maxStations;
  private int stations;
  private final LinkedHashMap<String,List<Map<String,Object>>> entries=new LinkedHashMap<>(64,.75f,true);
  TrajectoryStationCache(int maxEntries,int maxStations) { this.maxEntries=maxEntries;this.maxStations=maxStations; }
  synchronized List<Map<String,Object>> get(String key) {
    var value=entries.get(key);return value==null?null:copy(value);
  }
  synchronized List<Map<String,Object>> readOnly(String key) { return entries.get(key); }
  synchronized void put(String key,List<Map<String,Object>> rows) {
    if(rows.size()>maxStations)return;
    var old=entries.remove(key);if(old!=null)stations-=old.size();
    // Station caches retain only the six fixed-width numeric geometry fields.
    // Source document text, settings and mutable caller maps are never held.
    var retained=new ArrayList<Map<String,Object>>(rows.size());
    for(var row:rows) {
      var station=new LinkedHashMap<String,Object>();
      for(String column:List.of("md","inclination","azimuth","north","east","tvd"))station.put(column,row.get(column));
      retained.add(Collections.unmodifiableMap(station));
    }
    entries.put(key,Collections.unmodifiableList(retained));stations+=retained.size();
    while(entries.size()>maxEntries||stations>maxStations) {
      var iterator=entries.entrySet().iterator();var eldest=iterator.next();stations-=eldest.getValue().size();iterator.remove();
    }
  }
  synchronized int stationCount() {return stations;}
  synchronized int size() {return entries.size();}
  static List<Map<String,Object>> copy(List<Map<String,Object>> rows) {
    var result=new ArrayList<Map<String,Object>>(rows.size());for(var row:rows)result.add(new LinkedHashMap<>(row));return result;
  }
}
