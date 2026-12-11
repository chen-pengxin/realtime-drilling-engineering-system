package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import com.alibaba.fastjson.JSON;
import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

/** No business database: capture the exact JSON written by the result store. */
class InfeasiblePlanningResultTest {
  static class MemoryDb extends JdbcTemplate {
    final List<String> statements=new ArrayList<>();
    final List<Object[]> writes=new ArrayList<>();
    @Override public int update(String sql,Object... args){statements.add(sql);writes.add(args);return 1;}
    @Override public <T> T queryForObject(String sql,Class<T> type){
      assertEquals("SELECT LAST_INSERT_ID()",sql);return type.cast(9001L);
    }
  }
  @Test void httpAndHistoryPersistenceKeepInfeasibleCandidateAndDiagnostics() throws Exception {
    var expected=new LinkedHashMap<String,Object>();
    expected.put("status","INFEASIBLE");expected.put("feasible_solution",false);
    expected.put("stop_reason","NO_FEASIBLE_INITIAL_POINT");expected.put("total_length",20.);
    expected.put("target_error",1.25);expected.put("trajectory",List.of(Map.of("md",100.,"north",0.),Map.of("md",120.,"north",1.)));
    expected.put("segments",List.of(Map.of("segment_no",1,"segment_length",20.,"start_md",100.,"end_md",120.,"constraint_status","FAIL")));
    expected.put("constraint_violations",List.of("靶心距离不满足（实际 1.25 m，要求 ≤ 0.5 m）"));
    expected.put("diagnostics",Map.of("candidate_available",true,"constraints",List.of(Map.of("actual",1.25,"limit",.5,"passed",false))));
    expected.put("target_selection",Map.of("target_id",7,"target_name","靶点1","policy","NEAREST_UPCOMING_CONSTRAINED"));
    byte[] response=JSON.toJSONString(expected).getBytes(StandardCharsets.UTF_8);
    var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
    server.createContext("/",exchange->{
      exchange.getRequestBody().readAllBytes();exchange.getResponseHeaders().set("Content-Type","application/json");
      exchange.sendResponseHeaders(200,response.length);exchange.getResponseBody().write(response);exchange.close();
    });
    server.start();
    try{
      var db=new MemoryDb();var engine=new NativeEngineSupport(db);
      AutomationRuntimeTest.inject(engine,"url","http://127.0.0.1:"+server.getAddress().getPort());
      var input=new LinkedHashMap<String,Object>(Map.of("well_group_id",1L,"well_id",2L,"current_survey_version_id",3L,"target_id",7L,"solver","ALL"));
      var result=engine.json("/trajectory-plan/solve",input);
      var normalized=JSON.parseObject(JSON.toJSONString(expected));
      for(var key:normalized.keySet())assertEquals(normalized.get(key),result.get(key),key);
      assertNotNull(result.get("transport_timing"));
      new AlgorithmResultStore(db,null).save("REPLANNING",input,result,"isolated-test");
      assertEquals(2,db.writes.size());assertTrue(db.statements.get(0).contains("INSERT INTO trajectory_plan"));
      var stored=JSON.parseObject(String.valueOf(db.writes.get(0)[9]));
      for(var key:normalized.keySet())assertEquals(normalized.get(key),stored.get(key),key);
      assertEquals("INFEASIBLE",db.writes.get(0)[8]);assertEquals(20.,((Number)db.writes.get(0)[6]).doubleValue());assertEquals(1.25,((Number)db.writes.get(0)[7]).doubleValue());
      assertEquals(9001L,result.get("plan_id"));assertEquals("REPLANNING:9001",result.get("history_record_key"));
      assertTrue(db.statements.get(1).contains("trajectory_plan_segment"));
    }finally{server.stop(0);}
  }
}
