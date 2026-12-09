package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import com.alibaba.fastjson.JSON;
import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class PlanningRequestHttpTest {
  @Test void bothHttpOverloadsSeparateAlarmAssociationWithoutDroppingEngineeringInputs() throws Exception {
    var received=new ArrayList<Map<String,Object>>();
    var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
    server.createContext("/",exchange->{
      var request=JSON.parseObject(new String(exchange.getRequestBody().readAllBytes(),StandardCharsets.UTF_8));
      synchronized(received){received.add(request);}
      boolean invalid=request.containsKey("alarm_id");
      byte[] response=(invalid?"{\"detail\":\"extra_forbidden: alarm_id\"}":"{\"status\":\"SUCCESS\"}").getBytes(StandardCharsets.UTF_8);
      exchange.getResponseHeaders().set("Content-Type","application/json");
      exchange.sendResponseHeaders(invalid?422:200,response.length);exchange.getResponseBody().write(response);exchange.close();
    });
    server.start();
    try{
      var engine=new NativeEngineSupport(new JdbcTemplate());
      AutomationRuntimeTest.inject(engine,"url","http://127.0.0.1:"+server.getAddress().getPort());
      var request=new LinkedHashMap<String,Object>(Map.of("alarm_id",3301L,"wellbore_id",443L,
          "minimum_sf",1.5,"centerline_min_distance_m",5.,"native_options",Map.of("trigger_scene_audit",Map.of("scene","DEVIATION","requires_adjustment",true)),"_center_execution_id",91));
      var original=new LinkedHashMap<>(request);
      for(String endpoint:List.of("/trajectory-plan/solve","/trajectory-plan/assess")){
        assertEquals("SUCCESS",engine.json(endpoint,request).get("status"));
        assertEquals("SUCCESS",engine.json(endpoint,request,Duration.ofSeconds(10)).get("status"));
      }
      assertEquals(original,request);
      original.remove("alarm_id");original.remove("_center_execution_id");
      assertEquals(4,received.size());
      for(var wire:received)assertEquals(JSON.parseObject(JSON.toJSONString(original)),wire);
      var plain=new LinkedHashMap<>(request);plain.remove("alarm_id");
      assertEquals("SUCCESS",engine.json("/trajectory-plan/solve",plain).get("status"));
    }finally{server.stop(0);}
  }
}
