package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.*;
import org.junit.jupiter.api.Test;

class CollisionPriorityTransportTest {
  @Test void committedLiveMarkerBecomesHeaderAndNeverEntersNumericalBody() throws Exception {
    var received=new ArrayList<Map<String,String>>();
    var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
    server.createContext("/api/algorithm/anti-collision/network-scan",exchange->{
      received.add(Map.of("priority",Objects.toString(exchange.getRequestHeaders().getFirst("X-Collision-Priority"),""),
          "body",new String(exchange.getRequestBody().readAllBytes(),StandardCharsets.UTF_8)));
      byte[] response="{\"status\":\"COMPLETED\"}".getBytes(StandardCharsets.UTF_8);
      exchange.sendResponseHeaders(200,response.length);exchange.getResponseBody().write(response);exchange.close();
    });server.start();
    try{
      var engine=new NativeEngineSupport(null);
      AutomationRuntimeTest.inject(engine,"url","http://127.0.0.1:"+server.getAddress().getPort());
      var request=new LinkedHashMap<String,Object>(Map.of("neighbors",List.of(),"reference",Map.of(),"_realtime_collision",true));
      engine.json("/anti-collision/network-scan",request);
      request.remove("_realtime_collision");engine.json("/anti-collision/network-scan",request);
      assertEquals("live",received.get(0).get("priority"));assertEquals("",received.get(1).get("priority"));
      assertTrue(received.stream().noneMatch(row->row.get("body").contains("_realtime_collision")));
    }finally{server.stop(0);}
  }
}
