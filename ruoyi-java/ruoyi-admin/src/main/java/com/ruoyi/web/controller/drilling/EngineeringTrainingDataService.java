package com.ruoyi.web.controller.drilling;

import java.util.*;
import com.ruoyi.framework.security.DrillingDataScope;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

/** Builds a traceable, read-only one metre training view for the current actual survey. */
@Service
public class EngineeringTrainingDataService {
  private final JdbcTemplate db;
  public EngineeringTrainingDataService(SourceRegistrySupport support){db=support.jdbc;}

  private static Map<String,Object> obj(Object value){return SourceRegistryController.obj(value);}
  private static double num(Object value){
    if(value instanceof Number n)return n.doubleValue();
    try{return Double.parseDouble(Objects.toString(value,""));}catch(Exception ignored){return Double.NaN;}
  }
  private static String text(Object value){return value==null?"":Objects.toString(value,"").trim();}
  private static Double value(Map<String,Object> row,String... keys){
    if(row==null)return null;
    for(String key:keys){double n=num(row.get(key));if(Double.isFinite(n))return n;}
    return null;
  }
  private static double required(Map<String,Object> row,String key){
    Double value=value(row,key);if(value==null)throw new IllegalArgumentException("实钻测斜缺少"+key+"，无法生成训练数据");return value;
  }
  private static double[] direction(Map<String,Object> row){
    double inc=Math.toRadians(value(row,"inclination")==null?0:value(row,"inclination"));
    double azi=Math.toRadians(value(row,"azimuth")==null?0:value(row,"azimuth"));
    return new double[]{Math.sin(inc)*Math.cos(azi),Math.sin(inc)*Math.sin(azi),Math.cos(inc)};
  }
  private static double wrapAzimuth(double value){double v=value%360;return v<0?v+360:v;}

  /** Spherical direction interpolation plus Simpson integration is the minimum-curvature path. */
  private static Map<String,Object> interpolate(Map<String,Object> a,Map<String,Object> b,double md){
    double m0=required(a,"md"),m1=required(b,"md");
    if(m1<=m0)throw new IllegalArgumentException("实钻测斜测深必须严格递增");
    double f=Math.max(0,Math.min(1,(md-m0)/(m1-m0)));
    double[] u=direction(a);double[] v=direction(b);double dot=Math.max(-1,Math.min(1,u[0]*v[0]+u[1]*v[1]+u[2]*v[2]));
    double angle=Math.acos(dot),sin=Math.sin(angle),span=m1-m0;
    int n=Math.max(2,(int)Math.ceil(24*f));if((n&1)==1)n++;
    double dn=0,de=0,dt=0;
    for(int i=0;i<n;i++){
      double x0=f*i/n,x1=f*(i+1)/n,h=x1-x0;
      double[] p0=slerp(u,v,angle,sin,x0),pm=slerp(u,v,angle,sin,(x0+x1)/2),p1=slerp(u,v,angle,sin,x1);
      dn+=h*(p0[0]+4*pm[0]+p1[0])/6*span;
      de+=h*(p0[1]+4*pm[1]+p1[1])/6*span;
      dt+=h*(p0[2]+4*pm[2]+p1[2])/6*span;
    }
    double i0=value(a,"inclination")==null?0:value(a,"inclination"),i1=value(b,"inclination")==null?0:value(b,"inclination");
    double a0=value(a,"azimuth")==null?0:value(a,"azimuth"),a1=value(b,"azimuth")==null?0:value(b,"azimuth");
    double da=((a1-a0+540)%360)-180;
    var out=new LinkedHashMap<String,Object>();out.put("md",md);out.put("inclination",i0+(i1-i0)*f);out.put("azimuth",wrapAzimuth(a0+da*f));
    Double north=value(a,"north","northing"),east=value(a,"east","easting"),tvd=value(a,"tvd");
    out.put("north",north==null?null:north+dn);out.put("east",east==null?null:east+de);out.put("tvd",tvd==null?null:tvd+dt);
    out.put("geometry_complete",north!=null&&east!=null&&tvd!=null);out.put("attitude_complete",value(a,"inclination")!=null&&value(a,"azimuth")!=null&&value(b,"inclination")!=null&&value(b,"azimuth")!=null);return out;
  }
  private static double[] slerp(double[] u,double[] v,double angle,double sin,double f){
    if(angle<1e-10)return new double[]{u[0],u[1],u[2]};
    if(Math.abs(sin)<1e-10){double x=(1-f)*u[0]+f*v[0],y=(1-f)*u[1]+f*v[1],z=(1-f)*u[2]+f*v[2],norm=Math.sqrt(x*x+y*y+z*z);if(norm<1e-10)return new double[]{u[0],u[1],u[2]};return new double[]{x/norm,y/norm,z/norm};}
    double a=Math.sin((1-f)*angle)/sin,b=Math.sin(f*angle)/sin;return new double[]{a*u[0]+b*v[0],a*u[1]+b*v[1],a*u[2]+b*v[2]};
  }

  private List<Map<String,Object>> sourceRows(Long wellId,Long boreId,String group){
    var sources=db.queryForList("SELECT s.source_id,s.metadata_json FROM drilling_source_document s JOIN drilling_engineering_document_file df ON df.source_id=s.source_id JOIN drilling_engineering_document d ON d.document_id=df.document_id JOIN drilling_engineering_node n ON n.node_id=d.node_id WHERE n.well_id=? AND (n.wellbore_id IS NULL OR n.wellbore_id=?) AND n.status='ACTIVE' AND df.usage_state='ACTIVE' ORDER BY s.source_id",wellId,boreId);
    var result=new ArrayList<Map<String,Object>>();
    for(var source:sources){var tables=obj(obj(source.get("metadata_json")).get("engineering_tables"));Object raw=tables.get(group);if(!(raw instanceof List<?> rows))continue;for(Object row:rows){var item=new LinkedHashMap<>(obj(row));item.put("_source_id",source.get("source_id"));result.add(item);}}
    return result;
  }
  private static Map<String,Object> intervalRow(List<Map<String,Object>> rows,double md){
    Map<String,Object> selected=null;double source=-1;
    for(var row:rows){Double from=value(row,"from_md"),to=value(row,"to_md");double sid=num(row.get("_source_id"));if(from!=null&&to!=null&&md>=from-1e-6&&md<=to+1e-6&&sid>=source){selected=row;source=sid;}}
    return selected;
  }
  private static Map<String,Object> nearest(List<Map<String,Object>> rows,double md,String... depthKeys){
    Map<String,Object> selected=null;double distance=Double.POSITIVE_INFINITY,source=-1;
    for(var row:rows){Double depth=value(row,depthKeys);if(depth==null)continue;double d=Math.abs(depth-md),sid=num(row.get("_source_id"));if(d<distance-1e-8||(Math.abs(d-distance)<1e-8&&sid>=source)){selected=row;distance=d;source=sid;}}
    return selected;
  }
  private static String mode(Map<String,Object> row){
    String direct=text(row==null?null:row.get("drilling_mode")).toUpperCase(Locale.ROOT);if(Set.of("SLIDING","COMPOSITE").contains(direct))return direct;
    String work=text(row==null?null:row.get("work_summary"));if(work.matches(".*(滑动|滑钻|定向钻).*"))return "SLIDING";if(work.matches(".*(复合|转盘|旋转).*"))return "COMPOSITE";return "";
  }
  /** Toolface back-calculation from adjacent trajectory attitudes, in [0,360). */
  private static Double toolface(Map<String,Object> previous,Map<String,Object> current){
    if(previous==null||current==null)return null;
    double i1=Math.toRadians(value(previous,"inclination")==null?0:value(previous,"inclination")),i2=Math.toRadians(value(current,"inclination")==null?0:value(current,"inclination"));
    double a1=Math.toRadians(value(previous,"azimuth")==null?0:value(previous,"azimuth")),a2=Math.toRadians(value(current,"azimuth")==null?0:value(current,"azimuth"));double da=Math.atan2(Math.sin(a2-a1),Math.cos(a2-a1));
    double y=Math.sin(i2)*Math.sin(da),x=Math.cos(i1)*Math.sin(i2)*Math.cos(da)-Math.sin(i1)*Math.cos(i2);return wrapAzimuth(Math.toDegrees(Math.atan2(y,x)));
  }
  private static boolean differs(Map<String,Object> left,Map<String,Object> right,String... keys){
    if(left==null||right==null)return false;for(String key:keys){Double a=value(left,key),b=value(right,key);if(a!=null&&b!=null&&Math.abs(a-b)>Math.max(0.01,Math.abs(a)*0.02))return true;}return false;
  }

  public Map<String,Object> generate(Long fieldId,Long boreId){
    DrillingDataScope.current().requireAccess(fieldId);
    var bore=db.queryForList("SELECT b.well_id,b.reference_json FROM drilling_wellbore b JOIN drilling_field_wellbore x ON x.wellbore_id=b.wellbore_id WHERE x.field_id=? AND b.wellbore_id=?",fieldId,boreId);
    if(bore.isEmpty())throw new IllegalArgumentException("井眼不存在或不属于当前井场");
    Long wellId=SourceRegistryController.id(bore.get(0).get("well_id"));
    var actualRows=db.queryForList("SELECT survey_version_id FROM drilling_trajectory_head WHERE wellbore_id=? AND trajectory_kind='ACTUAL' ORDER BY survey_version_id DESC LIMIT 1",boreId);
    Long actual=actualRows.isEmpty()?null:SourceRegistryController.id(actualRows.get(0).get("survey_version_id"));
    var stations=actual==null?List.<Map<String,Object>>of():db.queryForList("SELECT md,inclination,azimuth,north,east,tvd FROM drilling_survey_station WHERE survey_version_id=? ORDER BY md",actual);
    if(stations.size()<2){var result=new LinkedHashMap<String,Object>();result.put("version_id",Objects.toString(actual,""));result.put("rows",List.of());result.put("total",0);result.put("status","INSUFFICIENT_SURVEY");return result;}
    var cleanStations=new ArrayList<Map<String,Object>>();double previousMd=Double.NEGATIVE_INFINITY;for(var station:stations){Double md=value(station,"md");if(md!=null&&md>previousMd){cleanStations.add(station);previousMd=md;}}
    if(cleanStations.size()<2)throw new IllegalArgumentException("实钻测斜有效测点少于两个");
    var bha=sourceRows(wellId,boreId,"bha_runs");var mud=sourceRows(wellId,boreId,"mud_performance");var logs=sourceRows(wellId,boreId,"drilling_logs");var formations=sourceRows(wellId,boreId,"formations");var drillingTime=sourceRows(wellId,boreId,"drilling_time");var motors=sourceRows(wellId,boreId,"motors");
    var result=new ArrayList<Map<String,Object>>();int start=(int)Math.ceil(required(cleanStations.get(0),"md")),end=(int)Math.floor(required(cleanStations.get(cleanStations.size()-1),"md"));
    int segment=0;Map<String,Object> left=cleanStations.get(0),right=cleanStations.get(1),previousPose=null;
    for(int md=start;md<=end;md++){
      while(segment+1<cleanStations.size()-1&&md>required(cleanStations.get(segment+1),"md")){segment++;left=cleanStations.get(segment);right=cleanStations.get(segment+1);}
      Map<String,Object> pose=interpolate(left,right,md);var row=new LinkedHashMap<String,Object>();row.put("index",result.size()+1);row.putAll(pose);
      Double north=value(pose,"north"),east=value(pose,"east");if(north!=null&&east!=null){row.put("horizontal_displacement",Math.hypot(north,east));row.put("translation_azimuth",wrapAzimuth(Math.toDegrees(Math.atan2(east,north))));row.put("apparent_horizontal_length",Math.hypot(north,east));}else{row.put("horizontal_displacement",null);row.put("translation_azimuth",null);row.put("apparent_horizontal_length",null);}
      Map<String,Object> log=nearest(logs,md,"hole_depth_md","survey_md"),time=nearest(drillingTime,md,"md"),mudRow=nearest(mud,md,"sample_md"),formation=nearest(formations,md,"base_md","design_base_md"),bhaRow=intervalRow(bha,md),motor=intervalRow(motors,md);
      String drillingMode=mode(log);row.put("drilling_mode",drillingMode.isBlank()?null:drillingMode);row.put("toolface_deg",toolface(previousPose,pose));previousPose=pose;
      if(log!=null){row.put("drilling_speed","SLIDING".equals(drillingMode)?"L":value(log,"rpm","rop"));for(String k:List.of("wob","flow_rate","standpipe_pressure","rop","rpm"))if(value(log,k)!=null)row.put(k,value(log,k));}
      if(time!=null)for(String k:List.of("wob","flow_rate","standpipe_pressure","rop","rpm"))if(!row.containsKey(k)&&value(time,k)!=null)row.put(k,value(time,k));
      if(formation!=null){String name=String.join("",List.of(text(formation.get("formation")),text(formation.get("member")),text(formation.get("submember"))).stream().filter(s->!s.isBlank()).toList());row.put("formation_description",name.isBlank()?null:name);row.put("lithology",text(time==null?null:time.get("lithology")));}
      if(motor!=null){row.put("motor_type",motor.get("motor_type"));row.put("motor_specification",motor.get("outer_diameter_mm"));row.put("motor_bend_angle",motor.get("bend_angle_deg"));row.put("motor_model",motor.get("model"));row.put("motor_length_m",motor.get("total_length_m"));}
      if(bhaRow!=null&&value(bhaRow,"sensor_offset_m")!=null)row.put("zero_length_m",value(bhaRow,"sensor_offset_m"));
      if(mudRow!=null)for(String k:List.of("mud_density","funnel_viscosity_s","sand_content_pct","ph","rheology_3rpm","rheology_6rpm","rheology_100rpm","rheology_200rpm","rheology_300rpm","rheology_600rpm","fluid_loss_ml","filter_cake_mm"))if(mudRow.get(k)!=null)row.put(k,mudRow.get(k));
      boolean conflict=differs(log,time,"wob","flow_rate","standpipe_pressure","rop","rpm");String status=drillingMode.isBlank()?"MISSING_MODE":!Boolean.TRUE.equals(pose.get("attitude_complete"))?"MISSING_ATTITUDE":!Boolean.TRUE.equals(pose.get("geometry_complete"))?"MISSING_GEOMETRY":conflict?"CONFLICT_RESOLVED":"VALID";row.put("cleaning_status",status);
      String note=conflict?"钻井日志与钻时数据同测深值冲突，按钻井日志优先；":"多来源按测深就近匹配；";if("SLIDING".equals(drillingMode))note+="滑动钻进转速按L记录";else if("COMPOSITE".equals(drillingMode))note+="复合钻进保留转速";else note+="未识别钻进方式";if("MISSING_ATTITUDE".equals(status))note+="；井斜角或方位角缺失";if("MISSING_GEOMETRY".equals(status))note+="；北坐标、东坐标或垂深缺失";row.put("cleaning_note",note);result.add(row);
    }
    var sources=new LinkedHashMap<String,Object>();sources.put("survey_version_id",actual);sources.put("bha",bha.size());sources.put("mud_performance",mud.size());sources.put("drilling_logs",logs.size());sources.put("formations",formations.size());sources.put("drilling_time",drillingTime.size());sources.put("motors",motors.size());
    var response=new LinkedHashMap<String,Object>();response.put("version_id",Objects.toString(actual,""));response.put("interval_m",1);response.put("interpolation","MINIMUM_CURVATURE");response.put("rows",result);response.put("total",result.size());response.put("status","READY");response.put("sources",sources);return response;
  }
}
