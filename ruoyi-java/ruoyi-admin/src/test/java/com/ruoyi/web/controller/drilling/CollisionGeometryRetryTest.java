package com.ruoyi.web.controller.drilling;
import static org.junit.jupiter.api.Assertions.*;
import com.alibaba.fastjson.JSON;
import com.sun.net.httpserver.HttpServer;
import java.net.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class CollisionGeometryRetryTest {
  @Test void evictedOrRestartedWorkerReceivesFullGeometryBeforeRetry() throws Exception {
    var calls=new ArrayList<Map<String,Object>>();var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
    server.createContext("/api/algorithm/anti-collision/network-scan",exchange->{
      var request=JSON.parseObject(new String(exchange.getRequestBody().readAllBytes(),java.nio.charset.StandardCharsets.UTF_8),Map.class);calls.add(request);
      boolean miss=calls.size()==2;byte[] body=(miss?"{\"detail\":\"COLLISION_GEOMETRY_CACHE_MISS\"}":"{\"status\":\"COMPLETED\",\"results\":[]}").getBytes(java.nio.charset.StandardCharsets.UTF_8);
      exchange.getResponseHeaders().set("Content-Type","application/json");exchange.sendResponseHeaders(miss?409:200,body.length);exchange.getResponseBody().write(body);exchange.close();
    });server.start();
    try {
      var engine=new NativeEngineSupport(new JdbcTemplate());AutomationRuntimeTest.inject(engine,"url","http://127.0.0.1:"+server.getAddress().getPort());
      var neighbor=Map.<String,Object>of("survey_version_id",2,"well_id",2,"canonical_coordinates",true,"stations",List.of(Map.of("md",0),Map.of("md",30)));
      var payload=Map.<String,Object>of("neighbors",List.of(neighbor));
      engine.json("/anti-collision/network-scan",payload);engine.json("/anti-collision/network-scan",payload);
      assertEquals(3,calls.size());
      assertTrue(AutomationInputs.rows(calls.get(0).get("neighbors")).get(0).containsKey("stations"));
      assertFalse(AutomationInputs.rows(calls.get(1).get("neighbors")).get(0).containsKey("stations"));
      assertTrue(AutomationInputs.rows(calls.get(2).get("neighbors")).get(0).containsKey("stations"));
      assertFalse(neighbor.containsKey("geometry_key"),"caller input must not be mutated");
    } finally {server.stop(0);}
  }
}
