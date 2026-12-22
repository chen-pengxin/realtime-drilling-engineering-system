package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import com.alibaba.fastjson.JSON;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.util.*;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class RealtimeConnectorPayloadTest {
  static class Db extends JdbcTemplate {
    boolean bound = true;
    String pendingEvent;
    List<Map<String,Object>> observations=List.of(),savedEvents=List.of();
    @Override public <T> T queryForObject(String sql, Class<T> type, Object... args) {
      if(sql.startsWith("SELECT COUNT(*) FROM drilling_well_group_wellbore"))return type.cast(bound ? 1 : 0);
      if(sql.startsWith("SELECT MAX(v.max_md)"))return null;
      if(sql.startsWith("SELECT well_id FROM drilling_well"))return type.cast(2L);
      throw new AssertionError(sql);
    }
    @Override public <T> List<T> queryForList(String sql, Class<T> type, Object... args) {
      assertTrue(sql.startsWith("SELECT b.wellbore_id"));
      return List.of(type.cast(42L));
    }
    @Override public List<Map<String,Object>> queryForList(String sql, Object... args) {
      if(sql.contains("FROM drilling_mwd_measurement"))return observations;
      if(sql.startsWith("SELECT source_name,raw_event_json")){assertTrue(sql.contains("COMMITTED"));return savedEvents;}
      assertTrue(sql.contains("drilling_realtime_ingest_event"));
      assertEquals("CONNECTOR:7:wellbore:42", args[2]);
      return sql.contains("status='PENDING'") && pendingEvent!=null
          ? List.of(Map.of("raw_event_json",pendingEvent)) : List.of();
    }
    @Override public int update(String sql,Object... args) {
      if(sql.startsWith("INSERT IGNORE INTO drilling_realtime_ingest_event"))pendingEvent=(String)args[4];
      return 1;
    }
  }

  @Test void timestampAdmissionUsesStoredSourceAfterGatewayRestartAndKeepsFollowingGoodRow() throws Exception {
    var db=new Db();db.observations=List.of(Map.of("source_name","CONNECTOR:old:wellbore:42","md",100.,"observed_at","2026-12-10T00:00:00Z"));
    var gateway=new AlgorithmGatewayController(db,PredictionDeviationDispatchTest.transactions());
    AutomationRuntimeTest.inject(gateway,"businessEvents",new com.ruoyi.web.controller.drilling.centers.BusinessEventService(null,PredictionDeviationDispatchTest.transactions()){
      @Override public void quality(Long group,Long well,Long survey,String type,String origin,Object raw,String reason){}
    });
    var method=AlgorithmGatewayController.class.getDeclaredMethod("persistRealtimeInputs",Map.class,Long.class,Long.class,String.class);method.setAccessible(true);
    var rows=List.of(Map.of("md",100.,"inc",1.,"azi",2.,"timestamp","2026-12-10T00:00:01.001Z"),Map.of("md",101.,"inc",1.,"azi",2.,"timestamp","2026-12-10T00:00:02Z"));
    var counts=method.invoke(gateway,Map.of("wellbore_id",42L,"events",rows),1L,2L,"CONNECTOR:7:wellbore:42");
    assertTrue(counts.toString().contains("invalid=1"));
    assertTrue(counts.toString().contains("alignmentSamples=1"));
    assertEquals(101.,((Number)JSON.parseObject(db.pendingEvent).get("md")).doubleValue());
  }

  @Test void committedRawTimestampSurvivesWithoutAuxiliaryMeasurementRows() throws Exception {
    var db=new Db();db.savedEvents=List.of(Map.of("source_name","CONNECTOR:old:wellbore:42","raw_event_json","{\"md\":100,\"timestamp\":\"2026-12-10T00:00:00Z\"}"));
    var gateway=new AlgorithmGatewayController(db,PredictionDeviationDispatchTest.transactions());
    AutomationRuntimeTest.inject(gateway,"businessEvents",new com.ruoyi.web.controller.drilling.centers.BusinessEventService(null,PredictionDeviationDispatchTest.transactions()){
      @Override public void quality(Long group,Long well,Long survey,String type,String origin,Object raw,String reason){}
    });
    var method=AlgorithmGatewayController.class.getDeclaredMethod("persistRealtimeInputs",Map.class,Long.class,Long.class,String.class);method.setAccessible(true);
    var counts=method.invoke(gateway,Map.of("wellbore_id",42L,"events",List.of(Map.of("md",100.,"inc",1.,"azi",2.,"timestamp","2026-12-10T00:00:01.001Z"))),1L,2L,"CONNECTOR:7:wellbore:42");
    assertTrue(counts.toString().contains("invalid=1"));assertNull(db.pendingEvent);
  }

  @Test void thirdSourceMustAgreeWithTheDeduplicatedSecondSourceAfterRestart() throws Exception {
    var db=new Db(){
      @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
        if(sql.startsWith("SELECT source_name,raw_event_json"))assertTrue(sql.contains("'DUPLICATE'"));
        return super.queryForList(sql,args);
      }
    };
    db.savedEvents=List.of(
        Map.of("source_name","A:wellbore:42","raw_event_json","{\"md\":100,\"timestamp\":\"2026-12-10T00:00:00Z\"}"),
        Map.of("source_name","B:wellbore:42","raw_event_json","{\"md\":100,\"timestamp\":\"2026-12-10T00:00:00.500Z\"}"));
    var gateway=new AlgorithmGatewayController(db,PredictionDeviationDispatchTest.transactions());
    AutomationRuntimeTest.inject(gateway,"businessEvents",new com.ruoyi.web.controller.drilling.centers.BusinessEventService(null,PredictionDeviationDispatchTest.transactions()){
      @Override public void quality(Long group,Long well,Long survey,String type,String origin,Object raw,String reason){}
    });
    var method=AlgorithmGatewayController.class.getDeclaredMethod("persistRealtimeInputs",Map.class,Long.class,Long.class,String.class);method.setAccessible(true);
    var counts=method.invoke(gateway,Map.of("wellbore_id",42L,"events",List.of(Map.of("md",100.,"inc",1.,"azi",2.,"timestamp","2026-12-09T23:59:59.250Z"))),1L,2L,"CONNECTOR:7:wellbore:42");
    assertTrue(counts.toString().contains("invalid=1"));
    assertTrue(counts.toString().contains("timestampSkewMs=1250.0"));
    assertNull(db.pendingEvent);
  }

  @Test void immutableExplicitAndInferredBoreRequestsReachNormalizerWithoutChangingCaller() throws Exception {
    var wire = new AtomicReference<Map<String,Object>>();
    var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
    server.createContext("/api/algorithm/realtime/ingest", exchange -> {
      wire.set(JSON.parseObject(exchange.getRequestBody().readAllBytes(), Map.class));
      exchange.sendResponseHeaders(503, -1);
      exchange.close();
    });
    server.start();
    try {
      var gateway = new AlgorithmGatewayController(new Db(), PredictionDeviationDispatchTest.transactions());
      AutomationRuntimeTest.inject(gateway, "algorithmUrl", "http://127.0.0.1:" + server.getAddress().getPort());
      for (var input : List.of(
          Map.<String,Object>of("well_group_id",1L,"well_id",2L,"wellbore_id",42L,"source","CONNECTOR:7"),
          Map.<String,Object>of("well_group_id",1L,"well_id",2L,"source","CONNECTOR:7"))) {
        var original = new LinkedHashMap<>(input);
        var error = assertThrows(IOException.class, () -> gateway.ingestConnectorBatch(input, "operator", 123L));
        assertEquals("realtime normalization failed", error.getMessage());
        assertEquals(original, input);
        assertEquals("CONNECTOR:7:wellbore:42", wire.get().get("source"));
        assertEquals(true, wire.get().get("replay"));
        assertEquals(true, wire.get().get("flush"));
        assertFalse(wire.get().containsKey("wellbore_id"));
      }
    } finally { server.stop(0); }
  }

  @Test void immutableRequestStillRejectsBoreOutsideAuthenticatedGroup() {
    var db = new Db(); db.bound = false;
    var gateway = new AlgorithmGatewayController(db, PredictionDeviationDispatchTest.transactions());
    var input = Map.<String,Object>of("well_group_id",1L,"well_id",2L,"wellbore_id",42L,"source","CONNECTOR:7");
    var error = assertThrows(IllegalArgumentException.class, () -> gateway.ingestConnectorBatch(input,"operator"));
    assertTrue(error.getMessage().contains("当前井场下的井眼"));
    assertEquals(42L, input.get("wellbore_id"));
  }

  @Test void connectorFrameIsForwardedAndSuccessfulNormalizerResponseIsReturned() throws Exception {
    var wire = new AtomicReference<Map<String,Object>>();
    var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
    server.createContext("/api/algorithm/realtime/ingest", exchange -> {
      wire.set(JSON.parseObject(exchange.getRequestBody().readAllBytes(), Map.class));
      byte[] response="{\"accepted\":[],\"flushed\":[],\"duplicates\":0}".getBytes(java.nio.charset.StandardCharsets.UTF_8);
      exchange.getResponseHeaders().add("Content-Type","application/json");
      exchange.sendResponseHeaders(200,response.length);
      exchange.getResponseBody().write(response);
      exchange.close();
    });
    server.start();
    try {
      var db=new Db();
      var gateway = new AlgorithmGatewayController(db, PredictionDeviationDispatchTest.transactions());
      AutomationRuntimeTest.inject(gateway, "algorithmUrl", "http://127.0.0.1:" + server.getAddress().getPort());
      Map<String,Object> frame=Map.of("md",110.0,"inclination",42.0,"azimuth",83.0,"sequence",110);
      Map<String,Object> input=Map.of("well_group_id",1L,"well_id",2L,"wellbore_id",42L,"source","CONNECTOR:7","events",List.of(frame));

      var result=gateway.ingestConnectorBatch(input,"operator",123L);

      assertEquals("CONNECTOR:7:wellbore:42",wire.get().get("source"));
      assertEquals(true,wire.get().get("replay"));
      assertEquals(true,wire.get().get("flush"));
      var forwarded=(Map<?,?>)((List<?>)wire.get().get("events")).get(0);
      assertEquals(110.0,((Number)forwarded.get("md")).doubleValue());
      assertEquals("2",forwarded.get("well_id"));
      assertEquals("CONNECTOR:7:wellbore:42",forwarded.get("source"));
      assertEquals("BUFFERED",result.get("persistence_status"));
      assertEquals(0,result.get("gateway_invalid_count"));
      assertEquals(0,result.get("timestamp_alignment_samples"));
      assertEquals(42L,input.get("wellbore_id"));
    } finally { server.stop(0); }
  }
}
