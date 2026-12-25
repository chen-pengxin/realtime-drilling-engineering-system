package com.ruoyi.web.controller.drilling.centers;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import java.nio.file.*;

class ConnectorReferenceTest {
  @Test void witsItemCodesAcceptConfiguredMwdChannelsAndRejectAliases() {
    var items=new LinkedHashMap<String,Object>();
    items.put("md","0708");items.put("inclination","0713");items.put("azimuth","0715");
    items.put("bit_depth","0810");items.put("bit_tvd","0811");items.put("gamma","0824");items.put("temperature","0835");
    assertDoesNotThrow(()->ConnectorCenterController.validateWitsItems(items));
    items.put("temperature","0715");
    assertThrows(IllegalArgumentException.class,()->ConnectorCenterController.validateWitsItems(items));
  }

  @Test void invalidOffsetsRemainAvailableForQuarantineWithoutBlockingFollowingRows(){
    for(Object north:List.of("bad",Double.NaN,Double.POSITIVE_INFINITY)){
      var invalid=Map.<String,Object>of("md",101.,"inclination",3.,"azimuth",30.,"north",north,"coordinates_are_offsets",true);
      var valid=Map.<String,Object>of("md",102.,"inclination",3.,"azimuth",30.,"north",2.,"coordinates_are_offsets",true);
      var rows=ConnectorCenterController.gridRecords(List.of(invalid,valid),Map.of("wellhead_north",1000.),Map.of());
      assertEquals(north,rows.get(0).get("north"));assertEquals(1002.,rows.get(1).get("north"));
    }
  }
  @Test void offsetFlagOnlyRequiresWellheadAxesActuallyReceived() {
    var attitude=Map.<String,Object>of("md",101.,"inclination",3.,"azimuth",30.,"coordinates_are_offsets",true);
    var result=ConnectorCenterController.gridRecords(List.of(attitude),Map.of(),Map.of()).get(0);
    assertEquals(30.,result.get("azimuth"));
    assertFalse(result.containsKey("coordinates_are_offsets"));
    var northOnly=new HashMap<>(attitude);northOnly.put("north",2.);
    assertEquals(1002.,ConnectorCenterController.gridRecords(List.of(northOnly),Map.of("wellhead_north",1000.),Map.of()).get(0).get("north"));
    assertThrows(IllegalArgumentException.class,()->ConnectorCenterController.gridRecords(List.of(northOnly),Map.of("wellhead_east",2000.),Map.of()));
    var eastOnly=new HashMap<>(attitude);eastOnly.put("east",3.);
    assertEquals(2003.,ConnectorCenterController.gridRecords(List.of(eastOnly),Map.of("wellhead_east",2000.),Map.of()).get(0).get("east"));
    assertThrows(IllegalArgumentException.class,()->ConnectorCenterController.gridRecords(List.of(eastOnly),Map.of("wellhead_north",1000.),Map.of()));
  }

  @Test void invalidBearingsAreNotWrappedIntoValidMeasurementsOrBlockValidRows() {
    for(Object bearing:List.of(-1.,360.,999.,Double.NaN,Double.POSITIVE_INFINITY,"bad")) {
      var invalid=Map.<String,Object>of("md",101.,"inclination",3.,"azimuth",bearing);
      var valid=Map.<String,Object>of("md",102.,"inclination",3.,"azimuth",30.);
      var rows=ConnectorCenterController.gridRecords(List.of(invalid,valid),Map.of(),Map.of());
      assertEquals(bearing,rows.get(0).get("azimuth"));
      assertEquals(30.,rows.get(1).get("azimuth"));
    }
  }

  @Test void failureOriginStaysStableWithinAnOutageAndChangesAfterRecovery() {
    var outage=Map.<String,Object>of("failureEpisode","first","failures",1);
    assertEquals(BusinessEventService.connectorFailureOrigin(45,outage,"heartbeat"),
        BusinessEventService.connectorFailureOrigin(45,Map.of("failureEpisode","first","failures",20),"heartbeat"));
    assertNotEquals(BusinessEventService.connectorFailureOrigin(45,outage,"heartbeat"),
        BusinessEventService.connectorFailureOrigin(45,Map.of("failureEpisode","second"),"heartbeat"));
  }

  @Test void liveFileSourcesRequireADirectoryOrValidatedHttpList() {
    assertDoesNotThrow(()->ConnectorCenterController.validateFileSource("CSV","/authorized/surveys",Map.of("fileSourceMode","DIRECTORY")));
    assertDoesNotThrow(()->ConnectorCenterController.validateFileSource("EXCEL","",Map.of("fileSourceMode","HTTP","fileUrls",List.of("https://source.example/survey.xlsx"))));
    assertThrows(IllegalArgumentException.class,()->ConnectorCenterController.validateFileSource("CSV","relative",Map.of("fileSourceMode","DIRECTORY")));
    assertThrows(IllegalArgumentException.class,()->ConnectorCenterController.validateFileSource("CSV","",Map.of("fileIds",List.of(1))));
    for(String url:List.of("file:///tmp/survey.csv","https://user:password@source.example/survey.csv","https://source.example/survey.csv?token=secret","https://source.example/survey.xlsx"))
      assertThrows(IllegalArgumentException.class,()->ConnectorCenterController.validateFileSource("CSV","",Map.of("fileSourceMode","HTTP","fileUrls",List.of(url))));
    assertThrows(IllegalArgumentException.class,()->ConnectorCenterController.validateFileSource("CSV","",Map.of("fileSourceMode","HTTP","fileUrls",List.of("https://source.example/a.csv","https://source.example/a.csv"))));
  }

  @Test void historicalUploadedFileConnectorsCannotRunAsLiveSources() {
    assertTrue(ConnectorCenterController.legacyFileConnector(Map.of("connector_type","CSV","config_json","{\"fileIds\":[1]}")));
    assertFalse(ConnectorCenterController.legacyFileConnector(Map.of("connector_type","EXCEL","config_json","{\"fileSourceMode\":\"DIRECTORY\"}")));
    assertFalse(ConnectorCenterController.legacyFileConnector(Map.of("connector_type","CSV","config_json","{\"fileSourceMode\":\"HTTP\"}")));
    assertFalse(ConnectorCenterController.legacyFileConnector(Map.of("connector_type","WITS_TCP")));
  }
  @Test void timeBackfillRequiresAnExplicitSourceTimestampColumn() {
    assertTrue(ConnectorCenterController.validBackfillConfig(Map.of()));
    assertTrue(ConnectorCenterController.validBackfillConfig(Map.of("backfillOnReconnect",false)));
    assertFalse(ConnectorCenterController.validBackfillConfig(Map.of("backfillOnReconnect",true)));
    assertFalse(ConnectorCenterController.validBackfillConfig(Map.of("backfillOnReconnect",true,"timestampColumn"," ")));
    assertTrue(ConnectorCenterController.validBackfillConfig(Map.of("backfillOnReconnect",true,"timestampColumn","received_at")));
  }

  @Test void serialCanUseAnAbsoluteSimulatorSymlinkButNotAnOrdinaryFile() throws Exception {
    assertTrue(ConnectorCenterController.validSerialEndpoint("/dev/ttyUSB0"));
    assertTrue(ConnectorCenterController.validSerialEndpoint("COM3"));
    assertFalse(ConnectorCenterController.validSerialEndpoint("COMbad"));
    assertFalse(ConnectorCenterController.validSerialEndpoint("tcp://127.0.0.1:18760"));
    org.junit.jupiter.api.Assumptions.assumeTrue(Files.exists(Path.of("/dev/null")));
    Path root=Path.of(".local-runtime","connector-config-tests").toAbsolutePath();Files.createDirectories(root);
    Path dir=Files.createTempDirectory(root,"serial-"),link=dir.resolve("device"),file=dir.resolve("file");
    try {
      Files.writeString(file,"ordinary file");
      assertFalse(ConnectorCenterController.validSerialEndpoint(file.toString()));
      Files.createSymbolicLink(link,Path.of("/dev/null"));
      assertTrue(ConnectorCenterController.validSerialEndpoint(link.toString()));
      Files.delete(link);Files.createSymbolicLink(link,file);
      assertFalse(ConnectorCenterController.validSerialEndpoint(link.toString()));
    } finally {Files.deleteIfExists(link);Files.deleteIfExists(file);Files.deleteIfExists(dir);}
  }
  @Test void sqlServerSupportsSchemaQualifiedTablesWithoutAcceptingSqlFragments() {
    assertTrue(ConnectorCenterController.validSqlIdentifier("SQL_SERVER","table","dbo.Survey"));
    assertTrue(ConnectorCenterController.validSqlIdentifier("SQL_SERVER","table","operations.directional_survey"));
    for(String invalid:List.of("db.dbo.Survey","dbo..Survey","dbo.Survey;DROP TABLE Survey","dbo.[Survey]","dbo.Survey--"))
      assertFalse(ConnectorCenterController.validSqlIdentifier("SQL_SERVER","table",invalid));
    assertFalse(ConnectorCenterController.validSqlIdentifier("SQL_SERVER","mdColumn","dbo.md"));
    assertFalse(ConnectorCenterController.validSqlIdentifier("SQLITE","table","dbo.Survey"));
  }
  @Test void etpObjectUriMustIdentifyOneWitsmlTrajectoryUuid() {
    assertTrue(ConnectorCenterController.validEtpObjectUri(
        "eml:///witsml20.Trajectory(11111111-1111-4111-8111-111111111111)"));
    assertTrue(ConnectorCenterController.validEtpObjectUri(
        "eml:///witsml20.Trajectory(uuid=11111111-1111-4111-8111-111111111111,version='v1')"));
    assertFalse(ConnectorCenterController.validEtpObjectUri("eml:///witsml20.Trajectory(anything)"));
    assertFalse(ConnectorCenterController.validEtpObjectUri("https://example.invalid/trajectory"));
  }
  @Test void onlyIncomingTrueAndMagneticBearingsAreReducedToStoredGrid() {
    var reference=Map.<String,Object>of("meridian_convergence",-.95,"magnetic_declination",-1.14);
    var source=Map.<String,Object>of("md",100.,"inclination",5.,"azimuth",10.,"north_reference","TRUE_NORTH");
    var result=ConnectorCenterController.gridRecords(List.of(source),reference,Map.of()).get(0);
    assertEquals(10.95,((Number)result.get("azimuth")).doubleValue(),1e-9);
    assertEquals(10.,source.get("azimuth"));
    assertEquals("GRID_NORTH",result.get("north_reference"));
    var unchanged=ConnectorCenterController.gridRecords(List.of(result),reference,Map.of()).get(0);
    assertEquals(result,unchanged);
    var magnetic=new HashMap<>(source);magnetic.put("north_reference","MAGNETIC_NORTH");
    assertEquals(9.81,((Number)ConnectorCenterController.gridRecords(List.of(magnetic),reference,Map.of()).get(0).get("azimuth")).doubleValue(),1e-9);
  }

  @Test void missingNorthReferenceCorrectionsCannotSilentlyBecomeZero() {
    var row=Map.<String,Object>of("md",100.,"inclination",5.,"azimuth",10.);
    assertThrows(IllegalArgumentException.class,()->ConnectorCenterController.gridRecords(List.of(row),Map.of(),Map.of("northReference","TRUE_NORTH")));
    assertThrows(IllegalArgumentException.class,()->ConnectorCenterController.gridRecords(List.of(row),Map.of("meridian_convergence",0.),Map.of("northReference","MAGNETIC_NORTH")));
    assertEquals(10.,ConnectorCenterController.gridRecords(List.of(row),Map.of(),Map.of()).get(0).get("azimuth"));
  }

  @Test void trueNorthRoundTripCannotProduceRounded360Degrees() {
    var row=Map.<String,Object>of("md",145.9,"inclination",0.,"azimuth",359.051928316,
        "north_reference","TRUE_NORTH");
    var result=ConnectorCenterController.gridRecords(List.of(row),Map.of("meridian_convergence",-.9480716836052889),Map.of()).get(0);
    assertEquals(0.,result.get("azimuth"));
  }
}
