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
  @Test void planningUsesTheSameLosslessGeometryAndExcludesOnlyInternalAuditKeys(){
    var rows=new ArrayList<Map<String,Object>>();for(int i=0;i<40;i++)rows.add(Map.of("md",i,"inclination",20,"azimuth",30,"north",i*.2,"east",i*.1,"tvd",i*.9));
    var obstacle=Map.<String,Object>of("stations",rows,"canonical_coordinates",true,"survey_version_id",20);
    var request=Map.of("obstacles",List.of(obstacle),"target",Map.of("north",10),"_center_execution_id",1);
    var wire=NativeEngineSupport.planningWire(request);
    assertFalse(wire.containsKey("_center_execution_id"));assertEquals(request.get("target"),wire.get("target"));
    var packed=(Map<?,?>)((List<?>)wire.get("obstacles")).get(0);assertNotNull(packed.get("geometry_f64le_zlib"));assertFalse(packed.containsKey("stations"));assertSame(rows,obstacle.get("stations"));
  }
  @Test void absoluteGeometryIsSharedAcrossReferenceWellheadsButNotAcrossFramesOrVersions(){
    var frame=new HashMap<String,Object>(Map.of("north_reference","GRID_NORTH","crs","EPSG:32650","meridian_convergence",0.,"origin_north",2500000.,"origin_east",500000.));
    var row=new HashMap<String,Object>(Map.of("survey_version_id",123L,"canonical_coordinates",true,"origin_north",2500000.,"origin_east",500000.,"origin_tvd",0.,"uncertainty",Map.of("calculation_frame",frame)));
    var key=NativeEngineSupport.collisionGeometryKey(row);
    frame.put("origin_north",2600000.);assertEquals(key,NativeEngineSupport.collisionGeometryKey(row));
    frame.put("meridian_convergence",1.);assertNotEquals(key,NativeEngineSupport.collisionGeometryKey(row));
    frame.put("meridian_convergence",0.);row.put("survey_version_id",124L);assertNotEquals(key,NativeEngineSupport.collisionGeometryKey(row));
    row.put("survey_version_id",123L);frame.remove("meridian_convergence");key=NativeEngineSupport.collisionGeometryKey(row);
    frame.put("origin_north",2700000.);assertNotEquals(key,NativeEngineSupport.collisionGeometryKey(row));
  }
}
