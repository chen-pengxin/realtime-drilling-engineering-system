package com.ruoyi.web.controller.operations;

import com.alibaba.fastjson.JSON;
import com.ruoyi.framework.web.domain.Server;
import java.net.URI;
import java.net.http.*;
import java.time.*;
import java.util.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

@Service
public class OperationsHealthService {
  private final OperationsSupport ops;
  private final GpuMonitorService gpus;
  private final HttpClient client =
      HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(2)).build();

  @org.springframework.beans.factory.annotation.Autowired
  private com.ruoyi.web.controller.drilling.AlgorithmServiceRoutes routes;

  public OperationsHealthService(OperationsSupport ops, GpuMonitorService gpus) {
    this.ops = ops;
    this.gpus = gpus;
  }

  public Map<String, Object> services() {
    Map<String, Object> result = new LinkedHashMap<>();
    result.put("java", Map.of("status", "UP"));
    long start = System.nanoTime();
    try {
      ops.jdbc.queryForObject("SELECT 1", Integer.class);
      result.put(
          "database", Map.of("status", "UP", "latencyMs", (System.nanoTime() - start) / 1000000));
    } catch (Exception e) {
      result.put("database", Map.of("status", "DOWN", "message", "数据库连接失败"));
    }
    var checks=new LinkedHashMap<String,java.util.concurrent.CompletableFuture<Map<String,Object>>>();
    var byAddress=new HashMap<String,java.util.concurrent.CompletableFuture<Map<String,Object>>>();
    for(var entry:routes.healthEndpoints().entrySet())checks.put(entry.getKey(),byAddress.computeIfAbsent(entry.getValue(),address->java.util.concurrent.CompletableFuture.supplyAsync(()->checkAlgorithm(address))));
    var nodes=new LinkedHashMap<String,Object>();boolean up=true;
    for(var entry:checks.entrySet()){var value=entry.getValue().join();nodes.put(entry.getKey(),value);up&="UP".equals(value.get("status"));}
    result.put("algorithm",Map.of("status",up?"UP":"DOWN","nodes",nodes));
    return result;
  }

  private Map<String,Object> checkAlgorithm(String address){
    long started=System.nanoTime();
    try{
      var response=client.send(com.ruoyi.web.controller.drilling.AlgorithmServiceAuth.request(URI.create(address)).timeout(Duration.ofSeconds(2)).GET().build(),HttpResponse.BodyHandlers.ofString());
      var body=JSON.parseObject(response.body(),Map.class);
      boolean ok=response.statusCode()==200&&body!=null&&Set.of("ok","healthy","up").contains(String.valueOf(body.get("status")).toLowerCase());
      return Map.of("status",ok?"UP":"DOWN","httpStatus",response.statusCode(),"latencyMs",(System.nanoTime()-started)/1000000);
    }catch(InterruptedException e){Thread.currentThread().interrupt();return Map.of("status","DOWN","message","健康检查已中断");}
    catch(Exception e){return Map.of("status","DOWN","message","独立算法服务连接失败或超时");}
  }

  public Map<String, Object> snapshot() throws Exception {
    Map<String, Object> r = new LinkedHashMap<>();
    Server server = new Server();
    server.copyTo();
    r.put("server", server);
    r.put("gpu", gpus.snapshot());
    r.put("services", services());
    r.put("checkedAt", OffsetDateTime.now(ZoneId.of("Asia/Shanghai")).toString());
    r.put("refreshSeconds", ops.intSetting("drilling.monitor.refreshSeconds", 30));
    r.put(
        "connectors",
        ops.jdbc.queryForList(
            "SELECT c.connector_id AS connectorId,c.connector_name AS"
                + " connectorName,c.connector_type AS connectorType,c.well_group_id AS"
                + " wellGroupId,f.well_group_name AS wellGroupName,c.status,c.last_heartbeat AS"
                + " lastHeartbeat,CASE WHEN c.last_error IS NULL OR c.last_error='' THEN FALSE ELSE"
                + " TRUE END AS hasError FROM drilling_realtime_connector c JOIN drilling_well_group f"
                + " ON f.well_group_id=c.well_group_id WHERE f.status='0' ORDER BY c.connector_id DESC"
                + " LIMIT 100"));
    r.put(
        "tasks",
        ops.jdbc.queryForList(
            "SELECT 'PREDICTION' AS taskType,status,COUNT(*) AS count FROM prediction_task GROUP BY"
                + " status UNION ALL SELECT 'MODEL_UPDATE',status,COUNT(*) FROM training_task GROUP"
                + " BY status"));
    return r;
  }
}
