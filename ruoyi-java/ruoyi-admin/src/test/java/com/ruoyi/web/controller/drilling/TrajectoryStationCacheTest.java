package com.ruoyi.web.controller.drilling;
import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;

class TrajectoryStationCacheTest {
  private List<Map<String,Object>> rows(int count) {
    var rows=new ArrayList<Map<String,Object>>();for(int i=0;i<count;i++)rows.add(new HashMap<>(Map.of("md",i,"north",i,"east",0,"tvd",i,"inclination",0,"azimuth",0,"unused_document","not retained")));return rows;
  }
  @Test void repeatedVersionsStayWithinBothLimitsAndCannotMutateCachedCoordinates() {
    var cache=new TrajectoryStationCache(3,100);
    for(int i=0;i<10000;i++) {cache.put("v"+i,rows(40));assertTrue(cache.stationCount()<=100);assertTrue(cache.size()<=3);}
    assertNull(cache.get("v0"));assertNotNull(cache.get("v9999"));
    var a=cache.get("v9999");assertFalse(a.get(0).containsKey("unused_document"));a.get(0).put("north",999);a.clear();
    assertEquals(0.,cache.get("v9999").get(0).get("north"));
    assertThrows(UnsupportedOperationException.class,()->cache.readOnly("v9999").get(0).put("north",999));
    assertThrows(UnsupportedOperationException.class,()->cache.readOnly("v9999").clear());
    cache.put("v9999",rows(10));assertEquals(50,cache.stationCount());
    cache.put("oversized",rows(101));assertNull(cache.get("oversized"));assertEquals(50,cache.stationCount());
  }
  @Test void frameKeyIgnoresSourceDocumentAndChangesWithCrsDatumOrGrid() {
    var source=new HashMap<String,Object>(Map.of("crs","EPSG:32631","depth_datum_elevation_m",25,"meridian_convergence",0));
    var frame=TrajectoryInputSupport.calculationFrame(source);
    source.put("source_document",List.of("a large original table"));assertEquals(frame,TrajectoryInputSupport.calculationFrame(source));
    for(String key:List.of("crs","depth_datum_elevation_m","meridian_convergence","local_frame_id")) {
      var altered=new HashMap<>(source);altered.put(key,"changed");assertNotEquals(frame,TrajectoryInputSupport.calculationFrame(altered));
    }
  }
  @Test void explicitConvergenceAllowsSharedAbsoluteFrameAcrossWellheads(){
    var a=new HashMap<String,Object>(Map.of("crs","EPSG:32650","meridian_convergence",0.,"origin_north",9_000_000.,"origin_east",9_000_000.));
    var b=new HashMap<>(a);b.put("origin_north",9_000_010.);
    assertEquals(TrajectoryInputSupport.calculationFrame(a),TrajectoryInputSupport.calculationFrame(b));
    a.remove("meridian_convergence");b.remove("meridian_convergence");
    assertNotEquals(TrajectoryInputSupport.calculationFrame(a),TrajectoryInputSupport.calculationFrame(b));
  }

  @Test void oversizedGeometryRemainsImmutableAndCompleteWithoutEnteringSharedCache(){
    var cache=new TrajectoryStationCache(1,2);cache.put("kept",rows(2));
    var input=rows(5000);input.get(1).remove("north");
    var retained=cache.put("large",input);input.clear();
    assertEquals(5000,retained.size());assertEquals(4999.,retained.get(4999).get("md"));assertNull(retained.get(1).get("north"));
    assertThrows(UnsupportedOperationException.class,()->retained.remove(0));
    assertThrows(UnsupportedOperationException.class,()->retained.get(0).put("md",3));
    assertNull(cache.readOnly("large"));assertEquals(2,cache.stationCount());assertNotNull(cache.readOnly("kept"));
  }

}
