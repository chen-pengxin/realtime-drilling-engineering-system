package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import java.util.*;

/** Version-level survey-program metadata, separate from the common SF policy. */
final class SurveyVersionMetadata {
  private SurveyVersionMetadata() {}

  static Map<String,Object> withGeomagneticReference(Map<String,Object> settings,Map<String,Object> reference) {
    Map<String,Object> copy=JSON.parseObject(JSON.toJSONString(settings),Map.class);
    Object field=reference.get("magnetic_field_strength"),dip=reference.get("magnetic_dip"),declination=reference.get("magnetic_declination");
    if(!(field instanceof Number b)||!(dip instanceof Number i)||!(declination instanceof Number d))return copy;
    if(!Double.isFinite(b.doubleValue())||b.doubleValue()<=0||!Double.isFinite(i.doubleValue())||Math.abs(i.doubleValue())>90||!Double.isFinite(d.doubleValue())||Math.abs(d.doubleValue())>180)
      throw new IllegalArgumentException("原件地磁参考值超出有效范围");
    var spec=SourceRegistryController.obj(copy.get("uncertainty_model"));
    if("iscwsa_rev0".equals(spec.get("type"))) {
      var parameters=SourceRegistryController.obj(spec.get("parameters"));
      parameters.put("b_total_nt",b);parameters.put("dip_deg",i);parameters.put("declination_deg",d);
      spec.put("parameters",parameters);copy.put("uncertainty_model",spec);
    } else if("iscwsa".equals(spec.get("type"))) {
      var header=SourceRegistryController.obj(copy.get("header"));
      header.put("b_total",b);header.put("dip",i);header.put("declination",d);
      copy.put("header",header);
    }
    return copy;
  }

  static Map<String,Object> uncertainty(Map<String,Object> reference, Map<String,Object> defaults) {
    var stored=SourceRegistryController.obj(reference.get("uncertainty"));
    var boreLevel=SourceRegistryController.obj(reference.get("wellbore_trajectory_uncertainty"));
    boolean shared=!boreLevel.isEmpty();
    if(shared)stored=boreLevel;
    var result=new LinkedHashMap<String,Object>();
    var common=NativeEngineSupport.modelPayload(defaults);
    String selected=Objects.toString(common.get("model_version"),"iscwsa_rev0");
    // A confirmed wellbore override is a live propagation choice. Imported
    // version profiles retain their historical model and are used only when
    // compatible with the engineering default.
    if(!stored.isEmpty() && (shared || selected.equals(Objects.toString(stored.get("model_version"),"")))) {
      if(!Boolean.TRUE.equals(stored.get("confirmed")) || !(stored.get("settings") instanceof Map<?,?>) || stored.get("model_version")==null)
        throw new IllegalArgumentException("测斜版本的仪器误差参数尚未确认，请在版本导入中核对参数后保存新版本");
      for(String key:List.of("model_version","settings","parameter_source"))if(stored.get(key)!=null)result.put(key,stored.get(key));
      result.putIfAbsent("parameter_source",shared?"WELLBORE_CONFIRMED":"VERSION_CONFIRMED");
    } else {
      // Historical imports predate instrument budgets. Do not claim that a
      // default profile was measured or extracted from their source document.
      result.put("model_version",common.get("model_version"));
      result.put("settings",common.get("settings"));
      result.put("parameter_source","ENGINEERING_DEFAULT");
    }
    result.put("tool",SourceRegistryController.obj(reference.get("survey_tool")));
    return result;
  }

  static Map<String,Object> effectiveReference(Map<String,Object> trajectoryReference,Map<String,Object> wellboreReference) {
    var result=new LinkedHashMap<String,Object>(trajectoryReference==null?Map.of():trajectoryReference);
    var shared=SourceRegistryController.obj(wellboreReference==null?null:wellboreReference.get("trajectory_uncertainty"));
    if(!shared.isEmpty())result.put("wellbore_trajectory_uncertainty",shared);
    return result;
  }

  static Map<String,Object> uncertainty(Map<String,Object> trajectoryReference,Map<String,Object> wellboreReference,Map<String,Object> defaults) {
    return uncertainty(effectiveReference(trajectoryReference,wellboreReference),defaults);
  }

  static void requireMatchingModel(Map<String,Object> profile) {
    var spec=SourceRegistryController.obj(SourceRegistryController.obj(profile.get("settings")).get("uncertainty_model"));
    if(profile.get("model_version")==null||!Objects.equals(profile.get("model_version"),spec.get("type")))
      throw new IllegalArgumentException("轨道不确定性模型须与误差参数类型一致");
  }

  static void requireCommonModel(Map<String,Object> profile,Map<String,Object> defaults) {
    var common=NativeEngineSupport.modelPayload(defaults);
    String selected=Objects.toString(common.get("model_version"),"");
    var spec=SourceRegistryController.obj(SourceRegistryController.obj(profile.get("settings")).get("uncertainty_model"));
    if (!selected.equals(profile.get("model_version"))||!selected.equals(spec.get("type")))
      throw new IllegalArgumentException("本版本参数必须使用当前统一的轨道不确定性模型，请刷新工程参数");
  }

  static Map<String,Object> identity(Map<String,Object> reference) {
    var result=new TreeMap<String,Object>();
    if(SourceImportPolicy.independentSurvey(reference)){
      result.put("survey_source",reference.get("survey_source"));
      result.put("survey_source_label",reference.get("survey_source_label"));
    }
    result.put("survey_tool",reference.get("survey_tool"));
    for(String key:List.of("crs","depth_datum","depth_datum_elevation_m","origin_md","origin_north","origin_east","origin_tvd","wellhead_north","wellhead_east","meridian_convergence","magnetic_declination","magnetic_dip","magnetic_field_strength","latitude","longitude"))
      result.put(key,reference.get(key));
    for(String key:List.of("survey_tool_program","source_tool_error_terms","source_geomagnetic_reference","source_depth_datums","source_position_uncertainty"))if(reference.get(key)!=null)result.put(key,reference.get(key));
    var profile=SourceRegistryController.obj(reference.get("uncertainty"));
    // Reviewer and timestamp do not change a numerical version's identity.
    var budget=new TreeMap<String,Object>();
    for(String key:List.of("model_version","settings"))budget.put(key,profile.get(key));
    result.put("uncertainty",budget);
    return result;
  }

  static String canonical(Object value) {
    return JSON.toJSONString(sorted(value));
  }
  private static Object sorted(Object value) {
    if(value instanceof Map<?,?> map) {var out=new TreeMap<String,Object>();map.forEach((k,v)->out.put(String.valueOf(k),sorted(v)));return out;}
    if(value instanceof List<?> list)return list.stream().map(SurveyVersionMetadata::sorted).toList();
    return value;
  }
}
