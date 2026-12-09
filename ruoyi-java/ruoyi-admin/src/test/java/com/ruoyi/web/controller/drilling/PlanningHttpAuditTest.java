package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import com.alibaba.fastjson.JSON;
import java.nio.file.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

/** Opt-in real numerical HTTP verification; no business database is connected. */
class PlanningHttpAuditTest {
  @Test void fiveScenariosThroughTheProductionHttpClient() throws Exception {
    String input=System.getProperty("drilling.audit.requests");
    org.junit.jupiter.api.Assumptions.assumeTrue(input!=null);
    Path output=Path.of(System.getProperty("drilling.audit.output"));Files.createDirectories(output);
    var engine=new NativeEngineSupport(new JdbcTemplate());
    AutomationRuntimeTest.inject(engine,"url","http://127.0.0.1:8000");
    var summary=new ArrayList<Map<String,Object>>();
    for(String name:List.of("grid-drop","grid-turn","grid-hold","horizontal-selected","grid-collision")){
      var inputFile=JSON.parseObject(Files.readString(Path.of(input,name+"-candidate.json")));
      var request=SourceRegistryController.obj(inputFile.get("raw"));
      request.put("sliding_curvature_deg_per_30m",10.);request.put("composite_curvature_deg_per_30m",1.);
      var options=SourceRegistryController.obj(request.get("native_options"));options.put("realtime_mode",true);options.put("realtime_max_wait_seconds",30.);request.put("native_options",options);
      long started=System.nanoTime();var result=engine.json("/trajectory-plan/solve",request);double elapsed=(System.nanoTime()-started)/1e9;
      var row=new LinkedHashMap<String,Object>();row.put("scenario",name);row.put("java_client_seconds",elapsed);
      for(String key:List.of("status","feasible_solution","solver_converged","constraint_violations","timing","transport_timing","target_position_audit"))row.put(key,result.get(key));
      Files.writeString(output.resolve(name+"-http-result.json"),JSON.toJSONString(result));summary.add(row);Files.writeString(output.resolve("http-timings.json"),JSON.toJSONString(summary));
      assertEquals(true,result.get("feasible_solution"),name+": "+result.get("constraint_violations"));
      assertEquals(List.of(),result.get("constraint_violations"));
      assertEquals(true,SourceRegistryController.obj(result.get("target_position_audit")).get("passed"));
    }
  }
}
