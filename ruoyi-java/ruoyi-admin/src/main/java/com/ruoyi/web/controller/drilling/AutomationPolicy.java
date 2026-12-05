package com.ruoyi.web.controller.drilling;

import java.util.*;

/** Automatic proposals never activate a design or issue a rig command. */
public final class AutomationPolicy {
  private AutomationPolicy(){}
  public static Map<String,Object> defaults(){
    var p=new LinkedHashMap<String,Object>();
    p.put("enabled",true);p.put("collisionEnabled",true);p.put("predictionEnabled",true);
    p.put("replanningDeviationEnabled",true);p.put("replanningEnabled",true);p.put("trainingEnabled",true);p.put("replanningMinimumLevel","ORANGE");
    p.put("maxRetries",8);p.put("replanningCooldownSeconds",30);
    p.put("triggerEvents",new ArrayList<>(List.of("VERSION_CHANGED","CONFIG_CHANGED","SCOPE_CHANGED","STARTUP")));
    p.put("eventBatchWindowMs",200);
    p.put("collisionMinimumNewSamples",1);p.put("collisionMinimumAdvanceM",0.);p.put("collisionMinimumIntervalSeconds",0.);
    p.put("predictionMinimumNewSamples",1);p.put("predictionMinimumAdvanceM",0.);p.put("predictionMinimumIntervalSeconds",0.);
    p.put("recalculateOnRevision",true);p.put("maximumResultAgeSeconds",5.);
    p.put("replanningSources",new ArrayList<>(List.of("ACTUAL","PREDICTED")));
    p.put("replanningTriggerMode","LEVEL");p.put("replanningConsecutiveResults",1);
    p.put("alarmSources",new ArrayList<>(List.of("ACTUAL","PREDICTED")));
    p.put("alarmPositions",new ArrayList<>(AlarmEvaluationRange.POSITIONS));
    p.put("alarmTransitions",new ArrayList<>(List.of("INITIAL","UPGRADE")));return p;
  }
  public static Map<String,Object> from(Map<String,Object> defaults){
    var p=defaults();var original=SourceRegistryController.obj(defaults.get("automation"));p.putAll(original);validate(p);AlarmEvaluationRange.normalize(p,original);return p;
  }
  public static void validate(Map<String,Object> p){
    for(var key:List.of("enabled","collisionEnabled","predictionEnabled","replanningEnabled","trainingEnabled","recalculateOnRevision","replanningDeviationEnabled"))
      if(p.containsKey(key)&&!(p.get(key) instanceof Boolean))throw new IllegalArgumentException("后台自动处理开关必须为布尔值："+key);
    if(p.containsKey("replanningMinimumLevel")&&!Set.of("YELLOW","ORANGE","RED").contains(String.valueOf(p.get("replanningMinimumLevel"))))
      throw new IllegalArgumentException("自动再规划触发等级无效");
    range(p,"maxRetries",0,20,true);range(p,"replanningCooldownSeconds",0,86400,true);
    choices(p,"triggerEvents",Set.of("VERSION_CHANGED","CONFIG_CHANGED","SCOPE_CHANGED","STARTUP"));
    choices(p,"replanningSources",Set.of("ACTUAL","PREDICTED"));choices(p,"alarmSources",Set.of("ACTUAL","PREDICTED"));
    choices(p,"alarmPositions",new HashSet<>(AlarmEvaluationRange.POSITIONS));
    choices(p,"alarmTransitions",Set.of("INITIAL","UPGRADE","DOWNGRADE","RESOLVED"));
    if(p.containsKey("replanningTriggerMode")&&!Set.of("LEVEL","UPGRADE").contains(String.valueOf(p.get("replanningTriggerMode"))))throw new IllegalArgumentException("自动再规划触发方式无效");
    range(p,"eventBatchWindowMs",0,5000,true);range(p,"maximumResultAgeSeconds",0,60,false);
    range(p,"replanningConsecutiveResults",1,100,true);
    for(var prefix:List.of("collision","prediction")){
      range(p,prefix+"MinimumNewSamples",1,10000,true);range(p,prefix+"MinimumAdvanceM",0,10000,false);
      range(p,prefix+"MinimumIntervalSeconds",0,3600,false);
    }
  }
  private static void choices(Map<String,Object> p,String key,Set<String> allowed){
    if(!p.containsKey(key))return;
    if(!(p.get(key) instanceof List<?> values)||values.size()>allowed.size()||new HashSet<>((List<?>)p.get(key)).size()!=values.size()||values.stream().anyMatch(v->!allowed.contains(v)))throw new IllegalArgumentException("自动触发选项无效："+key);
  }
  private static void range(Map<String,Object> p,String key,double min,double max,boolean integer){
    if(!p.containsKey(key))return;
    try{if(!(p.get(key) instanceof Number))throw new NumberFormatException();double n=Double.parseDouble(String.valueOf(p.get(key)));if(!Double.isFinite(n)||n<min||n>max||(integer&&n!=Math.rint(n)))throw new NumberFormatException();}
    catch(NumberFormatException e){throw new IllegalArgumentException("自动触发参数超出范围："+key);}
  }
  public static boolean contains(Map<String,Object> p,String key,Object value){return p.get(key) instanceof List<?> values&&values.contains(value);}
  public static String transition(Object previous,Object next){
    if(previous==null||rank(previous)<0)return "INITIAL";
    if(rank(next)==0&&rank(previous)>0)return "RESOLVED";
    return rank(next)>rank(previous)?"UPGRADE":rank(next)<rank(previous)?"DOWNGRADE":"UNCHANGED";
  }
  public static boolean notify(Map<String,Object> policy,Map<String,Object> prediction,String source,Object previous,Object next){
    String change=transition(previous,next);
    if((!"DESIGN".equals(source)&&!contains(policy,"alarmSources",source))||!contains(policy,"alarmTransitions",change))return false;
    int level=Set.of("DOWNGRADE","RESOLVED").contains(change)?rank(previous):rank(next);
    return level>=rank(prediction.getOrDefault("alertMinimumLevel","YELLOW"));
  }
  public static boolean stageEnabled(Map<String,Object> p,String stage){
    if(!enabled(p,"enabled"))return false;
    return switch(stage){case "COLLISION"->enabled(p,"collisionEnabled");case "PREDICTED_COLLISION","REPLANNING_ASSESSMENT"->enabled(p,"predictionEnabled")&&(enabled(p,"collisionEnabled")||enabled(p,"replanningEnabled")||AlarmEvaluationRange.future(p));case "PREDICTION"->enabled(p,"predictionEnabled");case "REPLANNING"->enabled(p,"replanningEnabled");case "LEARNING"->enabled(p,"trainingEnabled");default->true;};
  }
  public static boolean enabled(Map<String,Object> p,String key){return Boolean.TRUE.equals(p.get(key));}
  static boolean eventEnabled(Map<String,Object> policy,Object type){
    return contains(policy,"triggerEvents","COLLISION_REPAIR".equals(type)?"STARTUP":"MODEL_CHANGED".equals(type)?"CONFIG_CHANGED":"NEIGHBORS_CHANGED".equals(type)?"SCOPE_CHANGED":type);
  }
  static boolean collisionConfigurationMatches(Map<String,Object> previous,Map<String,Object> current){
    var a=new TreeMap<String,Object>(previous);var b=new TreeMap<String,Object>(current);
    a.remove("prediction");b.remove("prediction");
    return SurveyVersionMetadata.canonical(a).equals(SurveyVersionMetadata.canonical(b));
  }
  public static int rank(Object level){return switch(String.valueOf(level)){case "RED"->3;case "ORANGE"->2;case "YELLOW"->1;case "BLUE"->0;default->-1;};}
}
