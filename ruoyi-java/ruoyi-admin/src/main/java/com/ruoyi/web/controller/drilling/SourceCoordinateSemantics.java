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
  return headers.matches("(?s).*(北坐标|东坐标|北位移|东位移|南北位移|东西位移|（N）值|（E）值).*");
 }
}
