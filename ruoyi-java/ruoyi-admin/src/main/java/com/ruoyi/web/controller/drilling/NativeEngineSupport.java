package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import com.ruoyi.common.utils.ShiroUtils;
import com.ruoyi.framework.security.DrillingDataScope;
import java.net.URI;
import java.net.http.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.Duration;
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ConcurrentMap;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;

@Service
@org.springframework.context.annotation.DependsOn("runtimeParameters")
public class NativeEngineSupport {
  static final class CapacityBusy extends ResponseStatusException {
    CapacityBusy(){super(HttpStatus.SERVICE_UNAVAILABLE,"当前计算资源已满，请稍后重试");}
  }

  private final Map<String, CachedConfirmation> confirmationCache = Collections.synchronizedMap(
      new LinkedHashMap<>(64,.75f,true) {
        @Override protected boolean removeEldestEntry(Map.Entry<String,CachedConfirmation> entry) { return size()>RuntimeParameters.integer("http.confirmationEntries"); }
      });

  private record CachedConfirmation(long expiresAtNanos, Map<String, Object> value) {}
  private final JdbcTemplate jdbc;
  private final Map<String,Boolean> collisionGeometry=Collections.synchronizedMap(new LinkedHashMap<>(128,.75f,true){
    @Override protected boolean removeEldestEntry(Map.Entry<String,Boolean> entry){return size()>RuntimeParameters.integer("http.geometryEntries");}
  });
  @org.springframework.beans.factory.annotation.Autowired private EngineeringConfigService engineeringConfigs;
  private final HttpClient http =
      HttpClient.newBuilder()
          .version(HttpClient.Version.HTTP_1_1)
          .connectTimeout(Duration.ofSeconds(RuntimeParameters.integer("http.connectSeconds")))
          .build();

  @Value("${drilling.algorithm.url:http://localhost:8000}")
  private String url;
  @org.springframework.beans.factory.annotation.Autowired(required=false) private AutomationOutbox automation;
  @org.springframework.beans.factory.annotation.Autowired(required=false) private AlgorithmServiceRoutes services;

  String endpoint(String path){return services==null?(path.startsWith("/internal/")?base().replaceAll("/api/algorithm$","")+path:base()+path):services.endpoint(path);}

  public NativeEngineSupport(JdbcTemplate jdbc) {
    this.jdbc = jdbc;
  }

  public String base() {
    String s = url.replaceAll("/$", "");
    return s.endsWith("/api/algorithm") ? s : s + "/api/algorithm";
  }

  @SuppressWarnings("unchecked")
  public Map<String, Object> json(String path, Object body) {
    if("/anti-collision/network-scan".equals(path) && body instanceof Map<?,?> request) {
      var complete=new LinkedHashMap<String,Object>();request.forEach((k,v)->{if(!k.toString().startsWith("_"))complete.put(k.toString(),v);});
      // Audit metadata stays on the authoritative gateway request/snapshot.
      // Numerical scanning reads geometry, topology and uncertainty only.
      complete.remove("input_versions");complete.remove("evaluation_context");
      var keys=new ArrayList<String>();var neighbors=new ArrayList<Map<String,Object>>();
      for(Object item:(List<?>)complete.get("neighbors")) {
        // These are already canonical server-bound inputs. Normalizing a
        // neighbor map recursively would clone all its immutable stations.
        var row=new LinkedHashMap<>((Map<String,Object>)item);
        String key=collisionGeometryKey(row);row.put("geometry_key",key);keys.add(key);neighbors.add(row);
      }
      complete.put("neighbors",neighbors);var compact=new LinkedHashMap<>(complete);var sent=new ArrayList<Map<String,Object>>();
      for(var row:neighbors)sent.add(CollisionGeometryWire.neighbor(row,collisionGeometry.containsKey(row.get("geometry_key"))));
      compact.put("neighbors",sent);
      Map<String,Object> result;
      boolean live=Boolean.TRUE.equals(request.get("_realtime_collision"));
      try {result=collisionRequest(path,compact,live);}catch(IllegalArgumentException error){
        if(error.getMessage()==null||!error.getMessage().contains("COLLISION_GEOMETRY_CACHE_MISS"))throw error;
        // Pure evaluation only: a restarted/evicted worker safely requests
        // full immutable geometry before doing numerical work or persistence.
        collisionGeometry.clear();
        complete.put("neighbors",neighbors.stream().map(row->CollisionGeometryWire.neighbor(row,false)).toList());
        result=collisionRequest(path,complete,live);
      }
      for(String key:keys)collisionGeometry.put(key,true);return result;
    }
    if(planningInputPath(path) && body instanceof Map<?,?> request){
      return jsonRequest(path,planningWire(request));
    }
    return jsonRequest(path,body);
  }

  static String collisionGeometryKey(Map<String,Object> row){
    var identity=new LinkedHashMap<String,Object>();
    for(String column:List.of("survey_version_id","canonical_coordinates","origin_north","origin_east","origin_tvd"))identity.put(column,row.get(column));
    // Coordinates are absolute in the selected grid. An explicit convergence
    // lets all reference wellheads share the same immutable neighbor geometry.
    identity.put("frame",TrajectoryInputSupport.calculationFrame(SourceRegistryController.obj(SourceRegistryController.obj(row.get("uncertainty")).get("calculation_frame"))));
    return hash(SurveyVersionMetadata.canonical(identity));
  }

  private Map<String,Object> jsonRequest(String path,Object body) {
    return jsonRequest(path,body,Duration.ofSeconds(RuntimeParameters.integer(path.equals("/engine/validate") ? "http.validateSeconds" : path.equals("/survey/reduce") ? "http.reduceSeconds" : "http.requestSeconds")));
  }
  public Map<String,Object> json(String path,Object body,Duration timeout) {
    if(timeout==null||timeout.isZero()||timeout.isNegative())throw new IllegalArgumentException("计算超时时间必须大于0");
    return jsonRequest(path,planningInputPath(path)&&body instanceof Map<?,?> request?planningWire(request):body,timeout);
  }
  private static boolean planningInputPath(String path){
    return EngineeringAlgorithmRoute.planningSolve(path)||"/trajectory-plan/assess".equals(path);
  }
  static Map<String,Object> planningWire(Map<?,?> request){
    var wire=new LinkedHashMap<String,Object>();
    request.forEach((key,value)->{if(!key.toString().startsWith("_"))wire.put(key.toString(),value);});
    // Keep this association in the Java request for authorization and saved
    // task history; the strict numerical PlanningInput has no alarm_id field.
    wire.remove("alarm_id");
    if(wire.get("obstacles") instanceof List<?> list)wire.put("obstacles",list.stream().map(SourceRegistryController::obj).map(row->CollisionGeometryWire.neighbor(row,false)).toList());
    return wire;
  }
  private Map<String,Object> jsonRequest(String path,Object body,Duration timeout) {
    return jsonRequest(path,body,timeout,false);
  }
  private Map<String,Object> collisionRequest(String path,Object body,boolean live){
    return jsonRequest(path,body,Duration.ofSeconds(RuntimeParameters.integer("http.requestSeconds")),live);
  }
  private Map<String,Object> jsonRequest(String path,Object body,Duration timeout,boolean live) {
    try {
      long serializationStarted=System.nanoTime();
      String encoded=body==null?null:JSON.toJSONString(body,com.alibaba.fastjson.serializer.SerializerFeature.DisableCircularReferenceDetect);
      long serialized=System.nanoTime();
      var builder =
          com.ruoyi.web.controller.drilling.AlgorithmServiceAuth.request(URI.create(endpoint(path))).timeout(timeout);
      if(live)builder.header("X-Collision-Priority","live");
      var req =
          body == null
              ? builder.GET().build()
              : builder
                  .header("Content-Type", "application/json")
                  .POST(HttpRequest.BodyPublishers.ofString(encoded))
                  .build();
      // A pooled keep-alive connection may be reset while the algorithm
      // process stays healthy. Retry only pure view sampling / GET reads;
      // replaying a solve, import or publication could duplicate side effects.
      var res = sendJson(req, body == null || "/survey/sample".equals(path));
      for(int attempt=0;res.statusCode()==503&&res.body().contains("CAPACITY_EXCEEDED")&&attempt<RuntimeParameters.integer("http.capacityRetries");attempt++){
        // Admission rejected before execution; replay cannot duplicate work.
        Thread.sleep(100L*(attempt+1)+java.util.concurrent.ThreadLocalRandom.current().nextLong(50));
        res=sendJson(req,false);
      }
      long returned=System.nanoTime();
      if(res.statusCode()==503&&res.body().contains("CAPACITY_EXCEEDED"))throw new CapacityBusy();
      if(res.statusCode()>=500)throw new IllegalStateException("计算工作进程暂时不可用："+res.body().substring(0,Math.min(800,res.body().length())));
      if (res.statusCode() >= 300)
        throw new IllegalArgumentException(
            "计算服务拒绝请求：" + res.body().substring(0, Math.min(1000, res.body().length())));
      var result=JSON.parseObject(res.body(), Map.class);
      if("/anti-collision/network-scan".equals(path)||EngineeringAlgorithmRoute.planningSolve(path))result.put("transport_timing",Map.of(
          "request_serialization_seconds",(serialized-serializationStarted)/1e9,
          "http_round_trip_seconds",(returned-serialized)/1e9,
          "response_decode_seconds",(System.nanoTime()-returned)/1e9,
          "request_characters",encoded.length(),"response_characters",res.body().length()));
      return result;
    } catch (ResponseStatusException e) {
      throw e;
    } catch (IllegalArgumentException | IllegalStateException e) {
      throw e;
    } catch (InterruptedException e) {
      Thread.currentThread().interrupt();
      throw new IllegalStateException("计算请求已取消，请重新读取", e);
    } catch (Exception e) {
      throw new IllegalStateException("计算服务连接中断或超时，请检查算法服务与网络后重试", e);
    }
  }

  private HttpResponse<String> sendJson(HttpRequest request, boolean retryable)
      throws java.io.IOException, InterruptedException {
    try {
      return http.send(request, HttpResponse.BodyHandlers.ofString());
    } catch (java.io.IOException error) {
      if (!retryable || error instanceof HttpTimeoutException) throw error;
      return http.send(request, HttpResponse.BodyHandlers.ofString());
    }
  }

  public byte[] binary(String path, Object body) {
    try {
      var req =
          com.ruoyi.web.controller.drilling.AlgorithmServiceAuth.request(URI.create(endpoint(path)))
              .timeout(Duration.ofSeconds(RuntimeParameters.integer("http.exportSeconds")))
              .header("Content-Type", "application/json")
              .POST(HttpRequest.BodyPublishers.ofString(JSON.toJSONString(body,com.alibaba.fastjson.serializer.SerializerFeature.DisableCircularReferenceDetect)))
              .build();
      var res = http.send(req, HttpResponse.BodyHandlers.ofByteArray());
      if (res.statusCode() >= 300)
        throw new IllegalArgumentException(new String(res.body(), StandardCharsets.UTF_8));
      return res.body();
    } catch (IllegalArgumentException | IllegalStateException e) {
      throw e;
    } catch (Exception e) {
      throw new IllegalStateException("导出服务不可用", e);
    }
  }

  public Map<String, Object> inspect(String name, byte[] bytes) {
    return inspect(name,bytes,"","");
  }

  public Map<String,Object> inspect(String name,byte[] bytes,String well,String wellbore){
    return inspect(name,bytes,well,wellbore,List.of());
  }

  public Map<String,Object> inspect(String name,byte[] bytes,String well,String wellbore,List<Map<String,Object>> evidence){
    try {
      String boundary = "source-" + UUID.randomUUID();
      var out = new java.io.ByteArrayOutputStream();
      out.write(
          ("--"
                  + boundary
                  + "\r\nContent-Disposition: form-data; name=\"file\"; filename=\""
                  + name.replaceAll("[\\r\\n\"\\\\]", "_")
                  + "\"\r\nContent-Type: application/octet-stream\r\n\r\n")
              .getBytes(StandardCharsets.UTF_8));
      out.write(bytes);
      if(evidence!=null&&!evidence.isEmpty())out.write(("\r\n--"+boundary+"\r\nContent-Disposition: form-data; name=\"source_unit_evidence\"\r\n\r\n"+JSON.toJSONString(evidence)).getBytes(StandardCharsets.UTF_8));
      if(engineeringConfigs!=null){
        String units=JSON.toJSONString(engineeringConfigs.defaults().get("quantityUnits"));
        out.write(("\r\n--"+boundary+"\r\nContent-Disposition: form-data; name=\"unit_configuration\"\r\n\r\n"+units).getBytes(StandardCharsets.UTF_8));
      }
      out.write(("\r\n--" + boundary + "--\r\n").getBytes(StandardCharsets.UTF_8));
      String endpoint = endpoint("/internal/sources/inspect");
      endpoint+="?well_filter="+java.net.URLEncoder.encode(Objects.toString(well,""),StandardCharsets.UTF_8)+"&wellbore_filter="+java.net.URLEncoder.encode(Objects.toString(wellbore,""),StandardCharsets.UTF_8);
      long deadline=System.nanoTime()+Duration.ofSeconds(RuntimeParameters.integer("http.inspectSeconds")).toNanos();
      var req =
          com.ruoyi.web.controller.drilling.AlgorithmServiceAuth.request(URI.create(endpoint))
              .timeout(Duration.ofSeconds(RuntimeParameters.integer("http.inspectSeconds")))
              .header("Content-Type", "multipart/form-data; boundary=" + boundary)
              .POST(HttpRequest.BodyPublishers.ofByteArray(out.toByteArray()))
              .build();
      // Inspection only reads the supplied bytes; persistence happens later
      // in the gateway. A dropped keep-alive connection is safe to retry once.
      var res = sendJson(req, true);
      for(int attempt=0;inspectionCapacityRejected(res);attempt++){
        long remaining=deadline-System.nanoTime();
        long waitMillis=Math.min(5000L,500L*(1L<<Math.min(attempt,3)));
        if(remaining<=Duration.ofMillis(waitMillis+100).toNanos())break;
        Thread.sleep(waitMillis);
        var retry=com.ruoyi.web.controller.drilling.AlgorithmServiceAuth.request(req.uri())
            .timeout(Duration.ofNanos(deadline-System.nanoTime()))
            .header("Content-Type","multipart/form-data; boundary="+boundary)
            .POST(req.bodyPublisher().orElseThrow()).build();
        res=sendJson(retry,true);
      }
      if (res.statusCode() >= 300) {
        String message="文档解析服务暂时不可用，请稍后重新上传";
        try {
          Object detail=JSON.parseObject(res.body()).get("detail");
          if(detail instanceof String text && !text.isBlank())message=text.substring(0,Math.min(500,text.length()));
        } catch (RuntimeException ignored) {
          // Native server tracebacks and HTML error pages stay in service logs.
        }
        throw new IllegalArgumentException("文档解析失败：" + message);
      }
      var parsed=JSON.parseObject(res.body(), Map.class);
      var metadata=SourceRegistryController.obj(parsed.get("metadata"));metadata.put("parser_custom_units",parserCustomUnits());parsed.put("metadata",metadata);
      return parsed;
    } catch (IllegalArgumentException | IllegalStateException e) {
      throw e;
    } catch (InterruptedException e) {
      Thread.currentThread().interrupt();
      throw new IllegalStateException("文档解析已取消，请重新选择文件", e);
    } catch (Exception e) {
      throw new IllegalStateException("文档解析服务不可用", e);
    }
  }

  private static boolean inspectionCapacityRejected(HttpResponse<String> response){
    if(response.statusCode()!=503)return false;
    try{return "CAPACITY_EXCEEDED".equals(JSON.parseObject(response.body()).getString("code"));}
    catch(RuntimeException invalid){return false;}
  }

  public Object parserCustomUnits(){return engineeringConfigs==null?List.of():SourceRegistryController.obj(engineeringConfigs.defaults().get("quantityUnits")).getOrDefault("customUnits",List.of());}

  public static String hash(String text) {
    try {
      return HexFormat.of()
          .formatHex(
              MessageDigest.getInstance("SHA-256").digest(text.getBytes(StandardCharsets.UTF_8)));
    } catch (Exception e) {
      throw new IllegalStateException(e);
    }
  }

  public Map<String, Object> config(Long wellGroupId) {
    DrillingDataScope.current().requireAccess(wellGroupId);
    return engineeringConfigs.effective();
  }

  public Map<String, Object> confirmation(Long wellGroupId) {
    return confirmation(wellGroupId, null);
  }

  /**
   * Resolve the mandatory engineering confirmation.  The optional timings map
   * is used by the planning gateway to explain preparation latency without
   * exposing database or authorization internals to the algorithm service.
   */
  public Map<String, Object> confirmation(Long wellGroupId, Map<String, Object> timings) {
    long phase = System.nanoTime();
    var c = config(wellGroupId);
    putTiming(timings, "confirmation_config_and_access_seconds", phase);
    phase = System.nanoTime();
    long configVersion = ((Number) c.getOrDefault("engineering_config_version", 0)).longValue();
    long surveyRevision = surveyRevision(wellGroupId);
    putTiming(timings, "confirmation_survey_revision_seconds", phase);
    String session = hash(String.valueOf(ShiroUtils.getSessionId()));
    String cacheKey = wellGroupId + ":" + ShiroUtils.getUserId() + ":" + session + ":" + configVersion + ":" + surveyRevision;
    var cached = confirmationCache.get(cacheKey);
    if (cached != null && cached.expiresAtNanos() > System.nanoTime()) {
      if (timings != null) timings.put("confirmation_cache_hit", true);
      return cached.value();
    }
    if (timings != null) timings.put("confirmation_cache_hit", false);
    phase = System.nanoTime();
    String snapshot =
        JSON.toJSONString(DrillingAlgorithmDefaults.merged(c.get("algorithm_defaults_json")));
    var configuration=JSON.parseObject(snapshot,Map.class);
    var profiles=new TreeMap<String,Map<String,Object>>();
    for(var row:jdbc.queryForList("SELECT v.reference_json,b.reference_json AS wellbore_reference_json FROM drilling_trajectory_head h "
        + "JOIN drilling_trajectory_version v ON v.survey_version_id=h.survey_version_id "
        + "JOIN drilling_wellbore b ON b.wellbore_id=h.wellbore_id "
        + "JOIN drilling_well_group_wellbore x ON x.wellbore_id=h.wellbore_id WHERE x.well_group_id=?",wellGroupId)) {
      var reference=SurveyVersionMetadata.effectiveReference(SourceRegistryController.obj(row.get("reference_json")),SourceRegistryController.obj(row.get("wellbore_reference_json")));
      var profile=SurveyVersionMetadata.uncertainty(reference,configuration);
      // Geometry/version IDs and confirmation timestamps are not parameter
      // changes. A new live measurement with the same tool does not re-arm it.
      var key=SurveyVersionMetadata.canonical(Map.of("model_version",profile.get("model_version"),"settings",profile.get("settings"),"tool",profile.get("tool")));
      profiles.putIfAbsent(key,profile);
    }
    putTiming(timings, "confirmation_profile_build_seconds", phase);
    phase = System.nanoTime();
    var safetyPolicy=new LinkedHashMap<String,Object>(modelPayload(configuration));
    String configHash = hash(SurveyVersionMetadata.canonical(Map.of("policy",safetyPolicy,"surveyProfiles",profiles.keySet())));
    Map<String, Object> result = Map.of(
        "confirmed",
        true,
        "configHash",
        configHash,
        "configVersion",
        c.get("engineering_config_version"),
        "configuration",
        configuration,
        "surveyProfiles",
        new ArrayList<>(profiles.values()),
        "sessionHash",
        session);
    synchronized (confirmationCache) {
      long now=System.nanoTime();
      confirmationCache.values().removeIf(value -> value.expiresAtNanos() <= now);
      confirmationCache.put(cacheKey, new CachedConfirmation(now + Duration.ofSeconds(RuntimeParameters.integer("http.confirmationSeconds")).toNanos(), result));
    }
    return result;
  }

  private static void putTiming(Map<String, Object> timings, String key, long started) {
    if (timings == null) return;
    if (started == 0L) timings.put(key, 0.0);
    else timings.put(key, (System.nanoTime() - started) / 1_000_000_000.0);
  }

  private long surveyRevision(Long wellGroupId) {
    Map<String, Object> row = jdbc.queryForMap("SELECT COALESCE(MAX(v.survey_version_id),0) AS revision "
        + "FROM drilling_trajectory_version v JOIN drilling_well_group_wellbore x ON x.wellbore_id=v.wellbore_id "
        + "WHERE x.well_group_id=?", wellGroupId);
    return ((Number) row.getOrDefault("revision", 0)).longValue();
  }

  public void invalidateConfirmation(Long wellGroupId) {
    synchronized (confirmationCache) {
      confirmationCache.entrySet().removeIf(entry -> entry.getKey().startsWith(wellGroupId + ":"));
    }
  }

  @org.springframework.transaction.annotation.Transactional
  public void confirm(Long wellGroupId, String expectedHash) {
    var c = confirmation(wellGroupId);
    if (!c.get("configHash").equals(expectedHash))
      throw new IllegalArgumentException("配置已切换，请重新核对并确认");
    validate((Map<String, Object>) c.get("configuration"));
    for(var item:(List<Map<String,Object>>)c.get("surveyProfiles")) {
      var model=new LinkedHashMap<String,Object>(modelPayload((Map<String,Object>)c.get("configuration")));
      model.put("model_version",item.get("model_version"));model.put("settings",item.get("settings"));
      json("/engine/validate",Map.of("error_model",model));
    }
    jdbc.update("INSERT INTO drilling_operation_log(source,well_group_id,user_id,action,resource_type,resource_id,detail_json) VALUES('BUSINESS',?,?,'CONFIRM_ENGINEERING_CONFIG','ENGINEERING_CONFIG',?,?)",
      wellGroupId,ShiroUtils.getUserId(),String.valueOf(c.get("configVersion")),JSON.toJSONString(Map.of("configHash",c.get("configHash"),"policyHash",automationPolicyHash((Map<String,Object>)c.get("configuration")))));
    synchronized (confirmationCache) {
      confirmationCache.entrySet().removeIf(entry -> entry.getKey().startsWith(wellGroupId + ":" + ShiroUtils.getUserId() + ":"));
    }
    // Confirmation records review only; it does not submit calculation work.
  }

  static String automationPolicyHash(Map<String,Object> defaults){
    var snapshot=new TreeMap<String,Object>();
    for(var key:List.of("errorModel","thresholds","planning","automation"))snapshot.put(key,defaults.get(key));
    return hash(SurveyVersionMetadata.canonical(snapshot));
  }

  public void requireConfiguration(Long wellGroupId) {
    requireConfiguration(wellGroupId, null);
  }

  public void requireConfiguration(Long wellGroupId, Map<String, Object> timings) {
    long started = System.nanoTime();
    var current=config(wellGroupId);var defaults=DrillingAlgorithmDefaults.merged(current.get("algorithm_defaults_json"));
    modelPayload(defaults);QuantityUnitPolicy.validate(SourceRegistryController.obj(defaults.get("quantityUnits")));
    putTiming(timings, "confirmation_total_seconds", started);
  }

  public void validate(Map<String, Object> defaults) {
    Map<String,Object> request = new LinkedHashMap<>();
    // Validate effective engineering parameters without a confirmation gate. Planning
    // segment counts and solver settings are validated only when a planning
    // task is submitted, so unrelated stale planning fields cannot block it.
    request.put("error_model", modelPayload(defaults));
    request.put("geomagnetic_reference",defaults.get("geomagneticReference"));
    json("/engine/validate", request);
  }

  public static Map<String, Object> modelPayload(Map<String, Object> defaults) {
    Map<?, ?> raw = (Map<?, ?>) defaults.get("errorModel");
    if (raw == null || !raw.containsKey("settings"))
      throw new IllegalArgumentException("旧误差配置已停用，请在工程配置中选择新引擎模型");
    Map<?, ?> m = SeparationFactorPolicy.effective(raw);
    Map<String, Object> out = new LinkedHashMap<>();
    for (String[] pair :
        new String[][] {
          {"mode", "mode"},
          {"modelVersion", "model_version"},
          {"k", "k"},
          {"sfMethod", "sf_method"},
          {"sfCalculationMethod", "sf_calculation_method"},
          {"sfFormulaModel", "sf_formula_model"},
          {"distanceMethod", "distance_method"},
          {"radiusMethod", "radius_method"},
          {"referenceDiameterM", "reference_diameter_m"},
          {"neighborDiameterM", "neighbor_diameter_m"},
          {"settings", "settings"},
          {"radiiMarginM", "radii_margin_m"},
          {"sigmaPaM", "sigma_pa_m"},
          {"curveToleranceM", "curve_tolerance_m"}
        }) if (m.containsKey(pair[0])) out.put(pair[1], m.get(pair[0]));
    return out;
  }
}
