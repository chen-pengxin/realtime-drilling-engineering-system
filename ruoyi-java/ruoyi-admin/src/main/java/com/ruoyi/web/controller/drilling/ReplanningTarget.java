package com.ruoyi.web.controller.drilling;

import java.util.*;

/** Select the nearest constrained target still ahead of measured progress. */
final class ReplanningTarget {
  private static final List<String> AXES=List.of("north","east","tvd");
  private ReplanningTarget() {}
  static boolean constrained(Map<String,Object> row){
    for(var key:List.of("requires_constraint","constraint_enabled","is_constrained","constrained")){
      Object value=row.get(key);if(Boolean.FALSE.equals(value)||value instanceof Number n&&n.doubleValue()==0)return false;
    }
    String text=Objects.toString(row.get("target_name"),"")+Objects.toString(row.get("name"),"")+Objects.toString(row.get("remark"),"");
    return !java.util.regex.Pattern.compile("终止点|水平段终点|不约束|无需约束|不参与.*约束").matcher(text).find();
  }
  private static Double number(Object value){try{if(value==null||value.toString().isBlank())return null;double v=Double.parseDouble(value.toString());return Double.isFinite(v)?v:null;}catch(NumberFormatException e){return null;}}
  private static double[] point(Map<String,Object> row){
    if(row==null)return null;
    double[] p=new double[3];for(int i=0;i<3;i++){Double v=number(row.get(AXES.get(i)));if(v==null)return null;p[i]=v;}return p;
  }
  private static double distance(Map<String,Object> a,Map<String,Object> b){double[] x=point(a),y=point(b);return Math.sqrt(Math.pow(x[0]-y[0],2)+Math.pow(x[1]-y[1],2)+Math.pow(x[2]-y[2],2));}
  static Double progress(Map<String,Object> current,List<Map<String,Object>> stations){
    double[] p=point(current);Double md=null;double best=Double.POSITIVE_INFINITY;
    for(int i=1;i<stations.size();i++){
      var before=stations.get(i-1);var after=stations.get(i);double[] a=point(before),b=point(after);
      if(p==null||a==null||b==null||number(before.get("md"))==null||number(after.get("md"))==null)continue;
      double vv=0,dv=0;for(int j=0;j<3;j++){double v=b[j]-a[j];vv+=v*v;dv+=(p[j]-a[j])*v;}
      double t=vv==0?0:Math.max(0,Math.min(1,dv/vv)),error=0;
      for(int j=0;j<3;j++)error+=Math.pow(p[j]-a[j]-t*(b[j]-a[j]),2);
      if(error<best-1e-8){best=error;md=number(before.get("md"))+t*(number(after.get("md"))-number(before.get("md")));}
    }return md;
  }
  static Map<String,Object> manualStation(Object requestedMd,Map<String,Object> actualEnd,List<Map<String,Object>> design){
    Double md=number(requestedMd);
    Double drilled=design.isEmpty()?null:actualEnd==null?number(design.get(0).get("md")):progress(actualEnd,design);
    if(md==null||drilled==null||md<=drilled+1e-6)
      throw new IllegalArgumentException("所选设计测点必须位于当前钻进位置前方");
    return design.stream().filter(row->Objects.equals(md,number(row.get("md")))&&point(row)!=null&&number(row.get("inclination"))!=null&&number(row.get("azimuth"))!=null)
        .findFirst().orElseThrow(()->new IllegalArgumentException("所选测点不属于当前原始设计轨迹"));
  }
  static Map<String,Object> select(Map<String,Object> current,List<Map<String,Object>> design,List<Map<String,Object>> targets){
    if(point(current)==null)return Map.of();
    var stations=new ArrayList<>(design);stations.sort(Comparator.comparingDouble(row->Optional.ofNullable(number(row.get("md"))).orElse(0.)));
    Double projected=progress(current,stations);double drilled=projected!=null?projected:Optional.ofNullable(number(current.get("md"))).orElse(0.);
    var rows=new ArrayList<>(targets);
    if(rows.isEmpty())for(var row:stations)if(Objects.toString(row.get("remark"),Objects.toString(row.get("source_label"),"")).contains("靶"))rows.add(row);
    if(rows.isEmpty()&&!stations.isEmpty()){var last=new LinkedHashMap<>(stations.get(stations.size()-1));last.putIfAbsent("target_name","设计终点");rows.add(last);}
    Map<String,Object> selected=Map.of();double nearest=Double.POSITIVE_INFINITY;
    for(var raw:rows){
      var geometry=SourceRegistryController.obj(raw.get("geometry"));
      if(!constrained(raw)||!constrained(geometry))continue;
      var row=new LinkedHashMap<>(geometry);row.putAll(raw);
      if(point(row)==null||!constrained(row))continue;
      Double md=number(row.get("md"));if(md==null)md=progress(row,stations);
      if(md!=null&&md<=drilled+1e-6)continue;
      double distance=distance(current,row);
      Double selectedMd=number(selected.get("target_design_md"));
      if(distance>nearest||distance==nearest&&(md==null||selectedMd!=null&&md>=selectedMd))continue;
      var selectedPoint=new LinkedHashMap<String,Object>();
      if(md!=null){double best=Double.POSITIVE_INFINITY;for(var station:stations){Double value=number(station.get("md"));if(value!=null&&Math.abs(value-md)<best){best=Math.abs(value-md);selectedPoint.clear();selectedPoint.putAll(station);}}}
      selectedPoint.putAll(row);selectedPoint.put("target_design_md",md);selectedPoint.put("progress_md",drilled);selectedPoint.put("distance_m",distance);
      selected=selectedPoint;nearest=distance;
    }return selected;
  }
}
