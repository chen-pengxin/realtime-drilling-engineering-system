package com.ruoyi.web.controller.drilling;
import java.util.*;
/** Explicit source-frame evidence takes priority over ambiguous N/E headings. */
final class SourceCoordinateSemantics {
 private SourceCoordinateSemantics(){}
 static boolean offsets(Map<String,Object> reference,String headers){
  if(reference.get("coordinates_are_offsets") instanceof Boolean value)return value;
  String datum=Objects.toString(reference.get("coordinate_datum_name"),"")+" "+Objects.toString(reference.get("coordinate_system_text"),"");
  if(datum.matches("(?is).*(绝对坐标|absolute\\s+coordinates?).*"))return false;
  if(datum.matches("(?is).*(相对坐标|relative\\s+coordinates?|offset\\s+coordinates?).*"))return true;
  if(headers.matches("(?is).*(总位移|闭合距).*")){
   String compact=headers.replaceAll("\\s+","").toUpperCase(Locale.ROOT);
   if(compact.contains("N坐标")&&compact.contains("E坐标"))return true;
  }
  return headers.matches("(?s).*(北坐标|东坐标|北位移|东位移|南北|东西|offset_north|offset_east|（N）值|（E）值).*");
 }
 static void firstPointOrigin(Map<String,Object> reference,Map<String,Object> first,boolean offsets){
  for(String axis:List.of("north","east","tvd","md")){
   Object value=first.get(axis);
   if(value==null&&offsets&&Set.of("north","east").contains(axis))value=first.get("offset_"+axis);
   if(value==null)continue;
   if(offsets&&Set.of("north","east").contains(axis)&&reference.get("wellhead_"+axis) instanceof Number anchor)
    reference.put("origin_"+axis,((Number)value).doubleValue()+anchor.doubleValue());
   else reference.putIfAbsent("origin_"+axis,value);
  }
 }
}
