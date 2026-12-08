package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

/** The existing selected-version download must generate data without reading source files. */
class TrajectoryExchangeDownloadTest {
  @Test void selectedVersionIsPassedToTheExistingExportEngine() throws Exception {
    var jdbc=new NamesJdbc();var engine=new CapturingEngine(jdbc);var controller=new Fixture(jdbc,engine);
    var response=controller.sourceExport(7L,52L,"ORIGINAL","surveyData","csv","COMPASS");
    assertEquals("/survey/export",engine.path);
    assertEquals("COMPASS",engine.payload.get("schema"));
    assertEquals("ft",((Map<?,?>)((Map<?,?>)((Map<?,?>)engine.payload.get("metadata")).get("quantity_units")).get("displayUnits")).get("length"));
    assertEquals(2,((List<?>)engine.payload.get("stations")).size());
    assertEquals(true,engine.payload.get("canonical_coordinates"));
    assertEquals(145.9,engine.payload.get("origin_tvd"));
    assertTrue(response.getHeaders().getFirst("Content-Disposition").contains(".csv"));
    assertEquals("text/csv",response.getHeaders().getContentType().toString());
  }

  @Test void witsmlVersionAndReferenceSurviveDownloadSelection() throws Exception {
    var jdbc=new NamesJdbc();var engine=new CapturingEngine(jdbc);var controller=new Fixture(jdbc,engine);
    controller.sourceExport(7L,52L,"PATCHED","surveyData","witsml20","CANONICAL");
    assertEquals("witsml20",engine.payload.get("format"));
    var metadata=(Map<?,?>)engine.payload.get("metadata");
    assertEquals("F-1 A",metadata.get("wellbore_name"));assertEquals("grid north",metadata.get("north_reference"));
  }

  @Test void invalidFormatNeverCallsTheEngine() {
    var jdbc=new NamesJdbc();var engine=new CapturingEngine(jdbc);var controller=new Fixture(jdbc,engine);
    assertThrows(IllegalArgumentException.class,()->controller.sourceExport(7L,52L,"PATCHED","surveyData","unknown","CANONICAL"));
    assertNull(engine.path);
  }

  static class NamesJdbc extends JdbcTemplate {
    @Override public Map<String,Object> queryForMap(String sql,Object...args){return Map.of("well_name","F-1","wellbore_name","F-1 A");}
  }
  static class CapturingEngine extends NativeEngineSupport {
    String path;Map<String,Object> payload;
    CapturingEngine(JdbcTemplate jdbc){super(jdbc);}
    @Override public Map<String,Object> config(Long wellGroupId){return Map.of("algorithm_defaults_json",Map.of("quantityUnits",Map.of("displayUnits",Map.of("length","ft"))));}
    @Override public byte[] binary(String path,Object body){this.path=path;this.payload=(Map<String,Object>)body;return new byte[]{1,2,3};}
  }
  static class Fixture extends SourceRegistryController {
    Fixture(JdbcTemplate jdbc,NativeEngineSupport engine){super(new SourceRegistrySupport(jdbc),engine,null,null,null,null,null,null,null);}
    @Override public Map<String,Object> version(Long wellGroupId,Long versionId){
      assertEquals(7L,wellGroupId);assertEquals(52L,versionId);
      return Map.of("survey_version_id",52L,"version_no",3,"wellbore_id",10L,"trajectory_kind","ACTUAL",
          "reference",Map.of("north_reference","GRID_NORTH","depth_datum","Rotary Table"),
          "stations",List.of(Map.of("md",145.9,"inclination",0.,"azimuth",0.,"north",3.165,"east",-3.534,"tvd",145.9),
                                Map.of("md",150.15,"inclination",0.,"azimuth",0.,"north",3.165,"east",-3.534,"tvd",150.15)));
    }
  }
}
