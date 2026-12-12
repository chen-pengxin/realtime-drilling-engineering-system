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
  synchronized List<Map<String,Object>> put(String key,List<Map<String,Object>> rows) {
    var retained=Collections.unmodifiableList(rows instanceof CompactStations ? rows : new CompactStations(rows));
    // Oversized versions still use compact request-owned storage, without
    // evicting the bounded shared cache or retaining JDBC row maps.
    if(rows.size()>maxStations)return retained;
    var old=entries.remove(key);if(old!=null)stations-=old.size();
    // Station caches retain only the six fixed-width numeric geometry fields.
    // Source document text, settings and mutable caller maps are never held.
    entries.put(key,retained);stations+=retained.size();
    while(entries.size()>maxEntries||stations>maxStations) {
      var iterator=entries.entrySet().iterator();var eldest=iterator.next();stations-=eldest.getValue().size();iterator.remove();
    }
    return retained;
  }
  synchronized int stationCount() {return stations;}
  synchronized int size() {return entries.size();}
  private static final List<String> COLUMNS=List.of("md","inclination","azimuth","north","east","tvd");
  /** Builds full geometry directly from a forward-only JDBC result. */
  static final class Builder {
    private double[] values=new double[256*6];
    private final BitSet present=new BitSet();
    private int size;
    void addRow(){
      int required=(size+1)*6;
      if(required>values.length)values=Arrays.copyOf(values,Math.max(required,values.length+values.length/2));
      size++;
    }
    void value(int column,double value){
      Objects.checkIndex(column,6);
      if(size==0)throw new IllegalStateException("No current station");
      int index=(size-1)*6+column;values[index]=value;present.set(index);
    }
    List<Map<String,Object>> build(){return new CompactStations(Arrays.copyOf(values,size*6),(BitSet)present.clone());}
  }
  private static final class CompactStations extends AbstractList<Map<String,Object>> implements RandomAccess {
    private final double[] values;
    private final BitSet present;
    CompactStations(double[] values,BitSet present){this.values=values;this.present=present;}
    CompactStations(List<Map<String,Object>> rows){
      values=new double[rows.size()*6];present=new BitSet(values.length);
      for(int i=0;i<rows.size();i++)for(int j=0;j<6;j++){
        Object value=rows.get(i).get(COLUMNS.get(j));
        if(value!=null){values[i*6+j]=((Number)value).doubleValue();present.set(i*6+j);}
      }
    }
    @Override public int size(){return values.length/6;}
    @Override public Map<String,Object> get(int index){
      Objects.checkIndex(index,size());
      return Collections.unmodifiableMap(new AbstractMap<>(){
        @Override public Object get(Object key){int j=COLUMNS.indexOf(key);return j<0||!present.get(index*6+j)?null:values[index*6+j];}
        @Override public boolean containsKey(Object key){return COLUMNS.contains(key);}
        @Override public Set<Entry<String,Object>> entrySet(){
          var entries=new LinkedHashSet<Entry<String,Object>>();
          for(String key:COLUMNS)entries.add(new SimpleImmutableEntry<>(key,get(key)));
          return entries;
        }
      });
    }
  }
  static List<Map<String,Object>> copy(List<Map<String,Object>> rows) {
    var result=new ArrayList<Map<String,Object>>(rows.size());for(var row:rows)result.add(new LinkedHashMap<>(row));return result;
  }
}
