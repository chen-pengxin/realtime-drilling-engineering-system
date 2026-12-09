package com.ruoyi.web.controller.drilling;

import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

/** The supplied, trained attitude model uses the same committed survey contract. */
@Service
public class BuiltinAttitudeService {
 @org.springframework.beans.factory.annotation.Autowired(required=false) private EngineeringConfigService configs;
 private final JdbcTemplate db;private final NativeEngineSupport engine;
 public BuiltinAttitudeService(JdbcTemplate db,NativeEngineSupport engine){this.db=db;this.engine=engine;}
 static boolean selected(Map<String,Object> settings){return "ATTITUDE_V1".equals(settings.get("modelSource"));}
 public Map<String,Object> infer(Long bore,List<Map<String,Object>> stations,Map<String,Object> settings,Map<String,Object> defaults){
  if(stations==null||stations.size()<4)throw new IllegalArgumentException("姿态预测至少需要4个有效测点");
  settings=EngineeringEquipmentData.effectivePrediction(settings,SourceRegistryController.obj(db.queryForObject("SELECT reference_json FROM drilling_wellbore WHERE wellbore_id=?",String.class,bore)),((Number)stations.get(stations.size()-1).get("md")).doubleValue());
  var input=new LinkedHashMap<String,Object>();input.put("wellbore_id",bore);input.put("stations",stations);input.put("current_pose",new LinkedHashMap<>(stations.get(stations.size()-1)));
  input.put("prediction_step",PredictionAssessmentPolicy.trendLength(settings));input.put("sensor_offset_m",settings.getOrDefault("sensorOffsetM",10));
  if(settings.get("activeRuntimeVersion")!=null)input.put("model_version",settings.get("activeRuntimeVersion"));
  input.put("prediction_windows",PredictionAssessmentPolicy.windows(settings));
  var design=db.queryForList("SELECT s.md,s.inclination,s.azimuth,s.north,s.east,s.tvd FROM drilling_trajectory_head h JOIN drilling_trajectory_station s ON s.survey_version_id=h.survey_version_id WHERE h.wellbore_id=? AND h.trajectory_kind='DESIGN' ORDER BY s.md",bore);
  input.put("design_stations",design);
  var automation=AutomationPolicy.from(defaults);boolean enabled=Boolean.TRUE.equals(settings.get("autoIncrementalTraining"))&&AutomationPolicy.enabled(automation,"trainingEnabled");
  input.put("auto_incremental_training",enabled);
  var policy=new LinkedHashMap<String,Object>();policy.put("minimumNewSamples",settings.getOrDefault("minimumNewSamples",10000));policy.put("intervalSeconds",settings.getOrDefault("trainingIntervalSeconds",300));policy.put("validationRatio",.2);policy.put("autoActivate",!Boolean.FALSE.equals(settings.get("autoActivate")));input.put("training_policy",policy);
  double seconds=Double.parseDouble(String.valueOf(settings.getOrDefault("timeoutSeconds",30)));
  if(!Double.isFinite(seconds)||seconds<=0)throw new IllegalArgumentException("预测超时时间必须大于0");
  return engine.json("/prediction/attitude/infer",input,java.time.Duration.ofMillis(Math.max(1,Math.round(seconds*1000))));
 }
 public Map<String,Object> versions(){return engine.json("/prediction/attitude/models",null,java.time.Duration.ofSeconds(5));}
 public Map<String,Object> activate(String version){var result=engine.json("/prediction/attitude/models/activate",Map.of("version",version));if(configs!=null)configs.activateAttitudeModel(version);return result;}
 @org.springframework.scheduling.annotation.Scheduled(fixedDelayString="#{@runtimeParameters.integer('prediction.reconcileMs')}",initialDelay=25000)
 public void synchronizeRepository(){
  if(configs==null||!selected(SourceRegistryController.obj(configs.defaults().get("prediction"))))return;
  try{var current=versions();if(current.get("active_version")!=null)configs.activateAttitudeModel(current.get("active_version").toString());}catch(RuntimeException error){org.slf4j.LoggerFactory.getLogger(getClass()).debug("模型仓库状态同步暂不可用",error);}
 }
}
