package com.ruoyi.web.controller.drilling;

import java.util.*;

final class EngineeringEquipmentData {
  static final Set<String> GROUPS=Set.of("formations","bha_runs","stabilizers","motors","bits","drilling_time","mud_performance","drilling_logs","borehole_diameters");
  static List<Map<String,Object>> validate(String group,Object value){
    if(!GROUPS.contains(group))throw new IllegalArgumentException("未知工程数据类别");
    if(!(value instanceof List<?> list)||list.size()>100000)throw new IllegalArgumentException("工程数据必须为表格，最多100000行");
    var result=new ArrayList<Map<String,Object>>();
    for(Object item:list){
      var row=EngineeringFieldNames.normalizeEngineering(group,SourceRegistryController.obj(item));
      for(var entry:row.entrySet())if(entry.getValue() instanceof Number n&&!Double.isFinite(n.doubleValue()))throw new IllegalArgumentException("工程数据不能包含无效数值");
      if(Set.of("bha_runs","stabilizers","motors","bits").contains(group)){
        Object role=row.getOrDefault("data_role","ACTUAL");String normalizedRole=Objects.toString(role).trim().toUpperCase(Locale.ROOT);if(!Set.of("DESIGN","ACTUAL").contains(normalizedRole))throw new IllegalArgumentException("钻具参数阶段只能是设计阶段或实钻阶段");row.put("data_role",normalizedRole);
        Double from=optional(row.get("from_md"),"使用井段起点"),to=optional(row.get("to_md"),"使用井段终点");
        if(from!=null&&from<0||to!=null&&to<0||from!=null&&to!=null&&to<=from)throw new IllegalArgumentException("使用井段终点必须大于起点，起点不能小于0");
      }
      if("drilling_logs".equals(group)){
        Object mode=row.get("drilling_mode");
        if(mode!=null&&!Set.of("SLIDING","COMPOSITE").contains(Objects.toString(mode).trim().toUpperCase(Locale.ROOT)))throw new IllegalArgumentException("钻井日志的钻进方式只能是滑动钻进或复合钻进");
        if(mode!=null)row.put("drilling_mode",Objects.toString(mode).trim().toUpperCase(Locale.ROOT));
      }
      if("bha_runs".equals(group)){
        if(row.get("sensor_offset_m")!=null){double offset=number(row.get("sensor_offset_m"),"测斜传感器距钻头距离");if(offset<3||offset>30)throw new IllegalArgumentException("当前姿态模型支持3～30 m的传感器距钻头距离");}
        if(!(row.get("components") instanceof List<?> parts))row.put("components",List.of());
        else for(Object part:parts){var p=SourceRegistryController.obj(part);if(p.get("length_m")!=null&&number(p.get("length_m"),"钻具长度")<0)throw new IllegalArgumentException("钻具长度不能小于0");}
      }
      if("motors".equals(group)&&row.get("bend_angle_deg")!=null){double bend=number(row.get("bend_angle_deg"),"弯角");if(bend<0||bend>5)throw new IllegalArgumentException("弯角应在0～5°范围内");}
      result.add(row);
    }
    if("borehole_diameters".equals(group)){
      var depths=new HashSet<Double>();
      for(var row:result){
        double md=number(row.get("md"),"测深"),diameter=number(row.get("hole_diameter_m"),"实测井径");
        if(md<0||diameter<=0||!depths.add(md==0?0.:md))throw new IllegalArgumentException("测深须非负且不重复，实测井径须大于0");
        row.put("md",md);row.put("hole_diameter_m",diameter);
        var bit=optional(row.get("bit_diameter_m"),"钻头直径");
        if(bit!=null){if(bit<=0)throw new IllegalArgumentException("钻头直径须大于0");row.put("bit_diameter_m",bit);}
      }
      result.sort(Comparator.comparingDouble(row->(double)row.get("md")));
    }
    if("bha_runs".equals(group)){
      var ordered=new ArrayList<>(result.stream().filter(r->r.get("from_md")!=null&&r.get("to_md")!=null&&!"DESIGN".equals(r.get("data_role"))).toList());ordered.sort(Comparator.comparingDouble(r->number(r.get("from_md"),"起点")));
      for(int i=1;i<ordered.size();i++)if(number(ordered.get(i).get("from_md"),"起点")<number(ordered.get(i-1).get("to_md"),"终点"))throw new IllegalArgumentException("钻具组合使用井段不能重叠");
    }
    return result;
  }
  private static Double optional(Object value,String name){return value==null||value.toString().isBlank()?null:number(value,name);}
  static double number(Object value,String name){try{double x=Double.parseDouble(Objects.toString(value,""));if(Double.isFinite(x))return x;}catch(Exception ignored){}throw new IllegalArgumentException(name+"必须为有效数值");}
  /** Resolves the sensor offset from the BHA runs kept in drilling_bha_run. */
  static Map<String,Object> effectivePrediction(org.springframework.jdbc.core.JdbcTemplate db,Object bore,Map<String,Object> settings,double currentMd){
    if("MANUAL".equals(settings.get("sensorOffsetSource")))return new LinkedHashMap<>(settings);
    return effectivePrediction(settings,EngineeringBusinessStore.rows(db,bore,"bha_runs"),currentMd);
  }
  static Map<String,Object> effectivePrediction(Map<String,Object> settings,List<?> rows,double currentMd){
    var result=new LinkedHashMap<>(settings);
    if("MANUAL".equals(settings.get("sensorOffsetSource")))return result;
    if(rows!=null){
      Map<String,Object> active=null;
      for(Object item:rows){var row=SourceRegistryController.obj(item);String role=Objects.toString(row.get("data_role"),"").trim().toUpperCase(Locale.ROOT);if(EngineeringEquipmentMerge.conflicted(row)||(!role.isBlank()&&!"ACTUAL".equals(role))||row.get("from_md")==null||row.get("to_md")==null)continue;double start=number(row.get("from_md"),"使用井段起点"),end=number(row.get("to_md"),"使用井段终点");if(!EngineeringEquipmentMerge.conflicted(row)&&currentMd>=start&&currentMd<=end&&(active==null||start>number(active.get("from_md"),"使用井段起点")))active=row;}
      if(active!=null&&active.get("sensor_offset_m")!=null){result.put("sensorOffsetM",number(active.get("sensor_offset_m"),"测斜传感器距钻头距离"));result.put("sensorOffsetBha",active.getOrDefault("combination_no",""));}
    }
    return result;
  }
}
