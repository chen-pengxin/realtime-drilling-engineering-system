package com.ruoyi.web.controller.drilling;

import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

/** Builds a version-bound model forecast and same-frame design for assessment. */
@Service
public class PredictionAssessmentSupport {
  private final JdbcTemplate db;private final BuiltinAttitudeService builtin;private final NativeEngineSupport engine;private final TrajectoryInputSupport trajectories;
  public PredictionAssessmentSupport(JdbcTemplate db,BuiltinAttitudeService builtin,NativeEngineSupport engine,TrajectoryInputSupport trajectories){this.db=db;this.builtin=builtin;this.engine=engine;this.trajectories=trajectories;}
  Map<String,Object> predict(Long bore,List<Map<String,Object>> stations,Map<String,Object> settings,Map<String,Object> defaults){
    if(stations!=null&&!stations.isEmpty())settings=EngineeringEquipmentData.effectivePrediction(settings,SourceRegistryController.obj(db.queryForObject("SELECT reference_json FROM drilling_wellbore WHERE wellbore_id=?",String.class,bore)),((Number)stations.get(stations.size()-1).get("md")).doubleValue());
    PredictionAssessmentPolicy.validate(settings);
    if(stations==null||stations.isEmpty())throw new IllegalArgumentException("预测缺少有效的实测轨迹");
    if(BuiltinAttitudeService.selected(settings)){
      var result=builtin.infer(bore,stations,settings,defaults);PredictionModelResponse.validate(result);return result;
    }
    if(settings.get("modelVersionId")==null||Objects.toString(settings.get("templateRuntimePath"),"").isBlank())throw new IllegalArgumentException("尚未配置已训练预测模型与推理适配器");
    var models=db.queryForList("SELECT f.object_key FROM model_version m JOIN "+FileSql.FILES+" f ON f.file_id=m.file_id WHERE m.model_version_id=? AND m.status='READY' AND f.status='ACTIVE'",settings.get("modelVersionId"));
    var scripts=db.queryForList("SELECT t.template_id FROM training_template t JOIN "+FileSql.FILES+" f ON f.file_id=t.file_id WHERE t.runtime_path=? AND t.status='ACTIVE' AND f.status='ACTIVE' AND f.file_category='TEMPLATE' AND f.is_template='1'",settings.get("templateRuntimePath"));
    if(models.size()!=1||scripts.isEmpty())throw new IllegalArgumentException("预测模型或推理适配器已停用");
    var window=PredictionAssessmentPolicy.windows(settings);var inference=new LinkedHashMap<String,Object>();
    String key=models.get(0).get("object_key").toString().replace('\\','/');inference.put("model_path",key.substring(key.lastIndexOf('/')+1));
    inference.put("script",settings.get("templateRuntimePath"));inference.put("device",settings.getOrDefault("device","auto"));inference.put("timeout_seconds",settings.getOrDefault("timeoutSeconds",30));
    double distance=((Number)window.get("rod_length_m")).doubleValue()*((Number)window.get("trend_rods")).intValue();
    inference.put("input",Map.of("contract","drilling.pose-extrapolation.v1","stations",stations,"current_pose",new LinkedHashMap<>(stations.get(stations.size()-1)),"prediction_step",distance,"prediction_steps",PredictionAssessmentPolicy.horizons(settings),"prediction_windows",window));
    var result=new LinkedHashMap<>(SourceRegistryController.obj(engine.json("/infer",inference).get("result")));result.putIfAbsent("model_version",settings.get("modelVersionId"));
    PredictionModelResponse.validate(result);return result;
  }
  Map<String,Object> attach(Map<String,Object> payload,Map<String,Object> defaults,Map<String,Object> suppliedPrediction){return context(payload,defaults,suppliedPrediction,true);}
  Map<String,Object> forecastContext(Map<String,Object> payload,Map<String,Object> defaults,Map<String,Object> suppliedPrediction){return context(payload,defaults,suppliedPrediction,false);}
  private Map<String,Object> context(Map<String,Object> payload,Map<String,Object> defaults,Map<String,Object> suppliedPrediction,boolean assessDeviation){
    var settings=SourceRegistryController.obj(defaults.get("prediction"));
    Long field=AutomationInputs.id(payload.get("well_group_id")),versionId=AutomationInputs.id(payload.get("current_survey_version_id"));
    var version=trajectories.versionForAutomation(field,versionId);Long bore=AutomationInputs.id(version.get("wellbore_id"));
    DrillingTargetPolicy.require(version);
    var frame=SourceRegistryController.obj(version.get("reference"));
    var history=SourceRegistryController.obj(payload.get("history"));if(history.isEmpty())history=trajectories.prepare(version,frame,defaults);
    var rows=AutomationInputs.rows(history.get("stations"));
    var prediction=suppliedPrediction;
    if(prediction==null||prediction.isEmpty()){
      var readOnly=new LinkedHashMap<>(settings);readOnly.put("autoIncrementalTraining",false);
      prediction=predict(bore,rows,readOnly,defaults);
    }
    Object designId=null;Map<String,Object> design=Map.of("stations",List.of());
    boolean needsDesign=assessDeviation&&ReplanningDeviationPolicy.planes(SourceRegistryController.obj(defaults.get("planning"))).values().stream().map(SourceRegistryController::obj).anyMatch(row->Boolean.TRUE.equals(row.get("enabled")));
    if(needsDesign){
    for(var identity:AutomationInputs.rows(payload.get("input_versions")))if("TARGET_DESIGN".equals(identity.get("role")))designId=identity.get("survey_version_id");
    if(designId==null){var heads=db.queryForList("SELECT survey_version_id FROM drilling_trajectory_head WHERE wellbore_id=? AND trajectory_kind='DESIGN'",bore);if(!heads.isEmpty())designId=heads.get(0).get("survey_version_id");}
    if(designId==null)throw new IllegalArgumentException("再规划偏离判断缺少已确认的设计版本");
    var designVersion=trajectories.versionForAutomation(field,AutomationInputs.id(designId));
    if(!Objects.equals(bore,AutomationInputs.id(designVersion.get("wellbore_id")))||!"DESIGN".equals(designVersion.get("trajectory_kind"))||!"READY".equals(designVersion.get("quality_status")))throw new IllegalArgumentException("再规划偏离判断必须使用同一井眼的有效设计版本");
    TrajectoryProvenance.confirmedRoot(db,AutomationInputs.id(designId));
    design=trajectories.prepare(designVersion,frame,defaults);
    }
    settings=EngineeringEquipmentData.effectivePrediction(settings,SourceRegistryController.obj(db.queryForObject("SELECT reference_json FROM drilling_wellbore WHERE wellbore_id=?",String.class,bore)),((Number)rows.get(rows.size()-1).get("md")).doubleValue());
    var context=new LinkedHashMap<String,Object>();context.put("windows",PredictionAssessmentPolicy.windows(settings));context.put("planes",ReplanningDeviationPolicy.planes(SourceRegistryController.obj(defaults.get("planning"))));
    if(!assessDeviation){var planes=new LinkedHashMap<String,Object>();for(String key:List.of("horizontal","vertical","normal"))planes.put(key,Map.of("enabled",false,"threshold_m",5.));context.put("planes",planes);}
    context.put("predicted_stations",prediction.getOrDefault("predicted_stations",List.of()));context.put("design_stations",design.get("stations"));
    context.put("design_version_id",designId);context.put("actual_version_id",versionId);context.put("model_version",prediction.getOrDefault("model_version",""));
    double start=((Number)rows.get(rows.size()-1).get("md")).doubleValue();
    context.put("last_measured_md",start);context.put("last_measured_station",rows.get(rows.size()-1));
    context.put("bit_md",prediction.getOrDefault("bit_md",start+((Number)PredictionAssessmentPolicy.windows(settings).get("zero_length_m")).doubleValue()));
    var options=new LinkedHashMap<>(SourceRegistryController.obj(payload.get("native_options")));options.put("prediction_assessment",context);payload.put("native_options",options);
    return context;
  }
}
