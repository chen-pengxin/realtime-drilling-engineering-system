package com.ruoyi.web.controller.drilling;

import java.util.*;

/** Alarm selection changes only the notification interval, never the replanning scan. */
final class AlarmEvaluationRange {
  static final List<String> POSITIONS=List.of("MEASURED","BIT","NC","NP");
  private AlarmEvaluationRange(){}
  static void normalize(Map<String,Object> policy,Map<String,Object> original){
    Object raw=original.get("alarmPositions");
    if(original.containsKey("alarmPositions")){
      if(!(raw instanceof List<?> values)||values.size()>4||new HashSet<>(values).size()!=values.size()||!POSITIONS.containsAll(values))throw new IllegalArgumentException("报警位置选项无效");
    }else{
      Object sources=original.get("alarmSources");
      raw=sources instanceof List<?> values?(values.contains("PREDICTED")?List.of("NP"):values.contains("ACTUAL")?List.of("MEASURED"):List.of()):List.of("NP");
    }
    int end=-1;for(Object value:(List<?>)raw)end=Math.max(end,POSITIONS.indexOf(value));
    policy.put("alarmPositions",new ArrayList<>(POSITIONS.subList(0,end+1)));
    policy.put("alarmSources",end>0?List.of("ACTUAL","PREDICTED"):end==0?List.of("ACTUAL"):List.of());
  }
  static String selected(Map<String,Object> policy){var values=policy.get("alarmPositions");return values instanceof List<?> rows&&!rows.isEmpty()?rows.get(rows.size()-1).toString():"NONE";}
  static void validatePredictionScope(Map<String,Object> policy,Map<String,Object> prediction){
    var selected=selected(policy);
    var enabledReplan=(List<?>)PredictionAssessmentPolicy.windows(prediction).get("enabled_windows");
    if(AutomationPolicy.enabled(policy,"replanningEnabled")&&AutomationPolicy.contains(policy,"replanningSources","PREDICTED")&&!enabledReplan.contains("NP"))throw new IllegalArgumentException("预测轨迹再规划评价必须启用 Nₚ 范围");
    if("NONE".equals(selected))return;
    var windows=PredictionAssessmentPolicy.windows(prediction);var enabled=(List<?>)windows.get("enabled_windows");
    if(selected.equals("BIT")&&!enabled.contains("ZERO")||selected.equals("NC")&&!enabled.contains("NC")||selected.equals("NP")&&!enabled.contains("NP"))
      throw new IllegalArgumentException("报警评价范围必须包含在当前启用的预测范围内");
  }
  static boolean future(Map<String,Object> policy){return POSITIONS.indexOf(selected(policy))>0;}
  static double end(Map<String,Object> policy,Map<String,Object> prediction,double measuredMd,double bitMd){
    return end(selected(policy),prediction,measuredMd,bitMd);
  }
  private static double end(String position,Map<String,Object> prediction,double measuredMd,double bitMd){
    var window=PredictionAssessmentPolicy.windows(prediction);
    return switch(position){case "BIT"->bitMd;case "NC"->bitMd+((Number)window.get("control_length_m")).doubleValue();case "NP"->bitMd+((Number)window.get("trend_length_m")).doubleValue();default->measuredMd;};
  }
  static Map<String,Object> measuredRisk(Map<String,Object> payload,Map<?,?> scan,Map<String,Object> defaults){
    var policy=AutomationPolicy.from(defaults);if(!AutomationPolicy.contains(policy,"alarmPositions","MEASURED"))return Map.of();
    var reference=payload.get("reference") instanceof Map<?,?> value?value:Map.of();
    double measured=AutomationInputs.rows(reference.get("stations")).stream().filter(row->!predicted(row)).mapToDouble(row->number(row.get("md"),-1)).max().orElse(-1);
    if(measured<0)return Map.of();
    for(var row:AutomationInputs.rows(scan.get("profile")))if(Math.abs(number(row.get("md"),-1)-measured)<1e-6){
      String level=Objects.toString(row.getOrDefault("operating_risk_level",row.getOrDefault("risk_level","UNKNOWN")));
      double distance=number(row.get("center_distance"),Double.NaN);if(AutomationPolicy.rank(level)<0||!Double.isFinite(distance))return Map.of();
      return Map.of("risk_level",level,"min_distance",distance,"measured_md",measured,"alarm_end_md",measured,"alarm_position","MEASURED","alarm_positions",policy.get("alarmPositions"));
    }return Map.of();
  }
  static Map<String,Object> futureRisk(Map<String,Object> payload,Map<?,?> scan,Map<String,Object> defaults){
    var policy=AutomationPolicy.from(defaults);if(!future(policy))return Map.of();
    var reference=payload.get("reference") instanceof Map<?,?> value?value:Map.of();var stations=AutomationInputs.rows(reference.get("stations"));
    double measured=-1,predicted=-1;for(var row:stations){double md=number(row.get("md"),-1);if(predicted(row))predicted=Math.max(predicted,md);else measured=Math.max(measured,md);}
    if(measured<0||predicted<=measured)return Map.of();
    var prediction=SourceRegistryController.obj(defaults.get("prediction"));double bit=number(payload.get("_prediction_bit_md"),measured+((Number)PredictionAssessmentPolicy.windows(prediction).get("zero_length_m")).doubleValue());
    double end=end(policy,prediction,measured,bit);
    if(end>predicted+1e-6)return Map.of(); // Missing forecast is never a safe result.
    var profile=AutomationInputs.rows(scan.get("profile"));
    if(profile.stream().noneMatch(row->Math.abs(number(row.get("md"),-1)-end)<1e-6))return Map.of(); // Require an evaluated exact endpoint.
    String risk="BLUE";double distance=Double.POSITIVE_INFINITY,worstMd=end;
    double minimumSf=Double.POSITIVE_INFINITY;
    double alarmSfLimit=number(policy.get("alarmNpSfThreshold"),1.5);
    double avoidanceMd=Double.POSITIVE_INFINITY,avoidanceSf=Double.NaN;
    String position=selected(policy);
    // Popup/sound severity follows the collision scan and its engineering
    // alarm thresholds. Replanning has a separate numeric gate and settings.
    for(var row:profile){double md=number(row.get("md"),-1);if(md<=measured+1e-7||md>end+1e-7)continue;
      String level=Objects.toString(row.getOrDefault("operating_risk_level",row.getOrDefault("risk_level","UNKNOWN")));
      if(AutomationPolicy.rank(level)<0)return Map.of();
      if(AutomationPolicy.rank(level)>AutomationPolicy.rank(risk)){risk=level;worstMd=md;}
      double spacing=number(row.get("center_distance"),Double.POSITIVE_INFINITY);
      double sf=number(row.get("sf"),Double.POSITIVE_INFINITY);
      if(!Double.isFinite(spacing)||!Double.isFinite(sf))return Map.of();
      distance=Math.min(distance,spacing);
      minimumSf=Math.min(minimumSf,sf);
      if(position.equals("NP")&&sf<alarmSfLimit&&md<avoidanceMd){avoidanceMd=md;avoidanceSf=sf;}
    }
    if(!Double.isFinite(distance))return Map.of();
    if(Double.isFinite(avoidanceMd)&&AutomationPolicy.rank(risk)<AutomationPolicy.rank("ORANGE")){risk="ORANGE";worstMd=avoidanceMd;}
    var audit=new LinkedHashMap<String,Object>();audit.put("risk_level",risk);audit.put("min_distance",distance);audit.put("risk_md",worstMd);
    if(Double.isFinite(minimumSf))audit.put("min_sf",minimumSf);
    if(position.equals("NP")){audit.put("sf_threshold",alarmSfLimit);audit.put("sf_comparison","<");}
    if(Double.isFinite(avoidanceMd)){
      audit.put("avoidance_md",avoidanceMd);audit.put("first_alarm_sf_hit_md",avoidanceMd);
      if(Double.isFinite(avoidanceSf))audit.put("avoidance_sf",avoidanceSf);
    }
    var alarmThresholds=SourceRegistryController.obj(defaults.get("thresholds"));
    if(!alarmThresholds.isEmpty())audit.put("notification_thresholds",alarmThresholds);
    audit.put("measured_md",measured);audit.put("bit_md",bit);audit.put("predicted_md",predicted);audit.put("alarm_end_md",end);audit.put("alarm_position",selected(policy));audit.put("alarm_positions",policy.get("alarmPositions"));return audit;
  }
  static boolean predicted(Map<String,Object> row){return Set.of("TRAINED_MODEL","PREDICTED_TRAINED_MODEL").contains(Objects.toString(row.get("source"),""));}
  static double number(Object value,double fallback){return value instanceof Number n&&Double.isFinite(n.doubleValue())?n.doubleValue():fallback;}
}
