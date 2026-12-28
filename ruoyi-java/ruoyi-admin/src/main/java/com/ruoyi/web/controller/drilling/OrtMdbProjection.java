package com.ruoyi.web.controller.drilling;

import java.util.*;

/** Business mappings deliberately use explicit source columns and dimensions. */
final class OrtMdbProjection {
  static final Set<String> RATE_TABLES=Set.of("rop","roplas","depth");
  static final Set<String> RATE_UNITS=Set.of("", "m/h", "ft/h", "m/min", "min/m", "s/m");
  private OrtMdbProjection() {}

  static Double number(Object value) {
    if(value==null)return null;
    try {double n=Double.parseDouble(value.toString());return Double.isFinite(n)?n:null;}
    catch(NumberFormatException e){return null;}
  }
  static Double length(Object value,String unit) {
    Double n=number(value);return n==null?null:n*("ft".equals(unit)?0.3048:1);
  }
  static boolean yes(Object value){return "true".equalsIgnoreCase(Objects.toString(value,""))||"1".equals(Objects.toString(value,""));}
  static boolean no(Object value){return "false".equalsIgnoreCase(Objects.toString(value,""))||"0".equals(Objects.toString(value,""));}
  static boolean bad(Map<String,Object> row){return yes(row.get("Bad"))||yes(row.get("BadEdit"));}

  static Map<String,Object> drillingTime(String table,Map<String,Object> row,Map<String,Object> config) {
    var result=new LinkedHashMap<String,Object>();
    if(!RATE_TABLES.contains(table)||bad(row)||no(row.get("OnBtm"))||no(row.get("OnBottom")))return result;
    String rateUnit=Objects.toString(config.get("mdbRateUnit"),"");
    String lengthUnit=Objects.toString(config.get("lengthUnit"),"m");
    Double md=length(row.get("Md"),lengthUnit),rate=number(row.get("Rop"));
    if(md==null||md<0||rate==null||rate<0||rateUnit.isBlank()||!RATE_UNITS.contains(rateUnit))return result;
    double rop=switch(rateUnit){
      case "m/h" -> rate;
      case "ft/h" -> rate*0.3048;
      case "m/min" -> rate*60;
      case "min/m" -> rate==0?Double.NaN:60/rate;
      case "s/m" -> rate==0?Double.NaN:3600/rate;
      default -> Double.NaN;
    };
    if(!Double.isFinite(rop)||rop>0&&!Double.isFinite(60/rop))return result;
    result.put("md",md);
    Double tvd=length(row.get("Tvd"),lengthUnit);
    if(tvd!=null)result.put("tvd",tvd);
    result.put("rop",rop);
    if(rop>0)result.put("drilling_time",60/rop);
    return result;
  }

  static Map<String,Object> measurements(String table,Map<String,Object> row,Map<String,Object> config) {
    var result=new LinkedHashMap<String,Object>();
    if(bad(row))return result;
    switch(table){
      case "gamma","gammalas","neargamma","neargammalas" -> put(result,"gamma",number(row.get("Api")));
      case "probe" -> put(result,"gamma",number(row.get("GApi")));
      case "dirgamma","dirgammalas","dirgammaprobe" -> {
        for(String side:List.of("Up","Down","Left","Right"))put(result,"gamma_"+side.toLowerCase(Locale.ROOT),number(row.get(side+"Api")));
      }
      case "toolface" -> {
        Double angle=number(row.get("Calc"));
        if(angle!=null){double degrees="rad".equals(config.get("angleUnit"))?Math.toDegrees(angle):angle;
          if(Double.isFinite(degrees))result.put("toolface",(degrees%360+360)%360);}
      }
      case "rop","roplas","depth" -> put(result,"rop",number(drillingTime(table,row,config).get("rop")));
      default -> { }
    }
    return result;
  }

  static void put(Map<String,Object> values,String key,Object value){if(value!=null)values.put(key,value);}
  static int ratePriority(String table){return switch(table){case "rop" -> 3;case "depth" -> 2;default -> 1;};}
}
