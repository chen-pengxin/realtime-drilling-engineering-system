package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import java.time.Duration;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

/** The supplied attitude model uses the committed survey and current engineering data. */
@Service
public class BuiltinAttitudeService {
 @org.springframework.beans.factory.annotation.Autowired(required=false) private EngineeringConfigService configs;
 private final JdbcTemplate db;private final NativeEngineSupport engine;
 public BuiltinAttitudeService(JdbcTemplate db,NativeEngineSupport engine){this.db=db;this.engine=engine;}
 static boolean selected(Map<String,Object> settings){return "ATTITUDE_V1".equals(settings.get("modelSource"));}

 private static Map<String,Object> obj(Object value){return SourceRegistryController.obj(value);}
 private static String text(Object value){return value==null?"":value.toString().trim();}
 private static Double number(Map<String,Object> row,String... keys){
  if(row==null)return null;
  for(String key:keys){Object raw=row.get(key);if(raw==null||raw.toString().isBlank())continue;try{double value=Double.parseDouble(raw.toString());if(Double.isFinite(value))return value;}catch(NumberFormatException ignored){}}
  return null;
 }
 private static boolean actual(Map<String,Object> row){String role=text(row.get("data_role")).toUpperCase(Locale.ROOT);return role.isBlank()||"ACTUAL".equals(role);}
 private static boolean inInterval(Map<String,Object> row,double md){
  Double from=number(row,"from_md"),to=number(row,"to_md");
  return from!=null&&to!=null&&from<=md+1e-6&&md<=to+1e-6;
 }
 private static Map<String,Object> normalizedMeasurement(Map<String,Object> input){
  var row=EngineeringFieldNames.normalizeMeasurements(input);
  if(row.get("toolface")!=null&&row.get("toolface_deg")==null)row.put("toolface_deg",row.get("toolface"));
  if(row.get("pressure")!=null&&row.get("standpipe_pressure")==null)row.put("standpipe_pressure",row.get("pressure"));
  if(row.get("wob")==null&&row.get("weight_on_bit")!=null)row.put("wob",row.get("weight_on_bit"));
  if(row.get("rpm")==null){
   if(row.get("rotary_speed")!=null)row.put("rpm",row.get("rotary_speed"));
   else if(row.get("drilling_speed")!=null&&number(row,"drilling_speed")!=null)row.put("rpm",row.get("drilling_speed"));
  }
  if(row.get("standpipe_pressure")==null&&row.get("pump_pressure")!=null)row.put("standpipe_pressure",row.get("pump_pressure"));
  return row;
 }
 private static void mergeParameter(TreeMap<Double,Map<String,Object>> byMd,Map<String,Object> raw,boolean preferIncoming){
  var row=normalizedMeasurement(raw);Double md=number(row,"md","hole_depth_md","survey_md","to_md");if(md==null||md<0)return;
  var target=byMd.computeIfAbsent(md,key->new LinkedHashMap<>());
  for(var entry:row.entrySet()){
   if(entry.getValue()==null||entry.getValue().toString().isBlank())continue;
   if(preferIncoming||target.get(entry.getKey())==null)target.put(entry.getKey(),entry.getValue());
  }
  target.put("md",md);
 }
 private static List<Map<String,Object>> mwdParameters(JdbcTemplate db,Long bore,double bitMd){
  var rows=db.queryForList("SELECT md,observed_at,source_name,values_json FROM drilling_mwd_measurement WHERE wellbore_id=? AND md IS NOT NULL AND md<=? ORDER BY md,measurement_id",bore,bitMd);
  var result=new TreeMap<Double,Map<String,Object>>();
  for(var stored:rows){var values=normalizedMeasurement(obj(stored.get("values_json")));if(values.isEmpty())continue;Double md=number(stored,"md");if(md!=null)values.put("md",md);if(stored.get("observed_at")!=null)values.put("observed_at",stored.get("observed_at"));if(stored.get("source_name")!=null)values.put("source_name",stored.get("source_name"));mergeParameter(result,values,true);}
  return new ArrayList<>(result.values());
 }
 private static List<Map<String,Object>> businessParameters(Map<String,Object> equipment,double bitMd){
  var result=new TreeMap<Double,Map<String,Object>>();
  Object raw=equipment.get("drilling_time");
  if(raw instanceof List<?> rows)for(Object item:rows){var row=normalizedMeasurement(obj(item));Double md=number(row,"md","hole_depth_md","to_md","survey_md");if(md!=null&&md<=bitMd+1e-6)mergeParameter(result,row,false);}
  return new ArrayList<>(result.values());
 }
 private static List<Map<String,Object>> dailyReports(Map<String,Object> equipment,double bitMd){
  var result=new TreeMap<Double,Map<String,Object>>();Object raw=equipment.get("drilling_logs");
  if(raw instanceof List<?> rows)for(Object item:rows){var row=normalizedMeasurement(obj(item));Double md=number(row,"md","hole_depth_md","to_md","survey_md");if(md==null||md>bitMd+1e-6)continue;row.put("md",md);result.put(md,row);}
  return new ArrayList<>(result.values());
 }
 private static List<Map<String,Object>> modeSegments(List<Map<String,Object>> parameters,List<Map<String,Object>> daily,double bitMd){
  var all=new TreeMap<Double,Map<String,Object>>();for(var row:daily){Double md=number(row,"md");if(md!=null){var target=all.computeIfAbsent(md,key->new LinkedHashMap<>());row.forEach((key,value)->{if(value!=null&&!value.toString().isBlank())target.put(key,value);});}}for(var row:parameters){Double md=number(row,"md");if(md!=null){var target=all.computeIfAbsent(md,key->new LinkedHashMap<>());row.forEach((key,value)->{if(value!=null&&!value.toString().isBlank())target.put(key,value);});}}
  var values=new ArrayList<>(all.values());var result=new ArrayList<Map<String,Object>>();
  for(int i=0;i<values.size();i++){
   var row=values.get(i);Double md=number(row,"md"),wob=number(row,"wob"),rpm=number(row,"rpm");if(md==null||wob==null||rpm==null||wob<=0||rpm<0)continue;
   String mode=rpm<5?"slide":rpm>5?"rotary":null;if(mode==null)continue;
   double end=i+1<values.size()?Math.min(bitMd,Objects.requireNonNull(number(values.get(i+1),"md"))):bitMd;if(end<=md+1e-6)continue;
   var segment=new LinkedHashMap<String,Object>();segment.put("from_md",md);segment.put("to_md",end);segment.put("mode",mode);segment.put("toolface_deg",number(row,"toolface_deg","toolface"));result.add(segment);
  }
  return result;
 }
 private static List<Map<String,Object>> actualBha(Map<String,Object> equipment,double bitMd){
  var source=new ArrayList<Map<String,Object>>();Object raw=equipment.get("bha_runs");
  if(raw instanceof List<?> rows)for(Object item:rows){var row=obj(item);Double from=number(row,"from_md"),to=number(row,"to_md");if(actual(row)&&from!=null&&to!=null&&from<=bitMd+1e-6)source.add(row);}
  source.sort(Comparator.comparingDouble(row->number(row,"from_md")));
  var motors=intervalRows(equipment.get("motors"),bitMd);
  var stabilizers=intervalRows(equipment.get("stabilizers"),bitMd);
  var result=new ArrayList<Map<String,Object>>();
  for(var row:source){
   Double from=number(row,"from_md"),to=number(row,"to_md");String id=text(row.get("bha_id"));if(id.isBlank())id=text(row.get("combination_no"));if(id.isBlank())id="bha-"+from+"-"+to;
   var out=new LinkedHashMap<String,Object>();out.put("bha_id",id);out.put("from_md",from);out.put("to_md",to);out.put("data_role","ACTUAL");out.put("active",bitMd>=from-1e-6&&bitMd<=to+1e-6);out.put("combination_no",text(row.get("combination_no")));
   copyNumber(row,out,"hole_diameter_mm","hole_diameter_mm");if(out.get("hole_diameter_mm")==null&&row.get("hole_diameter_m")!=null)out.put("hole_diameter_mm",number(row,"hole_diameter_m")*1000);
   copyNumber(row,out,"sensor_offset_m","sensor_offset_m");
   var motor=overlap(motors,from,to);if(motor!=null){copyNumber(motor,out,"motor_od_mm","outer_diameter_mm","motor_od_mm");copyNumber(motor,out,"bend_angle_deg","bend_angle_deg");}
   var stab=overlapRows(stabilizers,from,to);out.put("stabilizer_count",stab.size());if(!stab.isEmpty()){copyNumber(stab.get(0),out,"stabilizer_diameter_mm","outer_diameter_mm","diameter_mm");copyNumber(stab.get(0),out,"stabilizer_distance_from_bit_m","distance_from_bit_m","from_bit_m","position_m");}
   var components=new ArrayList<Map<String,Object>>();Object parts=row.get("components");if(parts instanceof List<?> values)for(Object part:values){var p=obj(part);var c=new LinkedHashMap<String,Object>();c.put("name",text(p.get("name")));copyNumber(p,c,"outer_diameter_mm","outer_diameter_mm","od");copyNumber(p,c,"inner_diameter_mm","inner_diameter_mm","id");copyNumber(p,c,"length_m","length_m","length");if(c.get("outer_diameter_mm")!=null)c.put("od",c.get("outer_diameter_mm"));if(c.get("inner_diameter_mm")!=null)c.put("id",c.get("inner_diameter_mm"));if(c.get("length_m")!=null)c.put("length",c.get("length_m"));components.add(c);}out.put("components",components);result.add(out);
  }
  return result;
 }
 private static List<Map<String,Object>> intervalRows(Object raw,double bitMd){var result=new ArrayList<Map<String,Object>>();if(raw instanceof List<?> rows)for(Object item:rows){var row=obj(item);if(actual(row)&&number(row,"from_md")!=null&&number(row,"to_md")!=null&&number(row,"from_md")<=bitMd+1e-6)result.add(row);}return result;}
 private static List<Map<String,Object>> overlapRows(List<Map<String,Object>> rows,double from,double to){return rows.stream().filter(row->{Double a=number(row,"from_md"),b=number(row,"to_md");return a!=null&&b!=null&&a<=to+1e-6&&b>=from-1e-6;}).toList();}
 private static Map<String,Object> overlap(List<Map<String,Object>> rows,double from,double to){var values=overlapRows(rows,from,to);return values.isEmpty()?null:values.get(values.size()-1);}
 private static void copyNumber(Map<String,Object> source,Map<String,Object> target,String output,String... keys){Double value=number(source,keys);if(value!=null)target.put(output,value);}
 private static List<Map<String,Object>> formationTops(Map<String,Object> equipment){var result=new ArrayList<Map<String,Object>>();Object raw=equipment.get("formations");if(raw instanceof List<?> rows)for(Object item:rows){var row=obj(item);if(!actual(row))continue;Double tvd=number(row,"base_tvd","completion_base_tvd","design_base_tvd","logging_base_elevation_m"),md=number(row,"base_md","design_base_md"),dip=number(row,"dip_angle","dip_deg","formation_dip");String name=String.join("",List.of("formation","member","submember").stream().map(k->text(row.get(k))).toList());if(name.isBlank())name=text(row.get("lithology"));var out=new LinkedHashMap<String,Object>();if(tvd!=null)out.put("base_tvd",tvd);if(md!=null)out.put("base_md",md);if(dip!=null)out.put("dip_angle",dip);if(!name.isBlank())out.put("formation",name);if(!out.isEmpty())result.add(out);}result.sort(Comparator.comparingDouble(row->number(row,"base_tvd")==null?Double.POSITIVE_INFINITY:number(row,"base_tvd")));return result;}

 public Map<String,Object> infer(Long bore,List<Map<String,Object>> stations,Map<String,Object> settings,Map<String,Object> defaults){
  if(stations==null||stations.size()<4)throw new IllegalArgumentException("姿态预测至少需要4个有效测点");
  double measuredMd=Double.parseDouble(String.valueOf(stations.get(stations.size()-1).get("md")));
  var equipment=EngineeringBusinessStore.equipment(db,bore);
  settings=EngineeringEquipmentData.effectivePrediction(settings,(List<?>)equipment.getOrDefault("bha_runs",List.of()),measuredMd);
  var input=new LinkedHashMap<String,Object>();input.put("wellbore_id",bore);input.put("stations",stations);input.put("current_pose",new LinkedHashMap<>(stations.get(stations.size()-1)));
  input.put("prediction_step",PredictionAssessmentPolicy.trendLength(settings));input.put("sensor_offset_m",settings.getOrDefault("sensorOffsetM",10));
  if(settings.get("activeRuntimeVersion")!=null)input.put("model_version",settings.get("activeRuntimeVersion"));
  input.put("prediction_windows",PredictionAssessmentPolicy.windows(settings));
  var design=db.queryForList("SELECT s.md,s.inclination,s.azimuth,s.north,s.east,s.tvd FROM drilling_trajectory_head h JOIN drilling_trajectory_station s ON s.survey_version_id=h.survey_version_id WHERE h.wellbore_id=? AND h.trajectory_kind='DESIGN' ORDER BY s.md",bore);input.put("design_stations",design);
  double offset=Double.parseDouble(String.valueOf(settings.getOrDefault("sensorOffsetM",10)));double bitMd=measuredMd+offset;
  var parameters=businessParameters(equipment,bitMd);var mwd=mwdParameters(db,bore,bitMd);var daily=dailyReports(equipment,bitMd);
  var merged=new TreeMap<Double,Map<String,Object>>();for(var row:parameters)mergeParameter(merged,row,false);for(var row:mwd)mergeParameter(merged,row,true);parameters=new ArrayList<>(merged.values());
  var bha=actualBha(equipment,bitMd);var formations=formationTops(equipment);var segs=modeSegments(parameters,daily,bitMd);
  input.put("drilling_parameters",parameters);input.put("daily_reports",daily);input.put("bha_runs",bha);input.put("formation_tops",formations);input.put("formation_dips",formations.stream().filter(row->row.get("dip_angle")!=null).toList());input.put("segs",segs);input.put("engineering_data_source","SYSTEM_DATABASE");input.put("engineering_data_summary",Map.of("mwd_measurements",mwd.size(),"drilling_parameters",parameters.size(),"daily_reports",daily.size(),"actual_bha_runs",bha.size(),"formation_rows",formations.size(),"mode_segments",segs.size()));
  String activeBha=bha.stream().filter(r->Boolean.TRUE.equals(r.get("active"))).map(r->text(r.get("bha_id"))).findFirst().orElse("");input.put("active_bha_id",activeBha);bha.stream().filter(r->Boolean.TRUE.equals(r.get("active"))).findFirst().ifPresent(r->{if(r.get("bend_angle_deg")!=null)input.put("bha_bend_angle_deg",r.get("bend_angle_deg"));});
  var automation=AutomationPolicy.from(defaults);boolean enabled=Boolean.TRUE.equals(settings.get("autoIncrementalTraining"))&&AutomationPolicy.enabled(automation,"trainingEnabled");input.put("auto_incremental_training",enabled);
  var policy=new LinkedHashMap<String,Object>();policy.put("minimumNewSamples",settings.getOrDefault("minimumNewSamples",10000));policy.put("intervalSeconds",settings.getOrDefault("trainingIntervalSeconds",300));policy.put("validationRatio",.2);policy.put("autoActivate",!Boolean.FALSE.equals(settings.get("autoActivate")));input.put("training_policy",policy);
  double seconds=Double.parseDouble(String.valueOf(settings.getOrDefault("timeoutSeconds",30)));if(!Double.isFinite(seconds)||seconds<=0)throw new IllegalArgumentException("预测超时时间必须大于0");
  return engine.json("/prediction/attitude/infer",input,Duration.ofMillis(Math.max(1,Math.round(seconds*1000))));
 }
 public Map<String,Object> versions(){return engine.json("/prediction/attitude/models",null,Duration.ofSeconds(5));}
 public Map<String,Object> activate(String version){var result=engine.json("/prediction/attitude/models/activate",Map.of("version",version));if(configs!=null)configs.activateAttitudeModel(version);return result;}
 @org.springframework.scheduling.annotation.Scheduled(fixedDelayString="#{@runtimeParameters.integer('prediction.reconcileMs')}",initialDelay=25000)
 public void synchronizeRepository(){
  if(configs==null||!selected(SourceRegistryController.obj(configs.defaults().get("prediction"))))return;
  try{var current=versions();if(current.get("active_version")!=null)configs.activateAttitudeModel(current.get("active_version").toString());}catch(RuntimeException error){org.slf4j.LoggerFactory.getLogger(getClass()).debug("模型仓库状态同步暂不可用",error);}
 }
}
