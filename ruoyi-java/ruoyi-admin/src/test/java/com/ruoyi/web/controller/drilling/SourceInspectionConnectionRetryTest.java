package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import org.junit.jupiter.api.Test;

class SourceInspectionConnectionRetryTest {
  @Test void lostInspectionResponseReplaysTheSameBytesOnce() throws Exception {
    var requests=new ArrayList<byte[]>();
    var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
    server.createContext("/internal/sources/inspect",exchange->{
      requests.add(exchange.getRequestBody().readAllBytes());
      if(requests.size()==1){exchange.close();return;}
      byte[] result="{\"metadata\":{},\"status\":\"PARSED\"}".getBytes(StandardCharsets.UTF_8);
      exchange.sendResponseHeaders(200,result.length);
      try(var output=exchange.getResponseBody()){output.write(result);}
    });
    server.start();
    try {
      var engine=engine(server);
      assertEquals("PARSED",engine.inspect("原始数据.xlsx",new byte[]{0,1,2,3}).get("status"));
      assertEquals(2,requests.size());
      assertTrue(Arrays.equals(requests.get(0),requests.get(1)));
    } finally {server.stop(0);}
  }

  @Test void permanentDisconnectIsBoundedAndValidationErrorsAreNotRetried() throws Exception {
    var calls=new java.util.concurrent.atomic.AtomicInteger();
    var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
    server.createContext("/internal/sources/inspect",exchange->{
      exchange.getRequestBody().readAllBytes();calls.incrementAndGet();exchange.close();
    });
    server.start();
    try {
      var engine=engine(server);
      assertThrows(IllegalStateException.class,()->engine.inspect("数据.xlsx",new byte[]{1}));
      assertEquals(2,calls.get());
      server.removeContext("/internal/sources/inspect");calls.set(0);
      server.createContext("/internal/sources/inspect",exchange->{
        exchange.getRequestBody().readAllBytes();calls.incrementAndGet();
        byte[] error="invalid document".getBytes(StandardCharsets.UTF_8);
        exchange.sendResponseHeaders(422,error.length);
        try(var output=exchange.getResponseBody()){output.write(error);}
      });
      assertThrows(IllegalArgumentException.class,()->engine.inspect("数据.xlsx",new byte[]{1}));
      assertEquals(1,calls.get());
    } finally {server.stop(0);}
  }

  private NativeEngineSupport engine(HttpServer server) throws Exception {
    var engine=new NativeEngineSupport(null);
    var url=NativeEngineSupport.class.getDeclaredField("url");url.setAccessible(true);
    url.set(engine,"http://127.0.0.1:"+server.getAddress().getPort());
    return engine;
  }

  @Test void workerFailureHasReadableMessageAndDoesNotReplayUpload() throws Exception {
    var calls=new java.util.concurrent.atomic.AtomicInteger();
    var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
    server.createContext("/internal/sources/inspect",exchange->{
      exchange.getRequestBody().readAllBytes();calls.incrementAndGet();
      byte[] result="{\"detail\":\"解析工作进程连续中断\"}".getBytes(StandardCharsets.UTF_8);
      exchange.sendResponseHeaders(503,result.length);
      try(var output=exchange.getResponseBody()){output.write(result);}
    });
    server.start();
    try {
      var error=assertThrows(IllegalArgumentException.class,
          ()->engine(server).inspect("数据.xlsx",new byte[]{1}));
      assertEquals("文档解析失败：解析工作进程连续中断",error.getMessage());
      assertEquals(1,calls.get());
    } finally {server.stop(0);}
  }

  @Test void internalTracebacksAreNotShownAsDocumentErrors() throws Exception {
    var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
    server.createContext("/internal/sources/inspect",exchange->{
      exchange.getRequestBody().readAllBytes();
      byte[] result="Internal Server Error".getBytes(StandardCharsets.UTF_8);
      exchange.sendResponseHeaders(500,result.length);
      try(var output=exchange.getResponseBody()){output.write(result);}
    });
    server.start();
    try {
      var error=assertThrows(IllegalArgumentException.class,
          ()->engine(server).inspect("数据.xlsx",new byte[]{1}));
      assertEquals("文档解析失败：文档解析服务暂时不可用，请稍后重新上传",error.getMessage());
    } finally {server.stop(0);}
  }
  @Test void admissionRejectionWaitsAndReplaysIdenticalDocumentUntilAdmitted() throws Exception {
    var requests=new ArrayList<byte[]>();
    var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
    server.createContext("/internal/sources/inspect",exchange->{
      requests.add(exchange.getRequestBody().readAllBytes());
      boolean busy=requests.size()<3;
      byte[] result=(busy?"{\"code\":\"CAPACITY_EXCEEDED\",\"detail\":\"文档解析等待队列已满\"}":"{\"metadata\":{},\"status\":\"PARSED\"}").getBytes(StandardCharsets.UTF_8);
      exchange.sendResponseHeaders(busy?503:200,result.length);
      try(var output=exchange.getResponseBody()){output.write(result);}
    });
    server.start();
    try {
      assertEquals("PARSED",engine(server).inspect("完整井史.doc",new byte[]{0,1,2,3}).get("status"));
      assertEquals(3,requests.size());
      assertTrue(requests.stream().allMatch(bytes->Arrays.equals(requests.get(0),bytes)));
    } finally {server.stop(0);}
  }

}
