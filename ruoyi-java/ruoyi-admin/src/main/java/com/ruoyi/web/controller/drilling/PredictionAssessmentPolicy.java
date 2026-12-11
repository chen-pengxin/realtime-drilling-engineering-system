package com.ruoyi.web.controller.drilling;

import java.util.*;

/** One system-wide contract for prediction windows and selected plane limits. */
final class PredictionAssessmentPolicy {
  static Map<String,Object> defaults(){
    var value=new LinkedHashMap<String,Object>();value.put("rodLengthM",9.);value.put("controlRods",1);value.put("trendRods",3);
    value.put("controlMode","RODS");value.put("trendMode","METRES");value.put("trendLengthM",28.);
    value.put("enabledWindows",List.of("ZERO","NC","NP"));value.put("displayWindows",List.of("NP"));return value;
  }
  static Map<String,Object> settings(Map<String,Object> prediction){
    var result=defaults();ReplanningScenarios.merge(result,overrides(SourceRegistryController.obj(prediction.get("trajectoryAssessment"))));return result;
  }
  /** Stored settings that give rods without a unit were written when rods were the default. */
  static Map<String,Object> overrides(Map<String,Object> stored){
    var result=new LinkedHashMap<String,Object>(stored);
    if(result.get("trendMode")==null&&(result.get("trendRods")!=null||result.get("rodLengthM")!=null))result.put("trendMode","RODS");
    return result;
  }
  static Map<String,Object> windows(Map<String,Object> prediction){
    var s=settings(prediction);double rod=number(s,"rodLengthM",0,30,false),nc=number(s,"controlRods",0,100,true),np=number(s,"trendRods",0,100,true);
    String controlMode=mode(s,"controlMode"),trendMode=mode(s,"trendMode");
    double ncM=controlMode.equals("METRES")?number(s,"controlLengthM",0,1000,false):rod*nc;
    double npM=trendMode.equals("METRES")?number(s,"trendLengthM",0,1000,false):rod*np;
    double zero=number(prediction,"sensorOffsetM",0,30,false,10.);
    if(ncM>npM+1e-9||npM>1000)throw new IllegalArgumentException("Nc不能大于Np，Np预测长度不能超过1000m");
    choices(s,"enabledWindows");choices(s,"displayWindows");
    if(s.get("enabledWindows") instanceof List<?> enabled&&enabled.isEmpty())throw new IllegalArgumentException("至少选择一个预测范围");
    if(s.get("displayWindows") instanceof List<?> display&&display.isEmpty())throw new IllegalArgumentException("至少选择一个预测图展示范围");
    var enabled=stringChoices(s,"enabledWindows",List.of("ZERO","NC","NP"));
    var display=stringChoices(s,"displayWindows",List.of("NP"));
    if(!enabled.containsAll(display))throw new IllegalArgumentException("预测图展示范围必须包含在启用的预测范围内");
    var result=new LinkedHashMap<String,Object>();result.put("zero_length_m",zero);result.put("rod_length_m",rod);
    result.put("control_rods",(int)nc);result.put("trend_rods",(int)np);result.put("control_mode",controlMode);result.put("trend_mode",trendMode);
    result.put("control_length_m",ncM);result.put("trend_length_m",npM);result.put("enabled_windows",enabled);result.put("display_windows",display);
    return result;
  }
  private static List<String> stringChoices(Map<String,Object> values,String key,List<String> fallback){Object raw=values.get(key);if(raw==null)return fallback;if(!(raw instanceof List<?> rows)||rows.isEmpty()||rows.size()>3||new HashSet<>(rows).size()!=rows.size()||rows.stream().anyMatch(v->!Set.of("ZERO","NC","NP").contains(v)))throw new IllegalArgumentException("预测范围选项无效："+key);return rows.stream().map(String::valueOf).toList();}
  private static void choices(Map<String,Object> values,String key){Object raw=values.get(key);if(raw==null)return;if(!(raw instanceof List<?> rows)||rows.isEmpty()||rows.size()>3||new HashSet<>(rows).size()!=rows.size()||rows.stream().anyMatch(v->!Set.of("ZERO","NC","NP").contains(v)))throw new IllegalArgumentException("预测范围选项无效："+key);}
  static double trendLength(Map<String,Object> prediction){var w=windows(prediction);return horizon(w);}
  static void validate(Map<String,Object> prediction){windows(prediction);}
  static List<Double> horizons(Map<String,Object> prediction){
    var w=windows(prediction);double length=((Number)w.get("rod_length_m")).doubleValue(),end=horizon(w);
    var result=new TreeSet<Double>();for(int j=0;j*length<=end+1e-9;j++)result.add(j*length);
    for(String name:(List<String>)w.get("enabled_windows"))result.add(windowHorizon(w,name));return new ArrayList<>(result);
  }
  static double horizon(Map<String,Object> windows){return ((List<?>)windows.getOrDefault("enabled_windows",List.of("ZERO","NC","NP"))).stream().mapToDouble(v->windowHorizon(windows,String.valueOf(v))).max().orElse(0);}
  static double windowHorizon(Map<String,Object> windows,String name){return switch(name){case "ZERO"->0.;case "NC"->((Number)windows.get("control_length_m")).doubleValue();case "NP"->((Number)windows.get("trend_length_m")).doubleValue();default->throw new IllegalArgumentException("未知预测范围");};}
  private static String mode(Map<String,Object> settings,String key){String value=String.valueOf(settings.getOrDefault(key,"RODS"));if(!Set.of("RODS","METRES").contains(value))throw new IllegalArgumentException("预测范围单位无效："+key);return value;}
  static void bindForecast(Map<String,Object> request,Map<String,Object> context,Map<String,Object> audit,double measuredMd){
    var endpoint=SourceRegistryController.obj(audit.get("predicted_endpoint"));
    if(!"COMPLETED".equals(audit.get("status"))||!(endpoint.get("md") instanceof Number last)||last.doubleValue()<=measuredMd)
      throw new IllegalArgumentException("预测终点评价未完成，不能绑定预测防碰井段");
    double end=((Number)endpoint.get("md")).doubleValue();var reference=new LinkedHashMap<>(SourceRegistryController.obj(request.get("reference")));
    var combined=new ArrayList<Map<String,Object>>();
    for(var row:AutomationInputs.rows(reference.get("stations")))if(((Number)row.get("md")).doubleValue()<=measuredMd)combined.add(row);
    for(var raw:AutomationInputs.rows(context.get("predicted_stations"))){
      double md=((Number)raw.get("md")).doubleValue();if(md<=measuredMd||md>=end-1e-6)continue;
      var row=new LinkedHashMap<>(raw);row.put("source","PREDICTED_TRAINED_MODEL");row.put("predicted",true);combined.add(row);
    }
    var finalPoint=new LinkedHashMap<>(endpoint);finalPoint.put("source","PREDICTED_TRAINED_MODEL");finalPoint.put("predicted",true);combined.add(finalPoint);
    var windows=SourceRegistryController.obj(context.get("windows"));if(!windows.isEmpty()&&context.get("bit_md") instanceof Number){double bit=((Number)context.get("bit_md")).doubleValue();
    var checkpoints=new TreeSet<Double>();checkpoints.add(measuredMd);checkpoints.add(end);if(bit<=end+1e-6)checkpoints.add(bit);double nc=bit+((Number)windows.get("control_length_m")).doubleValue();if(nc<=end+1e-6)checkpoints.add(nc);
    request.put("evaluation_checkpoints_md",checkpoints);}
    reference.put("stations",combined);request.put("reference",reference);request.put("incremental_from_md",measuredMd);request.put("evaluation_from_md",measuredMd);request.remove("incremental_to_md");
  }
  private static double number(Map<String,Object> values,String key,double min,double max,boolean integer){return number(values,key,min,max,integer,Double.NaN);}
  private static double number(Map<String,Object> values,String key,double min,double max,boolean integer,double fallback){
    Object raw=values.getOrDefault(key,fallback);if(!(raw instanceof Number))throw new IllegalArgumentException("预测参数必须为数值："+key);
    double v=((Number)raw).doubleValue();if(!Double.isFinite(v)||v<=min||v>max||integer&&v!=Math.rint(v))throw new IllegalArgumentException("预测参数超出范围："+key);return v;
  }
  private PredictionAssessmentPolicy(){}
}
