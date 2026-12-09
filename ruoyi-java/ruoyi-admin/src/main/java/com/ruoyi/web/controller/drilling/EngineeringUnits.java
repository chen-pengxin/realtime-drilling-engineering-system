package com.ruoyi.web.controller.drilling;

import java.util.*;

/** Display preferences do not change the units of stored engineering quantities. */
final class EngineeringUnits {
  static final Set<String> RATES=Set.of("dogleg","build_rate","turn_rate");
  private static final Set<String> LENGTH=Set.of("md","tvd","north","east","northing","easting","offset_north","offset_east","offset_n","offset_e","closure_distance","horizontal_length","total_displacement","vertical_section","apparent_horizontal_length","elevation","radius","kelly_height","kelly_bushing_elevation_m","design_depth_m","design_tvd_m","actual_depth_m","actual_tvd_m","well_bottom_north","well_bottom_east","wellhead_elevation_m","water_depth_m","depth_datum_elevation_m","from_md","to_md","offset","vertical_offset","longitudinal_offset","lateral_offset","longitudinal_tolerance_m","lateral_tolerance_m","vertical_tolerance_m");
  private static final Set<String> ANGLES=Set.of("inclination","azimuth","true_azimuth","total_azimuth","closure_azimuth","magnetic_declination","meridian_convergence","target_azimuth","dip_angle","dip_direction","declination","toolface","dogleg_angle","axis_azimuth_deg","ellipse_azimuth");
  static double interval(Map<String,Object> defaults){
    var units=defaults.get("quantityUnits") instanceof Map<?,?> map?map:Map.of();
    Object raw=units.get("doglegIntervalM");double n=raw==null?30:Double.parseDouble(raw.toString());
    if(!Double.isFinite(n)||n<=0||n>10000)throw new IllegalArgumentException("狗腿度显示基长须大于0且不超过10000m");
    return n;
  }
  static String unit(String key,double interval){
    if(LENGTH.contains(key)||key.endsWith("_error")||key.endsWith("_bias"))return "m";
    if(ANGLES.contains(key))return "°";
    if(RATES.contains(key))return "°/"+String.format(Locale.ROOT,"%s",interval==Math.rint(interval)?Long.toString((long)interval):Double.toString(interval))+"m";
    return Map.ofEntries(Map.entry("curvature","rad/m"),Map.entry("rpm","r/min"),Map.entry("wob","kN"),Map.entry("rop","m/h"),Map.entry("flow_rate","L/s"),Map.entry("pressure","MPa"),Map.entry("standpipe_pressure","MPa"),Map.entry("temperature","℃"),Map.entry("gamma","API"),Map.entry("resistivity","Ω·m"),Map.entry("elapsed_time_s","s"),Map.entry("field_strength","nT"),Map.entry("total_gravity","m/s²"),Map.entry("total_magnetic","nT")).getOrDefault(key,key.startsWith("gravity_")?"m/s²":key.startsWith("magnetic_")?"nT":"—");
  }
  static Map<String,Object> sourceRow(Map<String,Object> original,Map<String,Object> reference){
    var row=new LinkedHashMap<String,Object>(original);
    var units=SourceRegistryController.obj(reference.get("field_units"));
    var canonicalUnits=new LinkedHashMap<String,Object>();
    for(var entry:units.entrySet())if(row.get(entry.getKey()) instanceof Number n){
      String key=entry.getKey(),u=entry.getValue().toString();String dimension=QuantityUnitPolicy.dimension(key);
      if(dimension!=null){try{row.put(key,QuantityUnitPolicy.convert(n.doubleValue(),dimension,u,QuantityUnitPolicy.CANONICAL.get(dimension),Map.of()));canonicalUnits.put(key,QuantityUnitPolicy.CANONICAL.get(dimension));}catch(IllegalArgumentException error){row.remove(key);}}
      else canonicalUnits.put(key,u);

    }
    // Ordinary Chinese survey N/E columns are wellhead offsets. Only an
    // explicitly projected source with a declared wellhead can be translated.
    boolean projected=!Boolean.TRUE.equals(reference.get("coordinates_are_offsets"))&&(Boolean.FALSE.equals(reference.get("coordinates_are_offsets"))||row.containsKey("northing")||row.containsKey("easting")||row.containsKey("offset_n")||row.containsKey("offset_e"));
    if(projected){
      var evidence=new LinkedHashMap<String,Object>();
      for(String[] axis:new String[][]{{"north","northing","wellhead_north"},{"east","easting","wellhead_east"}}){
        Object value=row.getOrDefault(axis[1],row.get(axis[0]));if(value!=null)evidence.put(axis[1],value);
        if(value instanceof Number n&&reference.get(axis[2]) instanceof Number origin)row.put(axis[0],n.doubleValue()-origin.doubleValue()*("ft".equals(reference.get("length_unit"))?.3048:1.));
        else if(Objects.equals(row.get(axis[0]),value))row.remove(axis[0]);
      }
      if(!evidence.isEmpty())row.put("_source_coordinates",evidence);
    }
    row.remove("northing");row.remove("easting");
    row.put("_units",canonicalUnits);row.put("_source_units",SourceRegistryController.obj(reference.get("source_units")));
    return row;
  }
  static String baseLabel(String label){return label.replaceFirst("（[^）]+）$","");}
  private EngineeringUnits(){}
}
