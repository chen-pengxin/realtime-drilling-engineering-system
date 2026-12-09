package com.ruoyi.web.controller.drilling;

import java.util.*;

/** Automatic proposals never activate a design or issue a rig command. */
public final class AutomationPolicy {
  private AutomationPolicy(){}
  public static Map<String,Object> defaults(){
    var p=new LinkedHashMap<String,Object>();
    p.put("enabled",true);p.put("collisionEnabled",true);p.put("predictionEnabled",true);
    p.put("replanningEnabled",true);p.put("trainingEnabled",true);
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
    p.put("alarmMinimumLevel","YELLOW");
    p.put("alarmTransitions",new ArrayList<>(List.of("INITIAL","UPGRADE")));
    var alarmRules=new ArrayList<Map<String,Object>>();
    for(String position:AlarmEvaluationRange.POSITIONS)for(String level:List.of("YELLOW","ORANGE","RED"))
      alarmRules.add(new LinkedHashMap<>(Map.of("position",position,"level",level,"popup",true,"sound",true,"autoReplan",!"YELLOW".equals(level),"message","")));
    p.put("alarmRules",alarmRules);return p;
  }
  public static Map<String,Object> from(Map<String,Object> defaults){
    var p=defaults();var original=SourceRegistryController.obj(defaults.get("automation"));p.putAll(original);
    if(!original.containsKey("alarmMinimumLevel")&&Set.of("YELLOW","ORANGE","RED").contains(String.valueOf(original.get("replanningMinimumLevel"))))p.put("alarmMinimumLevel",original.get("replanningMinimumLevel"));
    if(!Set.of("YELLOW","ORANGE","RED").contains(String.valueOf(p.get("alarmMinimumLevel"))))p.put("alarmMinimumLevel","YELLOW");
    Object rawRules=p.get("alarmRules");
    if(!(rawRules instanceof List<?> rows)||rows.isEmpty())p.put("alarmRules",defaults().get("alarmRules"));
    else p.put("alarmRules",completeAlarmRules(rows));
    // The alarm rules and their minimum level now define replanning gates too.
    p.remove("replanningMinimumLevel");
    // Older snapshots stored an independent deviation trigger switch. The
    // alarm-position actions now own that decision, so discard the obsolete
    // value when reading them.
    p.remove("replanningDeviationEnabled");
    validate(p);AlarmEvaluationRange.normalize(p,original);return p;
  }
  private static List<Map<String,Object>> completeAlarmRules(List<?> supplied){
    var merged=new LinkedHashMap<String,Map<String,Object>>();
    for(Object value:(List<?>)defaults().get("alarmRules")){var row=SourceRegistryController.obj(value);merged.put(row.get("position")+"/"+row.get("level"),row);}
    for(Object value:supplied){var row=SourceRegistryController.obj(value);String key=String.valueOf(row.get("position"))+"/"+String.valueOf(row.get("level"));var base=merged.get(key);if(base==null){merged.put(key,row);continue;}base.putAll(row);merged.put(key,base);}
    return new ArrayList<>(merged.values());
  }
  public static void validate(Map<String,Object> p){
    for(var key:List.of("enabled","collisionEnabled","predictionEnabled","replanningEnabled","trainingEnabled","recalculateOnRevision"))
      if(p.containsKey(key)&&!(p.get(key) instanceof Boolean))throw new IllegalArgumentException("后台自动处理开关必须为布尔值："+key);
    if(p.containsKey("alarmMinimumLevel")&&!Set.of("YELLOW","ORANGE","RED").contains(String.valueOf(p.get("alarmMinimumLevel"))))
      throw new IllegalArgumentException("最低报警等级无效");
    range(p,"maxRetries",0,20,true);range(p,"replanningCooldownSeconds",0,86400,true);
    choices(p,"triggerEvents",Set.of("VERSION_CHANGED","CONFIG_CHANGED","SCOPE_CHANGED","STARTUP"));
    choices(p,"replanningSources",Set.of("ACTUAL","PREDICTED"));choices(p,"alarmSources",Set.of("ACTUAL","PREDICTED"));
    choices(p,"alarmPositions",new HashSet<>(AlarmEvaluationRange.POSITIONS));
    choices(p,"alarmTransitions",Set.of("INITIAL","UPGRADE","DOWNGRADE","RESOLVED"));
    if(p.get("alarmRules") instanceof List<?> rules){
      if(rules.size()>12)throw new IllegalArgumentException("报警规则最多12条");var seen=new HashSet<String>();
      for(Object value:rules){var row=SourceRegistryController.obj(value);String position=String.valueOf(row.get("position")),level=String.valueOf(row.get("level"));
        if(!AlarmEvaluationRange.POSITIONS.contains(position)||!Set.of("YELLOW","ORANGE","RED").contains(level)||!seen.add(position+"/"+level))throw new IllegalArgumentException("报警规则位置或等级无效");
        for(String key:List.of("popup","sound","autoReplan"))if(row.containsKey(key)&&!(row.get(key) instanceof Boolean))throw new IllegalArgumentException("报警动作配置必须为布尔值："+key);
        if(row.get("message")!=null&&String.valueOf(row.get("message")).length()>500)throw new IllegalArgumentException("报警提示内容最多500字");
      }
    }else throw new IllegalArgumentException("报警规则配置必须是列表");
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
    return notify(policy,prediction,source,previous,next,AlarmEvaluationRange.selected(policy));
  }
  public static boolean notify(Map<String,Object> policy,Map<String,Object> prediction,String source,Object previous,Object next,String position){
    String change=transition(previous,next);
    if((!"DESIGN".equals(source)&&!contains(policy,"alarmSources",source))||!contains(policy,"alarmTransitions",change))return false;
    int level=Set.of("DOWNGRADE","RESOLVED").contains(change)?rank(previous):rank(next);
    if(level<rank(policy.getOrDefault("alarmMinimumLevel","YELLOW")))return false;
    var rule=alarmRule(policy,position,levelName(level));
    return level>0&&Boolean.TRUE.equals(rule.get("popup"))||level>0&&Boolean.TRUE.equals(rule.get("sound"))||level>0&&Boolean.TRUE.equals(rule.get("autoReplan"));
  }
  static Map<String,Object> alarmRule(Map<String,Object> policy,String position,String level){
    Object raw=policy.get("alarmRules");if(raw instanceof List<?> rows)for(Object item:rows){var row=SourceRegistryController.obj(item);if(Objects.equals(position,row.get("position"))&&Objects.equals(level,row.get("level")))return row;}
    return Map.of("position",position,"level",level,"popup",false,"sound",false,"autoReplan",false,"message","");
  }
  static boolean autoReplan(Map<String,Object> policy,String position,String level){return Boolean.TRUE.equals(alarmRule(policy,position,level).get("autoReplan"));}
  static boolean autoReplanEligible(Map<String,Object> policy,String position,String level){
    return rank(level)>=rank(policy.getOrDefault("alarmMinimumLevel","YELLOW"))&&autoReplan(policy,position,level);
  }
  static boolean autoReplanningConfigured(Map<String,Object> policy,String position){
    return List.of("YELLOW","ORANGE","RED").stream().anyMatch(level->autoReplanEligible(policy,position,level));
  }
  private static String levelName(int rank){return switch(rank){case 3->"RED";case 2->"ORANGE";case 1->"YELLOW";default->"BLUE";};}
  public static boolean stageEnabled(Map<String,Object> p,String stage){
    if(!enabled(p,"enabled"))return false;
    return switch(stage){case "COLLISION"->enabled(p,"collisionEnabled");case "PREDICTED_COLLISION","REPLANNING_ASSESSMENT"->enabled(p,"predictionEnabled")&&(enabled(p,"collisionEnabled")||enabled(p,"replanningEnabled")||AlarmEvaluationRange.future(p));case "PREDICTION"->enabled(p,"predictionEnabled");case "REPLANNING"->enabled(p,"replanningEnabled");case "LEARNING"->enabled(p,"trainingEnabled");default->true;};
  }
  public static boolean enabled(Map<String,Object> p,String key){return Boolean.TRUE.equals(p.get(key));}
  static boolean eventEnabled(Map<String,Object> policy,Object type){
    return contains(policy,"triggerEvents","COLLISION_REPAIR".equals(type)?"STARTUP":"MODEL_CHANGED".equals(type)?"CONFIG_CHANGED":"NEIGHBORS_CHANGED".equals(type)?"SCOPE_CHANGED":type);
  }
  static boolean collisionConfigurationMatches(Map<String,Object> previous,Map<String,Object> current){
    return EngineeringComputationConfig.matches(previous,current,"COLLISION");
  }
  public static int rank(Object level){return switch(String.valueOf(level)){case "RED"->3;case "ORANGE"->2;case "YELLOW"->1;case "BLUE"->0;default->-1;};}
}
