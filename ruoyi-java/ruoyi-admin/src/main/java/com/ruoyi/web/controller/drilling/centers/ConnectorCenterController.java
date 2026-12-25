package com.ruoyi.web.controller.drilling.centers;

import com.ruoyi.web.controller.drilling.FileSql;
import com.ruoyi.web.controller.drilling.OrtMdbIngest;
import static com.ruoyi.web.controller.drilling.centers.BusinessCenterSupport.*;

import com.alibaba.fastjson.JSON;
import com.ruoyi.common.config.RuoYiConfig;
import com.ruoyi.common.utils.ShiroUtils;
import com.ruoyi.framework.security.DrillingAccountPolicy;
import com.ruoyi.system.service.ISysUserService;
import com.ruoyi.web.controller.drilling.AlgorithmGatewayController;
import com.ruoyi.web.controller.drilling.TrajectoryInputSupport;
import java.net.URI;
import java.net.http.*;
import java.nio.file.*;
import java.time.Duration;
import java.time.Instant;
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;
import java.lang.management.ManagementFactory;
import org.apache.shiro.authz.annotation.*;
import org.apache.shiro.subject.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.ResponseEntity;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/drilling/centers/connectors")
@org.springframework.context.annotation.DependsOn("runtimeParameters")
public class ConnectorCenterController {
  public static final String SOURCE =
      """
      SELECT CAST(c.connector_id AS CHAR) record_key,c.connector_id record_id,c.well_group_id,c.well_id,w.well_name,
        f.block_id,b.block_name,f.well_group_name,wb.wellbore_id,wb.wellbore_name,
        c.connector_name title,c.connector_type record_type,c.endpoint_uri,c.status,c.last_heartbeat,c.last_error,
        JSON_UNQUOTE(JSON_EXTRACT(c.config_json,'$.fileSourceMode')) file_source_mode,
        c.create_by operator,c.create_time created_at,c.update_time,
        IF(c.credential_ref IS NULL OR c.credential_ref='',FALSE,TRUE) credential_configured
        FROM drilling_realtime_connector c LEFT JOIN drilling_well w ON w.well_id=c.well_id
        JOIN drilling_well_group f ON f.well_group_id=c.well_group_id
        JOIN drilling_block b ON b.block_id=f.block_id
        LEFT JOIN drilling_wellbore wb ON wb.wellbore_id=CAST(JSON_UNQUOTE(JSON_EXTRACT(c.config_json,'$.wellboreId')) AS UNSIGNED)
        WHERE f.status='0' AND b.status='0'
      """;
  private final BusinessCenterSupport s;
  private final BusinessEventService events;
  private final AlgorithmGatewayController gateway;
  private final DrillingAccountPolicy accounts;
  private final ISysUserService users;
  private final TrajectoryInputSupport trajectories;
  @org.springframework.beans.factory.annotation.Autowired
  private org.apache.shiro.mgt.SecurityManager securityManager;
  @org.springframework.beans.factory.annotation.Autowired private ConnectorRunLease leases;
  @org.springframework.beans.factory.annotation.Autowired private OrtMdbIngest mdb;
  private final Set<Long> running = ConcurrentHashMap.newKeySet();
  private final Set<Long> scheduled = ConcurrentHashMap.newKeySet();
  private final java.util.concurrent.ThreadPoolExecutor workers = new java.util.concurrent.ThreadPoolExecutor(
      8,8,0,java.util.concurrent.TimeUnit.SECONDS,new java.util.concurrent.ArrayBlockingQueue<>(com.ruoyi.web.controller.drilling.RuntimeParameters.integer("connector.queueCapacity")),
      job->{var thread=new Thread(job,"drilling-connector");thread.setDaemon(true);return thread;});
  private final HttpClient client =
      HttpClient.newBuilder()
          .version(HttpClient.Version.HTTP_1_1)
          .connectTimeout(Duration.ofSeconds(5))
          .build();

  @jakarta.annotation.PostConstruct
  public void applyRuntimeConfiguration(){
    com.ruoyi.web.controller.drilling.RuntimeParameters.resize(workers,com.ruoyi.web.controller.drilling.RuntimeParameters.integer("connector.workers"));
  }

  @Value("${drilling.connector.url:${drilling.algorithm.url:http://localhost:8000}}")
  private String algorithmUrl;

  @Value("${drilling.connector.token:${DRILLING_CONNECTOR_TOKEN:}}")
  private String workerToken;

  @Value("${drilling.connector.credential-key:${DRILLING_CONNECTOR_CREDENTIAL_KEY:}}")
  private String credentialKey;

  private static final Map<String, String> DEFAULT_WITS_ITEMS = Map.ofEntries(
      Map.entry("date", "0705"), Map.entry("time", "0706"), Map.entry("md", "0708"),
      Map.entry("tvd", "0709"), Map.entry("inclination", "0713"), Map.entry("azimuth_raw", "0714"),
      Map.entry("azimuth", "0715"), Map.entry("mtf", "0716"), Map.entry("gtf", "0717"),
      Map.entry("north", "0718"), Map.entry("east", "0719"),
      Map.entry("magnetic_field_strength", "0723"), Map.entry("magnetic_dip", "0724"),
      Map.entry("total_gravity", "0727"), Map.entry("bit_depth", "0810"), Map.entry("bit_tvd", "0811"),
      Map.entry("gamma", "0824"), Map.entry("gamma_up", "0827"),
      Map.entry("gamma_down", "0828"), Map.entry("near_bit_inclination", "0830"),
      Map.entry("resistivity_1", "0831"), Map.entry("resistivity_2", "0832"),
      Map.entry("gamma_left", "0833"), Map.entry("gamma_right", "0834"),
      Map.entry("temperature", "0835"), Map.entry("standoff_toolface", "0841"),
      Map.entry("standoff", "0842"));
  private static final Set<String> REQUIRED_WITS_ITEMS = Set.of("md", "inclination", "azimuth");

  private static final Set<String> TYPES =
      Set.of(
          "WITS_TCP",
          "SERIAL",
          "WITSML_1_4_1",
          "WITSML_2_0",
          "CSV",
          "EXCEL",
          "ACCESS_MDB",
          "SQLITE",
          "SQL_SERVER");

  public ConnectorCenterController(
      BusinessCenterSupport s,
      BusinessEventService events,
      AlgorithmGatewayController gateway,
      DrillingAccountPolicy accounts,
      ISysUserService users,
      TrajectoryInputSupport trajectories) {
    this.s = s;
    this.events = events;
    this.gateway = gateway;
    this.accounts = accounts;
    this.users = users;
    this.trajectories = trajectories;
  }

  @GetMapping("/files")
  @RequiresPermissions("drilling:connectors:list")
  public List<Map<String, Object>> files(@RequestParam Long wellGroupId) {
    s.access(wellGroupId);
    return s.jdbc.queryForList(
        "SELECT file_id,original_name,display_name,file_size FROM "+FileSql.FILES+" data_file WHERE well_group_id=? AND"
            + " status='ACTIVE' AND file_category IN ('SURVEY','DATASET') ORDER BY file_id DESC",
        wellGroupId);
  }

  @GetMapping
  @RequiresPermissions("drilling:connectors:list")
  public Map<String, Object> list(
      @RequestParam(required=false) Long wellGroupId, @RequestParam Map<String, String> p) {
    return s.visiblePage(
        SOURCE,
        wellGroupId,
        p,
        Map.of(
            "keyword",
            "q.title",
            "type",
            "q.record_type",
            "status",
            "q.status",
            "wellId",
            "q.well_id",
            "blockId","q.block_id",
            "wellboreId","q.wellbore_id"),
        Map.of(
            "created_at",
            "q.created_at",
            "record_id",
            "q.record_id",
            "status",
            "q.status",
            "last_heartbeat",
            "q.last_heartbeat"));
  }

  @GetMapping("/{id}")
  @RequiresPermissions("drilling:connectors:list")
  public Map<String, Object> detail(@RequestParam Long wellGroupId, @PathVariable Long id) {
    s.row(SOURCE, wellGroupId, id.toString(), false);
    var r = new LinkedHashMap<>(load(wellGroupId, id));
    r.remove("credential_ref");
    r.put("config", object(r.remove("config_json")));
    r.put("cursor", object(r.remove("cursor_json")));
    r.put("credentialConfigured", load(wellGroupId, id).get("credential_ref") != null);
    r.put(
        "runs",
        s.jdbc.queryForList(
            "SELECT r.run_id,r.outcome,r.record_count,r.received_count,r.sent_count,r.acknowledged_count,r.parsed_count,r.invalid_count,r.duplicate_count,r.isolated_count,r.backfill_count,r.completeness_ratio,r.parse_success_ratio,r.latency_avg_ms,r.latency_p50_ms,r.latency_p95_ms,r.reconnect_count,r.source_time_skew_ms,r.memory_start_bytes,r.memory_end_bytes,r.memory_growth_ratio,r.retention_until,r.survey_version_id,r.message,r.timings_json,r.create_by,r.create_time"
                + " FROM drilling_connector_run r JOIN drilling_realtime_connector c"
                + " ON c.connector_id=r.connector_id WHERE r.connector_id=? AND c.well_group_id=? ORDER BY"
                + " r.run_id DESC LIMIT 100",
            id,
            wellGroupId));
    return r;
  }

  @GetMapping("/{id}/runs")
  @RequiresPermissions("drilling:connectors:list")
  public Map<String,Object> runs(@RequestParam Long wellGroupId,@PathVariable Long id,
      @RequestParam Map<String,String> params) {
    s.row(SOURCE,wellGroupId,id.toString(),false);
    // The parent lookup authorizes the connector; every page retains the field scope.
    String source="SELECT CAST(r.run_id AS CHAR) record_key,r.*,r.create_time created_at FROM drilling_connector_run r WHERE r.connector_id="+id;
    return s.page(source,wellGroupId,params,Map.of("status","q.outcome"),
        Map.of("created_at","q.created_at","record_id","q.run_id"));
  }

  @GetMapping("/{id}/mdb-tables")
  @RequiresPermissions("drilling:connectors:list")
  public List<Map<String,Object>> mdbTables(@RequestParam Long wellGroupId,@PathVariable Long id){
    s.row(SOURCE,wellGroupId,id.toString(),false);
    return s.jdbc.queryForList("""
      SELECT table_id,file_name,table_name,columns_json,source_row_count,read_row_count,observed_at
      FROM drilling_connector_mdb_table WHERE connector_id=? ORDER BY file_name,file_key,table_name
      """,id);
  }

  @GetMapping("/{id}/mdb-tables/{tableId}/rows")
  @RequiresPermissions("drilling:connectors:list")
  public Map<String,Object> mdbRows(@RequestParam Long wellGroupId,@PathVariable Long id,@PathVariable Long tableId,
      @RequestParam(defaultValue="0") long after){
    s.row(SOURCE,wellGroupId,id.toString(),false);
    if(after<0)throw new IllegalArgumentException("MDB 源记录游标无效");
    var rows=s.jdbc.queryForList("""
      SELECT r.raw_id,r.source_row,r.values_json,r.projection_status,r.observed_at
      FROM drilling_connector_mdb_row r JOIN drilling_connector_mdb_table t ON t.table_id=r.table_id
      WHERE t.connector_id=? AND t.table_id=? AND r.raw_id>? ORDER BY r.raw_id LIMIT 21
      """,id,tableId,after);
    return Map.of("rows",rows.subList(0,Math.min(20,rows.size())),"hasMore",rows.size()>20);
  }

  @GetMapping("/{id}/measurements")
  @RequiresPermissions("drilling:connectors:list")
  public List<Map<String,Object>> measurements(@RequestParam Long wellGroupId,@PathVariable Long id,
      @RequestParam(defaultValue="100") int limit){
    s.row(SOURCE,wellGroupId,id.toString(),false);
    int size=Math.max(1,Math.min(limit,500));
    return s.jdbc.queryForList("""
      SELECT measurement_id,md,observed_at,source_name,values_json,units_json,locator,source_row
        FROM drilling_mwd_measurement
       WHERE well_group_id=? AND source_name LIKE CONCAT('CONNECTOR:',?,':%')
       ORDER BY measurement_id DESC LIMIT ?
      """,wellGroupId,id,size);
  }

  @PostMapping
  @RequiresPermissions("drilling:connectors:save")
  @Transactional
  public Map<String, Object> save(
      @RequestParam Long wellGroupId, @RequestBody Map<String, Object> b) {
    s.write(wellGroupId);
    Long id = b.get("id") == null ? null : Long.valueOf(b.get("id").toString());
    Map<String, Object> previous = id == null ? Map.of() : leases.lockConfiguration(wellGroupId,id);
    if (id != null && running.contains(id)) throw new IllegalArgumentException("连接器仍在完成本次读取，请稍后修改");
    if (id != null && !"DISABLED".equals(previous.get("status")))
      throw new IllegalArgumentException("请先停用连接器再修改配置");
    String name = text(b, "name", 128, true),
        type = text(b, "type", 32, true),
        endpoint = text(b, "endpoint", 512, false),
        credential = text(b, "credential", 2048, false),
        credentialReference = text(b, "credentialRef", 255, false);
    if (!TYPES.contains(type)) throw new IllegalArgumentException("连接器类型无效");
    if (endpoint.matches("(?i).*(password|passwd|pwd|token|secret|authorization)[=:].*")
        || endpoint.matches(".*://[^/]*@.*"))
      throw new IllegalArgumentException("连接地址不能包含账号或密钥，请使用服务端环境变量引用");
    if (!credential.isEmpty() && !credentialReference.isEmpty())
      throw new IllegalArgumentException("请只填写接口凭据或环境变量引用中的一项");
    if (!credentialReference.isEmpty() && !credentialReference.matches("env:[A-Z][A-Z0-9_]{2,100}"))
      throw new IllegalArgumentException("凭据环境变量引用格式无效");
    if (!credential.isEmpty()) credential = ConnectorCredentialVault.encrypt(credential, credentialKey);
    Long well = com.ruoyi.framework.security.DrillingDataScope.number(b.get("wellId"));
    if (well == null
        || s.jdbc.queryForObject(
                "SELECT COUNT(*) FROM drilling_well WHERE well_group_id=? AND well_id=? AND"
                    + " status<>'ARCHIVED'",
                Integer.class,
                wellGroupId,
                well)
            == 0) throw new IllegalArgumentException("请选择当前井场的有效井");
    Map<String, Object> c = object(b.get("config"));
    Set<String> allowed =
        Set.of(
            "pollSeconds",
            "timeoutSeconds",
            "batchSize",
            "reorderWindow",
            "wellboreId",
            "baudrate",
            "table",
            "mdColumn",
            "incColumn",
            "aziColumn",
            "witsItems",
            "lengthUnit",
            "angleUnit",
            "createTable",
            "exportSchema",
            "wireFormat",
            "trajectoryUid",
            "wellUid",
            "wellboreUid",
            "witsmlProtocol",
            "objectUri",
            "northReference",
            "fileId",
            "fileIds",
            "timestampColumn",
            "backfillOnReconnect",
            "fileSourceMode", "fileUrls", "filePattern", "sheetName", "csvEncoding", "mdbRateUnit");
    if (!allowed.containsAll(c.keySet())) throw new IllegalArgumentException("配置包含不支持的字段或明文凭据");
    Long wellbore=com.ruoyi.framework.security.DrillingDataScope.number(c.get("wellboreId"));
    if(wellbore==null) {
      var candidates=s.jdbc.queryForList("SELECT b.wellbore_id FROM drilling_wellbore b JOIN drilling_well_group_wellbore x ON x.wellbore_id=b.wellbore_id WHERE x.well_group_id=? AND b.well_id=?",wellGroupId,well);
      if(candidates.size()!=1)throw new IllegalArgumentException("请为连接器明确选择接入井眼");
      wellbore=com.ruoyi.framework.security.DrillingDataScope.number(candidates.get(0).get("wellbore_id"));
    }
    if(s.jdbc.queryForObject("SELECT COUNT(*) FROM drilling_well_group_wellbore x JOIN drilling_wellbore b ON b.wellbore_id=x.wellbore_id WHERE x.well_group_id=? AND b.well_id=? AND b.wellbore_id=?",Integer.class,wellGroupId,well,wellbore)!=1)throw new IllegalArgumentException("连接器井眼与井场或井不符");
    c.put("wellboreId",wellbore);
    c.put("pollSeconds", integer(c.get("pollSeconds"), 1, 1, 3600));
    // Keep transport detection below the 10-second reconnect requirement;
    // the scheduler still needs time for its bounded retry backoff.
    c.put("timeoutSeconds", integer(c.get("timeoutSeconds"), 5, 1, 5));
    c.put("batchSize", integer(c.get("batchSize"), 500, 1, 2000));
    c.put("baudrate", integer(c.get("baudrate"), 9600, 1200, 921600));
    double window =
        c.get("reorderWindow") == null ? 3 : Double.parseDouble(c.get("reorderWindow").toString());
    if (!Double.isFinite(window) || window < 0 || window > 100)
      throw new IllegalArgumentException("乱序窗口应在0～100 m之间");
    c.put("reorderWindow", window);
    if (c.containsKey("createTable") && !(c.get("createTable") instanceof Boolean))
      throw new IllegalArgumentException("创建目标数据表设置无效");
    if (!Set.of("CANONICAL", "COMPASS", "DRILLPLAN", "LANDMARK", "WELLPLAN").contains(Objects.toString(c.getOrDefault("exportSchema", "CANONICAL"))))
      throw new IllegalArgumentException("交换字段方案无效");
    if (!Set.of("WITS0", "WITS1", "JSONL", "CSV").contains(Objects.toString(c.getOrDefault("wireFormat", "WITS0"))))
      throw new IllegalArgumentException("发送记录格式无效");
    String wireFormat = Objects.toString(c.getOrDefault("wireFormat", "WITS0"));
    if ("WITS_TCP".equals(type) && !"WITS0".equals(wireFormat))
      throw new IllegalArgumentException("WITS Level 0（TCP）必须使用ASCII记录");
    if ("SERIAL".equals(type) && !Set.of("WITS0", "WITS1").contains(wireFormat))
      throw new IllegalArgumentException("串口报文格式应为 WITS Level 0 ASCII 或 WITS Level 1 LIS");
    if (!Set.of("m", "ft").contains(Objects.toString(c.getOrDefault("lengthUnit", "m")))
        || !Set.of("deg", "rad").contains(Objects.toString(c.getOrDefault("angleUnit", "deg"))))
      throw new IllegalArgumentException("接入单位无效");
    if(!Set.of("GRID_NORTH","TRUE_NORTH","MAGNETIC_NORTH").contains(Objects.toString(c.getOrDefault("northReference","GRID_NORTH"))))
      throw new IllegalArgumentException("接入指北方向无效");
    if("SERIAL".equals(type)&&"WITS1".equals(c.get("wireFormat"))&&!"deg".equals(c.getOrDefault("angleUnit","deg")))
      throw new IllegalArgumentException("LIS标准测斜记录的角度单位必须为度");
    if (c.containsKey("witsItems")) {
      validateWitsItems(object(c.get("witsItems")));
    }
    if (Set.of("WITS_TCP", "SERIAL").contains(type) && !c.containsKey("witsItems"))
      c.put("witsItems", Map.of("md", "0708", "inclination", "0713", "azimuth", "0715"));
    if (Set.of("SQL_SERVER", "SQLITE").contains(type))
      for (String field : List.of("table", "mdColumn", "incColumn", "aziColumn")) {
        String value =
            Objects.toString(
                c.get(field),
                switch (field) {
                  case "mdColumn" -> "md";
                  case "incColumn" -> "inclination";
                  case "aziColumn" -> "azimuth";
                  default -> "";
                });
        if (!validSqlIdentifier(type,field,value))
          throw new IllegalArgumentException("SQL表名和字段名只能使用简单标识符");
        c.put(field, value);
      }
    if (Set.of("SQL_SERVER", "SQLITE").contains(type) && c.get("timestampColumn") != null
        && !Objects.toString(c.get("timestampColumn"), "").isBlank()
        && !Objects.toString(c.get("timestampColumn"), "").matches("[A-Za-z_][A-Za-z0-9_]{0,63}"))
      throw new IllegalArgumentException("时间字段只能使用简单标识符");
    if (Set.of("SQL_SERVER", "SQLITE").contains(type)
        && c.get("timestampColumn") != null
        && Set.of(Objects.toString(c.get("mdColumn"), "md"),
                  Objects.toString(c.get("incColumn"), "inclination"),
                  Objects.toString(c.get("aziColumn"), "azimuth"))
            .contains(Objects.toString(c.get("timestampColumn"), "")))
      throw new IllegalArgumentException("时间字段不能与测深、井斜或方位字段相同");
    if (c.containsKey("backfillOnReconnect") && !(c.get("backfillOnReconnect") instanceof Boolean))
      throw new IllegalArgumentException("断线补拉设置无效");
    if (!validBackfillConfig(c))
      throw new IllegalArgumentException("启用断线补拉需要填写源表时间字段");
    if (type.equals("SQLITE")) {
      URI u = URI.create(endpoint);
      if (!"sqlite".equals(u.getScheme()) || u.getAuthority() != null || u.getQuery() != null
          || u.getFragment() != null || u.getPath() == null || !u.getPath().startsWith("/")
          || !u.getPath().matches("(?i).+\\.(sqlite|sqlite3|db)"))
        throw new IllegalArgumentException("SQLite地址格式为sqlite:///服务端授权目录/数据库.sqlite");
    }
    if (type.startsWith("WITSML")) {
      String protocol=Objects.toString(c.getOrDefault("witsmlProtocol","XML_HTTP"));
      if(!Set.of("XML_HTTP","SOAP","ETP12").contains(protocol)||("SOAP".equals(protocol)&&!"WITSML_1_4_1".equals(type))||("ETP12".equals(protocol)&&!"WITSML_2_0".equals(type)))
        throw new IllegalArgumentException("WITSML连接协议与版本不符");
      if("SOAP".equals(protocol))for(String key:List.of("wellUid","wellboreUid","trajectoryUid"))
        if(Objects.toString(c.get(key),"").isBlank())throw new IllegalArgumentException("Store连接需要井、井眼和轨迹唯一标识");
      URI u = URI.create(endpoint);
      if("ETP12".equals(protocol)&&!validEtpObjectUri(Objects.toString(c.get("objectUri"),"")))
        throw new IllegalArgumentException("请填写WITSML 2.0轨迹对象URI");
      if (!("ETP12".equals(protocol)?Set.of("ws","wss"):Set.of("http", "https")).contains(Objects.toString(u.getScheme(), ""))
          || u.getHost() == null) throw new IllegalArgumentException("请配置HTTP(S)轨迹XML接口");
    }
    if (type.equals("WITS_TCP")) {
      URI u = URI.create(endpoint);
      if (!"tcp".equals(u.getScheme()) || u.getHost() == null || u.getPort() < 1)
        throw new IllegalArgumentException("TCP地址格式为tcp://主机:端口");
    }
    if (type.equals("SERIAL") && !validSerialEndpoint(endpoint))
      throw new IllegalArgumentException("串口应为/dev/...、COM端口或指向/dev/设备的有效符号链接");
    if (Set.of("CSV", "EXCEL", "ACCESS_MDB").contains(type)) validateFileSource(type, endpoint, c);
    if("ACCESS_MDB".equals(type)){
      if(!Set.of("", "m/h", "ft/h", "m/min", "min/m", "s/m").contains(Objects.toString(c.get("mdbRateUnit"),"")))
        throw new IllegalArgumentException("MDB 钻速或钻时源单位无效");
      String surveyTable=Objects.toString(c.get("table"),"");
      if(!surveyTable.isBlank()&&!surveyTable.matches("[A-Za-z_][A-Za-z0-9_]{0,63}"))
        throw new IllegalArgumentException("MDB 测斜数据表名无效");
    }

    String ref = !credential.isEmpty() ? credential
        : !credentialReference.isEmpty() ? credentialReference
        : Objects.toString(previous.get("credential_ref"), null);
    if (Boolean.TRUE.equals(b.get("clearCredential"))) ref = null;
    if ("SQL_SERVER".equals(type) && (ref == null || ref.isBlank()))
      throw new IllegalArgumentException("SQL Server需要配置完整的ODBC连接凭据");
    if (id == null) {
      s.jdbc.update(
          "INSERT INTO"
              + " drilling_realtime_connector(well_group_id,well_id,connector_name,connector_type,endpoint_uri,credential_ref,config_json,create_by)"
              + " VALUES(?,?,?,?,?,?,?,?)",
          wellGroupId,
          well,
          name,
          type,
          endpoint,
          ref,
          JSON.toJSONString(c),
          ShiroUtils.getLoginName());
      id =
          s.jdbc.queryForObject(
              "SELECT connector_id FROM drilling_realtime_connector WHERE well_group_id=? AND"
                  + " connector_name=?",
              Long.class,
              wellGroupId,
              name);
    } else
      s.jdbc.update(
          "UPDATE drilling_realtime_connector SET"
              + " well_id=?,connector_name=?,connector_type=?,endpoint_uri=?,credential_ref=?,config_json=?,cursor_json=NULL,last_error=NULL,update_by=?,update_time=NOW()"
              + " WHERE well_group_id=? AND connector_id=?",
          well,
          name,
          type,
          endpoint,
          ref,
          JSON.toJSONString(c),
          ShiroUtils.getLoginName(),
          wellGroupId,
          id);
    s.logOperation(
        wellGroupId,
        "SAVE",
        "CONNECTOR",
        id.toString(),
        Map.of("type", type, "credentialConfigured", ref != null));
    return Map.of("code", 200, "id", id);
  }

  static void validateWitsItems(Map<String,Object> items) {
    if (items == null || !items.keySet().containsAll(REQUIRED_WITS_ITEMS))
      throw new IllegalArgumentException("WITS测深、井斜角、方位角项码必须配置");
    var effective = new LinkedHashMap<String,String>(DEFAULT_WITS_ITEMS);
    for (var entry : items.entrySet()) {
      String field = Objects.toString(entry.getKey(), "");
      if (!field.matches("[A-Za-z][A-Za-z0-9_]{0,63}"))
        throw new IllegalArgumentException("WITS字段名无效：" + field);
      String code = Objects.toString(entry.getValue(), "");
      if (!code.matches("[0-9]{4}"))
        throw new IllegalArgumentException("WITS项码必须是四位数字：" + field);
      effective.put(field, code);
    }
    var requiredCodes = REQUIRED_WITS_ITEMS.stream().map(effective::get).toList();
    if (new HashSet<>(requiredCodes).size() != requiredCodes.size())
      throw new IllegalArgumentException("WITS测深、井斜角、方位角项码必须是不同的四位数字");
    if (new HashSet<>(effective.values()).size() != effective.size())
      throw new IllegalArgumentException("WITS项码不能重复");
  }

  static boolean validBackfillConfig(Map<String,Object> config) {
    return !Boolean.TRUE.equals(config.get("backfillOnReconnect"))
        || !Objects.toString(config.get("timestampColumn"),"").isBlank();
  }

  static boolean legacyFileConnector(Map<String,Object> row) {
    return Set.of("CSV", "EXCEL", "ACCESS_MDB").contains(row.get("connector_type"))
        && !Set.of("DIRECTORY", "HTTP").contains(Objects.toString(object(row.get("config_json")).get("fileSourceMode"), ""));
  }

  static void validateFileSource(String type, String endpoint, Map<String,Object> config) {
    String mode=Objects.toString(config.get("fileSourceMode"), "");
    if(!Set.of("DIRECTORY","HTTP").contains(mode))throw new IllegalArgumentException("文件轮询需要选择服务器目录或HTTP文件列表");
    if(config.get("fileId")!=null || (config.get("fileIds") instanceof List<?> ids && !ids.isEmpty()))
      throw new IllegalArgumentException("离线导入原件不能作为持续轮询来源，请配置源目录或HTTP文件地址");
    if("DIRECTORY".equals(mode)) {
      if(endpoint.isBlank() || !Path.of(endpoint).isAbsolute())throw new IllegalArgumentException("采集目录必须为服务端绝对路径");
    } else {
      if(!(config.get("fileUrls") instanceof List<?> urls) || urls.isEmpty() || urls.size()>50 || new HashSet<>(urls).size()!=urls.size())
        throw new IllegalArgumentException("HTTP文件列表需要1～50个不重复的地址");
      for(Object value:urls) {
        if(!(value instanceof String url) || url.length()>2048 || url.matches("(?i).*(password|passwd|pwd|token|secret|authorization)[=:].*"))
          throw new IllegalArgumentException("文件地址不能包含账号或密钥，请使用认证请求头");
        URI uri=URI.create((String)value);
        if(!Set.of("http","https").contains(Objects.toString(uri.getScheme(),"")) || uri.getHost()==null || uri.getUserInfo()!=null || uri.getFragment()!=null)
          throw new IllegalArgumentException("文件地址必须是HTTP(S)地址且不能包含账号密码或片段");
        String path=Objects.toString(uri.getPath(),"").toLowerCase(Locale.ROOT),name=path.substring(path.lastIndexOf('/')+1);
        if(name.contains(".") && (!("CSV".equals(type)?name.endsWith(".csv"):"EXCEL".equals(type)?name.endsWith(".xls")||name.endsWith(".xlsx"):name.endsWith(".mdb"))))
          throw new IllegalArgumentException("文件地址后缀与连接器类型不一致");
      }
    }
    String pattern=Objects.toString(config.get("filePattern"),"");
    if(pattern.length()>128 || pattern.contains("/") || pattern.contains("\\"))throw new IllegalArgumentException("文件匹配规则只能包含文件名");
    if(Objects.toString(config.get("sheetName"),"").length()>128)throw new IllegalArgumentException("工作表名称不能超过128个字符");
    if(!Set.of("utf-8-sig","gb18030").contains(Objects.toString(config.getOrDefault("csvEncoding","utf-8-sig"))))throw new IllegalArgumentException("CSV编码无效");
  }

  static boolean validSerialEndpoint(String endpoint) {
    if(endpoint==null)return false;
    if(endpoint.startsWith("/dev/")||endpoint.matches("(?i)COM[0-9]+"))return true;
    try {
      Path path=Path.of(endpoint);
      return path.isAbsolute()&&Files.isSymbolicLink(path)&&path.toRealPath().startsWith(Path.of("/dev"));
    } catch(java.io.IOException|RuntimeException ignored) {return false;}
  }

  static boolean validSqlIdentifier(String type,String field,String value) {
    String identifier="[A-Za-z_][A-Za-z0-9_]{0,63}";
    return value.matches("SQL_SERVER".equals(type)&&"table".equals(field)?identifier+"(?:\\."+identifier+")?":identifier);
  }

  static boolean validEtpObjectUri(String value) {
    return value != null && value.matches("eml:///.*witsml20\\.Trajectory\\((?:uuid=)?[0-9A-Fa-f-]{36}(?:,version='[^']*')?\\)");
  }

  @PostMapping("/state")
  @RequiresPermissions("drilling:connectors:save")
  @Transactional
  public Map<String, Object> state(
      @RequestParam Long wellGroupId, @RequestBody Map<String, Object> b) {
    s.write(wellGroupId);
    String action = text(b, "action", 16, true);
    if (!Set.of("enable", "disable").contains(action)) throw new IllegalArgumentException("操作无效");
    var ids = keys(b);
    for (String id : ids) {
      s.jdbc.queryForList(
          "SELECT connector_id FROM drilling_realtime_connector WHERE well_group_id=? AND"
              + " connector_id=? FOR UPDATE",
          wellGroupId,
          id);
      s.row(SOURCE, wellGroupId, id, false);
    }
    if (action.equals("enable")) ShiroUtils.getSubject().checkPermission("drilling:connectors:run");
    for (String id : ids) {
      if (action.equals("enable") && legacyFileConnector(load(wellGroupId,Long.valueOf(id))))
        throw new IllegalArgumentException("历史离线文件连接器不可启用，请从工程目录导入原件");
      s.jdbc.update(
          "UPDATE drilling_realtime_connector SET"
              + " status=?,last_error=NULL,update_by=?,update_time=NOW() WHERE well_group_id=? AND"
              + " connector_id=?",
          action.equals("enable") ? "ENABLED" : "DISABLED",
          ShiroUtils.getLoginName(),
          wellGroupId,
          id);
      s.logOperation(wellGroupId, action.toUpperCase(), "CONNECTOR", id, Map.of());
      if (action.equals("disable")) stopTransport(wellGroupId, Long.valueOf(id));
    }
    return Map.of("code", 200, "count", ids.size());
  }

  @PostMapping("/poll")
  @RequiresPermissions("drilling:connectors:run")
  public Map<String, Object> poll(
      @RequestParam Long wellGroupId, @RequestBody Map<String, Object> b) {
    s.write(wellGroupId);
    List<Map<String, Object>> results = new ArrayList<>();
    var ids = keys(b);
    if (ids.size() > 5) throw new IllegalArgumentException("立即读取每批最多5个连接器；启用后由后台持续轮询");
    for (String id : ids) s.row(SOURCE, wellGroupId, id, false);
    String actor=ShiroUtils.getLoginName();
    Subject subject=ShiroUtils.getSubject();
    var futures=new ArrayList<java.util.concurrent.Future<Map<String,Object>>>();
    for (String id : ids) {
      if (legacyFileConnector(load(wellGroupId,Long.valueOf(id))))
        throw new IllegalArgumentException("离线文件请从工程目录导入");
    }
    for (String id : ids) {
      try { futures.add(workers.submit(subject.associateWith((java.util.concurrent.Callable<Map<String,Object>>)()->{
        subject.checkPermission("drilling:connectors:run");s.write(wellGroupId);
        return run(wellGroupId,Long.valueOf(id),actor);
      }))); }
      catch(java.util.concurrent.RejectedExecutionException full) {
        futures.add(java.util.concurrent.CompletableFuture.completedFuture(Map.of("id",Long.valueOf(id),"outcome","BUSY")));
      }
    }
    for(var future:futures)try{results.add(future.get());}
      catch(InterruptedException interrupted){Thread.currentThread().interrupt();throw new IllegalStateException("读取等待已取消；后台已接收的批次仍会完成",interrupted);}
      catch(java.util.concurrent.ExecutionException failed){throw new IllegalStateException("连接器读取失败，请查看接入记录",failed.getCause());}
    return Map.of("code", 200, "results", results);
  }

  @PostMapping("/export")
  @RequiresPermissions("drilling:connectors:export")
  public ResponseEntity<byte[]> export(
      @RequestParam Long wellGroupId, @RequestBody Map<String, Object> b) {
    List<Map<String, Object>> rows = new ArrayList<>();
    for (String id : keys(b)) rows.add(s.row(SOURCE, wellGroupId, id, false));
    s.logOperation(wellGroupId, "EXPORT", "CONNECTOR", null, b);
    return csv(rows, "connectors.csv");
  }

  @PostMapping("/send")
  @RequiresPermissions({"drilling:connectors:run", "drilling:connectors:export"})
  public ResponseEntity<?> send(@RequestParam Long wellGroupId, @RequestBody Map<String,Object> body)
      throws Exception {
    s.write(wellGroupId);
    Long id = com.ruoyi.framework.security.DrillingDataScope.number(body.get("id"));
    Long versionId = com.ruoyi.framework.security.DrillingDataScope.number(body.get("versionId"));
    if (id == null || versionId == null) throw new IllegalArgumentException("请选择连接器和轨迹版本");
    s.row(SOURCE, wellGroupId, id.toString(), false);
    if (!running.add(id)) throw new IllegalArgumentException("连接器正在处理数据，请稍后发送");
    String lease=null;
    long sendStarted=System.nanoTime();
    boolean sendLogged=false;
    try {
      lease=leases.acquire(wellGroupId,id,false);
      if(lease==null)throw new IllegalArgumentException("连接器正在处理数据，请稍后发送");
      var connector = load(wellGroupId, id);
      var config = object(connector.get("config_json"));
      var version = trajectories.version(wellGroupId, versionId);
      Long boreId = com.ruoyi.framework.security.DrillingDataScope.number(config.get("wellboreId"));
      if (!Objects.equals(boreId, com.ruoyi.framework.security.DrillingDataScope.number(version.get("wellbore_id")))
          || !Objects.equals(com.ruoyi.framework.security.DrillingDataScope.number(connector.get("well_id")), com.ruoyi.framework.security.DrillingDataScope.number(version.get("well_id"))))
        throw new IllegalArgumentException("所选版本与连接器的井、井眼不一致");
      var asset = s.jdbc.queryForList("SELECT w.well_name,b.wellbore_name FROM drilling_wellbore b JOIN drilling_well w ON w.well_id=b.well_id WHERE b.wellbore_id=? AND w.status<>'ARCHIVED'", boreId);
      if (asset.size() != 1) throw new IllegalArgumentException("井或井眼已不可用");
      String credential = "";
      if (connector.get("credential_ref") != null)
        credential = ConnectorCredentialVault.resolve(connector.get("credential_ref").toString(), credentialKey);
      var reference = object(version.get("reference"));
      String north = switch (Objects.toString(reference.get("north_reference"), "GRID_NORTH")) {
        case "TRUE_NORTH" -> "true north";
        case "MAGNETIC_NORTH" -> "magnetic north";
        default -> "grid north";
      };
      Map<String,Object> payload = new LinkedHashMap<>();
      payload.put("sessionKey",wellGroupId+":"+id);
      payload.put("type", connector.get("connector_type"));
      payload.put("endpoint", connector.get("endpoint_uri"));
      payload.put("config", config);
      payload.put("credential", credential);
      payload.put("stations", version.get("stations"));
      var metadata=new LinkedHashMap<String,Object>();
      metadata.put("well_name",asset.get(0).get("well_name"));metadata.put("wellbore_name",asset.get(0).get("wellbore_name"));
      metadata.put("north_reference",north);metadata.put("depth_datum",Objects.toString(reference.get("depth_datum"),"RKB"));
      for(String key:List.of("crs","wellhead_north","wellhead_east","meridian_convergence","magnetic_declination"))
        if(reference.get(key)!=null)metadata.put(key,reference.get(key));
      payload.put("metadata",metadata);
      String base = algorithmUrl.replaceAll("/api/algorithm/?$", "").replaceAll("/$", "");
      var call = com.ruoyi.web.controller.drilling.AlgorithmServiceAuth.request(URI.create(base + "/internal/connectors/write"))
          .timeout(Duration.ofSeconds(120)).header("Content-Type", "application/json")
          .header("X-Connector-Token", workerToken)
          .POST(HttpRequest.BodyPublishers.ofString(JSON.toJSONString(payload))).build();
      var response = client.send(call, HttpResponse.BodyHandlers.ofString());
      if (response.statusCode() != 200) throw new IllegalArgumentException("数据发送失败，请检查目标连接、写入权限及同井深数据冲突");
      var result = object(response.body());
      s.logOperation(wellGroupId, "SEND", "CONNECTOR", id.toString(), Map.of("surveyVersionId", versionId,
          "count", result.getOrDefault("count", 0), "delivery", result.getOrDefault("delivery", "UNKNOWN")));
      int sentCount=integer(result.get("count"),0,0,2_000_000);
      String delivery=Objects.toString(result.get("delivery"),"UNKNOWN");
      int acknowledgedCount=Set.of("COMMITTED","REMOTE_ACCEPTED").contains(delivery)?sentCount:0;
      Double completeness=Set.of("GENERATED","TRANSPORT_SENT").contains(delivery)?null:sentCount==0?1.0:(double)acknowledgedCount/sentCount;
      String outcome=Set.of("GENERATED","TRANSPORT_SENT").contains(delivery)?delivery:(completeness>=0.995?"SUCCESS":"UNACKNOWLEDGED");
      String message="GENERATED".equals(delivery)?"交换文件已生成，尚未确认外部接收":"TRANSPORT_SENT".equals(delivery)?"链路已发送，待对端业务确认":"已按所选轨迹版本发送，传输确认方式："+delivery;
      s.jdbc.update("INSERT INTO drilling_connector_run(connector_id,well_group_id,outcome,record_count,sent_count,acknowledged_count,completeness_ratio,survey_version_id,message,timings_json,retention_until,create_by) VALUES(?,?,?,?,?,?,?,?,?,?,DATE_ADD(CURRENT_TIMESTAMP,INTERVAL 90 DAY),?)",
          id, wellGroupId, outcome, sentCount, sentCount, acknowledgedCount, completeness, versionId, message, JSON.toJSONString(Map.of("direction","SEND","delivery",delivery,"send_total_ms",(System.nanoTime()-sendStarted)/1_000_000.0)), ShiroUtils.getLoginName());
      sendLogged=true;
      if (result.get("contentBase64") != null) {
        byte[] bytes = Base64.getDecoder().decode(result.get("contentBase64").toString());
        String extension = Objects.toString(result.get("extension"), "dat");
        if (!Set.of("csv", "xlsx").contains(extension)) throw new IllegalArgumentException("生成文件格式异常");
        String filename = asset.get(0).get("well_name") + "_轨迹交换_v" + version.get("version_no") + "." + extension;
        return ResponseEntity.ok().header("Content-Type", Objects.toString(result.get("mediaType"), "application/octet-stream"))
            .header("Content-Disposition", "attachment; filename*=UTF-8''" + java.net.URLEncoder.encode(filename, java.nio.charset.StandardCharsets.UTF_8).replace("+", "%20"))
            .body(bytes);
      }
      return ResponseEntity.ok(result);
    } catch(Exception failure) {
      if(lease!=null&&!sendLogged){
        s.jdbc.update("INSERT INTO drilling_connector_run(connector_id,well_group_id,outcome,survey_version_id,message,timings_json,retention_until,create_by) VALUES(?,?,'FAILED',?,?,?,DATE_ADD(CURRENT_TIMESTAMP,INTERVAL 90 DAY),?)",
            id,wellGroupId,versionId,"数据发送失败（"+failure.getClass().getSimpleName()+"），请核对连接、写入权限及源端确认",JSON.toJSONString(Map.of("direction","SEND","send_total_ms",(System.nanoTime()-sendStarted)/1_000_000.0)),ShiroUtils.getLoginName());
      }
      throw failure;
    } finally {
      try{if(lease!=null)leases.release(id,lease);}finally{running.remove(id);}
    }
  }

  private static List<Long> sourceFiles(Map<String,Object> config) {
    List<?> raw = config.get("fileIds") instanceof List<?> ids && !ids.isEmpty() ? ids
        : config.get("fileId") == null ? List.of() : List.of(config.get("fileId"));
    List<Long> ids = raw.stream().map(value -> Long.valueOf(value.toString())).toList();
    if (new HashSet<>(ids).size() != ids.size()) throw new IllegalArgumentException("数据文件不能重复");
    return ids;
  }

  private Map<String, Object> load(Long wellGroupId, Long id) {
    var rows =
        s.jdbc.queryForList(
            "SELECT * FROM drilling_realtime_connector WHERE connector_id=? AND well_group_id=?",
            id,
            wellGroupId);
    if (rows.isEmpty()) throw new IllegalArgumentException("连接器不存在或不属于当前井场");
    return rows.get(0);
  }

  private Map<String, Object> run(Long wellGroupId, Long id, String actor) {
    if (!running.add(id)) return Map.of("id", id, "outcome", "BUSY");
    long started=System.nanoTime();
    long initialMemory=residentMemoryBytes();
    var timings=new LinkedHashMap<String,Object>();
    int reconnectCount=0, backfillCount=0;
    String lease=null;
    try {
      lease=leases.acquire(wellGroupId,id,true);
      if(lease==null)return Map.of("id",id,"outcome","BUSY");
      var c = load(wellGroupId, id);
      if ("DISABLED".equals(c.get("status"))) return Map.of("id", id, "outcome", "DISABLED");
      Map<String, Object> config = object(c.get("config_json")),
          cursor = object(c.get("cursor_json"));
      String credential = "";
      if (c.get("credential_ref") != null) {
        String ref = c.get("credential_ref").toString();
        credential = ConnectorCredentialVault.resolve(ref, credentialKey);
      }
      List<Map<String, Object>> records;
      Map<String, Object> nextCursor;
      String transport;
      long transportStarted=System.nanoTime();timings.put("connector_prepare_ms",(transportStarted-started)/1_000_000.0);
      boolean mdbSource="ACCESS_MDB".equals(c.get("connector_type"));
      List<?> pending=cursor.get("pendingRecords") instanceof List<?> items?items:null;
      Map<String,Integer> mdbStats=Map.of();
      long mdbArrivedAt=0;
      if (pending!=null&&!mdbSource) {
        records = pending.stream().map(BusinessCenterSupport::object).toList();
        nextCursor = object(cursor.get("nextCursor"));
        transport=Objects.toString(cursor.get("nextTransport"),"CONNECTED");
      } else {
        Map<String, Object> answer;
        {
          Map<String, Object> request = new LinkedHashMap<>();
          request.put("type", c.get("connector_type"));
          request.put("sessionKey", wellGroupId + ":" + id);
          request.put("endpoint", c.get("endpoint_uri"));
          request.put("config", config);
          // MDB original tables can keep advancing while a survey batch waits
          // for a valid baseline. The pending survey records remain durable.
          request.put("cursor", pending==null?cursor:object(cursor.get("nextCursor")));
          if(pending!=null)request.put("mdbArchiveOnly",true);
          request.put("includeArrivalMetadata", true);
          if (cursor.get("backfill") instanceof Map<?, ?> backfill) request.put("backfill", object(backfill));
          request.put("credential", credential);
          if (legacyFileConnector(c)) {
            List<Map<String,Object>> sourceData = new ArrayList<>();
            long totalBytes = 0;
            for (Long fileId : sourceFiles(config)) {
              var file = s.jdbc.queryForMap("SELECT object_key,original_name,file_size FROM "+FileSql.FILES+" data_file WHERE well_group_id=? AND file_id=? AND status='ACTIVE'", wellGroupId, fileId);
              long size = ((Number) file.get("file_size")).longValue();
              totalBytes += size;
              if (size > 8 * 1024 * 1024 || totalBytes > 32 * 1024 * 1024)
                throw new IllegalArgumentException("接入文件单个不能超过8MiB、合计不能超过32MiB");
              Path root = Path.of(RuoYiConfig.getProfile(), "drilling-files", wellGroupId.toString()).toAbsolutePath().normalize();
              Path path = Path.of(RuoYiConfig.getProfile()).resolve(file.get("object_key").toString()).toAbsolutePath().normalize();
              if (!path.startsWith(root)) throw new IllegalArgumentException("数据文件路径无效");
              sourceData.add(Map.of("fileId", fileId, "originalName", file.get("original_name"), "contentBase64", Base64.getEncoder().encodeToString(Files.readAllBytes(path)), "suffix", file.get("original_name").toString().replaceAll("^.*\\.", "")));
            }
            request.put("files", sourceData);
          }
          String base = algorithmUrl.replaceAll("/api/algorithm/?$", "").replaceAll("/$", "");
          var call =
              com.ruoyi.web.controller.drilling.AlgorithmServiceAuth.request(URI.create(base + "/internal/connectors/read"))
                  .timeout(Duration.ofSeconds(30))
                  .header("Content-Type", "application/json")
                  .header("X-Connector-Token", workerToken)
                  .POST(HttpRequest.BodyPublishers.ofString(JSON.toJSONString(request)))
                  .build();
          var response = client.send(call, HttpResponse.BodyHandlers.ofString());
          if (response.statusCode() != 200)
            throw new IllegalArgumentException(
                "connector worker returned HTTP " + response.statusCode());
          answer = object(response.body());
        }
        if(mdbSource&&answer.get("mdb_pages") instanceof List<?> pages&&!pages.isEmpty()){
          mdbStats=mdb.receive(wellGroupId,id,Long.parseLong(config.get("wellboreId").toString()),lease,config,pages);
          if(answer.get("mdb_received_at_ms") instanceof Number n)mdbArrivedAt=n.longValue();
          timings.put("mdb",mdbStats);
        }
        records = (pending!=null?pending:(List<?>)answer.getOrDefault("records",List.of()))
            .stream().map(BusinessCenterSupport::object).toList();
        nextCursor = object(answer.get("cursor"));
        transport=Objects.toString(answer.get("transport"),"CONNECTED");
        reconnectCount = Math.max(integer(nextCursor.get("reconnectCount"), 0, 0, 1_000_000),
            integer(answer.get("reconnectCount"), 0, 0, 1_000_000));
        backfillCount = integer(nextCursor.get("backfill_count"), 0, 0, 2_000_000);
        if (config.get("backfillOnReconnect") instanceof Boolean enabled && enabled
            && nextCursor.get("backfill") == null
            && nextCursor.get("source_timestamp") != null) {
          nextCursor.put("lastSourceTimestamp", nextCursor.get("source_timestamp"));
        }
        if (Boolean.TRUE.equals(nextCursor.remove("backfill_done"))) {
          nextCursor.remove("backfill");
          nextCursor.remove("backfill_offset");
        }
        // Persist received transport data before normalization. Retry resumes this batch, not the
        // live socket.
        leases.checkpoint(id,lease,
            "UPDATE drilling_realtime_connector SET cursor_json=? WHERE connector_id=?",
            JSON.toJSONString(Map.of("pendingRecords", records, "nextCursor", nextCursor,"nextTransport",transport)),
            id);
      }
      // Keep the transport arrival timestamp until durable ingest and its
      // calculation have completed.  Measuring before the gateway call would
      // omit the very work this SLA is intended to cover.
      List<Long> receivedAtEpochMs=new ArrayList<>();
      List<Map<String,Object>> cleanRecords=new ArrayList<>(records.size());
      for(Map<String,Object> row:records){
        Map<String,Object> clean=new LinkedHashMap<>(row);
        Object receivedAt=clean.remove("_connector_received_at_epoch_ms");
        receivedAtEpochMs.add(receivedAt instanceof Number n ? n.longValue() : null);
        cleanRecords.add(clean);
      }
      records=cleanRecords;
      long geometryStarted=System.nanoTime();timings.put("transport_decode_and_inbox_ms",(geometryStarted-transportStarted)/1_000_000.0);
      // Normalize only received measurements; the immutable stored prefix is
      // already in the project's grid reference and must not rotate again.
      if(!records.isEmpty()) {
        var heads=s.jdbc.queryForList("SELECT survey_version_id FROM drilling_trajectory_head WHERE wellbore_id=? AND trajectory_kind IN ('ACTUAL','DESIGN') ORDER BY trajectory_kind='ACTUAL' DESC LIMIT 1",config.get("wellboreId"));
        if(heads.size()!=1)throw new IllegalArgumentException("接入井眼缺少已确认的工程坐标基准");
        var baseline=trajectories.version(wellGroupId,((Number)heads.get(0).get("survey_version_id")).longValue());
        records=gridRecords(records,object(baseline.get("reference")),config);
      }
      long ingestStarted=System.nanoTime();timings.put("coordinate_normalization_ms",(ingestStarted-geometryStarted)/1_000_000.0);
      Map<String, Object> result =
          records.isEmpty()
              ? Map.of()
              : gateway.ingestConnectorBatch(
                  Map.of(
                      "well_group_id",
                      wellGroupId,
                      "well_id",
                      c.get("well_id"),
                      "wellbore_id",
                      config.getOrDefault("wellboreId",0),
                      "source",
                      "CONNECTOR:" + id,
                      "_connector_lease",Map.of("id",id,"owner",lease),
                      "events",
                      records,
                      "reorder_window",
                      config.getOrDefault("reorderWindow", 3),
                      "flush",
                      true),
                  actor, receivedAtEpochMs.stream().filter(java.util.Objects::nonNull).min(Long::compare).orElse(0L));
      long persistedAndCalculatedAt=System.currentTimeMillis();
      List<Double> recordLatencies=new ArrayList<>();
      for(Long receivedAt:receivedAtEpochMs){
        if(receivedAt!=null){
          double elapsed=persistedAndCalculatedAt-receivedAt.doubleValue();
          if(Double.isFinite(elapsed))recordLatencies.add(elapsed);
        }
      }
      long cursorStarted=System.nanoTime();timings.put("ingest_gateway_ms",(cursorStarted-ingestStarted)/1_000_000.0);timings.putAll(object(result.get("timings")));
      timings.put("persisted_and_calculated_at_epoch_ms",persistedAndCalculatedAt);
      List<?> sourceErrors=nextCursor.get("source_errors") instanceof List<?> errors?errors:List.of();
      if (!"RECONNECTING".equals(transport) && sourceErrors.isEmpty()) {
        nextCursor.remove("failureEpisode");
        nextCursor.remove("failures");
        nextCursor.remove("nextAttemptAt");
      } else if (cursor.get("failureEpisode") != null) {
        nextCursor.put("failureEpisode", cursor.get("failureEpisode"));
      }
      String sourceErrorMessage=sourceErrors.isEmpty()?null:sourceErrors.size()+"个源文件读取或解析异常，请查看连接器详情中的源文件错误";
      if(!sourceErrors.isEmpty() && records.isEmpty()) {
        transport="RECONNECTING";
        nextCursor.put("nextAttemptAt",System.currentTimeMillis()+retryDelayMillis(1));
      }
      timings.put("source_file_errors",sourceErrors);
      // A concurrent disable takes precedence over completion of an in-flight read.
      leases.checkpoint(id,lease,
          "UPDATE drilling_realtime_connector SET"
              + " status=IF(status='DISABLED','DISABLED',?),cursor_json=?,last_heartbeat=NOW(),last_error=?"
              + " WHERE connector_id=?",
          "RECONNECTING".equals(transport)?"RECONNECTING":"CONNECTED",
          JSON.toJSONString(nextCursor),
          sourceErrorMessage,
          id);
      timings.put("cursor_commit_ms",(System.nanoTime()-cursorStarted)/1_000_000.0);
      timings.put("connector_processing_ms",(System.nanoTime()-started)/1_000_000.0);
      timings.put("connector_total_ms",(System.nanoTime()-started)/1_000_000.0);
      int mdbRawCount=mdbStats.getOrDefault("raw_rows",0);
      if(mdbArrivedAt>0)for(int i=0;i<mdbRawCount;i++)recordLatencies.add(persistedAndCalculatedAt-(double)mdbArrivedAt);
      if(!recordLatencies.isEmpty()){
        timings.put("record_latency_p50_ms",percentile(recordLatencies,0.50));
        timings.put("record_latency_p95_ms",percentile(recordLatencies,0.95));
      }
      timings.put("latency_sample_count",recordLatencies.size());
      int receivedCount=records.size()+mdbRawCount;
      int sentCount=receivedCount;
      int invalidCount=listSize(result.get("invalid"))
          + metricCount(result.get("gateway_invalid_count"));
      int lateCount=listSize(result.get("out_of_order_events"))+metricCount(result.get("gateway_out_of_order_count"));
      int duplicateCount=metricCount(result.getOrDefault("duplicate_events",result.get("duplicates")));
      int parsedCount=Math.max(0,receivedCount-invalidCount);
      int missingCount=missingSequenceCount(result.get("missing"));
      int acknowledgedCount=Math.min(receivedCount,
          listSize(result.get("accepted"))+listSize(result.get("flushed"))
              +invalidCount+lateCount+duplicateCount+mdbRawCount);
      int expectedCount=receivedCount+missingCount;
      Double completeness=expectedCount==0?null:(double)acknowledgedCount/expectedCount;
      Double parseSuccess=receivedCount==0?null:(double)parsedCount/receivedCount;
      Double latencyAverage=recordLatencies.isEmpty()?null:recordLatencies.stream().mapToDouble(Double::doubleValue).average().orElseThrow();
      Double latencyP50=percentile(recordLatencies,0.50), latencyP95=percentile(recordLatencies,0.95);
      long memoryEnd=residentMemoryBytes();
      String memorySource=memoryMetricSource();
      long serviceStartedEpochMs=ManagementFactory.getRuntimeMXBean().getStartTime();
      List<Map<String,Object>> baselineRows=s.jdbc.queryForList(
          "SELECT memory_end_bytes,TIMESTAMPDIFF(MICROSECOND,create_time,CURRENT_TIMESTAMP(3))/1000.0 age_ms FROM drilling_connector_run WHERE memory_end_bytes IS NOT NULL"
              + " AND create_time<=DATE_SUB(CURRENT_TIMESTAMP,INTERVAL 24 HOUR)"
              + " AND create_time>=DATE_SUB(CURRENT_TIMESTAMP,INTERVAL 25 HOUR)"
              + " AND JSON_UNQUOTE(JSON_EXTRACT(timings_json,'$.service_started_epoch_ms'))=?"
              + " ORDER BY create_time DESC LIMIT 1",
          Long.toString(serviceStartedEpochMs));
      Long memoryBaseline=baselineRows.isEmpty()?null:((Number)baselineRows.get(0).get("memory_end_bytes")).longValue();
      Double memoryBaselineAgeMs=baselineRows.isEmpty()?null:((Number)baselineRows.get(0).get("age_ms")).doubleValue();
      long memoryStart=memoryBaseline==null?initialMemory:memoryBaseline;
      Double growth=memoryBaseline==null||memoryBaseline<=0||memoryBaselineAgeMs==null||memoryBaselineAgeMs<=0||"JVM_HEAP_FALLBACK".equals(memorySource)?null:
          ((double)(memoryEnd-memoryBaseline)/memoryBaseline)*(24.0*60*60*1000/memoryBaselineAgeMs);
      timings.put("service_started_epoch_ms",serviceStartedEpochMs);
      timings.put("service_uptime_ms",ManagementFactory.getRuntimeMXBean().getUptime());
      timings.put("continuous_72h_observed",ManagementFactory.getRuntimeMXBean().getUptime()>=72L*60*60*1000);
      timings.put("memory_24h_baseline_available",memoryBaseline!=null);
      timings.put("memory_24h_baseline_age_ms",memoryBaselineAgeMs);
      Object skew=result.get("timestamp_skew_ms");
      int alignmentSamples=metricCount(result.get("timestamp_alignment_samples"));
      timings.put("memory_metric_source",memorySource);
      timings.put("received_count",receivedCount);
      timings.put("expected_count",expectedCount);
      timings.put("missing_sequence_count",missingCount);
      timings.put("timestamp_alignment_samples",alignmentSamples);
      timings.put("direction","RECEIVE");
      boolean qualityMeasured=receivedCount>0 && recordLatencies.size()==receivedCount;
      boolean qualityPass=qualityMeasured && completeness!=null && completeness>=0.995 && parseSuccess!=null && parseSuccess>=0.999
          && recordLatencies.stream().allMatch(value->value>=0)
          && latencyP50!=null && latencyP50<=2000
          && latencyP95!=null && latencyP95<=5000
          && (alignmentSamples==0 || (skew instanceof Number n && n.doubleValue()<=1000))
          && (growth==null || growth<=0.05);
      boolean evidenceComplete=qualityMeasured
          && ManagementFactory.getRuntimeMXBean().getUptime()>=72L*60*60*1000
          && memoryBaseline!=null && growth!=null && growth<=0.05;
      timings.put("acceptance_evidence_complete",evidenceComplete);
      String outcome=receivedCount==0?"NO_DATA":(!qualityPass?"QUALITY_FAILED":(evidenceComplete?"SUCCESS":"OBSERVING"));
      if(!sourceErrors.isEmpty())outcome=receivedCount==0?"SOURCE_ERROR":"PARTIAL";
      s.jdbc.update("INSERT INTO drilling_connector_run(connector_id,well_group_id,outcome,record_count,received_count,sent_count,acknowledged_count,parsed_count,invalid_count,duplicate_count,isolated_count,backfill_count,completeness_ratio,parse_success_ratio,latency_avg_ms,latency_p50_ms,latency_p95_ms,reconnect_count,source_time_skew_ms,memory_start_bytes,memory_end_bytes,memory_growth_ratio,retention_until,survey_version_id,message,timings_json,create_by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,DATE_ADD(CURRENT_TIMESTAMP,INTERVAL 90 DAY),?,?,?,?)",
          id,wellGroupId,outcome,receivedCount,receivedCount,sentCount,acknowledgedCount,parsedCount,invalidCount,duplicateCount,invalidCount+lateCount,backfillCount,completeness,parseSuccess,latencyAverage,latencyP50,latencyP95,reconnectCount,skew,memoryStart,memoryEnd,growth,result.get("persisted_survey_version_id"),sourceErrorMessage!=null?sourceErrorMessage:receivedCount==0?"本轮未收到新数据":qualityPass?(evidenceComplete?"本轮质量达标，72小时和24小时观察证据齐全":"本轮质量样本达标，仍在收集72小时运行和24小时内存基线") : "接入质量未达到配置阈值，请检查来源和链路",JSON.toJSONString(timings),actor);
      Map<String,Object> metrics=new LinkedHashMap<>();
      metrics.put("connector_id",id);
      metrics.put("processing_action","本轮接入：隔离非法记录 "+invalidCount+" 条、乱序记录 "+lateCount+" 条；去重 "+duplicateCount+" 条；回补 "+backfillCount+" 条；正式接收 "+acknowledgedCount+" 条");
      metrics.put("received",receivedCount);metrics.put("sent",sentCount);metrics.put("acknowledged",acknowledgedCount);
      metrics.put("parsed",parsedCount);metrics.put("invalid",invalidCount);
      metrics.put("duplicates",duplicateCount);metrics.put("isolated",invalidCount+lateCount);
      metrics.put("expected",expectedCount);metrics.put("missing",missingCount);
      metrics.put("completeness",completeness);metrics.put("parseSuccess",parseSuccess);
      metrics.put("timestampAlignmentSamples",alignmentSamples);
      metrics.put("latencyAverageMs",latencyAverage);metrics.put("latencyP50Ms",latencyP50);metrics.put("latencyP95Ms",latencyP95);metrics.put("reconnects",reconnectCount);
      metrics.put("qualityMeasured",qualityMeasured);
      metrics.put("backfill",backfillCount);metrics.put("memoryGrowth",growth);metrics.put("qualityPass",qualityPass);
      metrics.put("acceptanceEvidenceComplete",evidenceComplete);
      metrics.put("serviceUptimeMs",ManagementFactory.getRuntimeMXBean().getUptime());
      // Individual rejected records are logged by the gateway with their actual
      // category and quarantine result. Poll metrics stay in the connector run.
      return Map.of("id", id, "outcome", outcome, "count", receivedCount,"timings",timings,
          "metrics",metrics);
    } catch (Exception e) {
      if (e instanceof InterruptedException) Thread.currentThread().interrupt();
      if(e instanceof ConnectorRunLease.Lost||lease==null)return Map.of("id",id,"outcome","BUSY");
      var c = load(wellGroupId, id);
      // Closing the transport is part of an explicit disable. An in-flight
      // operation interrupted by that close must not recreate a failure alert.
      if ("DISABLED".equals(c.get("status"))) return Map.of("id",id,"outcome","DISABLED");
      org.slf4j.LoggerFactory.getLogger(ConnectorCenterController.class)
          .warn("连接器 {} 接入失败，异常类型 {}，位置 {}",id,e.getClass().getName(),
              e.getStackTrace().length==0?"unknown":e.getStackTrace()[0]);
      if(e instanceof org.springframework.dao.DataAccessException)
        org.slf4j.LoggerFactory.getLogger(ConnectorCenterController.class)
            .error("连接器 {} 接入事务失败",id,e);
      String message = "接入失败（" + e.getClass().getSimpleName() + "），请检查服务、协议、凭据引用及基线测斜版本";
      if(e instanceof IllegalArgumentException && Set.of("基线测斜版本缺少子午线收敛角，请先核对测量参数","基线测斜版本缺少磁偏角，请先核对测量参数","接入井眼尚未建立实钻基线").contains(e.getMessage()))message=e.getMessage();
      Map<String, Object> cursor = object(c.get("cursor_json"));
      int failures = integer(cursor.get("failures"), 0, 0, 1000000) + 1;
      cursor.put("failures", failures);
      cursor.computeIfAbsent("failureEpisode", ignored -> UUID.randomUUID().toString());
      cursor.put(
          "nextAttemptAt",
          System.currentTimeMillis() + retryDelayMillis(failures));
      Map<String,Object> failedConfig=object(c.get("config_json"));
      String connectorType=Objects.toString(c.get("connector_type"),"");
      if (Boolean.TRUE.equals(failedConfig.get("backfillOnReconnect"))
          && cursor.get("lastSourceTimestamp") != null) {
        cursor.put("backfill", Map.of("from", cursor.get("lastSourceTimestamp"), "to", Instant.now().toString()));
      } else if (Set.of("WITSML_1_4_1","WITSML_2_0").contains(connectorType)) {
        // WITSML object reads expose a complete trajectory snapshot instead of a
        // standard time-window query. Replay the snapshot from its own cursor;
        // the durable inbox makes already committed stations idempotent.
        cursor.put("backfill", Map.of("mode","OBJECT_SNAPSHOT","from",Objects.toString(c.get("last_heartbeat"),""),"to",Instant.now().toString()));
        cursor.put("backfill_offset",0);
      }
      try{leases.checkpoint(id,lease,
          "UPDATE drilling_realtime_connector SET"
              + " status=IF(status='DISABLED','DISABLED','RECONNECTING'),last_error=?,cursor_json=?"
              + " WHERE connector_id=?",
          message,
          JSON.toJSONString(cursor),
          id);}catch(ConnectorRunLease.Lost lost){return Map.of("id",id,"outcome","BUSY");}
      timings.put("direction","RECEIVE");
      timings.put("connector_failed_ms",(System.nanoTime()-started)/1_000_000.0);
      s.jdbc.update(
          "INSERT INTO drilling_connector_run(connector_id,well_group_id,outcome,message,timings_json,retention_until,create_by)"
              + " VALUES(?,?,'FAILED',?,?,DATE_ADD(CURRENT_TIMESTAMP,INTERVAL 90 DAY),?)",
          id,
          wellGroupId,
          message,
          JSON.toJSONString(timings),
          actor);
      events.alert(
          wellGroupId,
          BusinessEventService.number(c.get("well_id")),
          "CONNECTION_FAILURE",
          BusinessEventService.connectorFailureOrigin(id, cursor, c.get("last_heartbeat")),
          "连接异常：" + c.get("connector_name")+"；"+message,
          Map.of("connector_id", id, "error", message,"processing_action","系统已设置重连等待，连续失败 "+failures+" 次；下次重试时间 "+Instant.ofEpochMilli(((Number)cursor.get("nextAttemptAt")).longValue())+"；未提交本轮失败输入"));
      return Map.of("id", id, "outcome", "FAILED", "message", message);
    } finally {
      try{if(lease!=null)leases.release(id,lease);}finally{running.remove(id);}
    }
  }

  static long retryDelayMillis(int failures) {
    return failures<=1?1000:2000;
  }

  static int metricCount(Object value) {
    if(value==null)return 0;
    if(value instanceof Number n){
      double count=n.doubleValue();
      if(Double.isFinite(count)&&count>=0&&count<=2_000_000&&count==Math.rint(count))return (int)count;
    }
    throw new IllegalArgumentException("接入计数必须为非负整数");
  }

  private static int listSize(Object value) {
    return value instanceof List<?> list ? list.size() : 0;
  }

  static Double percentile(List<Double> values, double probability) {
    if (values.isEmpty()) return null;
    values.sort(Double::compareTo);
    int index=(int)Math.ceil(probability*values.size())-1;
    return values.get(Math.max(0,Math.min(values.size()-1,index)));
  }

  private static long residentMemoryBytes() {
    try {
      Path status=Path.of("/proc/self/status");
      if(Files.isReadable(status)) {
        for(String line:Files.readAllLines(status)) {
          if(line.startsWith("VmRSS:")) {
            String value=line.substring("VmRSS:".length()).trim().split("\\s+")[0];
            return Math.max(0L,Long.parseLong(value)*1024L);
          }
        }
      }
    } catch(Exception ignored) { }
    try {
      Process process=new ProcessBuilder("ps","-o","rss=","-p",Long.toString(ProcessHandle.current().pid()))
          .redirectErrorStream(true).start();
      String output=new String(process.getInputStream().readAllBytes(),java.nio.charset.StandardCharsets.US_ASCII).trim();
      if(process.waitFor(1,java.util.concurrent.TimeUnit.SECONDS) && !output.isEmpty())
        return Math.max(0L,Long.parseLong(output.split("\\s+")[0])*1024L);
    } catch(Exception ignored) { }
    Runtime runtime=Runtime.getRuntime();
    return Math.max(0L, runtime.totalMemory()-runtime.freeMemory());
  }

  private static String memoryMetricSource() {
    try {
      Path status=Path.of("/proc/self/status");
      if(Files.isReadable(status) && Files.readAllLines(status).stream().anyMatch(line->line.startsWith("VmRSS:"))) return "PROCESS_RSS_PROC";
    } catch(Exception ignored) { }
    try {
      Process process=new ProcessBuilder("ps","-o","rss=","-p",Long.toString(ProcessHandle.current().pid())).start();
      boolean available=process.waitFor(1,java.util.concurrent.TimeUnit.SECONDS);
      process.destroyForcibly();
      if(available) return "PROCESS_RSS_PS";
    } catch(Exception ignored) { }
    return "JVM_HEAP_FALLBACK";
  }

  private static int missingSequenceCount(Object value) {
    if(!(value instanceof List<?> rows)) return 0;
    long total=0;
    for(Object row:rows) {
      if(!(row instanceof Map<?,?> map)) continue;
      try {
        long from=Long.parseLong(String.valueOf(map.get("from_sequence")));
        long to=Long.parseLong(String.valueOf(map.get("to_sequence")));
        if(to>=from) total=Math.min(2_000_000L,total+to-from+1);
      } catch(Exception ignored) { }
    }
    return (int)total;
  }

  @Scheduled(initialDelay = 1000, fixedDelayString = "#{T(java.lang.Math).min(1000,@runtimeParameters.integer('connector.pollMs'))}")
  public void pollEnabled() {
    for (var c :
        s.jdbc.queryForList(
            "SELECT * FROM drilling_realtime_connector WHERE status IN"
                + " ('ENABLED','CONNECTED','RECONNECTING') AND (run_lease_until IS NULL OR run_lease_until<=CURRENT_TIMESTAMP(3)) ORDER BY COALESCE(last_heartbeat,'1970-01-01'),connector_id")) {
      if (legacyFileConnector(c)) continue;
      Long wellGroupId = BusinessEventService.number(c.get("well_group_id")),
          id = BusinessEventService.number(c.get("connector_id"));
      Map<String, Object> cursor = object(c.get("cursor_json")),
          config = object(c.get("config_json"));
      long now = System.currentTimeMillis();
      if (cursor.get("nextAttemptAt") instanceof Number n && n.longValue() > now) continue;
      java.util.Date heartbeat = c.get("last_heartbeat") instanceof java.util.Date d ? d : null;
      if (!"RECONNECTING".equals(c.get("status")) && heartbeat != null
          && now - heartbeat.getTime() < integer(config.get("pollSeconds"), 1, 1, 3600) * 1000L)
        continue;
      String actor = Objects.toString(c.get("update_by"), Objects.toString(c.get("create_by"), ""));
      var user = users.selectUserByLoginName(actor);
      if (user == null
          || accounts.unavailable(user) != null
          || accounts.mustChange(user)
          || !accounts.modules(user.getUserId()).contains("connectors")) {
        disableRevoked(id);
        continue;
      }
      Subject subject =
          new Subject.Builder(securityManager)
              .principals(new SimplePrincipalCollection(user, "UserRealm"))
              .authenticated(true)
              .sessionCreationEnabled(false)
              .buildSubject();
      if(!scheduled.add(id))continue;
      try { workers.execute(()->{
        try { subject.execute(
            (java.util.concurrent.Callable<Void>)
                () -> {
                  ShiroUtils.getSubject().checkPermission("drilling:connectors:run");
                  s.write(wellGroupId);
                  run(wellGroupId, id, actor);
                  return null;
                });
        } catch (Exception e) {scheduledFailure(id,e);}
        finally{scheduled.remove(id);}
      }); } catch(java.util.concurrent.RejectedExecutionException full) {scheduled.remove(id);}
    }
  }

  /** Keep connector run/audit evidence for at least the required 90 days. */
  @Scheduled(initialDelay = 90000, fixedDelayString = "#{@runtimeParameters.integer('connector.cleanupMs')}")
  public void cleanupConnectorRunLedger() {
    try {
      Integer configured = s.jdbc.queryForObject(
          "SELECT CAST(config_value AS UNSIGNED) FROM sys_config WHERE config_key='drilling.connector.logRetentionDays'",
          Integer.class);
      int days = configured == null ? 90 : Math.max(90, configured);
      s.jdbc.update("DELETE FROM drilling_connector_run WHERE create_time < TIMESTAMPADD(DAY, -?, CURRENT_TIMESTAMP)", days);
    } catch (Exception ignored) {
      // Startup ordering and older installations may not have the optional setting yet;
      // no cleanup is safer than deleting evidence with an unknown retention policy.
    }
  }

  static List<Map<String,Object>> gridRecords(List<Map<String,Object>> records,Map<String,Object> reference,Map<String,Object> config) {
    var result=new ArrayList<Map<String,Object>>();
    double convergence=((Number)reference.getOrDefault("meridian_convergence",0)).doubleValue();
    double declination=((Number)reference.getOrDefault("magnetic_declination",0)).doubleValue();
    for(var record:records) {
      var row=new LinkedHashMap<String,Object>(record);
      if(Boolean.TRUE.equals(row.get("coordinates_are_offsets"))) {
        // WITSML DispNs/DispEw and equivalent LIS fields are local offsets.
        // Convert them at the authenticated baseline boundary before they
        // enter the common grid-frame ingest transaction.
        if((row.get("north")!=null && reference.get("wellhead_north")==null)
            || (row.get("east")!=null && reference.get("wellhead_east")==null))
          throw new IllegalArgumentException("接入源提供相对N/E，但基线测斜版本缺少井口坐标");
        boolean invalidOffset=false;
        for(String field:List.of("north","east"))if(row.get(field)!=null){
          try{if(!Double.isFinite(Double.parseDouble(row.get(field).toString())))invalidOffset=true;}
          catch(NumberFormatException invalid){invalidOffset=true;}
        }
        if(invalidOffset){result.add(row);continue;}
        if(row.get("north")!=null)row.put("north",Double.parseDouble(row.get("north").toString())+((Number)reference.get("wellhead_north")).doubleValue());
        if(row.get("east")!=null)row.put("east",Double.parseDouble(row.get("east").toString())+((Number)reference.get("wellhead_east")).doubleValue());
        row.remove("coordinates_are_offsets");
      }
      String north=Objects.toString(row.getOrDefault("north_reference",config.getOrDefault("northReference","GRID_NORTH")));
      if(!"GRID_NORTH".equals(north)&&reference.get("meridian_convergence")==null)
        throw new IllegalArgumentException("基线测斜版本缺少子午线收敛角，请先核对测量参数");
      if("MAGNETIC_NORTH".equals(north)&&reference.get("magnetic_declination")==null)
        throw new IllegalArgumentException("基线测斜版本缺少磁偏角，请先核对测量参数");
      double correction=switch(north){case "TRUE_NORTH"->-convergence;case "MAGNETIC_NORTH"->declination-convergence;case "GRID_NORTH"->0;default->throw new IllegalArgumentException("接入指北方向无效");};
      Object bearing=row.getOrDefault("azimuth",row.getOrDefault("azi",row.get("AZI")));
      if(bearing!=null) {
        double rawAzimuth;
        try { rawAzimuth=Double.parseDouble(bearing.toString()); }
        catch (NumberFormatException invalid) { result.add(row);continue; }
        // Preserve invalid source values for per-record quarantine by the ingest gateway.
        if (!Double.isFinite(rawAzimuth) || rawAzimuth<0 || rawAzimuth>=360) {
          result.add(row);continue;
        }
        double azimuth=((rawAzimuth+correction)%360+360)%360;
        // A round trip through decimal WITS text can put north a few ulps
        // below 360. Normalize before the DECIMAL(…,6) database rounds to 360.
        if(azimuth<1e-8||360-azimuth<1e-8)azimuth=0;
        row.put("azimuth",azimuth);
      }
      row.put("north_reference","GRID_NORTH");result.add(row);
    }
    return result;
  }

  @jakarta.annotation.PreDestroy
  public void closeWorkers(){workers.shutdownNow();}

  void scheduledFailure(Long id,Exception failure) {
    for(Throwable cause=failure;cause!=null;cause=cause.getCause()) {
      if(cause instanceof org.apache.shiro.authz.AuthorizationException
          || cause instanceof org.apache.shiro.authc.AuthenticationException) {
        disableRevoked(id);
        return;
      }
    }
    // Transport/transaction failures must retain the enabled state and durable
    // cursor. The next scheduled attempt resumes the checkpointed batch.
    org.slf4j.LoggerFactory.getLogger(ConnectorCenterController.class)
        .warn("连接器 {} 调度失败，将保留接收配置并重试",id,failure);
  }

  void disableRevoked(Long id) {
    var rows=s.jdbc.queryForList("SELECT well_group_id FROM drilling_realtime_connector WHERE connector_id=?",id);
    if(!rows.isEmpty())stopTransport(BusinessEventService.number(rows.get(0).get("well_group_id")),id);
    s.jdbc.update(
        "UPDATE drilling_realtime_connector SET"
            + " status='DISABLED',last_error='操作账号已失效或权限已撤销，请重新授权启用' WHERE connector_id=?",
        id);
  }

  private void stopTransport(Long wellGroupId, Long id) {
    try {
      String base=algorithmUrl.replaceAll("/api/algorithm/?$", "").replaceAll("/$", "");
      var call=com.ruoyi.web.controller.drilling.AlgorithmServiceAuth.request(URI.create(base+"/internal/connectors/stop"))
          .timeout(Duration.ofSeconds(4)).header("Content-Type","application/json")
          .header("X-Connector-Token",workerToken)
          .POST(HttpRequest.BodyPublishers.ofString(JSON.toJSONString(Map.of("sessionKey",wellGroupId+":"+id)))).build();
      client.send(call,HttpResponse.BodyHandlers.discarding());
    } catch(Exception e) { if(e instanceof InterruptedException)Thread.currentThread().interrupt(); }
  }
}
