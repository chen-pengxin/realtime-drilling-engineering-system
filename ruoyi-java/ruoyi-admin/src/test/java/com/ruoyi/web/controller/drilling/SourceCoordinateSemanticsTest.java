package com.ruoyi.web.controller.drilling;
import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
class SourceCoordinateSemanticsTest {
 @Test void rawAttitudesAtSurfaceUseWellheadWithoutChangingExplicitStations(){
  var ref=new HashMap<String,Object>(Map.of("wellhead_north",4219396d,"wellhead_east",385970d,"origin_north",0d,"origin_east",0d));
  SourceCoordinateSemantics.firstPointOrigin(ref,Map.of("md",0,"inclination",0,"azimuth",47),false);
  assertEquals(4219396d,ref.get("origin_north"));assertEquals(385970d,ref.get("origin_east"));
  var explicit=new HashMap<String,Object>(Map.of("wellhead_north",4219396d,"wellhead_east",385970d));
  SourceCoordinateSemantics.firstPointOrigin(explicit,Map.of("md",300,"north",4219400d,"east",385980d,"tvd",300),false);
  assertEquals(4219400d,explicit.get("origin_north"));assertEquals(385980d,explicit.get("origin_east"));
  var below=new HashMap<String,Object>(Map.of("wellhead_north",4219396d,"wellhead_east",385970d));
  SourceCoordinateSemantics.firstPointOrigin(below,Map.of("md",300),false);
  assertFalse(below.containsKey("origin_north"));
  ref.put("origin_north",4219400d);
  SourceCoordinateSemantics.firstPointOrigin(ref,Map.of("md",0),false);
  assertEquals(4219400d,ref.get("origin_north"));
  var feet=new HashMap<String,Object>(Map.of("wellhead_north",3048d,"wellhead_east",6096d,"length_unit","ft"));
  SourceCoordinateSemantics.firstPointOrigin(feet,Map.of("md",0),false);
  assertEquals(10000d,feet.get("origin_north"));assertEquals(20000d,feet.get("origin_east"));
 }
 @Test void mixedResurveyAndNewDrillingNeverReplaceTheFullHistory(){
  assertEquals("FULL",SourceCoordinateSemantics.importMode(0,1800,0,1204.8));
  assertEquals("INCREMENTAL",SourceCoordinateSemantics.importMode(1204.8,1800,0,1204.8));
  assertEquals("RESURVEY",SourceCoordinateSemantics.importMode(1185.6,1204.8,0,1204.8));
  assertEquals("RESURVEY_APPEND",SourceCoordinateSemantics.importMode(1185.6,1800,0,1204.8));
 }
 @Test void absoluteCoordinatesNeverReceiveWellheadTwice(){
  assertFalse(SourceCoordinateSemantics.offsets(Map.of("coordinates_are_offsets",false),"北坐标N 东坐标E"));
  assertFalse(SourceCoordinateSemantics.offsets(Map.of("coordinate_datum_name","模拟平面坐标 网格北 N/E为绝对坐标"),"北坐标N 东坐标E"));
  assertTrue(SourceCoordinateSemantics.offsets(Map.of(),"北坐标N 东坐标E"));
  assertTrue(SourceCoordinateSemantics.offsets(Map.of("coordinates_are_offsets",true),"North East"));
 }
 @Test void explicitLocalFrameAndWellheadDatumAreUsableButNamedDatumAloneIsNot(){
  var ref=new HashMap<String,Object>(Map.of("origin_north",1000000,"origin_east",999997,"coordinate_system","LOCAL_ENU","local_frame_id","declared-grid","local_frame_explicit",true,"depth_datum","WELLHEAD","depth_datum_elevation_m",0));
  var rows=List.<Map<String,Object>>of(Map.of("md",0,"inclination",0,"azimuth",0,"north",1000000,"east",999997,"tvd",0),Map.of("md",1,"inclination",0,"azimuth",0,"north",1000000,"east",999997,"tvd",1));
  assertEquals("READY",SourceRegistryController.referenceStatus(ref,rows));
  ref.remove("local_frame_explicit");assertNotEquals("READY",SourceRegistryController.referenceStatus(ref,rows));
 }
 @Test void southNorthEastWestOffsetsUseWellheadAsOriginEvenWithParserZeroDefault(){
  var ref=new HashMap<String,Object>(Map.of("wellhead_north",4000000d,"wellhead_east",500000d,"origin_north",0d,"origin_east",0d));
  SourceCoordinateSemantics.firstPointOrigin(ref,Map.of("md",0,"tvd",0,"offset_north",2d,"offset_east",-3d),true);
  assertEquals(4000002d,ref.get("origin_north"));assertEquals(499997d,ref.get("origin_east"));
  assertTrue(SourceCoordinateSemantics.offsets(Map.of(),"南北(m) 东西(m)"));
 }
 @Test void displacementReportEnglishAxesFollowTheSameRuleAsChineseAxes(){
  assertTrue(SourceCoordinateSemantics.offsets(Map.of(),"总位移 E坐标 N坐标"));
  assertFalse(SourceCoordinateSemantics.offsets(Map.of("coordinates_are_offsets",false),"总位移 E坐标 N坐标"));
  assertFalse(SourceCoordinateSemantics.offsets(Map.of("coordinate_datum_name","N/E为绝对坐标"),"总位移 E坐标 N坐标"));
  assertFalse(SourceCoordinateSemantics.offsets(Map.of(),"E坐标 N坐标"));
 }
}
