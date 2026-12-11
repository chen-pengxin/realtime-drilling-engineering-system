package com.ruoyi.web.controller.drilling.centers;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;

class SimulatorConnectorSettingsTest {
  Map<String,Object> sender(String type) {
    return new HashMap<>(Map.of("name","F51：测试","transport",type,"bind_host","127.0.0.1","send_port",18863,
        "bit_id","source-1","wire_north","TRUE_NORTH","sql_table","f51_scene_5"));
  }
  @Test void readsActualHttpSourceWithBearerAndRejectsWrongTokenWithoutLeakingIt() throws Exception {
    var server=com.sun.net.httpserver.HttpServer.create(new java.net.InetSocketAddress("127.0.0.1",0),0);
    server.createContext("/api/bits",exchange->{
      boolean authorized="Bearer isolated-token".equals(exchange.getRequestHeaders().getFirst("Authorization"));
      byte[] data=com.alibaba.fastjson.JSON.toJSONBytes(Map.of("bits",List.of(sender("WITS_TCP"))));
      exchange.sendResponseHeaders(authorized?200:401,data.length);exchange.getResponseBody().write(data);exchange.close();
    });
    server.start();
    try {
      var client=java.net.http.HttpClient.newHttpClient();
      String address="http://127.0.0.1:"+server.getAddress().getPort();
      var result=SimulatorConnectorSettings.fetch(client,address,"isolated-token");
      assertEquals(1,((List<?>)result.get("rows")).size());assertFalse(result.toString().contains("isolated-token"));
      for(String token:List.of("","wrong-token")) {
        var error=assertThrows(IllegalArgumentException.class,()->SimulatorConnectorSettings.fetch(client,address,token));
        assertEquals("模拟器管理服务访问令牌无效或未填写",error.getMessage());
      }
    } finally {server.stop(0);}
  }

  @Test void doesNotAcceptRemoteHostsPathsCredentialsOrRedirectTargets() {
    assertEquals("http://127.0.0.1:18800/api/bits",SimulatorConnectorSettings.managementUri("http://127.0.0.1:18800/").toString());
    for(String address:List.of("https://127.0.0.1:18800","http://localhost:18800","http://192.168.1.2:18800","http://127.0.0.1:18800/other","http://user@127.0.0.1:18800","http://127.0.0.1:18800?token=secret"))
      assertThrows(IllegalArgumentException.class,()->SimulatorConnectorSettings.managementUri(address));
  }
  @Test void mapsActualProtocolsAndIdentifiersInsteadOfSceneOrder() {
    var soap=sender("WITSML_1_4_1");soap.put("witsml_protocol","SOAP");soap.put("well_uid","well3");soap.put("wellbore_uid","bore3");soap.put("trajectory_uid","traj3");
    var result=SimulatorConnectorSettings.map(soap);
    assertEquals("http://127.0.0.1:18863/store",result.get("endpoint"));
    var config=(Map<?,?>)result.get("config");assertEquals("SOAP",config.get("witsmlProtocol"));assertEquals("bore3",config.get("wellboreUid"));
    assertFalse(config.containsKey("wellboreId"));assertFalse(result.containsKey("credential"));
    var etp=sender("WITSML_2_0");etp.put("witsml_protocol","ETP12");etp.put("object_uri","eml:///witsml20.Trajectory(test)");
    assertEquals("ws://127.0.0.1:18863/etp",SimulatorConnectorSettings.map(etp).get("endpoint"));
    assertEquals("tcp://127.0.0.1:18863",SimulatorConnectorSettings.map(sender("WITS_TCP")).get("endpoint"));
  }
  @Test void neverInventsDeviceOrDatabaseAddressesOrCredentials() {
    assertEquals(false,SimulatorConnectorSettings.map(sender("SERIAL")).get("ready"));
    assertEquals(false,SimulatorConnectorSettings.map(sender("SQLITE")).get("ready"));
    var serial=sender("SERIAL");serial.put("endpoint","/actual/serial/source-1");
    assertEquals("/actual/serial/source-1",SimulatorConnectorSettings.map(serial).get("endpoint"));
    var sqlite=sender("SQLITE");sqlite.put("endpoint","sqlite:////actual/source.sqlite");
    var result=SimulatorConnectorSettings.map(sqlite);
    assertEquals("sqlite:////actual/source.sqlite",result.get("endpoint"));
    assertEquals(true,((Map<?,?>)result.get("config")).get("backfillOnReconnect"));
    var sql=sender("SQL_SERVER");sql.put("endpoint","SQL_SERVER（凭据环境变量：SECRET）");
    assertEquals("",SimulatorConnectorSettings.map(sql).get("endpoint"));
    assertFalse(SimulatorConnectorSettings.map(sql).toString().contains("SECRET"));
  }
}
