package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;

class NativeViewConnectionRetryTest {
  @Test void droppedViewConnectionIsRetriedWithoutReplayingMutations() throws Exception {
    var reads=new AtomicInteger();
    var writes=new AtomicInteger();
    var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
    server.createContext("/api/algorithm/survey/sample",exchange->{
      exchange.getRequestBody().readAllBytes();
      if(reads.incrementAndGet()==1){exchange.close();return;}
      var result="{\"stations\":[],\"measured_count\":2}".getBytes(StandardCharsets.UTF_8);
      exchange.sendResponseHeaders(200,result.length);
      try(var output=exchange.getResponseBody()){output.write(result);}
    });
    server.createContext("/api/algorithm/trajectory-plan/solve",exchange->{
      exchange.getRequestBody().readAllBytes();writes.incrementAndGet();exchange.close();
    });
    server.start();
    try {
      var engine=new NativeEngineSupport(null);
      var base=NativeEngineSupport.class.getDeclaredField("url");base.setAccessible(true);
      base.set(engine,"http://127.0.0.1:"+server.getAddress().getPort());
      assertEquals(2,engine.json("/survey/sample",Map.of("stations",new int[]{1,2})).get("measured_count"));
      assertEquals(2,reads.get());
      var failure=assertThrows(IllegalStateException.class,()->engine.json("/trajectory-plan/solve",Map.of("solver","SLSQP")));
      assertTrue(failure.getMessage().contains("连接中断"));
      assertEquals(1,writes.get());
    } finally {server.stop(0);}
  }
}
