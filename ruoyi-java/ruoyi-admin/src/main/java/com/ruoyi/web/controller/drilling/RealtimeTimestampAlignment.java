package com.ruoyi.web.controller.drilling;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.*;
import java.time.format.DateTimeParseException;
import java.util.*;

/** Compare source instants for the same station without rewriting device clocks. */
final class RealtimeTimestampAlignment {
  private final Map<BigDecimal,Map<String,Instant>> stations=new HashMap<>();
  private int samples;
  private double maxSkewMs;

  static Instant instant(Object raw){
    if(raw==null||raw.toString().isBlank())return null;
    if(raw instanceof java.util.Date date)return date.toInstant();
    String text=raw.toString().trim();
    try{return Instant.parse(text);}catch(DateTimeParseException ignored){}
    try{return OffsetDateTime.parse(text).toInstant();}catch(DateTimeParseException ignored){}
    try{return LocalDateTime.parse(text.replace(' ','T')).toInstant(ZoneOffset.UTC);}
    catch(DateTimeParseException invalid){throw new IllegalArgumentException("源时间戳无效");}
  }
  private static BigDecimal key(double md){return BigDecimal.valueOf(md).setScale(6,RoundingMode.HALF_EVEN);}
  void seed(String source,double md,Object raw){
    try{Instant stamp=instant(raw);if(stamp!=null)stations.computeIfAbsent(key(md),ignored->new HashMap<>()).put(source,stamp);}
    catch(IllegalArgumentException ignored){/* Legacy invalid timestamps cannot establish a baseline. */}
  }
  void check(String source,double md,Object raw){
    Instant stamp=instant(raw);if(stamp==null)return;
    var known=stations.getOrDefault(key(md),Map.of());
    double skew=0;
    for(var entry:known.entrySet())if(!source.equals(entry.getKey())){
      samples++;skew=Math.max(skew,Math.abs((stamp.getEpochSecond()-entry.getValue().getEpochSecond())*1000.0+(stamp.getNano()-entry.getValue().getNano())/1_000_000.0));
    }
    maxSkewMs=Math.max(maxSkewMs,skew);
    if(skew>1000)throw new IllegalArgumentException("同一井眼测点多源时间戳偏差超过1 s："+skew+" ms");
    seed(source,md,raw);
  }
  int samples(){return samples;}
  double maxSkewMs(){return maxSkewMs;}
}
