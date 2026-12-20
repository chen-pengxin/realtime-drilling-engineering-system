package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class TrajectoryReferenceFramesTest {
  static Map<String,Object> projected(String crs,double height){return Map.of("crs",crs,"depth_datum_elevation_m",height,"reference_status","READY");}

  @Test void aLocalTestCaseCannotBeMixedWithProjectedBusinessData(){
    var local=Map.<String,Object>of("crs","","local_frame_id","TEST_B","depth_datum_elevation_m",0);
    assertNotNull(TrajectoryReferenceFrames.incompatibility(local,projected("EPSG:23031",54.9)));
    assertNotNull(TrajectoryReferenceFrames.incompatibility(projected("EPSG:23031",54.9),local));
    assertFalse(TrajectoryReferenceFrames.sameFrame(local,projected("EPSG:23031",54.9)));
  }
  @Test void compatibleProjectedFramesMayStillRequireHorizontalOrVerticalConversion(){
    assertNull(TrajectoryReferenceFrames.incompatibility(projected("EPSG:23031",25),projected("EPSG:32631",54.9)));
    assertFalse(TrajectoryReferenceFrames.sameFrame(projected("EPSG:23031",25),projected("EPSG:32631",54.9)));
    assertFalse(TrajectoryReferenceFrames.sameFrame(projected("EPSG:23031",25),projected("EPSG:23031",54.9)));
    assertTrue(TrajectoryReferenceFrames.sameFrame(projected("EPSG:23031",25),projected("EPSG:23031",25)));
  }
  @Test void localFramesAndDepthDatumsMustMatchTheirDeclaredEvidence(){
    assertNotNull(TrajectoryReferenceFrames.incompatibility(Map.of("local_frame_id","A"),Map.of("local_frame_id","B")));
    assertNotNull(TrajectoryReferenceFrames.incompatibility(Map.of("depth_datum","RT"),Map.of("depth_datum","MSL")));
    assertNotNull(TrajectoryReferenceFrames.incompatibility(Map.of("crs","EPSG:23031"),Map.of("crs","EPSG:23031")));
    assertTrue(TrajectoryReferenceFrames.sameFrame(Map.of("local_frame_id","A"),Map.of("local_frame_id","A")));
    assertNotNull(TrajectoryReferenceFrames.incompatibility(Map.of("coordinate_system","LOCAL_ENU"),Map.of("coordinate_system","LOCAL_ENU")));
    assertFalse(TrajectoryReferenceFrames.sameFrame(Map.of("coordinate_system","LOCAL_ENU"),Map.of("coordinate_system","LOCAL_ENU")));
  }
  @Test void projectDefaultBeijing54IsSharedButDoesNotBlurLocalOrVerticalFrames(){
    var a=new HashMap<String,Object>(Map.of("coordinate_system","BEIJING54","coordinate_frame_assumption","PROJECT_DEFAULT_BEIJING54_SHARED","depth_datum_elevation_m",0));
    var b=new HashMap<String,Object>(a);
    assertNull(TrajectoryReferenceFrames.incompatibility(a,b));
    assertTrue(TrajectoryReferenceFrames.sameFrame(a,b));
    b.put("depth_datum_elevation_m",12);
    assertFalse(TrajectoryReferenceFrames.sameFrame(a,b));
    b.remove("coordinate_frame_assumption");
    assertNotNull(TrajectoryReferenceFrames.incompatibility(a,b));
  }
  @Test void confirmedStoredStationsAreNotReusedAcrossDifferentDatums(){
    var engine=new RecordingEngine();var service=new TrajectoryInputSupport(new JdbcTemplate(),engine);
    var version=version(projected("EPSG:23031",25));
    var prepared=service.prepare(version,projected("EPSG:23031",54.9));
    assertEquals(1,engine.calls);
    var stations=(List<?>)prepared.get("stations");
    assertEquals(129.9,((Map<?,?>)stations.get(0)).get("tvd"));
    assertEquals(100.0,((Map<?,?>)((List<?>)version.get("stations")).get(0)).get("tvd"));
  }
  @Test void identicalConfirmedFramesReuseImmutableStationsWithoutAnEngineRoundTrip(){
    var engine=new RecordingEngine();var service=new TrajectoryInputSupport(new JdbcTemplate(),engine);
    var source=projected("EPSG:23031",25);var version=version(source);
    service.prepare(version,source);service.prepare(version,source);
    assertEquals(0,engine.calls);
  }
  @Test void declaredAndConfirmedLocalTestFramesRemainUsableWithoutAnInventedProjection(){
    var ref=new HashMap<String,Object>(Map.of("coordinate_system","LOCAL_ENU","local_frame_id","TEST_CASE_A",
        "reference_status","READY","origin_north",30.0,"origin_east",-4.0,"depth_datum","测试统一深度基准","depth_datum_elevation_m",0));
    var rows=(List<Map<String,Object>>)version(ref).get("stations");
    assertEquals("READY",SourceRegistryController.referenceStatus(ref,rows));
    var other=new HashMap<>(ref);other.put("local_frame_id","TEST_CASE_B");
    assertNotNull(TrajectoryReferenceFrames.incompatibility(ref,other));
  }
  @Test void namingALocalFrameDoesNotConfirmNewOrIncompleteSurveyMetadata(){
    var ref=new HashMap<String,Object>(Map.of("coordinate_system","LOCAL_ENU","local_frame_id","NEW_LOCAL_FRAME",
        "reference_status","PENDING","origin_north",30.0,"origin_east",-4.0,"depth_datum","RT","depth_datum_elevation_m",0));
    var rows=(List<Map<String,Object>>)version(ref).get("stations");
    assertNotEquals("READY",SourceRegistryController.referenceStatus(ref,rows));
    ref.put("reference_status","READY");ref.remove("local_frame_id");
    assertNotEquals("READY",SourceRegistryController.referenceStatus(ref,rows));
    ref.put("local_frame_id","NEW_LOCAL_FRAME");ref.remove("depth_datum_elevation_m");
    assertEquals("VERTICAL_DATUM_UNCONFIRMED",SourceRegistryController.referenceStatus(ref,rows));
  }
  @Test void uncertaintyUsesTheCommonCalculationFrameRatherThanNeighborConvergence(){
    var engine=new RecordingEngine();var service=new TrajectoryInputSupport(new JdbcTemplate(),engine);
    var source=new HashMap<String,Object>(projected("EPSG:23031",25));source.put("meridian_convergence",3.0);
    var target=new HashMap<String,Object>(projected("EPSG:23031",25));target.put("meridian_convergence",-0.95);
    target.put("wellhead_north",6478566.687);target.put("wellhead_east",435046.488);
    var defaults=Map.<String,Object>of("errorModel",Map.of("modelVersion","iscwsa_rev0","settings",Map.of("uncertainty_model",Map.of("type","iscwsa_rev0"))));
    var prepared=service.prepare(version(source),target,defaults);
    var profile=(Map<?,?>)prepared.get("uncertainty");var frame=(Map<?,?>)profile.get("calculation_frame");
    assertEquals("GRID_NORTH",frame.get("north_reference"));assertEquals(-0.95,frame.get("meridian_convergence"));
    assertEquals(6478566.687,frame.get("origin_north"));assertEquals(3.,source.get("meridian_convergence"));
  }
  @Test void uncertaintyViewUsesStoredCanonicalStationsAsGridNorthFrame(){
    var source=new HashMap<String,Object>(Map.of(
        "north_reference","TRUE_NORTH","length_unit","m","angle_unit","deg",
        "crs","EPSG:32631","meridian_convergence",1.2));
    @SuppressWarnings("unchecked")
    var stations=(List<Map<String,Object>>)version(source).get("stations");
    var frame=SourceRegistryController.uncertaintyCalculationFrame(source,stations);
    assertEquals("GRID_NORTH",frame.get("north_reference"));
    assertEquals("m",frame.get("length_unit"));
    assertEquals(6477887.468,frame.get("origin_north"));
    assertEquals(437506.858,frame.get("origin_east"));
    assertEquals(100.0,frame.get("origin_tvd"));
    assertEquals(1.2,frame.get("meridian_convergence"));
  }
  static Map<String,Object> version(Map<String,Object> reference){
    return Map.of("survey_version_id",143L,"reference",reference,"stations",List.of(
        Map.of("md",100.0,"inclination",0.0,"azimuth",0.0,"north",6477887.468,"east",437506.858,"tvd",100.0),
        Map.of("md",130.0,"inclination",0.0,"azimuth",0.0,"north",6477887.468,"east",437506.858,"tvd",130.0)));
  }
  static final class RecordingEngine extends NativeEngineSupport {
    int calls;RecordingEngine(){super(new JdbcTemplate());}
    @Override public Map<String,Object> json(String path,Object body){
      assertEquals("/survey/reduce",path);calls++;
      return Map.of("stations",List.of(Map.of("md",100.0,"tvd",129.9),Map.of("md",130.0,"tvd",159.9)));
    }
  }
}
