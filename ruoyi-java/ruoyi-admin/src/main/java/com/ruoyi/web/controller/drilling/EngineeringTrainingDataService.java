package com.ruoyi.web.controller.drilling;

import java.util.*;
import com.ruoyi.framework.security.DrillingDataScope;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** Read-only training records from the current actual survey and engineering tables. */
@Service
public class EngineeringTrainingDataService {
  private static final List<String> GROUPS=List.of("bha_runs","mud_performance","drilling_logs","formations","drilling_time","motors");
  private static final List<String> MUD_KEYS=List.of("mud_density","funnel_viscosity_s","sand_content_pct","ph","rheology_3rpm","rheology_6rpm","rheology_100rpm","rheology_200rpm","rheology_300rpm","rheology_600rpm","fluid_loss_ml","filter_cake_mm");
  private static final Map<String,String> REQUIRED;
  static {
    var required=new LinkedHashMap<String,String>();
    String[][] fields={{"drilling_mode","钻进方式"},{"formation_description","地层描述"},{"lithology","岩性"},{"motor_type","螺杆类型"},{"motor_specification","螺杆规格"},{"motor_bend_angle","螺杆弯角"},{"motor_model","螺杆型号"},{"motor_length_m","螺杆长度"},{"wob","钻压"},{"drilling_speed","转速"},{"flow_rate","排量"},{"standpipe_pressure","立管压力"},{"mud_density","钻井液密度"},{"funnel_viscosity_s","漏斗黏度"},{"sand_content_pct","含砂量"},{"ph","PH值"},{"rheology_3rpm","3转读数"},{"rheology_300rpm","300转读数"},{"rheology_600rpm","600转读数"},{"fluid_loss_ml","失水"},{"filter_cake_mm","泥饼"},{"zero_length_m","零长段距离"}};
    for(var f:fields)required.put(f[0],EngineeringTableSchema.trainingName(f[0]));
    REQUIRED=Collections.unmodifiableMap(required);
  }
  private final JdbcTemplate db;
  public EngineeringTrainingDataService(SourceRegistrySupport support){db=support.jdbc;}
  @Transactional
  public Map<String,Object> generateAndStore(Long wellGroupId,Long wellboreId){
    DrillingDataScope.current().requireRole(wellGroupId,"OWNER","ENGINEER");
    var data=generate(wellGroupId,wellboreId);
    var heads=db.queryForList("SELECT survey_version_id FROM drilling_trajectory_head WHERE wellbore_id=? AND trajectory_kind='ACTUAL'",wellboreId);
    if(heads.isEmpty()||!(data.get("rows") instanceof List<?> rows)||rows.isEmpty())return data;
    Object version=heads.get(0).get("survey_version_id");
    String hash=NativeEngineSupport.hash(SurveyVersionMetadata.canonical(data.get("rows")));
    db.update("INSERT INTO drilling_training_generation(wellbore_id,survey_version_id,content_sha256,row_count,valid_count,data_json) VALUES(?,?,?,?,?,?) ON DUPLICATE KEY UPDATE generation_id=LAST_INSERT_ID(generation_id)",wellboreId,version,hash,rows.size(),data.getOrDefault("valid_total",0),com.alibaba.fastjson.JSON.toJSONString(data));
    data.put("generation_id",db.queryForObject("SELECT generation_id FROM drilling_training_generation WHERE survey_version_id=? AND content_sha256=?",Long.class,version,hash));
    return data;
  }
  private static Map<String,Object> obj(Object value){return SourceRegistryController.obj(value);}
  private static Double value(Map<String,Object> row,String... keys){
    if(row!=null)for(String key:keys)try{Object v=row.get(key);if(v==null||v.toString().isBlank())continue;double n=Double.parseDouble(v.toString());if(Double.isFinite(n))return n;}catch(NumberFormatException ignored){}
    return null;
  }
  private static String text(Object value){return value==null?"":value.toString().trim();}
  private static double required(Map<String,Object> row,String key){
    Double v=value(row,key);if(v==null)throw new IllegalArgumentException("实钻测斜缺少"+key+"，无法生成训练数据");return v;
  }
  private static double wrap(double angle){return (angle%360+360)%360;}
  private static double[] direction(Map<String,Object> row){
    double inc=required(row,"inclination");
    if(inc<0||inc>180)throw new IllegalArgumentException("实钻测斜井斜角应在0～180°范围内");
    double i=Math.toRadians(inc),a=Math.toRadians(required(row,"azimuth"));
    return new double[]{Math.sin(i)*Math.cos(a),Math.sin(i)*Math.sin(a),Math.cos(i)};
  }

  /** Position and attitude use the same circular arc, including azimuth wrap. */
  static Map<String,Object> interpolate(Map<String,Object> a,Map<String,Object> b,double md){
    double span=required(b,"md")-required(a,"md");
    if(span<=0)throw new IllegalArgumentException("实钻测斜测深必须严格递增");
    double fraction=Math.max(0,Math.min(1,(md-required(a,"md"))/span));
    double[] u=direction(a),v=direction(b);
    double dot=Math.max(-1,Math.min(1,u[0]*v[0]+u[1]*v[1]+u[2]*v[2]));
    double cross=Math.sqrt(Math.pow(u[1]*v[2]-u[2]*v[1],2)+Math.pow(u[2]*v[0]-u[0]*v[2],2)+Math.pow(u[0]*v[1]-u[1]*v[0],2));
    double angle=Math.atan2(cross,dot);
    if(Math.PI-angle<1e-8)throw new IllegalArgumentException("相邻测点方向相反，最小曲率插值不唯一，请核对实钻测斜数据");
    double x,y,integralU,integralV;
    if(angle<1e-8){x=1-fraction;y=fraction;integralU=fraction-fraction*fraction/2;integralV=fraction*fraction/2;}
    else {
      double denominator=Math.sin(angle);
      x=Math.sin((1-fraction)*angle)/denominator;y=Math.sin(fraction*angle)/denominator;
      // cos(p)-cos(q) in product form avoids cancellation for small doglegs.
      integralU=2*Math.sin((2-fraction)*angle/2)*Math.sin(fraction*angle/2)/(angle*denominator);
      integralV=2*Math.pow(Math.sin(fraction*angle/2),2)/(angle*denominator);
    }
    double n=x*u[0]+y*v[0],e=x*u[1]+y*v[1],t=x*u[2]+y*v[2];
    var out=new LinkedHashMap<String,Object>();out.put("md",md);
    out.put("inclination",Math.toDegrees(Math.atan2(Math.hypot(n,e),t)));
    out.put("azimuth",Math.hypot(n,e)<1e-12?wrap(required(a,"azimuth")):wrap(Math.toDegrees(Math.atan2(e,n))));
    String[] keys={"north","east","tvd"};
    for(int k=0;k<3;k++)out.put(keys[k],required(a,keys[k])+span*(integralU*u[k]+integralV*v[k]));
    return out;
  }

  private Map<String,List<Map<String,Object>>> equipment(Long wellId,Long boreId,Map<String,Object> reference){
    var merged=EngineeringEquipmentMerge.merge(EngineeringEquipmentMerge.sources(db,wellId,boreId),reference);
    var result=new LinkedHashMap<String,List<Map<String,Object>>>();
    for(String key:GROUPS)result.put(key,((List<?>)merged.getOrDefault(key,List.of())).stream().map(EngineeringTrainingDataService::obj).filter(r->!"DESIGN".equals(r.get("data_role"))).toList());
    return result;
  }
  private static double priority(Map<String,Object> row){Double id=value(row,"_source_id");return id==null?0:id;}
  private static Map<String,Object> intervalRow(List<Map<String,Object>> rows,double md){
    Map<String,Object> selected=null;
    for(var row:rows){Double from=value(row,"from_md"),to=value(row,"to_md");if(from!=null&&to!=null&&md>=from&&md<=to&&(selected==null||priority(row)>priority(selected)||(priority(row)==priority(selected)&&from>=required(selected,"from_md"))))selected=row;}
    return selected;
  }
  private static Map<String,Object> logRow(List<Map<String,Object>> rows,double md){
    Map<String,Object> selected=null;
    for(var row:rows){Double to=value(row,"hole_depth_md"),footage=value(row,"daily_footage_m");if(to==null)continue;
      Double explicitFrom=value(row,"from_md");double from=explicitFrom!=null?explicitFrom:footage!=null&&footage>0?to-footage:to;
      boolean covers=Math.abs(md-to)<1e-6||(md>from&&md<=to)||(md==0&&from==0);
      if(covers&&(selected==null||priority(row)>=priority(selected)))selected=row;
    }
    return selected;
  }
  private static Map<String,Object> formationRow(List<Map<String,Object>> rows,double md){
    Map<String,Object> selected=null;double selectedBase=Double.POSITIVE_INFINITY;
    for(var row:rows){Double base=value(row,"base_md"),thickness=value(row,"thickness_m");if(base==null)continue;
      double top=thickness==null?0:base-thickness;
      if(thickness==null)for(var other:rows){Double boundary=value(other,"base_md");if(boundary!=null&&boundary<base)top=Math.max(top,boundary);}
      if(md>=top&&md<=base&&(base<selectedBase||base==selectedBase&&priority(row)>=priority(selected))){selected=row;selectedBase=base;}
    }
    return selected;
  }
  /** Nearest sample within the measured coverage only; no unbounded extrapolation. */
  private static Map<String,Object> sampleRow(List<Map<String,Object>> rows,double md,String key){
    Map<String,Object> selected=null;double min=Double.POSITIVE_INFINITY,max=Double.NEGATIVE_INFINITY,distance=Double.POSITIVE_INFINITY;
    for(var row:rows){Double depth=value(row,key);if(depth==null)continue;min=Math.min(min,depth);max=Math.max(max,depth);double d=Math.abs(depth-md);
      if(d<distance||d==distance&&(selected==null||priority(row)>=priority(selected))){selected=row;distance=d;}}
    return md>=min-1e-6&&md<=max+1e-6?selected:null;
  }
  static String mode(Map<String,Object> row){
    if(row==null)return "";
    String work=text(row.get("work_summary"));boolean sliding=work.matches("(?s).*(滑动|滑钻|定向钻进).*"),composite=work.matches("(?s).*(复合|转盘|旋转).*"),drilling=work.contains("钻井")||work.contains("钻进");
    String direct=text(row.get("drilling_mode")).toUpperCase(Locale.ROOT);
    if(sliding&&composite||sliding&&direct.equals("COMPOSITE")||composite&&direct.equals("SLIDING"))return "";
    if(Set.of("SLIDING","COMPOSITE").contains(direct))return direct;
    if(sliding)return "SLIDING";if(composite||drilling&&value(row,"rpm")!=null&&value(row,"rpm")>0)return "COMPOSITE";return "";
  }
  static Double toolface(Map<String,Object> previous,Map<String,Object> current){
    if(previous==null)return null;
    double i1=Math.toRadians(required(previous,"inclination")),i2=Math.toRadians(required(current,"inclination")),da=Math.toRadians(required(current,"azimuth")-required(previous,"azimuth"));
    double y=Math.sin(i2)*Math.sin(da),x=Math.cos(i1)*Math.sin(i2)*Math.cos(da)-Math.sin(i1)*Math.cos(i2);
    return Math.hypot(x,y)<1e-10?null:wrap(Math.toDegrees(Math.atan2(y,x)));
  }
  private static boolean conflict(Map<String,Object> a,Map<String,Object> b){
    for(String k:List.of("wob","rpm","flow_rate","standpipe_pressure")){Double x=value(a,k),y=value(b,k);if(x!=null&&y!=null&&Math.abs(x-y)>Math.max(.01,Math.abs(x)*.02))return true;}return false;
  }

  @Transactional(readOnly=true)
  public Map<String,Object> generate(Long wellGroupId,Long boreId){
    DrillingDataScope.current().requireAccess(wellGroupId);
    var bores=db.queryForList("SELECT b.well_id,b.reference_json,w.wellhead_n,w.wellhead_e FROM drilling_wellbore b JOIN drilling_well w ON w.well_id=b.well_id JOIN drilling_well_group_wellbore x ON x.wellbore_id=b.wellbore_id WHERE x.well_group_id=? AND b.wellbore_id=?",wellGroupId,boreId);
    if(bores.isEmpty())throw new IllegalArgumentException("井眼不存在或不属于当前井场");
    var bore=bores.get(0);var reference=obj(bore.get("reference_json"));
    var heads=db.queryForList("SELECT h.survey_version_id,t.reference_json FROM drilling_trajectory_head h JOIN drilling_trajectory_version t ON t.survey_version_id=h.survey_version_id WHERE h.wellbore_id=? AND h.trajectory_kind='ACTUAL'",boreId);
    Long version=heads.isEmpty()?null:SourceRegistryController.id(heads.get(0).get("survey_version_id"));
    var stations=version==null?List.<Map<String,Object>>of():db.queryForList("SELECT md,inclination,azimuth,north,east,tvd FROM drilling_trajectory_station WHERE survey_version_id=? ORDER BY md",version);
    if(stations.size()<2)return Map.of("version_id",Objects.toString(version,""),"rows",List.of(),"total",0,"valid_total",0,"status","INSUFFICIENT_SURVEY","interval_m",1);
    double lastMd=-1;
    for(var station:stations){double md=required(station,"md");if(md<0||md<=lastMd)throw new IllegalArgumentException("实钻测斜测深必须非负且严格递增");lastMd=md;direction(station);for(String key:List.of("north","east","tvd"))required(station,key);}
    if(lastMd>1000000||lastMd-required(stations.get(0),"md")>100000)throw new IllegalArgumentException("1 m训练数据超过允许测深范围，请核对实钻测斜数据");
    int start=(int)Math.ceil(required(stations.get(0),"md")),end=(int)Math.floor(lastMd);
    if((long)end-start>100000)throw new IllegalArgumentException("1 m训练数据超过100000行，请核对实钻测深范围");
    var equipment=equipment(SourceRegistryController.id(bore.get("well_id")),boreId,reference);
    var surveyRef=obj(heads.get(0).get("reference_json"));
    Double n0=value(surveyRef,"wellhead_north","origin_north"),e0=value(surveyRef,"wellhead_east","origin_east");
    if(n0==null)n0=value(bore,"wellhead_n");if(e0==null)e0=value(bore,"wellhead_e");
    Double section=value(surveyRef,"vertical_section_azimuth","section_azimuth");
    var finalStation=stations.get(stations.size()-1);
    if(section==null&&n0!=null&&e0!=null)section=wrap(Math.toDegrees(Math.atan2(required(finalStation,"east")-e0,required(finalStation,"north")-n0)));
    var result=new ArrayList<Map<String,Object>>();int segment=0,valid=0,withNulls=0;Map<String,Object> previous=null;
    for(int md=start;md<=end;md++){
      while(segment+1<stations.size()-1&&md>required(stations.get(segment+1),"md"))segment++;
      var pose=interpolate(stations.get(segment),stations.get(segment+1),md);var row=new LinkedHashMap<String,Object>(pose);row.put("index",result.size()+1);
      if(n0!=null&&e0!=null){double n=required(pose,"north")-n0,e=required(pose,"east")-e0;row.put("north",n);row.put("east",e);row.put("horizontal_displacement",Math.hypot(n,e));row.put("translation_azimuth",Math.hypot(n,e)<1e-10?null:wrap(Math.toDegrees(Math.atan2(e,n))));row.put("apparent_horizontal_length",section==null?null:n*Math.cos(Math.toRadians(section))+e*Math.sin(Math.toRadians(section)));}
      else {row.put("north",null);row.put("east",null);}
      var log=logRow(equipment.get("drilling_logs"),md);var time=sampleRow(equipment.get("drilling_time"),md,"md");var mud=sampleRow(equipment.get("mud_performance"),md,"sample_md");
      var formation=formationRow(equipment.get("formations"),md);var bha=intervalRow(equipment.get("bha_runs"),md);var motor=intervalRow(equipment.get("motors"),md);
      String mode=mode(log);row.put("drilling_mode",mode.isBlank()?null:mode);row.put("toolface_deg",toolface(previous,pose));previous=pose;
      for(String k:List.of("wob","rpm","flow_rate","standpipe_pressure","rop")){Double v=value(time,k);if(v==null)v=value(log,k);if(v!=null)row.put(k,v);}
      row.put("drilling_speed",mode.equals("SLIDING")?"L":value(row,"rpm"));
      if(formation!=null){String description=String.join("",List.of("formation","member","submember").stream().map(k->text(formation.get(k))).toList());row.put("formation_description",description.isBlank()?null:description);row.put("lithology",!text(formation.get("lithology")).isBlank()?formation.get("lithology"):time==null?null:time.get("lithology"));}
      if(motor!=null){row.put("motor_type",motor.get("motor_type"));row.put("motor_specification",value(motor,"outer_diameter_mm"));row.put("motor_bend_angle",value(motor,"bend_angle_deg"));row.put("motor_model",motor.get("model"));row.put("motor_length_m",value(motor,"total_length_m"));}
      if(bha!=null)row.put("zero_length_m",value(bha,"sensor_offset_m"));
      if(mud!=null)for(String key:MUD_KEYS)row.put(key,value(mud,key));
      var missing=new ArrayList<String>();
      for(var entry:REQUIRED.entrySet())if(text(row.get(entry.getKey())).isBlank())missing.add(entry.getValue());
      if(mode.equals("SLIDING")&&row.get("toolface_deg")==null)missing.add("工具面角");
      if(n0==null||e0==null)missing.add("井口坐标");
      boolean conflicting=conflict(log,time)||java.util.stream.Stream.of(log,time,mud,formation,bha,motor).anyMatch(EngineeringEquipmentMerge::conflicted);boolean usable=!conflicting;
      row.put("training_eligible",usable);row.put("missing_fields",missing);
      row.put("cleaning_status",conflicting?"CONFLICT":missing.isEmpty()?"VALID":"WITH_GAPS");
      var notes=new ArrayList<String>();if(!missing.isEmpty())notes.add("空项："+String.join("、",missing));if(conflicting)notes.add("工程数据来源存在冲突，需核对");if(mode.equals("SLIDING"))notes.add("滑动钻进，转速记为L");else if(mode.equals("COMPOSITE"))notes.add("复合钻进");
      row.put("cleaning_note",String.join("；",notes));if(usable)valid++;
      if(!missing.isEmpty())withNulls++;
      result.add(row);
    }
    var sources=new LinkedHashMap<String,Object>();sources.put("survey_version_id",version);for(String k:GROUPS)sources.put(k,equipment.get(k).size());
    var response=new LinkedHashMap<String,Object>();response.put("version_id",Objects.toString(version,""));response.put("interval_m",1);response.put("interpolation","MINIMUM_CURVATURE");response.put("rows",result);response.put("total",result.size());response.put("valid_total",valid);response.put("null_total",withNulls);response.put("excluded_total",result.size()-valid);response.put("status",valid<result.size()?"INCOMPLETE":withNulls>0?"READY_WITH_GAPS":"READY");response.put("sources",sources);response.put("section_azimuth",section);return response;
  }
}
