package com.ruoyi.web.controller.drilling;

import java.util.*;

/** Engineering target parameters; legacy N/E box bounds stay inside the adapter. */
final class TargetRegions {
  static Map<String,Object> zone(Object rawType,Map<String,Object> geometry,Map<String,Object> tolerance){
    var shape=new LinkedHashMap<String,Object>(geometry);
    shape.putAll(SourceRegistryController.obj(geometry.get("geometry")));
    if(geometry.get("shape") instanceof Map<?,?> map)shape.putAll(SourceRegistryController.obj(map));
    String type=Objects.toString(shape.getOrDefault("type",geometry.getOrDefault("shape",rawType)),"").toUpperCase(Locale.ROOT);
    if(type.contains("POINT")||type.contains("无约束"))type="CIRCLE";
    var out=new LinkedHashMap<String,Object>();for(String key:List.of("north","east","tvd"))if(geometry.get(key)!=null)out.put(key,geometry.get(key));
    if(type.contains("RECT")||type.contains("矩形")){
      out.put("kind","RECTANGLE");
      for(String[] axis:new String[][]{{"lateral_tolerance_m","width_m","width"},{"vertical_tolerance_m","height_m","height"}}){
        Object value=shape.get(axis[0]);if(value==null)value=tolerance.get(axis[0]);
        if(value==null){Object full=shape.getOrDefault(axis[1],shape.get(axis[2]));if(full!=null)value=number(full)/2;}
        if(value==null||number(value)<=0)return Map.of();out.put(axis[0],number(value));
      }
      out.put("target_plane_inclination_deg",shape.getOrDefault("target_plane_inclination_deg",90));
      out.put("target_plane_azimuth_deg",shape.getOrDefault("target_plane_azimuth_deg",shape.getOrDefault("axis_azimuth_deg",0)));
      return out;
    }
    if(type.contains("BOX")||type.contains("RECT")||type.contains("盒")||type.contains("长方体")){
      out.put("kind","BOX");
      for(String[] axis:new String[][]{{"longitudinal_tolerance_m","length_m","length"},{"lateral_tolerance_m","width_m","width"},{"vertical_tolerance_m","height_m","height"}}){
        Object value=shape.get(axis[0]);if(value==null)value=tolerance.get(axis[0]);if(value==null){Object full=shape.getOrDefault(axis[1],shape.get(axis[2]));if(full!=null)value=number(full)/2;}
        if(value==null||number(value)<=0)return Map.of();out.put(axis[0],number(value));
      }
      out.put("axis_azimuth_deg",shape.getOrDefault("axis_azimuth_deg",0));return out;
    }
    Object radius=shape.getOrDefault("radius_m",shape.getOrDefault("radius",tolerance.get("radius")));
    if(radius==null&&Objects.toString(rawType,"").toUpperCase(Locale.ROOT).contains("POINT"))radius=tolerance.getOrDefault("tolerance_north",0.5);
    if(radius==null||number(radius)<=0)return Map.of();
    out.put("radius_m",number(radius));
    out.put("kind",type.contains("CIRCLE")||type.contains("圆")&&!type.contains("球")?"CIRCLE":"SPHERE");
    for(String key:List.of("dip_angle","dip_direction"))out.put(key,shape.getOrDefault(key,0));
    return out;
  }
  static void validate(String type,Map<String,Object> geometry,Map<String,Object> tolerance){
    if(!Set.of("CIRCLE","SPHERE","BOX","RECTANGLE").contains(type))throw new IllegalArgumentException("靶区类型仅支持圆形靶窗、球形靶体、矩形靶窗或盒体靶");
    for(String key:List.of("north","east","tvd")){if(geometry.get(key)==null)throw new IllegalArgumentException("请填写靶心北坐标、东坐标及垂深");number(geometry.get(key));}
    var zone=zone(type,geometry,tolerance);if(zone.isEmpty())throw new IllegalArgumentException("请填写有效的靶区尺寸");
    if(!type.equals(zone.get("kind")))throw new IllegalArgumentException("靶区形状与几何参数不一致，请核对后保存");
    for(String key:List.of("axis_azimuth_deg","dip_angle","dip_direction","plane_tolerance_m","target_plane_inclination_deg","target_plane_azimuth_deg"))if(zone.get(key)!=null)number(zone.get(key));
    if(zone.get("dip_angle")!=null&&(number(zone.get("dip_angle"))<0||number(zone.get("dip_angle"))>90))throw new IllegalArgumentException("靶面倾角须为0～90°");
    if(zone.get("target_plane_inclination_deg")!=null&&(number(zone.get("target_plane_inclination_deg"))<0||number(zone.get("target_plane_inclination_deg"))>180))throw new IllegalArgumentException("矩形靶面法线井斜须为0～180°");
    if(zone.get("plane_tolerance_m")!=null&&number(zone.get("plane_tolerance_m"))<=0)throw new IllegalArgumentException("靶面数值判定误差限必须大于0");
  }
  private static double number(Object raw){double n=Double.parseDouble(raw.toString());if(!Double.isFinite(n))throw new IllegalArgumentException("靶区参数必须是有限数值");return n;}
  private TargetRegions(){}
}
