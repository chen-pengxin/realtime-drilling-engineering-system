package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import java.net.URI;
import java.net.http.*;
import java.time.Duration;
import java.util.*;
import org.springframework.stereotype.Service;
import org.springframework.scheduling.annotation.Scheduled;

@Service
public class RuntimeConfigurationService {
  private final RuntimeParameters parameters;
  private final AlgorithmServiceRoutes routes;
  private final AutomationCoordinator automation;
  private final AutomationEventStream events;
  private final com.ruoyi.web.controller.drilling.centers.ConnectorCenterController connectors;
  private final org.springframework.scheduling.concurrent.ThreadPoolTaskScheduler scheduler;
  private final HttpClient client=HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1).connectTimeout(Duration.ofSeconds(2)).build();
  private volatile List<Map<String,Object>> services=List.of();
  private long nextSync;
  private final org.springframework.core.env.Environment environment;
  public RuntimeConfigurationService(RuntimeParameters parameters,AlgorithmServiceRoutes routes,AutomationCoordinator automation,
      AutomationEventStream events,com.ruoyi.web.controller.drilling.centers.ConnectorCenterController connectors,
      org.springframework.scheduling.concurrent.ThreadPoolTaskScheduler scheduler,org.springframework.core.env.Environment environment){
    this.environment=environment;this.parameters=parameters;this.routes=routes;this.automation=automation;this.events=events;this.connectors=connectors;this.scheduler=scheduler;
  }
  @Scheduled(fixedDelay=1000,initialDelay=3000) public synchronized void reconcile(){
    if(System.nanoTime()<nextSync)return;
    try{parameters.load();applyBackend();syncAlgorithms();}
    catch(Exception error){org.slf4j.LoggerFactory.getLogger(getClass()).warn("运行配置同步失败: {}",error.getClass().getSimpleName());}
    finally{nextSync=System.nanoTime()+RuntimeParameters.integer("runtime.syncSeconds")*1000000000L;}
  }
  public synchronized Map<String,Object> save(long revision,Map<String,Object> values,String operator){
    parameters.save(revision,values,operator);applyBackend();syncAlgorithms();return status();
  }
  public synchronized Map<String,Object> retry(){parameters.load();applyBackend();syncAlgorithms();return status();}
  private void applyBackend(){
    automation.applyRuntimeConfiguration();events.applyRuntimeConfiguration();connectors.applyRuntimeConfiguration();
    NeighborScreeningSupport.applyRuntimeConfiguration();scheduler.setPoolSize(RuntimeParameters.integer("scheduler.workers"));
  }
  private void syncAlgorithms(){
    var addresses=new LinkedHashMap<String,List<String>>();
    routes.healthEndpoints().forEach((role,url)->addresses.computeIfAbsent(url.replaceAll("/health$","/internal/runtime-config"),k->new ArrayList<>()).add(role));
    var result=new ArrayList<Map<String,Object>>();
    for(var entry:addresses.entrySet()){
      var row=new LinkedHashMap<String,Object>();row.put("roles",entry.getValue());row.put("address",entry.getKey());
      try{
        var request=AlgorithmServiceAuth.request(URI.create(entry.getKey())).timeout(Duration.ofSeconds(5))
          .header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(JSON.toJSONString(Map.of("revision",parameters.revision(),"values",parameters.desired())))).build();
        var response=client.send(request,HttpResponse.BodyHandlers.ofString());
        if(response.statusCode()==200){row.putAll(JSON.parseObject(response.body()));row.put("status","CONNECTED");}
        else {row.put("status",response.statusCode()==409?"WAITING_IDLE":"SYNC_FAILED");row.put("message",response.statusCode()==409?"任务运行中，空闲后自动重试":syncFailure(response));
          // Fetch actual values even while a requested pool change is pending.
          var actual=client.send(AlgorithmServiceAuth.request(URI.create(entry.getKey())).timeout(Duration.ofSeconds(3)).GET().build(),HttpResponse.BodyHandlers.ofString());
          if(actual.statusCode()==200)row.putAll(JSON.parseObject(actual.body()));
        }
      }catch(Exception error){row.put("status","OFFLINE");row.put("message","服务不可达，恢复后自动同步");if(error instanceof InterruptedException)Thread.currentThread().interrupt();}
      result.add(row);
    }
    services=List.copyOf(result);
  }
  private String syncFailure(HttpResponse<String> response){
    try {String detail=JSON.parseObject(response.body()).getString("detail");if(detail!=null&&detail.length()<500)return detail;}
    catch(RuntimeException ignored){}
    return "配置同步未完成（HTTP "+response.statusCode()+"）";
  }
  private List<Map<String,Object>> deployment(){
    var rows=new ArrayList<Map<String,Object>>();
    for(var spec:new String[][]{
      {"server.port","业务后端监听端口","8080"},
      {"spring.datasource.druid.master.url","业务数据库地址",""},
      {"spring.datasource.druid.master.username","业务数据库用户名",""},
      {"spring.datasource.druid.master.password","业务数据库密码","secret"},
      {"drilling.algorithm.url","默认计算服务地址","http://localhost:8000"},
      {"drilling.parsing.url","文件解析服务地址","沿用默认计算服务"},
      {"drilling.prediction.url","预测服务地址","沿用默认计算服务"},
      {"drilling.planning.url","再规划服务地址","沿用默认计算服务"},
      {"drilling.training.url","训练服务地址","沿用默认计算服务"},
      {"drilling.connector.url","连接器服务地址","沿用默认计算服务"},
      {"drilling.collision.url","防碰服务地址","沿用默认计算服务"},
      {"ruoyi.profile","业务上传存储根目录",""},
      {"drilling.storage.endpoint","业务对象存储地址",""},
      {"drilling.storage.bucket","业务对象存储桶","drilling-files"},
      {"drilling.storage.access-key","业务对象存储访问密钥","secret"},
      {"drilling.storage.secret-key","业务对象存储私有密钥","secret"},
      {"drilling.connector.token","连接器访问令牌","secret"},
      {"drilling.connector.credential-key","连接器凭据加密密钥","secret"},
      {"drilling.training.callback-token","训练回调令牌","secret"},
      {"DRILLING_SERVICE_TOKEN","计算服务访问令牌","secret"}}){
      String value=environment.getProperty(spec[0],"secret".equals(spec[2])?"":spec[2]);
      if(value.isBlank()&&spec[0].equals("drilling.connector.token"))value=environment.getProperty("DRILLING_CONNECTOR_TOKEN","");
      if(value.isBlank()&&spec[0].equals("drilling.connector.credential-key"))value=environment.getProperty("DRILLING_CONNECTOR_CREDENTIAL_KEY","");
      if("secret".equals(spec[2]))value=value.isBlank()?"未配置":"已配置";
      if(spec[0].endsWith(".url"))value=value.replaceAll("(?i)(password|passwd|pwd|token|secret)=[^&;]*","$1=***").replaceAll("//[^/@]+@","//***@");
      rows.add(Map.of("key",spec[0],"label",spec[1],"value",value.isBlank()?"未配置":value));
    }
    for(int i=0;i<services.size();i++){
      Object deployment=services.get(i).get("deployment");
      if(deployment instanceof List<?> list)for(Object item:list){var row=new LinkedHashMap<>(SourceRegistryController.obj(item));row.put("label","计算服务 "+(i+1)+" · "+row.get("label"));rows.add(row);}
    }
    return rows;
  }
  public Map<String,Object> status(){
    return Map.of("schema",RuntimeParameters.schema(),"revision",parameters.revision(),"values",parameters.desired(),
      "backendValues",RuntimeParameters.backendValues(),"services",services,"deployment",deployment());
  }
}
