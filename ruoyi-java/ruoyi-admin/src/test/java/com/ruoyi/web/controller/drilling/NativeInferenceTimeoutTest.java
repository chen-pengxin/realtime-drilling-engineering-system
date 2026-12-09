package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.net.http.HttpTimeoutException;
import java.time.Duration;
import java.util.Map;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;

class NativeInferenceTimeoutTest {
  @Test void blockedInferenceHonorsDeadlineWithoutReplaying() throws Exception {
    var release=new CountDownLatch(1);var calls=new AtomicInteger();
    var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
    var executor=Executors.newSingleThreadExecutor();server.setExecutor(executor);
    server.createContext("/api/algorithm/prediction/attitude/infer",exchange->{
      exchange.getRequestBody().readAllBytes();calls.incrementAndGet();
      try {release.await();} catch(InterruptedException e){Thread.currentThread().interrupt();}
      finally {exchange.close();}
    });server.start();
    try {
      var engine=new NativeEngineSupport(null);
      var url=NativeEngineSupport.class.getDeclaredField("url");url.setAccessible(true);
      url.set(engine,"http://127.0.0.1:"+server.getAddress().getPort());
      var failure=assertThrows(IllegalStateException.class,()->engine.json("/prediction/attitude/infer",Map.of(),Duration.ofMillis(300)));
      assertInstanceOf(HttpTimeoutException.class,failure.getCause());assertEquals(1,calls.get());
    } finally {release.countDown();server.stop(0);executor.shutdownNow();}
  }
}
