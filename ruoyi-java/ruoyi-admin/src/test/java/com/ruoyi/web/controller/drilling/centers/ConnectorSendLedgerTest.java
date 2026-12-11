package com.ruoyi.web.controller.drilling.centers;

import static org.junit.jupiter.api.Assertions.*;
import com.alibaba.fastjson.JSON;
import com.ruoyi.common.core.domain.entity.SysUser;
import com.ruoyi.common.utils.spring.SpringUtils;
import com.ruoyi.framework.security.DrillingDataScope;
import com.ruoyi.web.controller.drilling.TrajectoryInputSupport;
import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.lang.reflect.Field;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;
import org.apache.shiro.mgt.DefaultSecurityManager;
import org.apache.shiro.subject.*;
import org.apache.shiro.util.ThreadContext;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.support.DefaultListableBeanFactory;
import org.springframework.jdbc.core.JdbcTemplate;

class ConnectorSendLedgerTest {
  @Test void sendRecordsTransportWithoutInventingAckAndLogsFailureAndReleasesLease() throws Exception {
    var http=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
    var status=new AtomicInteger(200);
    http.createContext("/internal/connectors/write",exchange->{
      var wire=JSON.parseObject(new String(exchange.getRequestBody().readAllBytes(),StandardCharsets.UTF_8));
      assertEquals(2,wire.getJSONArray("stations").size());
      byte[] data="{\"count\":2,\"delivery\":\"TRANSPORT_SENT\"}".getBytes(StandardCharsets.UTF_8);
      exchange.sendResponseHeaders(status.get(),data.length);exchange.getResponseBody().write(data);exchange.close();
    });
    http.start();var db=new Db();var lease=new ConnectorRunLease(db){
      @Override public String acquire(Long field,Long id,boolean reading){return "test-lease";}
      @Override public void release(Long id,String token){db.released++;}
    };
    var support=new BusinessCenterSupport(db){
      @Override public void write(Long id){}
      @Override public Map<String,Object> row(String source,Long field,String key,boolean lock){return Map.of();}
      @Override public void logOperation(Long field,String action,String type,String id,Object details){}
    };
    var trajectories=new TrajectoryInputSupport(db,null){
      @Override public Map<String,Object> version(Long field,Long id){return Map.of("well_id",42L,"wellbore_id",84L,"version_no",1,"reference",Map.of(),"stations",List.of(Map.of("md",0,"inclination",0,"azimuth",0),Map.of("md",100,"inclination",1,"azimuth",2)));}
    };
    var controller=new ConnectorCenterController(support,null,null,null,null,trajectories);
    inject(controller,"leases",lease);inject(controller,"algorithmUrl","http://127.0.0.1:"+http.getAddress().getPort());inject(controller,"workerToken","");
    var user=new SysUser();user.setUserId(91L);user.setLoginName("send-ledger-test");
    ThreadContext.bind(new Subject.Builder(new DefaultSecurityManager()).principals(new SimplePrincipalCollection(user,"test")).authenticated(true).buildSubject());
    try{
      controller.send(13L,Map.of("id",77L,"versionId",9L));
      var args=db.writes.get(0);assertEquals("TRANSPORT_SENT",args[2]);
      assertEquals(2,args[4]);assertEquals(0,args[5]);assertNull(args[6]);
      var timings=JSON.parseObject((String)args[9]);assertEquals("SEND",timings.get("direction"));assertTrue(timings.getDoubleValue("send_total_ms")>=0);
      status.set(503);
      assertThrows(IllegalArgumentException.class,()->controller.send(13L,Map.of("id",77L,"versionId",9L)));
      assertEquals(2,db.writes.size());assertEquals(2,db.released);
      assertTrue(db.sql.get(1).contains("'FAILED'"));
      assertEquals("SEND",JSON.parseObject((String)db.writes.get(1)[4]).get("direction"));
      assertTrue(db.sql.stream().allMatch(sql->sql.contains("INTERVAL 90 DAY")));
    }finally{ThreadContext.unbindSubject();http.stop(0);}
  }
  private static void inject(Object object,String key,Object value) throws Exception {Field field=object.getClass().getDeclaredField(key);field.setAccessible(true);field.set(object,value);}
  private static class Db extends JdbcTemplate {
    int released;List<String> sql=new ArrayList<>();List<Object[]> writes=new ArrayList<>();
    @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
      if(sql.startsWith("SELECT * FROM drilling_realtime_connector"))return List.of(Map.of("connector_type","WITS_TCP","well_id",42L,"endpoint_uri","tcp://127.0.0.1:19000","config_json","{\"wellboreId\":84}"));
      if(sql.startsWith("SELECT w.well_name"))return List.of(Map.of("well_name","test-well","wellbore_name","test-bore"));
      throw new AssertionError(sql);
    }
    @Override public int update(String statement,Object... args){sql.add(statement);writes.add(args);return 1;}
  }
}
