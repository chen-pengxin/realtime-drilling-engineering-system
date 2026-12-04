package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.io.ByteArrayInputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.*;
import java.util.zip.InflaterInputStream;
import org.junit.jupiter.api.Test;

class CollisionGeometryWireTest {
  @Test void packedCoordinatesHaveExactPythonCompatibleValuesAndLeaveInputUntouched() throws Exception {
    var rows=new ArrayList<Map<String,Object>>();
    for(int i=0;i<100;i++)rows.add(Map.of("md",i*.1,"inclination",i*.5,"azimuth",359.5,
        "north",6478559.613-i,"east",435052.248,"tvd",-12.5+i));
    var original=Map.<String,Object>of("canonical_coordinates",true,"stations",rows,"survey_version_id",123L);
    var wire=CollisionGeometryWire.neighbor(original,false);
    assertFalse(wire.containsKey("stations"));assertSame(rows,original.get("stations"));
    byte[] raw;
    try(var input=new InflaterInputStream(new ByteArrayInputStream(Base64.getDecoder().decode((String)wire.get("geometry_f64le_zlib"))))){raw=input.readAllBytes();}
    assertEquals(100*48,raw.length);
    var buffer=ByteBuffer.wrap(raw).order(ByteOrder.LITTLE_ENDIAN);
    for(var row:rows)for(String col:List.of("md","inclination","azimuth","north","east","tvd"))assertEquals(((Number)row.get(col)).doubleValue(),buffer.getDouble());
    var hit=CollisionGeometryWire.neighbor(original,true);
    assertFalse(hit.containsKey("stations"));assertFalse(hit.containsKey("geometry_f64le_zlib"));
    assertEquals(123L,hit.get("survey_version_id"));
  }
}
