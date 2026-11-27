package com.ruoyi.web.controller.drilling;

import java.util.*;

/** Automatic proposals never activate a design or issue a rig command. */
public final class AutomationPolicy {
  private AutomationPolicy(){}
  public static Map<String,Object> defaults(){
    var p=new LinkedHashMap<String,Object>();
    p.put("enabled",true);p.put("collisionEnabled",true);p.put("predictionEnabled",true);
    p.put("replanningEnabled",true);p.put("replanningMinimumLevel","ORANGE");
    p.put("maxRetries",8);p.put("replanningCooldownSeconds",30);return p;
  }
  public static Map<String,Object> from(Map<String,Object> defaults){
    var p=defaults();p.putAll(SourceRegistryController.obj(defaults.get("automation")));validate(p);return p;
  }
  public static void validate(Map<String,Object> p){
    for(var key:List.of("enabled","collisionEnabled","predictionEnabled","replanningEnabled"))
      if(p.containsKey(key)&&!(p.get(key) instanceof Boolean))throw new IllegalArgumentException("后台自动处理开关必须为布尔值："+key);
    if(p.containsKey("replanningMinimumLevel")&&!Set.of("YELLOW","ORANGE","RED").contains(String.valueOf(p.get("replanningMinimumLevel"))))
      throw new IllegalArgumentException("自动再规划触发等级无效");
    for(var key:List.of("maxRetries","replanningCooldownSeconds"))if(p.containsKey(key)){
      double n=Double.parseDouble(p.get(key).toString());
      if(!Double.isFinite(n)||n!=Math.rint(n)||n<0||n>(key.equals("maxRetries")?20:86400))
        throw new IllegalArgumentException("后台自动处理参数超出范围："+key);
    }
  }
  public static boolean enabled(Map<String,Object> p,String key){return Boolean.TRUE.equals(p.get(key));}
  public static int rank(Object level){return switch(String.valueOf(level)){case "RED"->3;case "ORANGE"->2;case "YELLOW"->1;case "BLUE"->0;default->-1;};}
}
