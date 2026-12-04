package com.ruoyi.web.controller.drilling;

import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.*;
import java.util.zip.Deflater;
import java.util.zip.DeflaterOutputStream;

/** Lossless internal transport for server-bound, canonical neighbor coordinates. */
final class CollisionGeometryWire {
  private CollisionGeometryWire() {}

  static Map<String,Object> neighbor(Map<String,Object> original,boolean omitStations) {
    var wire=new LinkedHashMap<>(original);
    if(omitStations){wire.remove("stations");return wire;}
    var rows=AutomationInputs.rows(original.get("stations"));
    if(!Boolean.TRUE.equals(original.get("canonical_coordinates"))||rows.size()<32||rows.size()>200_000)return wire;
    var values=ByteBuffer.allocate(Math.multiplyExact(rows.size(),48)).order(ByteOrder.LITTLE_ENDIAN);
    for(var row:rows)for(String column:List.of("md","inclination","azimuth","north","east","tvd")) {
      double value=((Number)row.get(column)).doubleValue();
      if(!Double.isFinite(value))throw new IllegalArgumentException("邻井归算坐标必须是有限数");
      values.putDouble(value);
    }
    var deflater=new Deflater(1);
    try {
      var bytes=new ByteArrayOutputStream();
      try(var compressed=new DeflaterOutputStream(bytes,deflater)){compressed.write(values.array());}
      wire.remove("stations");
      wire.put("geometry_f64le_zlib",Base64.getEncoder().encodeToString(bytes.toByteArray()));
      return wire;
    } catch(java.io.IOException error){throw new IllegalStateException("邻井轨迹编码失败",error);}
    finally {deflater.end();}
  }
}
