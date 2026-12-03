package com.ruoyi.web.controller.drilling;

import java.util.*;

/** One system-wide contract for prediction windows and selected plane limits. */
final class PredictionAssessmentPolicy {
  static Map<String,Object> defaults(){
    var planes=new LinkedHashMap<String,Object>();
    for(String name:List.of("horizontal","vertical","normal"))planes.put(name,new LinkedHashMap<>(Map.of("enabled",name.equals("normal"),"thresholdM",5.)));
    return new LinkedHashMap<>(Map.of("rodLengthM",9.,"controlRods",1,"trendRods",3,"planes",planes));
  }
  static Map<String,Object> settings(Map<String,Object> prediction){
    var result=defaults();ReplanningScenarios.merge(result,SourceRegistryController.obj(prediction.get("trajectoryAssessment")));return result;
  }
  static Map<String,Object> windows(Map<String,Object> prediction){
    var s=settings(prediction);double rod=number(s,"rodLengthM",0,30,false),nc=number(s,"controlRods",0,100,true),np=number(s,"trendRods",0,100,true);
    double zero=number(prediction,"sensorOffsetM",0,30,false,10.);
    if(nc>np||rod*np>1000)throw new IllegalArgumentException("Nc不能大于Np，Np预测长度不能超过1000m");
    return new LinkedHashMap<>(Map.of("zero_length_m",zero,"rod_length_m",rod,"control_rods",(int)nc,"trend_rods",(int)np));
  }
  static Map<String,Object> planes(Map<String,Object> prediction){
    var configured=SourceRegistryController.obj(settings(prediction).get("planes"));var result=new LinkedHashMap<String,Object>();
    if(!Set.of("horizontal","vertical","normal").containsAll(configured.keySet()))throw new IllegalArgumentException("未知偏离判断平面");
    for(String name:List.of("horizontal","vertical","normal")){
      var row=SourceRegistryController.obj(configured.get(name));if(!(row.get("enabled") instanceof Boolean))throw new IllegalArgumentException("判断平面启用值必须为布尔值");
      result.put(name,Map.of("enabled",row.get("enabled"),"threshold_m",number(row,"thresholdM",0,10000,false)));
    }return result;
  }
  static double trendLength(Map<String,Object> prediction){var w=windows(prediction);return ((Number)w.get("rod_length_m")).doubleValue()*((Number)w.get("trend_rods")).intValue();}
  static void validate(Map<String,Object> prediction){windows(prediction);planes(prediction);}
  static List<Double> horizons(Map<String,Object> prediction){
    var w=windows(prediction);double length=((Number)w.get("rod_length_m")).doubleValue();int count=((Number)w.get("trend_rods")).intValue();
    var result=new ArrayList<Double>();for(int j=0;j<=count;j++)result.add(j*length);return result;
  }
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
    reference.put("stations",combined);request.put("reference",reference);request.put("incremental_from_md",measuredMd);request.put("evaluation_from_md",measuredMd);request.remove("incremental_to_md");
  }
  private static double number(Map<String,Object> values,String key,double min,double max,boolean integer){return number(values,key,min,max,integer,Double.NaN);}
  private static double number(Map<String,Object> values,String key,double min,double max,boolean integer,double fallback){
    Object raw=values.getOrDefault(key,fallback);if(!(raw instanceof Number))throw new IllegalArgumentException("预测参数必须为数值："+key);
    double v=((Number)raw).doubleValue();if(!Double.isFinite(v)||v<=min||v>max||integer&&v!=Math.rint(v))throw new IllegalArgumentException("预测参数超出范围："+key);return v;
  }
  private PredictionAssessmentPolicy(){}
}
