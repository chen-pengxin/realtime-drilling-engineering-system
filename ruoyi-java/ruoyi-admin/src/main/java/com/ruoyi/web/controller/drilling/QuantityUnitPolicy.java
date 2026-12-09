package com.ruoyi.web.controller.drilling;

import java.util.*;
import java.io.*;
import java.nio.charset.StandardCharsets;

/** Dimensional conversion: canonical = source * scale + offset. */
final class QuantityUnitPolicy {
  record Unit(String dimension,String canonical,String symbol,double scale,double offset,List<String> aliases){}
  static final List<Unit> UNITS=new ArrayList<>();
  static final Map<String,String> FIELDS=new LinkedHashMap<>(),CANONICAL=new LinkedHashMap<>();
  static {
    try{
      for(String[] r:read("engineering_units.tsv")){var unit=new Unit(r[0],r[1],r[2],Double.parseDouble(r[3]),Double.parseDouble(r[4]),List.of(r[5].split("\\|")));UNITS.add(unit);CANONICAL.put(r[0],r[1]);}
      for(String[] r:read("engineering_fields.tsv"))FIELDS.put(r[0],r[1]);
    }catch(IOException e){throw new ExceptionInInitializerError(e);}
  }
  static List<String[]> read(String name)throws IOException{
    try(var input=new org.springframework.core.io.ClassPathResource("drilling/"+name).getInputStream();var reader=new BufferedReader(new InputStreamReader(input,StandardCharsets.UTF_8))){return reader.lines().skip(1).filter(s->!s.isBlank()).map(s->s.split("\t",-1)).toList();}
  }
  static Map<String,Object> defaults(){return new LinkedHashMap<>(Map.of("doglegIntervalM",30.,"displayUnits",new LinkedHashMap<>(),"fieldUnits",new LinkedHashMap<>(),"customUnits",new ArrayList<>()));}
  static String dimension(String key){
    if(FIELDS.containsKey(key))return FIELDS.get(key);
    if(key.matches(".*(_m|_error|_bias)$"))return "length";
    if(key.matches(".*(_deg|_degrees)$"))return "angle";
    if(key.matches(".*(_seconds|_s)$"))return "time";return null;
  }
  static String normalized(Object value){return Objects.toString(value,"").replaceAll("\\s+","").toLowerCase(Locale.ROOT).replace("℃","degc").replace("℉","degf").replace("／","/").replace("°","deg").replace("度","deg").replace("英尺","ft").replace("米","m").replace("²","2").replace("³","3").replace("·",".").replace("μ","µ");}
  static List<Unit> units(Map<String,Object> policy){
    var out=new ArrayList<>(UNITS);
    for(var row:AutomationInputs.rows(policy.get("customUnits"))){String d=Objects.toString(row.get("dimension"),""),symbol=Objects.toString(row.get("symbol"),"");double scale=n(row.get("scale")),offset=n(row.getOrDefault("offset",0));
      if(!CANONICAL.containsKey(d)||symbol.isBlank()||symbol.length()>40||scale<=0)throw new IllegalArgumentException("自定义单位定义不正确");
      String key=normalized(symbol);if(out.stream().anyMatch(u->u.dimension().equals(d)&&(normalized(u.symbol()).equals(key)||u.aliases().stream().anyMatch(a->normalized(a).equals(key)))))throw new IllegalArgumentException("自定义单位不能重复或覆盖标准单位");
      out.add(new Unit(d,CANONICAL.get(d),symbol,scale,offset,List.of()));
    }return out;
  }
  static Unit definition(String dimension,String symbol,Map<String,Object> policy){
    String key=normalized(symbol);
    for(Unit u:units(policy))if(u.dimension().equals(dimension)&&(normalized(u.symbol()).equals(key)||u.aliases().stream().anyMatch(a->normalized(a).equals(key))))return u;
    if("angularRate".equals(dimension)){
      var m=java.util.regex.Pattern.compile("(deg|rad)/(\\d+(?:\\.\\d+)?)(m|ft)").matcher(key);
      if(m.matches()){double base=Double.parseDouble(m.group(2))*(m.group(3).equals("ft")?.3048:1);if(base>0)return new Unit(dimension,"deg/30m",symbol,(m.group(1).equals("rad")?180/Math.PI:1)*30/base,0,List.of());}
    }
    throw new IllegalArgumentException("单位与字段量纲不匹配或未登记："+symbol);
  }
  static double convert(double value,String dimension,String source,String target,Map<String,Object> policy){
    Unit a=definition(dimension,source,policy),b=definition(dimension,target,policy);return n((value*a.scale()+a.offset()-b.offset())/b.scale());
  }
  static String displayUnit(String key,Map<String,Object> policy){
    String d=dimension(key);if(d==null)return "—";
    var fields=SourceRegistryController.obj(policy.get("fieldUnits"));var displays=SourceRegistryController.obj(policy.get("displayUnits"));
    return Objects.toString(fields.getOrDefault(key,displays.getOrDefault(d,"angularRate".equals(d)?"deg/"+java.math.BigDecimal.valueOf(EngineeringUnits.interval(Map.of("quantityUnits",policy))).stripTrailingZeros().toPlainString()+"m":CANONICAL.get(d))));
  }
  static Object display(Object value,String key,Map<String,Object> policy){
    String d=dimension(key);if(!(value instanceof Number number)||d==null)return value;
    Unit target=definition(d,displayUnit(key,policy),policy);return target.scale()==1&&target.offset()==0?value:convert(number.doubleValue(),d,CANONICAL.get(d),target.symbol(),policy);
  }
  static String label(String unit){return unit.replace("deg","°").replace("ohm.m","Ω·m").replace("m3","m³").replace("m2","m²");}
  static void validate(Map<String,Object> policy){
    EngineeringUnits.interval(Map.of("quantityUnits",policy));units(policy);
    SourceRegistryController.obj(policy.get("displayUnits")).forEach((d,u)->definition(d,u.toString(),policy));
    SourceRegistryController.obj(policy.get("fieldUnits")).forEach((k,u)->{if(dimension(k)==null)throw new IllegalArgumentException("未知单位字段："+k);definition(dimension(k),u.toString(),policy);});
  }
  private static double n(Object raw){double v=Double.parseDouble(raw.toString());if(!Double.isFinite(v))throw new IllegalArgumentException("单位换算值必须有限");return v;}
  private QuantityUnitPolicy(){}
}
