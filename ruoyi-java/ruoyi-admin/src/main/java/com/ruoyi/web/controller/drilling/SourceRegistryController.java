package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import com.ruoyi.common.utils.ShiroUtils;
import com.ruoyi.framework.security.DrillingDataScope;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.Base64;
import org.apache.shiro.authz.annotation.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

@RestController
@RequestMapping("/api/drilling/well-groups/{wellGroupId}/registry")
@RequiresAuthentication
public class SourceRegistryController {
  @ExceptionHandler(org.springframework.web.server.ResponseStatusException.class)
  public org.springframework.http.ResponseEntity<Map<String, Object>> conflict(
      org.springframework.web.server.ResponseStatusException error) {
    return org.springframework.http.ResponseEntity.status(error.getStatusCode())
        .body(
            Map.of(
                "code",
                error.getStatusCode().value(),
                "msg",
                Objects.requireNonNullElse(error.getReason(), "请求被拒绝")));
  }

  @ExceptionHandler(org.springframework.dao.DataAccessException.class)
  public org.springframework.http.ResponseEntity<Map<String,Object>> storageError(org.springframework.dao.DataAccessException error){
    org.slf4j.LoggerFactory.getLogger(getClass()).error("工程资料数据库操作失败",error);
    return org.springframework.http.ResponseEntity.status(503).body(Map.of("code",503,"msg","工程资料读取或保存失败，请刷新后重试"));
  }

  @ExceptionHandler(IllegalArgumentException.class)
  public org.springframework.http.ResponseEntity<Map<String, Object>> invalid(
      IllegalArgumentException error) {
    return org.springframework.http.ResponseEntity.unprocessableEntity()
        .body(Map.of("code", 422, "msg", Objects.requireNonNullElse(error.getMessage(), "版本参数无效")));
  }

  private final JdbcTemplate db;
  private final NativeEngineSupport engine;
  private final DrillingFileController files;
  private final TrajectoryVersionSupport trajectories;
  private final TrajectoryInputSupport trajectoryInputs;
  private final NeighborScreeningSupport neighborScreening;
  private final EngineeringLibraryService engineeringLibrary;
  private final SourceContentService sourceContents;
  private final EngineeringTableService engineeringTables;
  private final org.springframework.transaction.support.TransactionTemplate uploadTransactions;

  @org.springframework.beans.factory.annotation.Autowired private AutomationOutbox automation;

  public SourceRegistryController(
      SourceRegistrySupport support,
      NativeEngineSupport engine,
      DrillingFileController files,
      TrajectoryVersionSupport trajectories,
      TrajectoryInputSupport trajectoryInputs,
      EngineeringLibraryService engineeringLibrary,
      SourceContentService sourceContents,
      EngineeringTableService engineeringTables,
      org.springframework.transaction.PlatformTransactionManager transactionManager) {
    this.db = support.jdbc;
    this.engine = engine;
    this.files = files;
    this.trajectories = trajectories;
    this.trajectoryInputs = trajectoryInputs;
    this.neighborScreening = new NeighborScreeningSupport(trajectoryInputs,engine);
    this.engineeringLibrary = engineeringLibrary;
    this.sourceContents = sourceContents;
    this.engineeringTables=engineeringTables;
    this.uploadTransactions = new org.springframework.transaction.support.TransactionTemplate(transactionManager);
    this.uploadTransactions.setPropagationBehavior(org.springframework.transaction.TransactionDefinition.PROPAGATION_REQUIRES_NEW);
    this.uploadTransactions.setIsolationLevel(org.springframework.transaction.TransactionDefinition.ISOLATION_READ_COMMITTED);
  }

  private void read(Long p) {
    DrillingDataScope.current().requireAccess(p);
  }

  private void write(Long p) {
    DrillingDataScope.current().requireRole(p, "OWNER", "ENGINEER");
  }

  private void writeBore(Long wellGroupId, Long wellbore) {
    write(wellGroupId);
    var b = bore(wellGroupId, wellbore);
    Long owner =
        db.queryForObject(
            "SELECT well_group_id FROM drilling_well WHERE well_id=?",
            Long.class,
            id(b.get("well_id")));
    // Referencing a neighbor grants access to its snapshots, not the right to
    // change the asset's shared current head from an unrelated wellGroupId.
    DrillingDataScope.current().requireRole(owner, "OWNER", "ENGINEER");
  }

  private Map<String, Object> bore(Long p, Long b) {
    read(p);
    var rows =
        db.queryForList(
            // A planned-relief well is still a valid engineering asset.  Its
            // design and measured versions must be readable from the catalog;
            // the planned-relief exclusion belongs only to task candidate
            // lists (for example automatic neighbor selection), not to the
            // ownership check for an explicitly selected wellbore.
            "SELECT b.* FROM drilling_wellbore b JOIN drilling_well_group_wellbore x ON"
                + " x.wellbore_id=b.wellbore_id JOIN drilling_well w ON w.well_id=b.well_id"
                + " WHERE x.well_group_id=? AND b.wellbore_id=? AND w.status<>'ARCHIVED'",
            p,
            b);
    if (rows.isEmpty()) throw new IllegalArgumentException("井眼不属于当前井场");
    return rows.get(0);
  }

  static Map<String, Object> obj(Object x) {
    if (x == null) return new LinkedHashMap<>();
    if (x instanceof Map<?, ?> m) {
      Map<String, Object> r = new LinkedHashMap<>();
      m.forEach((k, v) -> r.put(k.toString(), v));
      return EngineeringFieldNames.normalize(r);
    }
    return EngineeringFieldNames.normalize(JSON.parseObject(x.toString(), Map.class));
  }

  static Long id(Object x) {
    return x == null ? null : Long.valueOf(x.toString());
  }

  static String text(Map<String, Object> p, String k, String def) {
    return Objects.toString(p.get(k), def);
  }

  static String required(Map<String, Object> p, String k, int max) {
    String s = text(p, k, "").trim();
    if (s.isEmpty() || s.length() > max) throw new IllegalArgumentException(k + "为空或过长");
    return s;
  }

  static String normalizeSourcePath(String value, String fallback) {
    String path = Objects.toString(value, "").replace('\\', '/').trim();
    if (path.isBlank()) return fallback;
    // A browser folder upload supplies a relative path. Local absolute paths have no server meaning.
    if(path.startsWith("/") || path.matches("^[A-Za-z]:/.*"))return DrillingFileController.safeName(path.substring(path.lastIndexOf('/')+1));
    if(java.util.Arrays.asList(path.split("/")).contains(".."))throw new IllegalArgumentException("文件夹路径不能包含上级目录");
    var parts = new ArrayList<String>();
    for (String part : path.split("/")) {
      if (part.isBlank() || ".".equals(part) || "..".equals(part)) continue;
      parts.add(DrillingFileController.safeName(part));
    }
    if (parts.isEmpty()) return fallback;
    String normalized = String.join("/", parts);
    return normalized.length() > 1024 ? normalized.substring(normalized.length() - 1024) : normalized;
  }

  /**
   * Explain the evidence gate instead of collapsing every import diagnostic
   * into "坐标未确认".  A source may contain X/Y values while its projection
   * reference or vertical datum is still absent.
   */
  static String referenceStatus(Map<String, Object> ref, List<Map<String, Object>> stations) {
    boolean coordinate = ref.get("origin_north") != null && ref.get("origin_east") != null;
    boolean crs = ref.get("crs") != null && !Objects.toString(ref.get("crs"), "").isBlank();
    boolean confirmedLocal = !Objects.toString(ref.get("local_frame_id"), "").isBlank()
        && "LOCAL_ENU".equals(ref.get("coordinate_system"))
        && (Set.of("READY","CONFIRMED").contains(Objects.toString(ref.get("reference_status"), "")) || Boolean.TRUE.equals(ref.get("local_frame_explicit")));
    boolean vertical = ref.get("depth_datum_elevation_m") != null
        && !Objects.toString(ref.get("depth_datum"), "").isBlank();
    boolean validSurvey = stations != null && stations.size() >= 2;
    double previousMd = -1d;
    if (validSurvey) {
      for (var station : stations) {
        try {
          double md = ((Number) station.get("md")).doubleValue();
          double inc = ((Number) station.get("inclination")).doubleValue();
          double azi = ((Number) station.get("azimuth")).doubleValue();
          double north = ((Number) station.get("north")).doubleValue();
          double east = ((Number) station.get("east")).doubleValue();
          double tvd = ((Number) station.get("tvd")).doubleValue();
          if (!Double.isFinite(md) || md < 0 || md <= previousMd
              || !Double.isFinite(inc) || inc < 0 || inc > 180
              || !Double.isFinite(azi) || !Double.isFinite(north)
              || !Double.isFinite(east) || !Double.isFinite(tvd)) {
            validSurvey = false;
            break;
          }
          previousMd = md;
        } catch (RuntimeException invalid) {
          validSurvey = false;
          break;
        }
      }
    }
    if (!coordinate) return "COORDINATE_MISSING";
    if (!crs && !confirmedLocal) return ref.get("coordinate_datum_name") != null
        ? "DATUM_NAMED_PROJECTION_REQUIRED" : "COORDINATE_REFERENCE_UNCONFIRMED";
    if (!vertical) return "VERTICAL_DATUM_UNCONFIRMED";
    if (!validSurvey) return "SURVEY_HISTORY_INVALID";
    // A survey may begin at any positive measured depth.  The first real
    // station is the local tie-on for propagated uncertainty; no synthetic
    // MD=0 station is invented or required for evaluation.
    return "READY";
  }

  static String referenceMessage(Map<String, Object> ref, String status) {
    return switch (status) {
      case "COORDINATE_MISSING" -> "来源文件未读取井口投影坐标 X/Y，不能进行跨井安全评价";
      case "DATUM_NAMED_PROJECTION_REQUIRED" -> "已读取坐标基准名称（" + ref.get("coordinate_datum_name")
          + "），但尚未确认投影分带/中央经线，不能进行跨井安全评价";
      case "COORDINATE_REFERENCE_UNCONFIRMED" -> "已读取井口投影坐标 X/Y，但来源文件未明确完整坐标参考系";
      case "VERTICAL_DATUM_UNCONFIRMED" -> "已读取平面坐标，但深度基准名称或基准高程尚未确认";
      case "SURVEY_HISTORY_INVALID" -> "测斜版本至少需要两个有效且井深递增的真实测点";
      default -> "当前版本可用于跨井评价";
    };
  }

  /**
   * Build the frame used by the uncertainty view from the stored, canonical
   * survey stations.  Imported stations are normalized to grid north before
   * they are persisted, while reference_json also retains the source file's
   * original north reference for audit and round-trip export.  Passing that
   * source reference directly to the uncertainty engine makes a TRUE_NORTH or
   * MAGNETIC_NORTH source look like an un-normalized trajectory and is
   * correctly rejected by the engine.  The view must therefore use the same
   * common grid frame as anticollision preparation.
   */
  static Map<String, Object> uncertaintyCalculationFrame(
      Map<String, Object> reference, List<Map<String, Object>> stations) {
    var frame = new LinkedHashMap<String, Object>();
    if (reference != null) frame.putAll(reference);
    frame.put("north_reference", "GRID_NORTH");
    frame.put("length_unit", "m");
    frame.put("angle_unit", "deg");
    if (stations != null && !stations.isEmpty()) {
      var first = stations.get(0);
      frame.put("origin_north", first.get("north"));
      frame.put("origin_east", first.get("east"));
      frame.put("origin_tvd", first.get("tvd"));
    }
    return frame;
  }

  private void logOperation(Long p, String action, Object detail) {
    db.update(
        "INSERT INTO"
            + " drilling_operation_log(well_group_id,action,resource_type,resource_id,detail_json,user_id)"
            + " VALUES(?,?,'REGISTRY',NULL,?,?)",
        p,
        action,
        JSON.toJSONString(detail),
        ShiroUtils.getUserId());
  }

  @GetMapping("/wellbores")
  @RequiresPermissions("drilling:well:list")
  public List<Map<String, Object>> wellbores(@PathVariable Long wellGroupId) {
    read(wellGroupId);
    return db.queryForList(
        """
        SELECT b.*,w.well_id,w.well_code,w.well_name,w.status AS well_status,w.wellhead_n,w.wellhead_e,w.wellhead_tvd,x.purpose,
        a.survey_version_id AS actual_version_id,d.survey_version_id AS design_version_id,
        av.quality_status AS actual_quality_status,dv.quality_status AS design_quality_status,
        f.well_group_id,f.well_group_name,k.block_id,k.block_name,w.well_group_id AS owner_well_group_id,x.well_group_id AS context_well_group_id
        FROM drilling_well_group_wellbore x JOIN drilling_wellbore b ON b.wellbore_id=x.wellbore_id JOIN drilling_well w ON w.well_id=b.well_id
        LEFT JOIN drilling_well_group f ON f.well_group_id=w.well_group_id LEFT JOIN drilling_block k ON k.block_id=f.block_id
        LEFT JOIN drilling_trajectory_head a ON a.wellbore_id=b.wellbore_id AND a.trajectory_kind='ACTUAL'
        LEFT JOIN drilling_trajectory_head d ON d.wellbore_id=b.wellbore_id AND d.trajectory_kind='DESIGN'
        LEFT JOIN drilling_trajectory_version av ON av.survey_version_id=a.survey_version_id
        LEFT JOIN drilling_trajectory_version dv ON dv.survey_version_id=d.survey_version_id
        WHERE x.well_group_id=? AND w.status<>'ARCHIVED' AND LEFT(w.well_code,17)<>'__ARCHIVED_ALIAS_' AND NOT EXISTS(SELECT 1 FROM @@FILE_SQL_DIRECTORIES@@ hidden WHERE hidden.wellbore_id=b.wellbore_id AND hidden.well_group_id=x.well_group_id AND hidden.node_type='WELLBORE' AND hidden.status='ARCHIVED')
          AND NOT EXISTS(SELECT 1 FROM @@FILE_SQL_DIRECTORIES@@ en WHERE en.well_group_id=w.well_group_id
            AND en.well_id=w.well_id AND en.node_type='WELL' AND en.entity_kind='PLANNED_RELIEF' AND en.status='ACTIVE')
        ORDER BY w.well_code,b.wellbore_code
        """ .replace("@@FILE_SQL_DIRECTORIES@@",FileSql.DIRECTORIES),
        wellGroupId);
  }

  @PostMapping("/wellbores")
  @RequiresPermissions("drilling:well:add")
  @Transactional
  public Map<String, Object> createBore(
      @PathVariable Long wellGroupId, @RequestBody Map<String, Object> body) {
    write(wellGroupId);
    String code = required(body, "wellCode", 64), bcode = required(body, "wellboreCode", 128);
    var p =
        db.queryForMap(
            "SELECT well_group_id FROM drilling_well_group WHERE well_group_id=? FOR UPDATE", wellGroupId);
    Long wellGroup = id(p.get("well_group_id"));
    Long well =
        db.query(
            "SELECT well_id FROM drilling_well WHERE well_group_id=? AND well_code=?",
            rs -> rs.next() ? rs.getLong(1) : null,
            wellGroup,
            code);
    if (well == null) {
      db.update(
          "INSERT INTO drilling_well(well_group_id,well_code,well_name,status,create_by)"
              + " VALUES(?,?,?,'PLANNED',?)",
          wellGroupId,
          code,
          text(body, "wellName", code),
          ShiroUtils.getLoginName());
      well =
          db.queryForObject(
              "SELECT well_id FROM drilling_well WHERE well_group_id=? AND well_code=?",
              Long.class,
              wellGroupId,
              code);
    } else if (!ShiroUtils.isAdmin(ShiroUtils.getUserId())) {
      Long owner =
          db.queryForObject(
              "SELECT well_group_id FROM drilling_well WHERE well_id=?", Long.class, well);
      DrillingDataScope.current().requireRole(owner, "OWNER", "ENGINEER");
    }
    Long parent = id(body.get("parentWellboreId"));
    if (parent != null && !Objects.equals(id(bore(wellGroupId, parent).get("well_id")), well))
      throw new IllegalArgumentException("侧钻井眼的父井眼必须属于同一物理井");
    db.update(
        "INSERT INTO"
            + " drilling_wellbore(well_id,parent_wellbore_id,wellbore_code,wellbore_name,reference_json)"
            + " VALUES(?,?,?,?,?)",
        well,
        parent,
        bcode,
        text(body, "wellboreName", bcode),
        JSON.toJSONString(obj(body.get("reference"))));
    Long bid =
        db.queryForObject(
            "SELECT wellbore_id FROM drilling_wellbore WHERE well_id=? AND wellbore_code=?",
            Long.class,
            well,
            bcode);
    db.update(
        "INSERT INTO drilling_well_group_wellbore(well_group_id,wellbore_id) VALUES(?,?)",
        wellGroupId,
        bid);
    logOperation(wellGroupId, "CREATE_WELLBORE", Map.of("wellboreId", bid));
    return bore(wellGroupId, bid);
  }

  @PostMapping("/wellbores/{wellboreId}/link")
  @RequiresPermissions("drilling:well:add")
  public void link(@PathVariable Long wellGroupId, @PathVariable Long wellboreId) {
    write(wellGroupId);
    var row =
        db.queryForMap(
            "SELECT w.well_group_id FROM drilling_wellbore b JOIN drilling_well w ON"
                + " w.well_id=b.well_id WHERE b.wellbore_id=?",
            wellboreId);
    read(id(row.get("well_group_id")));
    db.update(
        "INSERT IGNORE INTO drilling_well_group_wellbore(well_group_id,wellbore_id,purpose)"
            + " VALUES(?,?,'NEIGHBOR')",
        wellGroupId,
        wellboreId);
    engineeringLibrary.registerWellboreReference(wellGroupId,wellboreId);
    logOperation(wellGroupId, "LINK_EXISTING_WELLBORE", Map.of("wellboreId", wellboreId));
  }

  @GetMapping("/available-wellbores")
  @RequiresPermissions("drilling:well:list")
  public List<Map<String, Object>> available(@PathVariable Long wellGroupId) {
    read(wellGroupId);
    return db.queryForList(
        "SELECT b.wellbore_id,b.wellbore_code,w.well_code,w.well_name FROM drilling_wellbore b JOIN"
            + " drilling_well w ON w.well_id=b.well_id WHERE w.status<>'ARCHIVED' AND"
            + " NOT EXISTS(SELECT 1 FROM "+FileSql.DIRECTORIES+" en WHERE en.well_group_id=w.well_group_id"
            + " AND en.well_id=w.well_id AND en.node_type='WELL' AND en.entity_kind='PLANNED_RELIEF' AND en.status='ACTIVE') AND ("
            + DrillingDataScope.current().predicate("w.well_group_id")
            + ") AND NOT EXISTS(SELECT 1 FROM drilling_well_group_wellbore x WHERE x.well_group_id=? AND"
            + " x.wellbore_id=b.wellbore_id) ORDER BY w.well_code",
        wellGroupId);
  }

  @PutMapping("/wellbores/{wellboreId}")
  @RequiresPermissions("drilling:well:edit")
  public void updateBore(
      @PathVariable Long wellGroupId,
      @PathVariable Long wellboreId,
      @RequestBody Map<String, Object> body) {
    writeBore(wellGroupId,wellboreId);
    var current=bore(wellGroupId, wellboreId);
    String status = WellboreEngineeringStatus.require(body.get("engineeringStatus"));
    EngineeringUsageGuard.requireStatusChange(db,wellboreId,Objects.toString(current.get("engineering_status"),"UNKNOWN"),status);
    db.update(
        "UPDATE drilling_wellbore SET"
            + " engineering_status=?,reference_json=COALESCE(?,reference_json),update_time=NOW()"
            + " WHERE wellbore_id=?",
        status,
        body.containsKey("reference") ? JSON.toJSONString(body.get("reference")) : null,
        wellboreId);
    logOperation(wellGroupId, "UPDATE_WELLBORE", body);
  }

  @GetMapping("/wellbores/{wellboreId}/versions")
  @RequiresPermissions("drilling:well:list")
  public List<Map<String, Object>> versions(
      @PathVariable Long wellGroupId,
      @PathVariable Long wellboreId,
      @RequestParam(defaultValue = "") String kind) {
    bore(wellGroupId, wellboreId);
    if (!kind.isEmpty() && !Set.of("ACTUAL", "DESIGN").contains(kind))
      throw new IllegalArgumentException("轨道类型无效");
    return TrajectoryProvenance.reviewStatus(db,RealtimeDataVersions.businessVersions(db.queryForList(
        """
        SELECT t.*,t.trajectory_version_no AS version_no,s.quality_summary_json AS realtime_quality_summary,s.source_format,s.max_md,s.parent_version_id,s.source_file_id,s.import_mode,s.config_version,
          s.create_by,s.create_time AS imported_at,COALESCE(h.survey_version_id=t.survey_version_id,0) AS is_active,
          f.original_name,f.display_name,p.trajectory_version_no AS parent_version_no,COALESCE(r.revision_type,s.import_mode) AS revision_type,
          r.changed_from_md,r.changed_to_md,r.summary_json,COALESCE(sr.status,'PENDING') AS source_review_status
        FROM drilling_trajectory_version t JOIN drilling_trajectory_version s ON s.survey_version_id=t.survey_version_id
        LEFT JOIN drilling_trajectory_head h ON h.wellbore_id=t.wellbore_id AND h.trajectory_kind=t.trajectory_kind
        LEFT JOIN drilling_trajectory_version p ON p.survey_version_id=s.parent_version_id
        LEFT JOIN drilling_trajectory_revision r ON r.survey_version_id=t.survey_version_id
        LEFT JOIN @@FILE_SQL_FILES@@ f ON f.file_id=s.source_file_id
        LEFT JOIN @@FILE_SQL_SOURCES@@ sr ON sr.source_id=(SELECT sd.source_id FROM @@FILE_SQL_SOURCES@@ sd WHERE sd.file_id=s.source_file_id ORDER BY sd.source_id DESC LIMIT 1)
        WHERE t.wellbore_id=? AND (?='' OR t.trajectory_kind=?) ORDER BY t.trajectory_version_no DESC
        """ .replace("@@FILE_SQL_FILES@@",FileSql.FILES) .replace("@@FILE_SQL_SOURCES@@",FileSql.SOURCES),
        wellboreId,
        kind,
        kind)));
  }

  @GetMapping("/wellbores/{wellboreId}/trajectory-uncertainty")
  @RequiresPermissions("drilling:well:list")
  public Map<String,Object> wellboreTrajectoryUncertainty(@PathVariable Long wellGroupId,@PathVariable Long wellboreId) {
    var bore=bore(wellGroupId,wellboreId);
    var reference=obj(bore.get("reference_json"));
    var defaults=DrillingAlgorithmDefaults.merged(engine.config(wellGroupId).get("algorithm_defaults_json"));
    var common=NativeEngineSupport.modelPayload(defaults);
    var stored=obj(reference.get("trajectory_uncertainty"));
    boolean configured=!stored.isEmpty();
    var inherited=Map.of("model_version",common.get("model_version"),"settings",common.get("settings"),
        "parameter_source","ENGINEERING_DEFAULT","confirmed",false);
    return Map.of("wellbore_id",wellboreId,"configured",configured,"uncertainty",configured?stored:inherited,"engineering_default",inherited);
  }

  @PutMapping("/wellbores/{wellboreId}/trajectory-uncertainty")
  @RequiresPermissions("drilling:well:survey:import")
  @Transactional
  public Map<String,Object> saveWellboreTrajectoryUncertainty(@PathVariable Long wellGroupId,@PathVariable Long wellboreId,@RequestBody Map<String,Object> body) {
    writeBore(wellGroupId,wellboreId);
    String note=required(body,"note",500);
    var locked=db.queryForMap("SELECT reference_json FROM drilling_wellbore WHERE wellbore_id=? FOR UPDATE",wellboreId);
    var reference=obj(locked.get("reference_json"));
    var before=obj(reference.get("trajectory_uncertainty"));
    var profile=obj(body.get("uncertainty"));
    var defaults=DrillingAlgorithmDefaults.merged(engine.config(wellGroupId).get("algorithm_defaults_json"));
    if(Boolean.TRUE.equals(body.get("inherit_engineering_default"))){
      if(!before.isEmpty()){
        db.update("UPDATE drilling_wellbore SET reference_json=JSON_REMOVE(reference_json,'$.trajectory_uncertainty'),update_time=NOW() WHERE wellbore_id=?",wellboreId);
        engine.invalidateConfirmation(wellGroupId);
        automation.engineeringChangedForLinkedGroups(wellboreId);
        logOperation(wellGroupId,"RESET_WELLBORE_TRAJECTORY_UNCERTAINTY",Map.of("wellboreId",wellboreId,"before",before,"note",note));
      }
      return wellboreTrajectoryUncertainty(wellGroupId,wellboreId);
    }
    if(!(profile.get("settings") instanceof Map<?,?>)||profile.get("model_version")==null)
      throw new IllegalArgumentException("请核对井眼统一轨道误差参数");
    SurveyVersionMetadata.requireMatchingModel(profile);
    var model=new LinkedHashMap<String,Object>(NativeEngineSupport.modelPayload(defaults));
    model.put("model_version",profile.get("model_version"));model.put("settings",profile.get("settings"));
    engine.json("/engine/validate",Map.of("error_model",model));
    var numericalBefore=new LinkedHashMap<String,Object>();
    for(String key:List.of("model_version","settings"))numericalBefore.put(key,before.get(key));
    var numericalAfter=new LinkedHashMap<String,Object>();
    for(String key:List.of("model_version","settings"))numericalAfter.put(key,profile.get(key));
    if(!before.isEmpty()&&SurveyVersionMetadata.canonical(numericalBefore).equals(SurveyVersionMetadata.canonical(numericalAfter)))
      return Map.of("wellbore_id",wellboreId,"configured",true,"duplicate",true,"uncertainty",before);
    profile.put("confirmed",true);profile.put("parameter_source","WELLBORE_CONFIRMED");
    profile.put("confirmed_by",ShiroUtils.getLoginName());profile.put("confirmed_at",java.time.Instant.now().toString());
    db.update("UPDATE drilling_wellbore SET reference_json=JSON_SET(COALESCE(reference_json,JSON_OBJECT()),'$.trajectory_uncertainty',CAST(? AS JSON)),update_time=NOW() WHERE wellbore_id=?",JSON.toJSONString(profile),wellboreId);
    engine.invalidateConfirmation(wellGroupId);
    automation.engineeringChangedForLinkedGroups(wellboreId);
    logOperation(wellGroupId,"SAVE_WELLBORE_TRAJECTORY_UNCERTAINTY",Map.of("wellboreId",wellboreId,"before",numericalBefore,"after",numericalAfter,"note",note));
    return Map.of("wellbore_id",wellboreId,"configured",true,"duplicate",false,"uncertainty",profile);
  }

  @GetMapping("/versions/{versionId}")
  @RequiresPermissions("drilling:well:list")
  public Map<String, Object> version(@PathVariable Long wellGroupId, @PathVariable Long versionId,
      @RequestParam(required=false) Long viewReferenceId,
      @RequestParam(required=false) Double viewStep,
      @RequestParam(defaultValue="false") boolean alignStations) {
    var rows =
        db.queryForList(
            """
            SELECT t.*,t.trajectory_version_no AS version_no,s.quality_summary_json AS realtime_quality_summary,s.source_format,s.well_id,s.source_file_id,s.parent_version_id,s.import_mode,s.max_md,
              s.config_snapshot_json,s.create_by,COALESCE(r.revision_type,s.import_mode) AS revision_type,
              r.changed_from_md,r.changed_to_md,r.summary_json,COALESCE(h.survey_version_id=t.survey_version_id,0) AS is_active,
              COALESCE(sr.status,'PENDING') AS source_review_status
            FROM drilling_trajectory_version t JOIN drilling_trajectory_version s ON s.survey_version_id=t.survey_version_id
            LEFT JOIN drilling_trajectory_revision r ON r.survey_version_id=t.survey_version_id
            LEFT JOIN drilling_trajectory_head h ON h.wellbore_id=t.wellbore_id AND h.trajectory_kind=t.trajectory_kind
            LEFT JOIN @@FILE_SQL_SOURCES@@ sr ON sr.source_id=(SELECT sd.source_id FROM @@FILE_SQL_SOURCES@@ sd WHERE sd.file_id=s.source_file_id ORDER BY sd.source_id DESC LIMIT 1)
            WHERE t.survey_version_id=?
            """ .replace("@@FILE_SQL_SOURCES@@",FileSql.SOURCES),
            versionId);
    if (rows.isEmpty()) throw new IllegalArgumentException("轨迹版本不存在");
    TrajectoryProvenance.reviewStatus(db,rows);
    var r = RealtimeDataVersions.decorate(rows.get(0));
    bore(wellGroupId, id(r.get("wellbore_id")));
    r.put(
        "stations",
        db.queryForList(
            "SELECT md,inclination,azimuth,north,east,tvd,dogleg,curvature,raw_json FROM"
                + " drilling_trajectory_station WHERE survey_version_id=? ORDER BY md",
            versionId));
    @SuppressWarnings("unchecked")
    var stationRows=(List<Map<String,Object>>)r.get("stations");
    for(var station:stationRows){
      Double n=numberOrNull(station.get("north")),e=numberOrNull(station.get("east"));
      Object raw=station.get("raw_json");if(raw!=null){var extra=obj(raw);for(String key:List.of("remark","closure_distance","closure_azimuth","horizontal_length","apparent_horizontal_length","is_key_node","source_covariance_nev_m2","source_tool_name"))if(extra.get(key)!=null)station.put(key,extra.get(key));}
    }
    var reference = obj(r.get("reference_json"));
    @SuppressWarnings("unchecked")
    var stations = (List<Map<String, Object>>) r.get("stations");
    // Recalculate the derived eligibility from the immutable evidence so
    // legacy MD0_HISTORY_REQUIRED records are corrected on read as well.
    String referenceStatus = referenceStatus(reference, stations);
    reference.put("reference_status", referenceStatus);
    reference.put("evaluation_eligibility", "READY".equals(referenceStatus) ? "ELIGIBLE" : "BLOCKED");
    reference.put("evaluation_message", referenceMessage(reference, referenceStatus));
    r.put("reference", reference);
    var wellboreReference=obj(db.queryForObject("SELECT reference_json FROM drilling_wellbore WHERE wellbore_id=?",String.class,id(r.get("wellbore_id"))));
    r.put("effective_uncertainty",SurveyVersionMetadata.uncertainty(reference,wellboreReference,DrillingAlgorithmDefaults.merged(engine.config(wellGroupId).get("algorithm_defaults_json"))));
    r.put("revision_summary", obj(r.get("summary_json")));
    if(viewStep!=null) {
      if(!Double.isFinite(viewStep)||viewStep<1||viewStep>100)throw new IllegalArgumentException("绘图间距必须为1～100 m");
      Map<String,Object> sample=new LinkedHashMap<>();
      if(viewReferenceId!=null&&!viewReferenceId.equals(versionId)) {
        var target=trajectoryInputs.version(wellGroupId,viewReferenceId);
        sample.putAll(trajectoryInputs.prepare(trajectoryInputs.version(wellGroupId,versionId),obj(target.get("reference"))));
        if(alignStations)r.put("aligned_stations",sample.get("stations"));
      } else {
        sample.put("stations",r.get("stations"));sample.put("canonical_coordinates",true);
        var points=(List<Map<String,Object>>)r.get("stations");
        if(!points.isEmpty())for(var axis:List.of("north","east","tvd"))sample.put("origin_"+axis,points.get(0).get(axis));
      }
      if("DESIGN".equals(r.get("trajectory_kind"))){var tableData=engineeringTables.data(wellGroupId,id(r.get("wellbore_id")),versionId);if(tableData.get("design_nodes") instanceof List<?> nodes)sample.put("key_mds",nodes.stream().map(n->obj(n).get("md")).toList());}
      sample.put("step",viewStep);
      r.put("plot_stations",engine.json("/survey/sample",sample).get("stations"));
    }
    return r;
  }

  @GetMapping("/versions/{versionId}/interpolation")
  @RequiresPermissions("drilling:well:list")
  public Map<String,Object> interpolation(@PathVariable Long wellGroupId,@PathVariable Long versionId,
      @RequestParam String axis,@RequestParam Double start,@RequestParam Double step) {
    if(!Set.of("MD","TVD").contains(axis))throw new IllegalArgumentException("插值起点类型只能为 MD 或 TVD");
    if(start==null||!Double.isFinite(start)||step==null||!Double.isFinite(step)||step<0.001||step>100)
      throw new IllegalArgumentException("起始值必须为有限数，插值间距必须为0.001～100 m");
    var detail=version(wellGroupId,versionId);
    @SuppressWarnings("unchecked")
    var stations=(List<Map<String,Object>>)detail.get("stations");
    if(stations==null||stations.size()<2)throw new IllegalArgumentException("至少需要两个有效测点才能生成插值表");
    var request=new LinkedHashMap<String,Object>();
    request.put("stations",stations);request.put("canonical_coordinates",true);
    request.put("origin_north",stations.get(0).get("north"));
    request.put("origin_east",stations.get(0).get("east"));
    request.put("origin_tvd",stations.get(0).get("tvd"));
    var reference=obj(detail.get("reference"));
    if(((Number)stations.get(0).get("md")).doubleValue()>0){
      var wellhead=obj(reference.get("wellhead_station"));
      if(wellhead.isEmpty())wellhead.putAll(Map.of("md",0d,"inclination",0d,"azimuth",0d,"north",0d,"east",0d,"tvd",0d));
      request.put("wellhead_station",wellhead);
    }
    request.put("step",step);
    if("MD".equals(axis))request.put("start_md",start);else request.put("start_tvd",start);
    return engine.json("/survey/sample",request);
  }

  private static Double numberOrNull(Object value){try{return value==null?null:Double.valueOf(value.toString());}catch(Exception e){return null;}}

  // Internal callers need the immutable data, without view resampling.
  public Map<String,Object> version(Long wellGroupId,Long versionId){return version(wellGroupId,versionId,null,null,false);}

  @PostMapping("/versions/{versionId}/geomagnetic-reference")
  @RequiresPermissions("drilling:well:list")
  public Map<String,Object> geomagneticReference(@PathVariable Long wellGroupId,@PathVariable Long versionId,@RequestBody Map<String,Object> body) {
    var selected=version(wellGroupId,versionId);
    var reference=exchangeReference(selected);
    String date=required(body,"date",10);
    try{java.time.LocalDate.parse(date);}catch(Exception e){throw new IllegalArgumentException("地磁参考日期应为年-月-日");}
    var request=new LinkedHashMap<String,Object>();request.put("date",date);
    request.put("service",DrillingAlgorithmDefaults.merged(engine.config(wellGroupId).get("algorithm_defaults_json")).get("geomagneticReference"));
    for(String key:List.of("latitude","longitude","wellhead_north","wellhead_east","crs","ground_elevation_m"))if(reference.get(key)!=null)request.put(key,reference.get(key));
    request.put("altitude",reference.getOrDefault("ground_elevation_m",0));
    if(request.get("latitude")==null||request.get("longitude")==null)
      if(request.get("crs")==null||request.get("wellhead_north")==null||request.get("wellhead_east")==null)
        throw new IllegalArgumentException("当前版本缺少井位经纬度或可转换的井口坐标，请先核对坐标资料");
    return engine.json("/survey/geomagnetic",request);
  }

  @PostMapping("/versions/{versionId}/uncertainty") @RequiresPermissions("drilling:well:list")
  public Map<String,Object> uncertaintyView(@PathVariable Long wellGroupId,@PathVariable Long versionId,@RequestBody Map<String,Object> body){
    var selected=version(wellGroupId,versionId);var defaults=DrillingAlgorithmDefaults.merged(engine.config(wellGroupId).get("algorithm_defaults_json"));
    var profile=new LinkedHashMap<String,Object>(obj(selected.get("effective_uncertainty")));
    if(body.get("settings") instanceof Map<?,?>){
      profile.put("settings",body.get("settings"));
      if(body.get("model_version")!=null)profile.put("model_version",body.get("model_version"));
      SurveyVersionMetadata.requireMatchingModel(profile);
    }
    @SuppressWarnings("unchecked")
    var stations=(List<Map<String,Object>>)selected.get("stations");
    profile.put("calculation_frame",uncertaintyCalculationFrame(obj(selected.get("reference")),stations));
    return engine.json("/survey/uncertainty",Map.of("stations",selected.get("stations"),"profile",profile,"error_model",NativeEngineSupport.modelPayload(defaults)));
  }

  private Map<String,Object> exchangeReference(Map<String,Object> selected) {
    var reference=new LinkedHashMap<String,Object>(obj(selected.get("reference")));
    var keys=List.of("latitude","longitude","wellhead_north","wellhead_east","crs","ground_elevation_m","meridian_convergence","magnetic_declination");
    if(keys.stream().allMatch(key->reference.get(key)!=null)||selected.get("source_file_id")==null)return reference;
    var originals=db.queryForList("SELECT well_group_id,original_name FROM "+FileSql.FILES+" data_file WHERE file_id=?",selected.get("source_file_id"));
    if(!originals.isEmpty())try {
      var file=originals.get(0);
      var inspected=engine.inspect(file.get("original_name").toString(),files.readBytes(id(file.get("well_group_id")),id(selected.get("source_file_id"))));
      if(inspected.get("trajectories") instanceof List<?> paths)for(Object path:paths) {
        var trajectory=obj(path);
        if(!Objects.equals(trajectory.get("locator"),selected.get("source_locator"))&&!(selected.get("source_locator")==null&&paths.size()==1))continue;
        var fresh=obj(trajectory.get("reference"));
        for(String key:keys)if(reference.get(key)==null&&fresh.get(key)!=null)reference.put(key,fresh.get(key));
      }
    } catch(java.io.IOException e) {throw new IllegalArgumentException("来源井位资料读取失败，请检查原件");}
    return reference;
  }

  @GetMapping("/versions/{versionId}/reduction-export")
  @RequiresPermissions("drilling:well:list")
  public org.springframework.http.ResponseEntity<byte[]> reductionExport(
      @PathVariable Long wellGroupId, @PathVariable Long versionId) {
    var v = version(wellGroupId, versionId);
    var payload = new LinkedHashMap<String, Object>();
    payload.put("rows", v.get("stations"));
    var ref = obj(v.get("reference_json"));
    ref.put("north_reference", "GRID_NORTH");
    ref.put("length_unit", "m");
    ref.put("angle_unit", "deg");
    var rows = (List<Map<String, Object>>) v.get("stations");
    if (!rows.isEmpty()) {
      var first = rows.get(0);
      ref.put("origin_north", first.get("north"));
      ref.put("origin_east", first.get("east"));
      ref.put("origin_tvd", first.get("tvd"));
    }
    payload.put("reference", ref);
    payload.put("format", "xlsx");
    payload.put("kind", v.get("trajectory_kind"));
    payload.put("name", v.get("label"));
    return org.springframework.http.ResponseEntity.ok()
        .header("Content-Disposition", "attachment; filename=trajectory-reduction.xlsx")
        .contentType(
            org.springframework.http.MediaType.parseMediaType(
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))
        .body(engine.binary("/survey/reduce", payload));
  }

  @PutMapping("/versions/{versionId}/activate")
  @RequiresPermissions("drilling:well:survey:import")
  @Transactional
  public Map<String, Object> activate(
      @PathVariable Long wellGroupId,
      @PathVariable Long versionId,
      @RequestBody(required = false) Map<String, Object> body) {
    var v = version(wellGroupId, versionId);
    writeBore(wellGroupId, id(v.get("wellbore_id")));
    Long well = id(v.get("well_id")), bid = id(v.get("wellbore_id"));
    String kind = v.get("trajectory_kind").toString();
    trajectories.lockWell(well);
    Long previous = trajectories.head(bid, kind);
    if (body != null
        && body.containsKey("expectedCurrentVersionId")
        && !Objects.equals(previous, id(body.get("expectedCurrentVersionId"))))
      throw new org.springframework.web.server.ResponseStatusException(
          org.springframework.http.HttpStatus.CONFLICT, "当前版本已变化，请刷新后重新操作");
    trajectories.setHead(bid, kind, versionId, well);
    engineeringLibrary.registerImportedTrajectory(wellGroupId,well,bid,versionId,null,kind,
        Objects.toString(v.get("label"),""),"","TRAJECTORY_DATA");
    var detail = new LinkedHashMap<String, Object>();
    detail.put("previousVersionId", previous);
    detail.put("versionId", versionId);
    detail.put("wellboreId", bid);
    detail.put("kind", kind);
    logOperation(wellGroupId, "ACTIVATE_TRAJECTORY", detail);
    return version(wellGroupId, versionId);
  }

  @GetMapping("/sources")
  @RequiresPermissions("drilling:file:list")
  public Map<String, Object> sources(
      @PathVariable Long wellGroupId,
      @RequestParam(defaultValue = "1") int pageNum,
      @RequestParam(defaultValue = "20") int pageSize,
      @RequestParam(defaultValue = "") String keyword,
      @RequestParam(defaultValue = "") String status,
      @RequestParam(defaultValue = "false") boolean includeAccessible) {
    read(wellGroupId);
    pageSize = Math.max(1, Math.min(100, pageSize));
    pageNum = Math.max(1, pageNum);
    String where =
        " FROM "+FileSql.SOURCES+" s JOIN "+FileSql.FILES+" f ON f.file_id=s.file_id"
            + " LEFT JOIN "+FileSql.SOURCES+" sr ON sr.well_group_id=s.well_group_id AND sr.source_id=s.source_id WHERE"
            + (includeAccessible ? " ("+DrillingDataScope.current().predicate("s.well_group_id")+")" : " "+FileSql.inGroup("s")+"")
            + " AND (f.original_name LIKE ? OR f.display_name LIKE ?) AND (?='' OR s.parse_status=?)";
    var args = new ArrayList<Object>();
    if(!includeAccessible)args.add(wellGroupId);
    args.add("%" + keyword + "%");args.add("%" + keyword + "%");args.add(status);args.add(status);
    Long total = db.queryForObject("SELECT COUNT(*)" + where, Long.class, args.toArray());
    args.add(pageSize);args.add((pageNum-1)*pageSize);
    var rows =
        db.queryForList(
            "SELECT s.source_id,s.well_group_id,s.file_id,s.source_path,s.source_format,s.parse_status,s.create_time,s.diagnostics_json,JSON_REMOVE(s.metadata_json,'$.engineering_tables') AS metadata_json,f.original_name,f.display_name,f.sha256,f.file_size,COALESCE(sr.status,'PENDING') AS review_status"
                + where
                + " ORDER BY s.source_id DESC LIMIT ? OFFSET ?",
            args.toArray());
    return Map.of("rows", rows, "total", total);
  }

  @PostMapping("/sources")
  @RequiresPermissions("drilling:well:survey:import")
  @Transactional(isolation = org.springframework.transaction.annotation.Isolation.READ_COMMITTED)
  public Map<String, Object> upload(
      @PathVariable Long wellGroupId, @RequestPart("file") MultipartFile file,
      @RequestParam(required=false) Long nodeId,
      @RequestParam(required=false) Long wellboreId,
      @RequestParam(defaultValue="REFERENCE") String documentRole,
      @RequestParam(defaultValue="") String trajectoryKind,
      @RequestParam(required=false) Long documentId,
      @RequestParam(required=false) Integer expectedEditionNo,
      @RequestParam(required=false) String displayName,
      @RequestParam(defaultValue="false") boolean deferTrajectory,
      @RequestParam(required=false) String sourcePath) throws Exception {
    var target=engineeringLibrary.uploadTarget(wellGroupId,nodeId,wellboreId,documentRole,trajectoryKind,documentId,expectedEditionNo);
    if(target!=null)target.put("defer_trajectory",deferTrajectory);
    var scope=engineeringLibrary.importScope(wellGroupId,nodeId);
    return importSource(wellGroupId,file,target,documentRole,trajectoryKind,displayName,sourcePath,scope);
  }

  private Map<String,Object> finishSourceUpload(Long wellGroupId,Map<String,Object> source,
      Map<String,Object> target,String role,String kind) {
    Long sourceId=id(source.get("source_id"));
    var result=new LinkedHashMap<String,Object>(source);
    if(target!=null){
      var association=new LinkedHashMap<String,Object>();association.put("documentRole",role);association.put("trajectoryKind",kind);
      if(target.get("upload_document_id")!=null){association.put("documentId",target.get("upload_document_id"));association.put("revisionId",target.get("upload_revision_id"));association.put("expectedEditionNo",target.get("upload_expected_edition_no"));}
      boolean staging=Boolean.TRUE.equals(target.get("staging_scope"))||Boolean.TRUE.equals(target.get("defer_trajectory"));
      var attached=staging ? Map.<String,Object>of("alreadyLinked",false) : engineeringLibrary.attachFile(id(target.get("node_id")),sourceId,association);
      result.put("document_id",staging?null:attached.get("documentId"));result.put("edition_no",staging?null:attached.get("editionNo"));result.put("file_unchanged",attached.get("alreadyLinked"));
      if (staging) { result.put("trajectory_status", "PENDING_CONFIRMATION"); }
      if(staging&&db.queryForObject("SELECT confirmed_at IS NULL FROM data_file WHERE file_id=?",Boolean.class,sourceId)){
        // Retain the selected existing scope without creating parsed wells or
        // publishing trajectories before the engineer confirms the import.
        FileMetadata.assign(db,sourceId,target);
        db.update("UPDATE data_file SET file_status='DRAFT' WHERE file_id=? AND confirmed_at IS NULL",sourceId);
      }
      if(!staging&&!Boolean.TRUE.equals(attached.get("alreadyLinked"))){
        String generated=engineeringSystemName(target,role,kind,((Number)attached.get("editionNo")).intValue());
        if(generated!=null)db.update("UPDATE data_file SET system_name=? WHERE file_id=?",generated,source.get("file_id"));
      }
      if(!Boolean.TRUE.equals(attached.get("alreadyLinked")) && target.get("wellbore_id")!=null && !kind.isBlank() && !Boolean.TRUE.equals(target.get("defer_trajectory"))) {
        var publication=db.execute((org.springframework.jdbc.core.ConnectionCallback<java.sql.Savepoint>) connection->connection.setSavepoint());
        try {
          var version=autoCreateTrajectoryVersion(wellGroupId,target,sourceId,kind);
          if(version!=null) {
            result.put("trajectory_version_id",version.get("survey_version_id"));
            result.put("trajectory_version_no",version.get("version_no"));
            result.put("trajectory_status","CONFIRMED");
            String generated=engineeringSystemName(target,role,kind,((Number)version.get("version_no")).intValue());
            if(generated!=null) db.update("UPDATE data_file SET system_name=? WHERE file_id=?",generated,source.get("file_id"));
          }
          db.execute((org.springframework.jdbc.core.ConnectionCallback<Void>) connection->{connection.releaseSavepoint(publication);return null;});
        } catch (RuntimeException autoImportFailure) {
          db.execute((org.springframework.jdbc.core.ConnectionCallback<Void>) connection->{connection.rollback(publication);connection.releaseSavepoint(publication);return null;});
          // Keep the source and its parsed tables available for the explicit
          // import dialog when a safe trajectory cannot be built from the
          // source metadata alone.
          result.put("trajectory_status","PENDING_CONFIRMATION");
          result.put("trajectory_message",Objects.toString(autoImportFailure.getMessage(),"请在轨迹导入窗口核对来源参数"));
        }
      }
    }
    var file=db.queryForMap("SELECT original_name,display_name FROM "+FileSql.FILES+" data_file WHERE file_id=?",source.get("file_id"));
    result.put("original_name",file.get("original_name"));result.put("display_name",file.get("display_name"));
    Map<String,Object> parsedMetadata=obj(source.get("metadata_json"));
    result.put("parsed_metadata",parsedMetadata);
    result.put("parsed_engineering",parsedMetadata.get("engineering"));
    result.put("import_scope_type",parsedMetadata.get("import_scope_type"));
    result.put("import_scope_id",parsedMetadata.get("import_scope_id"));
    result.put("associations",engineeringLibrary.sourceAssociations(sourceId));
    result.put("review_status",db.queryForObject("SELECT status FROM "+FileSql.SOURCES+" drilling_file_source WHERE well_group_id=? AND source_id=?",String.class,wellGroupId,sourceId));
    if(target!=null)result.put("upload_node_id",target.get("node_id"));
    return target!=null&&Boolean.TRUE.equals(target.get("defer_trajectory"))?SourceReviewSummary.compact(result):result;
  }

  /** Build and publish a trajectory immediately when a source upload contains
   * a complete, confirmed trajectory table.  Explicit imports remain the
   * fallback for documents with incomplete source metadata. */
  @SuppressWarnings("unchecked")
  private Map<String,Object> autoCreateTrajectoryVersion(Long wellGroupId,Map<String,Object> target,Long sourceId,String kind) {
    var entries=SourceRegistrySupport.orderedRows(db.queryForList("SELECT extraction_id,payload_json FROM "+FileSql.CANDIDATES+" drilling_import_candidate WHERE source_id=?",sourceId),"extraction_id");
    Map<String,Object> chosen=null; Long extractionId=null;
    Long storageWellGroup=sourceReadGroup(sourceId,wellGroupId);
    var review=sourceReview(storageWellGroup,sourceId);var confirmed=obj(review.get("confirmed"));
    Long selectedExtraction=id(confirmed.get("selected_extraction_id"));
    // A design's detailed points are its canonical geometry; its nodes are
    // roles of that same business version, never independent publications.
    for(var entry:entries){var payload=obj(entry.get("payload_json"));
      if(selectedExtraction!=null&&!selectedExtraction.equals(id(entry.get("extraction_id"))))continue;
      if(!kind.equals(Objects.toString(payload.get("kind"),kind)))continue;
      if(payload.get("rows") instanceof List<?> rows && rows.size()>=2 && (chosen==null||rows.size()>((List<?>)chosen.get("rows")).size())){chosen=payload;extractionId=id(entry.get("extraction_id"));}}
    if(chosen==null||extractionId==null)return null;
    // Re-uploading an unchanged original must not silently apply today's
    // engineering defaults to yesterday's published measurement version.
    // Parameter revisions are explicit operations, separate from file reuse.
    if(!Boolean.TRUE.equals(confirmed.get("reference_edited"))){
      String hash=db.queryForObject("SELECT f.sha256 FROM "+FileSql.SOURCES+" s JOIN "+FileSql.FILES+" f ON f.file_id=s.file_id WHERE s.source_id=?",String.class,sourceId);
      String role=Objects.toString(confirmed.get("document_role"),"DESIGN".equals(kind)?"ENGINEERING_REPORT":"TRAJECTORY_DATA");
      var previous=db.queryForList("SELECT DISTINCT t.survey_version_id,t.trajectory_version_no AS version_no,COALESCE(h.survey_version_id=t.survey_version_id,0) is_current FROM "+FileSql.FILE_CONSTRAINTS+" i JOIN "+FileSql.DIRECTORIES+" n ON n.node_id=i.node_id JOIN "+FileSql.DOCUMENT_FILES+" df ON df.document_file_id=i.document_file_id JOIN "+FileSql.SOURCES+" original ON original.source_id=df.source_id JOIN "+FileSql.SOURCES+" reviewed ON reviewed.source_id=original.source_id AND reviewed.status='CONFIRMED' JOIN drilling_trajectory_version s ON s.source_file_id=original.file_id JOIN drilling_trajectory_version t ON t.survey_version_id=s.survey_version_id AND t.wellbore_id=n.wellbore_id LEFT JOIN drilling_trajectory_head h ON h.wellbore_id=t.wellbore_id AND h.trajectory_kind=t.trajectory_kind WHERE n.wellbore_id=? AND i.document_role=? AND i.content_sha256=? AND t.trajectory_kind=? AND t.quality_status='READY' AND t.source_locator <=> ? AND JSON_UNQUOTE(JSON_EXTRACT(t.reference_json,'$.business_parser_version'))=? ORDER BY is_current DESC,version_no DESC",target.get("wellbore_id"),role,hash,kind,chosen.get("locator"),SourceImportPolicy.PARSER_VERSION);
      if(!previous.isEmpty()){
        var reused=new LinkedHashMap<String,Object>(previous.get(0));reused.put("duplicate",true);reused.put("unchanged",true);
        if(Boolean.TRUE.equals(confirmed.get("select_current_survey"))&&Boolean.TRUE.equals(confirmed.get("activate_trajectory"))
            &&SourceImportPolicy.independentSurvey(obj(chosen.get("reference")))){
          Long well=id(target.get("well_id"));
          trajectories.lockWell(well);
          trajectories.setHead(id(target.get("wellbore_id")),kind,id(reused.get("survey_version_id")),well);
          reused.put("is_current",1);
        }
        sourceContents.imported(extractionId,reused.get("survey_version_id"));
        return reused;
      }
    }
    var reference=obj(chosen.get("reference"));
    reference.putAll(obj(confirmed.get("reference")));
    var firstSource=obj(((List<?>)chosen.get("rows")).get(0));
    var sourceTables=obj(obj(review.get("metadata")).get("engineering_tables"));
    if("DESIGN".equals(kind)&&sourceTables.get("design_nodes") instanceof List<?> nodes&&!nodes.isEmpty()){
      var node=obj(nodes.get(0));if(finite(node.get("md"),"井深")<finite(firstSource.get("md"),"井深"))firstSource=node;
    }
    boolean sourceOffsets=SourceCoordinateSemantics.offsets(reference,JSON.toJSONString(chosen.get("headers")));
    SourceCoordinateSemantics.firstPointOrigin(reference,firstSource,sourceOffsets);
    var tool=obj(reference.get("survey_tool"));
    if(Objects.toString(tool.get("name"),"").isBlank())reference.put("instrument_status","NOT_RECORDED");
    var uncertainty=obj(reference.get("uncertainty"));if(uncertainty.get("model_version")==null||uncertainty.get("settings")==null){var defaults=DrillingAlgorithmDefaults.merged(engine.config(wellGroupId).get("algorithm_defaults_json"));uncertainty.put("model_version",obj(defaults.get("errorModel")).get("modelVersion"));uncertainty.put("settings",obj(defaults.get("errorModel")).get("settings"));}
    uncertainty.put("settings",SurveyVersionMetadata.withGeomagneticReference(obj(uncertainty.get("settings")),reference));
    uncertainty.putIfAbsent("parameter_source","ENGINEERING_DEFAULT");
    uncertainty.put("confirmed",true);reference.put("uncertainty",uncertainty);
    var boreRow=bore(wellGroupId,id(target.get("wellbore_id")));trajectories.lockWell(id(boreRow.get("well_id")));
    var body=new LinkedHashMap<String,Object>();body.put("automaticPublication",true);body.put("wellboreId",target.get("wellbore_id"));body.put("kind",kind);Long parent=trajectories.head(id(target.get("wellbore_id")),kind);
    // Independently sampled histories must not inherit missing stations from another method.
    String mode="FULL";if(parent!=null&&"ACTUAL".equals(kind)&&!SourceImportPolicy.fullSnapshot(reference,confirmed)){
      double max=db.queryForObject("SELECT max_md FROM drilling_trajectory_version WHERE survey_version_id=?",Double.class,parent);
      double min=db.queryForObject("SELECT MIN(md) FROM drilling_trajectory_station WHERE survey_version_id=?",Double.class,parent);
      double scale="ft".equals(reference.get("length_unit"))?.3048:1.;
      var selectedRows=(List<?>)chosen.get("rows");double first=((Number)obj(selectedRows.get(0)).get("md")).doubleValue()*scale;double last=((Number)obj(selectedRows.get(selectedRows.size()-1)).get("md")).doubleValue()*scale;
      // A complete source snapshot is not a sparse resurvey. In particular,
      // LIS float32 MD quantisation must not double every historical station.
      mode=SourceCoordinateSemantics.importMode(first,last,min,max);
    }
    var identity=SourceImportPolicy.identity(obj(review.get("metadata")),confirmed);
    reference.put("source_business_identity",identity);
    body.put("parentVersionId",parent);body.put("expectedCurrentVersionId",parent);body.put("importMode",mode);body.put("reference",reference);body.put("policy",Map.of("duplicate_tolerance",0.000001,"max_dls_deg_per_30m",30,"remove_anomalies",false));body.put("activate",SourceImportPolicy.activate(identity,confirmed));body.put("label",SourceImportPolicy.surveyLabel(reference,Objects.toString(identity.get("outcome_name"),"")));body.put("businessRevision",Objects.toString(identity.get("business_revision"),""));body.put("note",Objects.toString(confirmed.get("file_revision_reason"),"文件导入自动生成轨迹版本"));body.put("documentRole",Objects.toString(confirmed.get("document_role"),"TRAJECTORY_DATA"));
    var published=commitFromSource(wellGroupId,storageWellGroup,extractionId,body);
    if("DESIGN".equals(kind))for(var entry:entries){var payload=obj(entry.get("payload_json"));if("DESIGN".equals(payload.get("kind"))&&obj(sourceTables.get("locators")).containsValue(payload.get("locator")))sourceContents.imported(entry.get("extraction_id"),published.get("survey_version_id"));}
    return published;
  }

  private String engineeringSystemName(Map<String,Object> target,String role,String kind,int version){
    Object well=target.get("well_id"); if(well==null)return null;
    String wellName=db.queryForObject("SELECT well_name FROM drilling_well WHERE well_id=?",String.class,well);
    Long bore=id(target.get("wellbore_id"));
    String asset=bore==null?wellName:FileMetadata.ownerName(Map.of("node_type","WELLBORE","well_name",wellName,"wellbore_name",db.queryForObject("SELECT wellbore_name FROM drilling_wellbore WHERE wellbore_id=?",String.class,bore)));
    return FileMetadata.defaultName(asset==null||asset.isBlank()?"井":asset,role,version);
  }

  private Map<String,Object> importSource(Long wellGroupId,MultipartFile file,
      Map<String,Object> target,String documentRole,String trajectoryKind,String displayName,String sourcePath,Map<String,Object> importScope) throws Exception {
    long importStarted=System.nanoTime();
    Object importScopeId=importScope!=null&&importScope.get("import_scope_node_id")!=null?importScope.get("import_scope_node_id"):target==null?null:target.get("node_id");
    write(wellGroupId);
    if (file.getSize() > 256L * 1024 * 1024) throw new IllegalArgumentException("单文件上限256MiB");
    String name = DrillingFileController.safeName(file.getOriginalFilename());
    String relativePath = normalizeSourcePath(sourcePath, name);
    // System names are generated from the confirmed well, trajectory kind and
    // edition.  The original filename remains the source filename.
    String alias = null;
    String hash =
        HexFormat.of()
            .formatHex(java.security.MessageDigest.getInstance("SHA-256").digest(file.getBytes()));
    engineeringLibrary.validateFileEdition(target,hash);
    // A repeated file edition does not create another original merely because
    // the local upload filename changed. The retained edition keeps its name.
    if(target!=null&&target.get("upload_document_id")!=null){
      var repeated=db.queryForList("SELECT sd.source_id FROM "+FileSql.DOCUMENT_FILES+" df JOIN "+FileSql.SOURCES+" sd ON sd.source_id=df.source_id JOIN "+FileSql.FILES+" f ON f.file_id=sd.file_id WHERE df.document_id=? AND f.sha256=? ORDER BY df.edition_no DESC LIMIT 1",target.get("upload_document_id"),hash);
      if(!repeated.isEmpty()){
        Long sourceId=id(repeated.get(0).get("source_id"));
        return timedSourceReuse(wellGroupId,db.queryForMap("SELECT * FROM "+FileSql.SOURCES+" drilling_file_source WHERE source_id=?",sourceId),target,documentRole,trajectoryKind,name,file,importStarted);
      }
    }
    if(target!=null&&target.get("wellbore_id")!=null){
      var sameTrajectory=db.queryForList("SELECT sd.source_id FROM "+FileSql.DOCUMENT_FILES+" df JOIN "+FileSql.DOCUMENTS+" d ON d.document_id=df.document_id JOIN "+FileSql.DIRECTORIES+" n ON n.node_id=d.node_id JOIN "+FileSql.SOURCES+" sd ON sd.source_id=df.source_id JOIN "+FileSql.FILES+" f ON f.file_id=sd.file_id WHERE sd.well_group_id=? AND n.wellbore_id=? AND f.sha256=? AND d.document_role=? AND COALESCE(JSON_UNQUOTE(JSON_EXTRACT(df.properties_json,'$.trajectory_kind')),CASE n.node_type WHEN 'PLAN' THEN 'DESIGN' WHEN 'SURVEY' THEN 'ACTUAL' END)=? ORDER BY df.edition_no DESC LIMIT 1",wellGroupId,target.get("wellbore_id"),hash,documentRole,trajectoryKind);
      if(!sameTrajectory.isEmpty())return timedSourceReuse(wellGroupId,db.queryForMap("SELECT * FROM "+FileSql.SOURCES+" drilling_file_source WHERE source_id=?",sameTrajectory.get(0).get("source_id")),target,documentRole,trajectoryKind,name,file,importStarted);
    }
    var existing =
        db.queryForList(
            "SELECT s.source_id,s.file_id,s.well_group_id,s.source_path,s.source_key,s.source_format,s.parse_status,s.metadata_json,s.diagnostics_json,s.create_time,s.create_time AS source_created_at,f.original_name,f.display_name,f.sha256,f.file_size"
                + " FROM "+FileSql.SOURCES+" s JOIN "+FileSql.FILES+" f ON f.file_id=s.file_id"
                + " WHERE "+FileSql.inGroup("s")+" AND f.sha256=? AND BINARY f.original_name=BINARY ? AND COALESCE(JSON_UNQUOTE(JSON_EXTRACT(s.metadata_json,'$.import_scope_id')),'')=? LIMIT 1",
            wellGroupId,
            hash,name,Objects.toString(importScopeId,""));
    if (!existing.isEmpty()) {
      Long sourceId=id(existing.get(0).get("source_id"));
      return timedSourceReuse(wellGroupId,existing.get(0),target,documentRole,trajectoryKind,name,file,importStarted);
    }
    // Directory names are parser context; the stored original filename stays
    // the basename used for download and audit.
    long parsingStarted=System.nanoTime();
    String selectedWell="",selectedBore="";
    if(target!=null&&target.get("well_id")!=null)selectedWell=db.queryForObject("SELECT well_code FROM drilling_well WHERE well_id=?",String.class,target.get("well_id"));
    if(target!=null&&target.get("wellbore_id")!=null)selectedBore=db.queryForObject("SELECT wellbore_code FROM drilling_wellbore WHERE wellbore_id=?",String.class,target.get("wellbore_id"));
    var unitEvidence=SourceUnitEvidence.forWell(db,target==null?null:target.get("well_id"),null);
    var parsed = engine.inspect(relativePath, file.getBytes(),selectedWell,selectedBore,unitEvidence);
    double parsingMs=(System.nanoTime()-parsingStarted)/1_000_000.0;
    long storageStarted=System.nanoTime();
    var stored = files.upload(wellGroupId, file, "SURVEY", "SOURCE_DOCUMENT", null, false);
    Long fid = id(stored.containsKey("file_id") ? stored.get("file_id") : stored.get("fileId"));
    if(alias!=null)db.update("UPDATE data_file SET system_name=? WHERE file_id=?",alias,fid);
    String sourceKey=NativeEngineSupport.hash(name+":"+hash+":"+Objects.toString(importScopeId,"")+":"+relativePath);
    var sourceMetadata = obj(parsed.get("metadata"));
    sourceMetadata.put("unit_context_digest",SourceContentService.digest(JSON.toJSONString(unitEvidence)));
    if (importScope != null) sourceMetadata.putAll(importScope);
    sourceMetadata.put("original_name", name);
    sourceMetadata.remove("source_path");
    sourceMetadata.put("document_role", documentRole);
    if (trajectoryKind != null && !trajectoryKind.isBlank()) sourceMetadata.put("trajectory_kind", trajectoryKind);
    if (target != null) {
      sourceMetadata.put("import_scope_type", target.get("node_type"));
      sourceMetadata.put("import_scope_id", target.get("node_id"));
      sourceMetadata.put("import_scope_path", target.get("engineering_path"));
      sourceMetadata.put("import_scope_block_id", target.get("block_id"));
      sourceMetadata.put("import_scope_well_group_id", target.get("well_group_id"));
      sourceMetadata.put("import_scope_well_id", target.get("well_id"));
      sourceMetadata.put("import_scope_wellbore_id", target.get("wellbore_id"));
    }
    if(importScope!=null){sourceMetadata.putAll(importScope);if("BLOCK".equals(importScope.get("import_scope_type"))){sourceMetadata.remove("import_scope_well_group_id");sourceMetadata.remove("import_scope_well_id");sourceMetadata.remove("import_scope_wellbore_id");}}
    if (parsed.get("engineering") != null) sourceMetadata.put("engineering", EngineeringFieldNames.normalize(obj(parsed.get("engineering"))));
    // Keep a bounded text excerpt with source metadata so PDF/Word/TXT files
    // can be reviewed without modifying or replacing the original binary.
    Object excerpt = parsed.get("text_excerpt");
    if (excerpt != null) {
      String textExcerpt = Objects.toString(excerpt, "");
      sourceMetadata.put("text_excerpt", textExcerpt.substring(0, Math.min(textExcerpt.length(), 250000)));
    }
    FileRecordStore.source(db,fid,wellGroupId,relativePath,sourceKey,parsed.get("format"),parsed.get("status"),JSON.toJSONString(sourceMetadata),JSON.toJSONString(parsed.get("diagnostics")));
    Long source=fid;
    // Parsing only proposes identities.  The engineer's explicit review
    // confirmation is the write gate that creates missing directory nodes.
    saveInspectedContent(source,parsed,sourceMetadata);
    var timings=new LinkedHashMap<String,Object>(obj(parsed.get("timings")));
    timings.put("gateway_parse_roundtrip_ms",parsingMs);timings.put("original_and_parse_database_ms",(System.nanoTime()-storageStarted)/1_000_000.0);
    timings.put("upload_service_ms",(System.nanoTime()-importStarted)/1_000_000.0);
    FileRecordStore.metadataField(db,source,"import_timings",timings);
    logOperation(
        wellGroupId,
        "IMPORT_SOURCE",
        Map.of("sourceId", source, "sha256", Objects.toString(parsed.get("sha256"))));
    var uploaded=finishSourceUpload(wellGroupId,db.queryForMap("SELECT * FROM "+FileSql.SOURCES+" drilling_file_source WHERE source_id=?", source),target,documentRole,trajectoryKind);uploaded.put("timings",timings);uploaded.put("staged_new",target!=null&&(Boolean.TRUE.equals(target.get("staging_scope"))||Boolean.TRUE.equals(target.get("defer_trajectory"))));return uploaded;
  }

  private Map<String,Object> timedSourceReuse(Long wellGroupId,Map<String,Object> source,Map<String,Object> target,String role,String kind,String name,MultipartFile file,long started) throws Exception {
    boolean refreshed=false;var refreshTimings=new LinkedHashMap<String,Object>();
    var oldMetadata=obj(source.get("metadata_json"));Object scope=target==null?oldMetadata.get("import_scope_id"):target.get("node_id");
    if(!SourceImportPolicy.currentParser(oldMetadata)||!SourceImportPolicy.currentUnits(oldMetadata,engine.parserCustomUnits())||!Objects.equals(Objects.toString(scope,""),Objects.toString(oldMetadata.get("import_scope_id"),""))){
      // New parser/scope gets a new staged parse, while the archived bytes,
      // canonical file edition and already-published snapshots stay intact.
      String key=NativeEngineSupport.hash(source.get("file_id")+":"+SourceImportPolicy.PARSER_VERSION+":"+scope+":"+SurveyVersionMetadata.canonical(engine.parserCustomUnits()));
      var staged=db.queryForList("SELECT * FROM "+FileSql.SOURCES+" drilling_file_source WHERE well_group_id=? AND source_key=?",wellGroupId,key);
      if(!staged.isEmpty())source=staged.get(0);
      else {
        String path=Objects.toString(source.get("source_path"),name);long parseStarted=System.nanoTime();var parsed=engine.inspect(path,file.getBytes());refreshTimings.putAll(obj(parsed.get("timings")));refreshTimings.put("gateway_parse_roundtrip_ms",(System.nanoTime()-parseStarted)/1_000_000.0);long storedAt=System.nanoTime();
        var metadata=new LinkedHashMap<String,Object>(oldMetadata);metadata.putAll(obj(parsed.get("metadata")));metadata.put("engineering",parsed.get("engineering"));metadata.remove("confirmed_engineering");metadata.remove("review_status");metadata.remove("original_engineering_tables");
        if(target!=null){metadata.put("import_scope_id",scope);metadata.put("import_scope_type",target.get("node_type"));metadata.put("import_scope_path",target.get("engineering_path"));int depth=Map.of("BLOCK",1,"WELL_GROUP",2,"WELL",3,"WELLBORE",4).getOrDefault(Objects.toString(target.get("node_type")),4),rank=0;for(String level:List.of("block","well_group","well","wellbore")){metadata.remove("import_scope_"+level+"_id");if(++rank<=depth&&target.get(level+"_id")!=null)metadata.put("import_scope_"+level+"_id",target.get(level+"_id"));}}
        metadata.put("document_role",role);if(!kind.isBlank())metadata.put("trajectory_kind",kind);
        FileRecordStore.source(db,source.get("file_id"),wellGroupId,path,key,parsed.get("format"),parsed.get("status"),JSON.toJSONString(metadata),JSON.toJSONString(parsed.get("diagnostics")));
        source=db.queryForMap("SELECT * FROM "+FileSql.SOURCES+" drilling_file_source WHERE well_group_id=? AND source_key=?",wellGroupId,key);
            saveInspectedContent(id(source.get("source_id")),parsed,metadata);
        refreshed=true;refreshTimings.put("original_and_parse_database_ms",(System.nanoTime()-storedAt)/1_000_000.0);
      }
    }
    var timings=new LinkedHashMap<String,Object>();boolean hasContent=sourceContents.exists(id(source.get("source_id")));boolean cached=hasContent&&!refreshed;
    for(String key:List.of("decode_and_structure_ms","trajectory_extract_ms","business_clean_and_identity_ms","parse_total_ms","gateway_parse_roundtrip_ms","original_and_parse_database_ms"))timings.put(key,0.0);
    if(!hasContent){long parsing=System.nanoTime();var parsed=engine.inspect(name,file.getBytes());long storage=System.nanoTime();saveInspectedContent(id(source.get("source_id")),parsed,obj(source.get("metadata_json")));timings.putAll(obj(parsed.get("timings")));timings.put("gateway_parse_roundtrip_ms",(storage-parsing)/1_000_000.0);timings.put("original_and_parse_database_ms",(System.nanoTime()-storage)/1_000_000.0);}
    timings.putAll(refreshTimings);timings.put("parser_refreshed",refreshed);
    timings.put("cache_reused",cached);timings.put("deduplication_and_lookup_ms",(System.nanoTime()-started)/1_000_000.0);
    var result=finishSourceUpload(wellGroupId,source,target,role,kind);timings.put("upload_service_ms",(System.nanoTime()-started)/1_000_000.0);result.put("timings",timings);result.put("cached_import_timings",obj(obj(source.get("metadata_json")).get("import_timings")));return result;
  }

  private void saveInspectedContent(Long sourceId,Map<String,Object> parsed,Map<String,Object> sourceMetadata){
    var normalizedInput=new LinkedHashMap<String,Object>(parsed);
    normalizedInput.put("metadata",sourceMetadata);
    sourceContents.save(sourceId,null,normalizedInput);
    if(parsed.get("trajectories") instanceof List<?> tables)for(Object value:tables){
      var table=obj(value);
      sourceContents.candidate(sourceId,table);
    }
  }

  /** Upload a bounded batch while retaining one source record per original file. */
  @PostMapping(value = "/sources/batch", consumes = org.springframework.http.MediaType.MULTIPART_FORM_DATA_VALUE)
  @RequiresPermissions("drilling:well:survey:import")
  public Map<String,Object> uploadBatch(@PathVariable Long wellGroupId, @RequestPart("files") MultipartFile[] files,
      @RequestParam(required=false) Long nodeId,@RequestParam(required=false) Long wellboreId,
      @RequestParam(defaultValue="REFERENCE") String documentRole,
      @RequestParam(defaultValue="") String trajectoryKind,
      @RequestParam(required=false) Long documentId,
      @RequestParam(required=false) Integer expectedEditionNo,
      @RequestParam(required=false) String sourcePaths) throws Exception {
    write(wellGroupId);
    // Reject invalid ownership before any file in the batch can be stored.
    engineeringLibrary.uploadTarget(wellGroupId,nodeId,wellboreId,documentRole,trajectoryKind,documentId,expectedEditionNo);
    if (files == null || files.length == 0 || files.length > 200) throw new IllegalArgumentException("批量文件数量必须为1～200");
    if(documentId!=null&&files.length!=1)throw new IllegalArgumentException("更新已有文件时一次只能上传一个文件");
    List<String> paths = new ArrayList<>();
    if (sourcePaths != null && !sourcePaths.isBlank()) {
      try { var parsedPaths = JSON.parseArray(sourcePaths, String.class); if (parsedPaths != null) paths.addAll(parsedPaths); }
      catch (Exception ignored) { }
    }
    var summary=new LinkedHashMap<String,Object>(); var rows=new ArrayList<Map<String,Object>>(); int ok=0,failed=0;
    for (int index=0; index<files.length; index++) {
      MultipartFile file=files[index];
      String relativePath=index<paths.size()?paths.get(index):file.getOriginalFilename();
      try { rows.add(uploadTransactions.execute(status->{
        try {
          var target=engineeringLibrary.uploadTarget(wellGroupId,nodeId,wellboreId,documentRole,trajectoryKind,documentId,expectedEditionNo);
          return importSource(wellGroupId,file,target,documentRole,trajectoryKind,null,relativePath,
              engineeringLibrary.importScope(wellGroupId,nodeId));
        } catch(Exception ex){throw new IllegalArgumentException(Objects.toString(ex.getMessage(),"文件导入失败"),ex);}
      })); ok++; }
      catch (Exception ex) { failed++; rows.add(Map.of("name",Objects.toString(file.getOriginalFilename(),"source"),"status","FAILED","message",Objects.toString(ex.getMessage(),ex.getClass().getSimpleName()))); }
    }
    summary.put("total",files.length); summary.put("succeeded",ok); summary.put("failed",failed); summary.put("rows",rows);
    logOperation(wellGroupId,"IMPORT_SOURCE_BATCH",summary); return summary;
  }

  @GetMapping("/sources/{sourceId}/extractions")
  @RequiresPermissions("drilling:well:list")
  public List<Map<String, Object>> extractions(
      @PathVariable Long wellGroupId, @PathVariable Long sourceId) {
    read(wellGroupId);
    sourceContents.ensure(sourceId);
    return SourceRegistrySupport.orderedRows(db.queryForList(
        "SELECT e.* FROM "+FileSql.CANDIDATES+" e JOIN "+FileSql.SOURCES+" s ON"
            + " s.source_id=e.source_id WHERE "+FileSql.inGroup("s")+" AND e.source_id=?",
        wellGroupId,
        sourceId),"extraction_id");
  }

  @GetMapping("/sources/{sourceId}/original")
  @RequiresPermissions("drilling:file:list")
  public org.springframework.http.ResponseEntity<org.springframework.core.io.InputStreamResource> original(
      @PathVariable Long wellGroupId, @PathVariable Long sourceId) throws java.io.IOException {
    read(wellGroupId);
    var rows=db.queryForList("SELECT file_id FROM "+FileSql.SOURCES+" drilling_file_source WHERE source_id=? AND "+FileSql.inGroup("drilling_file_source"),sourceId,wellGroupId);
    if(rows.isEmpty()) throw new IllegalArgumentException("来源文件不存在");
    return files.download(wellGroupId,id(rows.get(0).get("file_id")));
  }

  @PostMapping("/sources/{sourceId}/mapping")
  @RequiresPermissions("drilling:well:survey:import")
  @Transactional
  public Map<String,Object> mapSource(@PathVariable Long wellGroupId,@PathVariable Long sourceId,
      @RequestBody Map<String,Object> selection) throws java.io.IOException {
    write(wellGroupId);
    var rows=db.queryForList("SELECT s.file_id,f.original_name FROM "+FileSql.SOURCES+" s JOIN "+FileSql.FILES+" f ON f.file_id=s.file_id WHERE "+FileSql.inGroup("s")+" AND s.source_id=?",wellGroupId,sourceId);
    if(rows.isEmpty())throw new IllegalArgumentException("来源资料不存在");
    var source=rows.get(0);
    sourceContents.ensure(sourceId);
    var request=new LinkedHashMap<String,Object>();
    request.put("original_base64",Base64.getEncoder().encodeToString(files.readBytes(wellGroupId,id(source.get("file_id")))));
    request.put("original_name",source.get("original_name"));
    if(!selection.isEmpty())request.put("selection",selection);
    var result=engine.json("/source/map",request);
    if(result.containsKey("extraction")) {
      var extraction=obj(result.get("extraction"));
      // Mapping revisions are append-only. Existing version provenance never
      // changes when an engineer later maps the same original differently.
      sourceContents.candidate(sourceId,extraction);
      sourceContents.rememberMapping(sourceId,selection);
      result.put("extraction_id",db.queryForObject("SELECT extraction_id FROM "+FileSql.CANDIDATES+" drilling_import_candidate WHERE source_id=? AND locator=?",Long.class,sourceId,extraction.get("locator")));
      db.update("UPDATE data_file SET parse_status='PARSED' WHERE file_id=?",sourceId);
      logOperation(wellGroupId,"MAP_SOURCE_FIELDS",Map.of("sourceId",sourceId,"extractionId",result.get("extraction_id"),"mapping",selection));
    }
    return result;
  }

  /**
   * Export the selected immutable trajectory through the original source
   * adapter. ORIGINAL is byte-for-byte; PATCHED keeps the source family and
   * replaces only the selected trajectory table. The original file remains an
   * immutable audit object in data_file.
   */
  @GetMapping("/versions/{versionId}/source-export")
  @RequiresPermissions("drilling:file:list")
  public org.springframework.http.ResponseEntity<byte[]> sourceExport(
      @PathVariable Long wellGroupId,
      @PathVariable Long versionId,
      @RequestParam(defaultValue = "PATCHED") String mode, @RequestParam(defaultValue="") String tableRole,
      @RequestParam(defaultValue="SOURCE") String format, @RequestParam(defaultValue="CANONICAL") String schema)
      throws java.io.IOException {
    var version = version(wellGroupId, versionId);
    if (!"SOURCE".equalsIgnoreCase(format))
      return exchangeExport(wellGroupId, version, tableRole, format, schema);
    sourceContents.ensureFile(id(version.get("source_file_id")));
    String exportMode = mode == null ? "PATCHED" : mode.toUpperCase(Locale.ROOT);
    if (!Set.of("ORIGINAL", "PATCHED").contains(exportMode))
      throw new IllegalArgumentException("导出模式必须是 ORIGINAL 或 PATCHED");
    var extractionRows = db.queryForList(
        "SELECT e.payload_json,s.file_id,f.well_group_id AS storage_well_group_id,f.original_name,f.content_type FROM "+FileSql.CANDIDATES+" e"
            + " JOIN "+FileSql.SOURCES+" s ON s.source_id=e.source_id JOIN "+FileSql.FILES+" f ON f.file_id=s.file_id"
            + " WHERE e.extraction_id=(SELECT MAX(x.extraction_id) FROM "+FileSql.CANDIDATES+" x"
            + " JOIN "+FileSql.SOURCES+" d ON d.source_id=x.source_id WHERE d.file_id=? AND x.locator=?)",
        version.get("source_file_id"), version.get("source_locator"));
    Map<String, Object> source;
    if (extractionRows.isEmpty() && "ORIGINAL".equals(exportMode)) {
      // A scanned PDF, legacy DOC/XLS or a report without a trajectory table
      // can still be exported exactly as stored.  ORIGINAL is deliberately
      // independent of parser success; PATCHED still requires a locator.
      var originals = db.queryForList(
          "SELECT s.source_file_id AS file_id,f.well_group_id AS storage_well_group_id,f.original_name,f.content_type "
              + "FROM drilling_trajectory_version s JOIN "+FileSql.FILES+" f ON f.file_id=s.source_file_id "
              + "WHERE s.survey_version_id=? LIMIT 1", versionId);
      if (originals.isEmpty()) throw new IllegalArgumentException("该版本没有可下载的来源原件");
      source = new LinkedHashMap<>(originals.get(0));
    } else {
      if (extractionRows.isEmpty()) throw new IllegalArgumentException("该版本没有可回写的来源文件");
      source = new LinkedHashMap<>(extractionRows.get(0));
    }
    var tableData=engineeringTables.data(wellGroupId,id(version.get("wellbore_id")),versionId);
    if(tableRole.isBlank()&&"DESIGN".equals(version.get("trajectory_kind")))tableRole="designDetails";
    if(!"ORIGINAL".equals(exportMode)&&Set.of("designNodes","designDetails").contains(tableRole)){
      Object locator=obj(tableData.get("locators")).get("designNodes".equals(tableRole)?"design_nodes":"design_details");
      if(locator!=null){var entries=db.queryForList("SELECT payload_json FROM "+FileSql.CANDIDATES+" drilling_import_candidate WHERE extraction_id=(SELECT MAX(e.extraction_id) FROM "+FileSql.CANDIDATES+" e JOIN "+FileSql.SOURCES+" s ON s.source_id=e.source_id WHERE s.file_id=? AND e.locator=?)",version.get("source_file_id"),locator);if(!entries.isEmpty())source.put("payload_json",entries.get(0).get("payload_json"));}
    }
    byte[] original = files.readBytes(id(source.get("storage_well_group_id")), id(source.get("file_id")));
    String originalName = Objects.toString(source.get("original_name"), "trajectory");
    String contentType = Objects.toString(source.get("content_type"), "application/octet-stream");
    if ("ORIGINAL".equals(exportMode)) {
      return org.springframework.http.ResponseEntity.ok()
          .header("Content-Disposition", org.springframework.http.ContentDisposition.attachment()
              .filename(originalName, java.nio.charset.StandardCharsets.UTF_8).build().toString())
          .contentType(safeMediaType(contentType)).body(original);
    }
    Map<String, Object> payload = new LinkedHashMap<>();
    payload.put("original_base64", Base64.getEncoder().encodeToString(original));
    payload.put("original_name", originalName);
    payload.put("mode", exportMode);
    payload.put("extraction", obj(source.get("payload_json")));
    var reference = obj(version.get("reference"));
    var sourceRef=reference.get("source_reference") instanceof Map<?,?>?obj(reference.get("source_reference")):obj(obj(source.get("payload_json")).get("reference"));
    String headers=JSON.toJSONString(obj(source.get("payload_json")).get("headers"));
    boolean offsets=SourceCoordinateSemantics.offsets(sourceRef,headers);
    if(offsets){sourceRef.put("coordinates_are_offsets",true);sourceRef.put("origin_north",reference.getOrDefault("wellhead_north",reference.getOrDefault("origin_north",0)));sourceRef.put("origin_east",reference.getOrDefault("wellhead_east",reference.getOrDefault("origin_east",0)));}
    var exportStations=(List<Map<String,Object>>)version.get("stations");
    if("designNodes".equals(tableRole)&&tableData.get("design_nodes") instanceof List<?> nodes&&!nodes.isEmpty()){
      exportStations=new ArrayList<>();for(Object node:nodes){var row=obj(node);if(!Boolean.FALSE.equals(tableData.get("nodes_are_offsets"))){row.put("north",((Number)row.get("north")).doubleValue()+((Number)sourceRef.getOrDefault("origin_north",0)).doubleValue());row.put("east",((Number)row.get("east")).doubleValue()+((Number)sourceRef.getOrDefault("origin_east",0)).doubleValue());}exportStations.add(row);}
    }
    var mapped=obj(source.get("payload_json"));var mapping=obj(mapped.get("mapping"));
    if(mapped.get("headers") instanceof List<?> labels)for(int i=0;i<labels.size();i++){
      String label=Objects.toString(labels.get(i),"").replaceAll("\\s","").toLowerCase(Locale.ROOT);
      for(var field:Map.of("remark","备注|remark|comment","dogleg","井眼曲率|全角变化率|dogleg|dls","closure_distance","水平位移|闭合距","closure_azimuth","平移方位|闭合方位","horizontal_length","水平长度","apparent_horizontal_length","视平长|视平移").entrySet())if(label.matches(".*("+field.getValue()+").*"))mapping.put(field.getKey(),i);
    }
    mapped.put("mapping",mapping);source.put("payload_json",mapped);payload.put("extraction",mapped);
    var outputRows=new ArrayList<Map<String,Object>>();for(var row:exportStations){var copy=new LinkedHashMap<String,Object>(row);if(copy.get("curvature") instanceof Number c)copy.put("dogleg",c.doubleValue()*180/Math.PI*30);outputRows.add(copy);}exportStations=outputRows;
    payload.put("source_reference",sourceRef);payload.put("stations",exportStations);
    byte[] output=original;
    var patches=new ArrayList<Map<String,Object>>();patches.add(new LinkedHashMap<>(payload));
    if("DESIGN".equals(version.get("trajectory_kind"))){
      var locators=obj(tableData.get("locators"));
      for(String key:List.of("design_nodes","design_details")){
        String locator=Objects.toString(locators.get(key),"");if(locator.isBlank()||locator.equals(mapped.get("locator")))continue;
        var entries=db.queryForList("SELECT payload_json FROM "+FileSql.CANDIDATES+" drilling_import_candidate WHERE extraction_id=(SELECT MAX(e.extraction_id) FROM "+FileSql.CANDIDATES+" e JOIN "+FileSql.SOURCES+" s ON s.source_id=e.source_id WHERE s.file_id=? AND e.locator=?)",version.get("source_file_id"),locator);
        if(entries.isEmpty())continue;
        var companion=obj(entries.get(0).get("payload_json"));var rows=new ArrayList<Map<String,Object>>();
        Object values="design_nodes".equals(key)?tableData.get("design_nodes"):version.get("stations");
        if(!(values instanceof List<?> records)||records.isEmpty())continue;
        for(Object item:records){var row=new LinkedHashMap<String,Object>(obj(item));
          if("design_nodes".equals(key)&&!Boolean.FALSE.equals(tableData.get("nodes_are_offsets")))for(String axis:List.of("north","east"))if(row.get(axis) instanceof Number number)row.put(axis,number.doubleValue()+((Number)sourceRef.getOrDefault("origin_"+axis,0)).doubleValue());
          if(row.get("curvature") instanceof Number c)row.put("dogleg",c.doubleValue()*180/Math.PI*30);rows.add(row);
        }
        var patch=new LinkedHashMap<String,Object>(payload);patch.put("extraction",companion);patch.put("stations",rows);patches.add(patch);
      }
    }
    // Rewrite later source tables first so adding source rows never moves a
    // table that still needs patching. Both roles come from one version.
    patches.sort(Comparator.comparingLong((Map<String,Object> p)->sourceTableOrder(Objects.toString(obj(p.get("extraction")).get("locator"),""))).reversed());
    for(var patch:patches){
      if(originalName.toLowerCase(Locale.ROOT).endsWith(".xls"))output=SourceSpreadsheetExporter.patch(output,obj(patch.get("extraction")),(List<Map<String,Object>>)patch.get("stations"),sourceRef);
      else{patch.put("original_base64",Base64.getEncoder().encodeToString(output));output=engine.binary("/source/export",patch);}
    }
    String name = originalName;
    if ("PATCHED".equals(exportMode)) {
      // A source without an extension must remain extensionless.  Adding a
      // synthetic .dat changes the user's source name and breaks round-trip
      // export for legacy files whose format is identified by content.
      int dot = name.lastIndexOf('.');
      boolean hasExtension = dot > 0 && dot < name.length() - 1;
      String suffix = hasExtension ? name.substring(dot) : "";
      String stem = hasExtension ? name.substring(0, dot) : name;
      name = stem + "-exported" + suffix;
    }
    return org.springframework.http.ResponseEntity.ok()
        .header("Content-Disposition", org.springframework.http.ContentDisposition.attachment().filename(name, java.nio.charset.StandardCharsets.UTF_8).build().toString())
        .contentType(safeMediaType(contentType))
        .body(output);
  }

  public org.springframework.http.ResponseEntity<byte[]> sourceExport(Long wellGroupId,Long versionId,String mode,String tableRole) throws java.io.IOException {
    return sourceExport(wellGroupId,versionId,mode,tableRole,"SOURCE","CANONICAL");
  }

  @SuppressWarnings("unchecked")
  private org.springframework.http.ResponseEntity<byte[]> exchangeExport(Long wellGroupId,Map<String,Object> version,String tableRole,String format,String schema) {
    var extensions=Map.ofEntries(Map.entry("wits1","lis"),Map.entry("wbp","wbp"),Map.entry("csv","csv"),Map.entry("xlsx","xlsx"),Map.entry("witsml141","xml"),Map.entry("witsml20","xml"),Map.entry("las","las"),Map.entry("sqlite","sqlite"),Map.entry("sqlserver","sql"),Map.entry("wits0","wits"));
    var media=Map.ofEntries(Map.entry("csv","text/csv"),Map.entry("xlsx","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),Map.entry("witsml141","application/xml"),Map.entry("witsml20","application/xml"),Map.entry("las","text/plain"),Map.entry("sqlite","application/vnd.sqlite3"),Map.entry("sqlserver","application/sql"),Map.entry("wits0","text/plain"),Map.entry("wits1","application/octet-stream"),Map.entry("wbp","text/plain"));
    if(!extensions.containsKey(format)||!Set.of("CANONICAL","COMPASS","DRILLPLAN","LANDMARK","WELLPLAN").contains(schema))
      throw new IllegalArgumentException("不支持的下载格式或字段方案");
    List<Map<String,Object>> rows=(List<Map<String,Object>>)version.get("stations");
    var reference=exchangeReference(version);
    if("designNodes".equals(tableRole)) {
      var tables=engineeringTables.data(wellGroupId,id(version.get("wellbore_id")),id(version.get("survey_version_id")));
      if(tables.get("design_nodes") instanceof List<?> nodes&&!nodes.isEmpty()) {
        rows=new ArrayList<>();
        for(Object node:nodes) {
          var row=new LinkedHashMap<String,Object>(obj(node));
          if(!Boolean.FALSE.equals(tables.get("nodes_are_offsets")))
            for(String axis:List.of("north","east"))if(row.get(axis) instanceof Number value)
              row.put(axis,value.doubleValue()+((Number)reference.getOrDefault("wellhead_"+axis,reference.getOrDefault("origin_"+axis,0))).doubleValue());
          rows.add(row);
        }
      }
    }
    if(rows.isEmpty())throw new IllegalArgumentException("所选版本没有可导出的轨迹数据");
    var names=db.queryForMap("SELECT w.well_name,b.wellbore_name FROM drilling_wellbore b JOIN drilling_well w ON w.well_id=b.well_id WHERE b.wellbore_id=?",version.get("wellbore_id"));
    String north=switch(Objects.toString(reference.get("north_reference"),"GRID_NORTH")) {
      case "TRUE_NORTH" -> "true north";
      case "MAGNETIC_NORTH" -> "magnetic north";
      default -> "grid north";
    };
    var payload=new LinkedHashMap<String,Object>();
    payload.put("format",format);payload.put("schema",schema);payload.put("stations",rows);
    payload.put("canonical_coordinates",rows.stream().allMatch(row->row.get("north")!=null&&row.get("east")!=null&&row.get("tvd")!=null));
    for(String axis:List.of("north","east","tvd"))payload.put("origin_"+axis,rows.get(0).getOrDefault(axis,0));
    var metadata=new LinkedHashMap<String,Object>();
    metadata.put("well_name",Objects.toString(names.get("well_name"),"井"));metadata.put("wellbore_name",Objects.toString(names.get("wellbore_name"),"井眼"));
    metadata.put("north_reference",north);metadata.put("depth_datum",Objects.toString(reference.get("depth_datum"),"RKB"));
    for(String key:List.of("crs","wellhead_north","wellhead_east","meridian_convergence","magnetic_declination"))if(reference.get(key)!=null)metadata.put(key,reference.get(key));
    metadata.put("quantity_units",DrillingAlgorithmDefaults.merged(engine.config(wellGroupId).get("algorithm_defaults_json")).get("quantityUnits"));
    payload.put("metadata",metadata);
    byte[] output=engine.binary("/survey/export",payload);
    String well=Objects.toString(names.get("well_name"),"井").replaceAll("[\\\\/:*?\"<>|]","_");
    String type="DESIGN".equals(version.get("trajectory_kind"))?"设计方案":"实测测斜";
    String filename=well+"_"+type+"_"+version.get("version_no")+"."+extensions.get(format);
    return org.springframework.http.ResponseEntity.ok().contentType(safeMediaType(media.get(format)))
        .header("Content-Disposition",org.springframework.http.ContentDisposition.attachment().filename(filename,java.nio.charset.StandardCharsets.UTF_8).build().toString()).body(output);
  }

  private static org.springframework.http.MediaType safeMediaType(String value) {
    try { return org.springframework.http.MediaType.parseMediaType(value); }
    catch (IllegalArgumentException ignored) { return org.springframework.http.MediaType.APPLICATION_OCTET_STREAM; }
  }

  private static long sourceTableOrder(String locator){
    long table=0,header=0;var t=java.util.regex.Pattern.compile("(?:^|:)table:(\\d+)").matcher(locator);if(t.find())table=Long.parseLong(t.group(1));var h=java.util.regex.Pattern.compile(":header:(\\d+)").matcher(locator);if(h.find())header=Long.parseLong(h.group(1));return table*1000000+header;
  }

  private Map<String, Object> extraction(Long p, Long e) {
    read(p);
    sourceContents.ensure(e/100000);
    var rows =
        db.queryForList(
            "SELECT e.*,s.file_id,s.source_format,s.well_group_id AS source_well_group_id FROM "+FileSql.CANDIDATES+" e JOIN"
                + " "+FileSql.SOURCES+" s ON s.source_id=e.source_id WHERE e.extraction_id=? AND "+FileSql.inGroup("s"),
            e,p);
    if (rows.isEmpty()) throw new IllegalArgumentException("无权访问提取表");
    rows.get(0).put("source_well_group_id",p);
    return rows.get(0);
  }

  private Long sourceReadGroup(Long sourceId,Long preferred){
    var rows=db.queryForList("SELECT f.* FROM "+FileSql.FILES+" f WHERE f.file_id=? AND f.status='ACTIVE'",sourceId);
    if(rows.isEmpty())throw new IllegalArgumentException("来源文件不存在");
    Long group=FileSql.readGroup(db,rows.get(0),preferred);
    read(group);
    return group;
  }

  private Map<String,Object> sourceReview(Long wellGroupId, Long sourceId) {
    read(wellGroupId);
    sourceContents.ensure(sourceId);
    var rows = db.queryForList(
        "SELECT r.*,s.source_path,s.parse_status,s.metadata_json,s.diagnostics_json FROM "+FileSql.SOURCES+" r "
            + "JOIN "+FileSql.SOURCES+" s ON s.source_id=r.source_id WHERE "+FileSql.inGroup("r")+" AND r.source_id=?",
        wellGroupId, sourceId);
    if (rows.isEmpty()) {
      var source = db.queryForList("SELECT source_id,well_group_id,source_path,parse_status,metadata_json FROM "+FileSql.SOURCES+" drilling_file_source WHERE source_id=? AND "+FileSql.inGroup("drilling_file_source"), sourceId, wellGroupId);
      if (source.isEmpty()) throw new IllegalArgumentException("来源资料不存在");
        rows = db.queryForList(
          "SELECT r.*,s.source_path,s.parse_status,s.metadata_json,s.diagnostics_json FROM "+FileSql.SOURCES+" r JOIN "+FileSql.SOURCES+" s ON s.source_id=r.source_id WHERE "+FileSql.inGroup("r")+" AND r.source_id=?",
          wellGroupId, sourceId);
    }
    var result = new LinkedHashMap<String,Object>(rows.get(0));
    result.put("source_well_group_id",wellGroupId);
    result.put("proposed", obj(result.get("proposed_json") == null ? result.get("metadata_json") : result.get("proposed_json")));
    result.put("confirmed", obj(result.get("confirmed_json")));
    result.remove("proposed_json"); result.remove("confirmed_json");
    result.put("metadata", obj(result.remove("metadata_json")));
    result.put("associations",engineeringLibrary.sourceAssociations(sourceId));
    // Keep the parser output visible in the review form.  These are source
    // extraction facts only; no extraction is considered usable until the
    // review itself is confirmed.
    var extractionRows = SourceRegistrySupport.orderedRows(db.queryForList(
        "SELECT extraction_id,locator,import_status,payload_json FROM "+FileSql.CANDIDATES+" drilling_import_candidate "
            + "WHERE source_id=?", sourceId),"extraction_id");
    var extractionSummary = new ArrayList<Map<String,Object>>();
    for (var extraction : extractionRows) {
      var payload = obj(extraction.get("payload_json"));
      var summary = new LinkedHashMap<String,Object>();
      summary.put("extraction_id", extraction.get("extraction_id"));
      summary.put("locator", extraction.get("locator"));
      summary.put("import_status", extraction.get("import_status"));
      summary.put("kind", payload.get("kind"));
      summary.put("label", payload.get("label"));
      if(payload.get("_survey_version_id")!=null)summary.put("survey_version_id",payload.get("_survey_version_id"));
      summary.put("mapping", payload.get("mapping"));
      summary.put("reference", payload.get("reference"));
      Object rowsValue = payload.get("rows");
      if (rowsValue instanceof List<?> stations && !stations.isEmpty()) {
        summary.put("row_count", stations.size());
        summary.put("first_md", obj(stations.get(0)).get("md"));
        summary.put("last_md", obj(stations.get(stations.size() - 1)).get("md"));
      } else {
        summary.put("row_count", 0);
      }
      extractionSummary.add(summary);
    }
    result.put("extractions", extractionSummary);
    enrichReviewCandidates(wellGroupId, result);
    return result;
  }

  /**
   * The parser proposes names only.  This read builds the editable wellGroupId
   * side candidate list; it deliberately writes no neighbour relationship.
   * The relationship is materialised only by confirmReview after the engineer
   * has reviewed the form.
   */
  private void enrichReviewCandidates(Long wellGroupId, Map<String, Object> review) {
    Map<String, Object> selected =
        "CONFIRMED".equalsIgnoreCase(Objects.toString(review.get("status"), ""))
            ? obj(review.get("confirmed"))
            : obj(review.get("proposed"));
    Map<String, Object> engineering = obj(selected.get("engineering"));
    String referenceCode = Objects.toString(
        selected.get("well"), Objects.toString(engineering.get("well"), "")).trim();
    Set<String> proposed = new LinkedHashSet<>();
    Object values = selected.get("neighbor_candidates");
    if (!(values instanceof List<?>)) values = engineering.get("neighbor_candidates");
    if (values instanceof List<?> list) {
      for (Object value : list) {
        String code = Objects.toString(value, "").trim();
        if (!code.isBlank()) proposed.add(code);
      }
    }
    var rows = db.queryForList(
        "SELECT b.wellbore_id,b.well_id,w.well_code,w.well_name,b.wellbore_code,b.wellbore_name,"
            + "b.engineering_status,w.wellhead_n,w.wellhead_e,f.well_group_id,f.well_group_name,k.block_id,k.block_name "
            + "FROM drilling_well_group_wellbore x JOIN drilling_wellbore b ON b.wellbore_id=x.wellbore_id "
            + "JOIN drilling_well w ON w.well_id=b.well_id "
            + "LEFT JOIN drilling_well_group f ON f.well_group_id=w.well_group_id LEFT JOIN drilling_block k ON k.block_id=f.block_id WHERE x.well_group_id=? "
            + "AND w.status<>'ARCHIVED' AND NOT EXISTS(SELECT 1 FROM "+FileSql.DIRECTORIES+" en"
            + " WHERE en.well_group_id=w.well_group_id AND en.well_id=w.well_id AND en.node_type='WELL'"
            + " AND en.entity_kind='PLANNED_RELIEF' AND en.status='ACTIVE') ORDER BY w.well_code,b.wellbore_code",
        wellGroupId);
    var options = new ArrayList<Map<String, Object>>();
    var unresolved = new ArrayList<String>();
    var matched = new HashSet<String>();
    for (var row : rows) {
      String wellCode = Objects.toString(row.get("well_code"), "");
      String boreCode = Objects.toString(row.get("wellbore_code"), "");
      if (!referenceCode.isBlank()
          && (referenceCode.equals(wellCode) || referenceCode.equals(boreCode))) continue;
      boolean suggested = proposed.contains("id:"+row.get("wellbore_id")) || proposed.contains(wellCode) || proposed.contains(boreCode)
          || proposed.contains(Objects.toString(row.get("well_name"), ""))
          || proposed.contains(Objects.toString(row.get("wellbore_name"), ""));
      if (suggested) for(String candidate:proposed)if(List.of("id:"+row.get("wellbore_id"),wellCode,boreCode,Objects.toString(row.get("well_name"),""),Objects.toString(row.get("wellbore_name"),"")).contains(candidate))matched.add(candidate);
      var option = new LinkedHashMap<String, Object>(row);
      option.put("engineering_label",List.of(Objects.toString(row.get("block_name"),""),Objects.toString(row.get("well_group_name"),""),Objects.toString(row.get("well_name"),wellCode),Objects.toString(row.get("wellbore_name"),boreCode)).stream().filter(value->!value.isBlank()).collect(java.util.stream.Collectors.joining(" / ")));
      option.put("suggested", suggested);
      option.put("selected", suggested);
      options.add(option);
    }
    for (String value : proposed) if (!matched.contains(value)) unresolved.add(value);
    review.put("neighbor_options", options);
    review.put("unresolved_neighbor_candidates", unresolved);
    review.put("neighbor_confirmation_required", true);
    review.put("neighbor_confirmation_message", unresolved.isEmpty()
        ? "自动识别结果已映射到当前井场井眼，可在表单中修改后人工确认"
        : "存在未映射的候选井，请从表单中删除或先将该井眼纳入当前井场后再确认");
  }

  @GetMapping("/sources/{sourceId}/review")
  @RequiresPermissions("drilling:file:list")
  public Map<String,Object> review(@PathVariable Long wellGroupId, @PathVariable Long sourceId) {
    return sourceReview(wellGroupId, sourceId);
  }

  @GetMapping("/sources/{sourceId}/review-summary")
  @RequiresPermissions("drilling:file:list")
  public Map<String,Object> reviewSummary(@PathVariable Long wellGroupId,@PathVariable Long sourceId){
    return SourceReviewSummary.compact(sourceReview(wellGroupId,sourceId));
  }

  @PutMapping("/sources/{sourceId}/review-summary")
  @RequiresPermissions("drilling:well:survey:import")
  @Transactional(isolation = org.springframework.transaction.annotation.Isolation.READ_COMMITTED)
  public Map<String,Object> confirmReviewSummary(@PathVariable Long wellGroupId,@PathVariable Long sourceId,@RequestBody Map<String,Object> body){
    return SourceReviewSummary.compact(confirmReview(wellGroupId,sourceId,body));
  }

  @PutMapping("/sources/{sourceId}/review")
  @RequiresPermissions("drilling:well:survey:import")
  @Transactional(isolation = org.springframework.transaction.annotation.Isolation.READ_COMMITTED)
  public Map<String,Object> confirmReview(@PathVariable Long wellGroupId, @PathVariable Long sourceId,
      @RequestBody Map<String,Object> body) {
    long confirmationStarted=System.nanoTime();
    write(wellGroupId);
    var current = sourceReview(wellGroupId, sourceId);
    String status = text(body, "status", "CONFIRMED").toUpperCase(Locale.ROOT);
    if (!Set.of("CONFIRMED", "REJECTED", "PENDING").contains(status))
      throw new IllegalArgumentException("解析确认状态无效");
    Map<String,Object> confirmed = EngineeringFieldNames.normalize(
        body.get("confirmed") instanceof Map<?,?> raw ? new LinkedHashMap<>((Map<String,Object>)raw) : obj(body.get("confirmed")),true);
    if (confirmed.isEmpty()) confirmed = obj(current.get("proposed"));
    if("CONFIRMED".equals(status)&&confirmed.get("associations") instanceof List<?> associations){
      if(!Boolean.TRUE.equals(confirmed.get("association_confirmed"))||!Boolean.TRUE.equals(confirmed.get("data_parse_confirmed")))throw new IllegalArgumentException("请核对并勾选工程关联和解析数据确认项");
      if(associations.isEmpty()||associations.size()>100)throw new IllegalArgumentException("请选择1～100组需要导入的轨迹数据");
      var saved=new ArrayList<Map<String,Object>>();var publications=new ArrayList<Object>();
      var selectedMeasurementLocators=new ArrayList<String>();for(Object value:associations){String locator=text(obj(value),"measurement_locator","");if(!locator.isBlank()&&!selectedMeasurementLocators.contains(locator))selectedMeasurementLocators.add(locator);}
      int associationIndex=0;
      for(Object value:associations){var item=new LinkedHashMap<String,Object>(obj(value));item.remove("associations");
        if(confirmed.get("import_categories") instanceof List<?> categories)item.put("import_categories",categories);
        item.put("_selected_measurement_locators",selectedMeasurementLocators);
        if(associationIndex++>0)item.put("_skip_shared_import_categories",true);
        item.put("association_confirmed",true);item.put("data_parse_confirmed",true);
        var result=confirmReview(sourceReadGroup(sourceId,wellGroupId),sourceId,Map.of("status","CONFIRMED","confirmed",item,"note",text(body,"note","")));saved.add(obj(result.get("confirmed")));if(result.get("publication")!=null)publications.add(result.get("publication"));}
      FileMetadata.assignCommon(db,sourceId,saved);
      FileMetadata.metadata(db,sourceId,saved.get(0));
      confirmed.put("associations",saved);confirmed.put("publication",publications);
      FileRecordStore.confirmation(db,sourceId,confirmed);
      var result=sourceReview(sourceReadGroup(sourceId,wellGroupId),sourceId);result.put("publication",publications);confirmationTimings(result,confirmationStarted);return result;
    }
    if ("CONFIRMED".equals(status)) {
      if (!Boolean.TRUE.equals(confirmed.get("association_confirmed")))
        throw new IllegalArgumentException("请勾选“是否确认关联层级正确”后再确认");
      if (!Boolean.TRUE.equals(confirmed.get("data_parse_confirmed")))
        throw new IllegalArgumentException("请勾选“是否确认数据解析正确”后再确认");
      String reviewedKind=Objects.toString(confirmed.get("trajectory_kind"),"").trim().toUpperCase(Locale.ROOT);
      String reviewedRole=Objects.toString(confirmed.get("document_role"),"").trim().toUpperCase(Locale.ROOT);
      if (!FileMetadata.ROLES.containsKey(reviewedRole))throw new IllegalArgumentException("文件用途仅支持工程设计、测斜数据、钻井报表、固井数据、完井数据");
      confirmed.put("document_roles",FilePurposes.normalize(confirmed.get("document_roles"),reviewedRole));
      FileRecordStore.metadataField(db,sourceId,"document_roles",confirmed.get("document_roles"));
      // The parser's initial role is only a proposal.  Persist the edited
      // role before attaching the source; otherwise a CSV initially classified
      // as TRAJECTORY_DATA still reaches attachFile with an empty kind even
      // after the engineer changes it to ordinary reference material.
      if (Set.of("DESIGN","ACTUAL").contains(reviewedKind)) {
        FileRecordStore.metadataField(db,sourceId,"trajectory_kind",reviewedKind);FileRecordStore.metadataField(db,sourceId,"document_role",reviewedRole);
      } else {
        FileRecordStore.metadataField(db,sourceId,"trajectory_kind",null);FileRecordStore.metadataField(db,sourceId,"document_role",reviewedRole);
      }
      String well = Objects.toString(confirmed.get("well"), "").trim();
      String scope = Objects.toString(confirmed.get("document_scope"), "").trim().toUpperCase(Locale.ROOT);
      if (well.isBlank() && !"WELL_GROUP".equals(scope))
        throw new IllegalArgumentException("确认前必须填写归属井；来源文件必须归入井或井眼");

      // The parser supplies a candidate identity, while the confirmation form
      // remains authoritative.  If the confirmed well/bore is absent from the
      // current field, create it before validating the final relationship.  The
      // whole operation is transactional, so a failed confirmation cannot
      // leave a half-created well in the engineering catalog.
      applyImportScopeMetadata(sourceId, confirmed);
      validateParsedScopeIdentity(sourceId,confirmed);
      ensureConfirmedDirectory(wellGroupId, confirmed);
      Long resolvedWellGroupId = id(confirmed.get("resolved_well_group_id"));
      if (resolvedWellGroupId == null) resolvedWellGroupId = wellGroupId;
      validateImportScope(sourceId, confirmed, resolvedWellGroupId);

      // Normalize the editable form to one canonical candidate list.  Never
      // silently accept a parser name that is not an actual wellGroupId wellbore.
      Map<String,Object> engineering = obj(confirmed.get("engineering"));
      Object candidateValue = confirmed.get("neighbor_candidates");
      if (!(candidateValue instanceof List<?>)) candidateValue = engineering.get("neighbor_candidates");
      var candidates = new ArrayList<String>();
      if (candidateValue instanceof List<?> list) {
        for (Object value : list) {
          String code = Objects.toString(value, "").trim();
          if (!code.isBlank() && !candidates.contains(code)) candidates.add(code);
        }
      }
      confirmed.put("neighbor_candidates", candidates);
      if (!engineering.isEmpty()) {
        engineering.put("neighbor_candidates", candidates);
        confirmed.put("engineering", engineering);
      }
      if (!well.isBlank() && id(confirmed.get("resolved_well_id"))==null)
        throw new IllegalArgumentException("归属井不属于当前工程目录");
      if(Set.of("DESIGN","ACTUAL").contains(reviewedKind)&&id(confirmed.get("resolved_wellbore_id"))==null){
        Integer count=db.queryForObject("SELECT COUNT(*) FROM "+FileSql.CANDIDATES+" drilling_import_candidate WHERE source_id=?",Integer.class,sourceId);
        if(count!=null&&count>0)throw new IllegalArgumentException("轨迹数据必须选择所属井眼；井级原件可清除轨迹类别后登记，不能自动创建主井眼");
      }
      var unresolved = new ArrayList<String>();
      for (String code : candidates) {
        var neighbor = db.queryForList(
            "SELECT b.wellbore_id FROM drilling_well w JOIN drilling_wellbore b ON b.well_id=w.well_id "
                + "JOIN drilling_well_group_wellbore x ON x.wellbore_id=b.wellbore_id "
                + "WHERE x.well_group_id=? AND (CONCAT('id:',b.wellbore_id)=? OR w.well_code=? OR w.well_name=? OR b.wellbore_code=? OR b.wellbore_name=?) "
                + "ORDER BY b.wellbore_id", resolvedWellGroupId, code, code, code, code, code);
        if (neighbor.size()!=1) unresolved.add(code);
      }
      if (!unresolved.isEmpty())
        throw new IllegalArgumentException("邻井候选未映射到当前工程井眼：" + String.join("、", unresolved)
            + "。请在表单中删除，或先关联对应井眼后再确认");
    }
    FileRecordStore.confirm(db,sourceId,status,confirmed,ShiroUtils.getLoginName(),text(body,"note",""));
    if ("CONFIRMED".equals(status)) {
      attachConfirmedSource(sourceId, confirmed);
      String wellCode = Objects.toString(confirmed.get("well"), "").trim();
      String wellboreCode = Objects.toString(confirmed.get("wellbore"), "").trim();
      Long resolvedWellGroupId = id(confirmed.get("resolved_well_group_id"));
      if (resolvedWellGroupId == null) resolvedWellGroupId = wellGroupId;
      var reference = db.queryForList(
          "SELECT b.wellbore_id FROM drilling_well w JOIN drilling_wellbore b ON b.well_id=w.well_id "
              + "JOIN drilling_well_group_wellbore x ON x.wellbore_id=b.wellbore_id WHERE x.well_group_id=? "
              + "AND (w.well_code=? OR w.well_name=? OR b.wellbore_code=? OR b.wellbore_name=?) "
              + "AND (?='' OR b.wellbore_code=? OR b.wellbore_name=?) ORDER BY b.wellbore_id",
          resolvedWellGroupId, wellCode, wellCode, wellCode, wellCode, wellboreCode, wellboreCode, wellboreCode);
      Object candidatesValue = confirmed.get("neighbor_candidates");
      boolean editNeighbors=Boolean.TRUE.equals(confirmed.get("neighbors_edited"));
      if (!reference.isEmpty() && editNeighbors) {
        // The edited form is authoritative for this source confirmation. A
        // previously selected candidate that was removed in the form must no
        // longer participate in a default scan.
        Long referenceBore=id(reference.get(0).get("wellbore_id"));
        db.update("UPDATE drilling_neighbor_selection SET included=FALSE WHERE well_group_id=? AND reference_wellbore_id=?",
            resolvedWellGroupId, referenceBore);
        if (!(candidatesValue instanceof List<?>)) candidatesValue = List.of();
      }
      if (!reference.isEmpty() && editNeighbors && candidatesValue instanceof List<?> candidates) {
        for (Object candidate : candidates) {
          String code = Objects.toString(candidate, "").trim();
          if (code.isBlank()) continue;
          var neighbor = db.queryForList(
              "SELECT b.wellbore_id FROM drilling_well w JOIN drilling_wellbore b ON b.well_id=w.well_id "
                  + "JOIN drilling_well_group_wellbore x ON x.wellbore_id=b.wellbore_id WHERE x.well_group_id=? "
                  + "AND (CONCAT('id:',b.wellbore_id)=? OR w.well_code=? OR w.well_name=? OR b.wellbore_code=? OR b.wellbore_name=?) "
                  + "ORDER BY b.wellbore_id", resolvedWellGroupId, code, code, code, code, code);
          if (neighbor.isEmpty()) throw new IllegalArgumentException("所选邻井已不存在，请刷新后重新选择");
          if(neighbor.size()!=1)throw new IllegalArgumentException("邻井名称不唯一，请从完整层级列表中重新选择");
          Long referenceBore=id(reference.get(0).get("wellbore_id")), neighborBore=id(neighbor.get(0).get("wellbore_id"));
          if (referenceBore.equals(neighborBore)) continue;
          db.update("INSERT INTO drilling_neighbor_selection(well_group_id,reference_wellbore_id,neighbor_wellbore_id,included,version_policy) VALUES(?,?,?,TRUE,'CURRENT_ACTUAL') ON DUPLICATE KEY UPDATE included=TRUE,version_policy='CURRENT_ACTUAL',pinned_version_id=NULL", resolvedWellGroupId, referenceBore, neighborBore);
        }
      }
    }
    var confirmationLog = new LinkedHashMap<String,Object>();
    confirmationLog.put("sourceId", sourceId);
    confirmationLog.put("status", status);
    confirmationLog.put("confirmationHash", NativeEngineSupport.hash(SurveyVersionMetadata.canonical(confirmed)));
    for (String key : List.of("resolved_well_group_id", "resolved_well_id", "resolved_wellbore_id", "document_role", "trajectory_kind"))
      if (confirmed.get(key) != null) confirmationLog.put(key, confirmed.get(key));
    // The review and immutable published versions own the data; a log references them.
    logOperation(wellGroupId, "CONFIRM_SOURCE_REVIEW", confirmationLog);
    var result=sourceReview(sourceReadGroup(sourceId,wellGroupId), sourceId);
    result.put("publication",confirmed.get("publication"));
    if("CONFIRMED".equals(status))sourceContents.discardAfterCommit(sourceId);
    confirmationTimings(result,confirmationStarted);
    return result;
  }

  private void confirmationTimings(Map<String,Object> result,long started){
    var timings=new LinkedHashMap<String,Object>();long ready=System.nanoTime();
    timings.put("confirmation_service_ms",(ready-started)/1_000_000.0);result.put("timings",timings);
    if(org.springframework.transaction.support.TransactionSynchronizationManager.isSynchronizationActive())
      org.springframework.transaction.support.TransactionSynchronizationManager.registerSynchronization(new org.springframework.transaction.support.TransactionSynchronization(){
        @Override public void afterCommit(){long ended=System.nanoTime();timings.put("confirmation_commit_finalize_ms",(ended-ready)/1_000_000.0);timings.put("confirmation_through_commit_ms",(ended-started)/1_000_000.0);}
      });
  }

  private void validateImportScope(Long sourceId, Map<String,Object> confirmed, Long resolvedWellGroupId) {
    var rows=db.queryForList("SELECT metadata_json FROM "+FileSql.SOURCES+" drilling_file_source WHERE source_id=?",sourceId);
    if(rows.isEmpty()) return;
    Map<String,Object> metadata=obj(rows.get(0).get("metadata_json"));
    String scope=Objects.toString(metadata.get("import_scope_type"),"").toUpperCase(Locale.ROOT);
    if(scope.isBlank()) return;
    Long expectedWellGroup=id(metadata.get("import_scope_well_group_id"));
    Long expectedBlock=id(metadata.get("import_scope_block_id"));
    Long expectedWell=id(metadata.get("import_scope_well_id"));
    Long expectedBore=id(metadata.get("import_scope_wellbore_id"));
    Long resolvedWell=id(confirmed.get("resolved_well_id")), resolvedBore=id(confirmed.get("resolved_wellbore_id"));
    Long resolvedBlock=id(confirmed.get("resolved_block_id"));
    if(expectedBlock!=null&&!expectedBlock.equals(resolvedBlock)) throw new IllegalArgumentException("导入资料不能修改当前区块及其上级层级");
    if(Set.of("WELL_GROUP","WELL","WELLBORE").contains(scope)&&expectedWellGroup!=null&&!expectedWellGroup.equals(resolvedWellGroupId)) throw new IllegalArgumentException("导入资料不能修改当前井场及其上级层级");
    if(Set.of("WELL","WELLBORE").contains(scope)&&expectedWell!=null&&!expectedWell.equals(resolvedWell)) throw new IllegalArgumentException("导入资料不能修改当前井及其上级层级");
    if("WELLBORE".equals(scope)&&expectedBore!=null&&!expectedBore.equals(resolvedBore)) throw new IllegalArgumentException("导入资料不能修改当前井眼及其上级层级");
  }

  private void applyImportScopeMetadata(Long sourceId, Map<String,Object> confirmed) {
    var rows=db.queryForList("SELECT metadata_json FROM "+FileSql.SOURCES+" drilling_file_source WHERE source_id=?",sourceId);
    if(rows.isEmpty()) return;
    Map<String,Object> metadata=obj(rows.get(0).get("metadata_json"));
    for(String key: List.of("import_scope_type","import_scope_node_id","import_scope_block_id","import_scope_well_group_id","import_scope_well_id","import_scope_wellbore_id"))
      if(metadata.get(key)!=null) confirmed.put("_"+key, metadata.get(key));
    if(confirmed.get("_import_scope_type")!=null) confirmed.put("import_scope_type", confirmed.get("_import_scope_type"));
  }

  private void validateParsedScopeIdentity(Long sourceId,Map<String,Object> confirmed){
    // A locked bore cannot silently replace another bore explicitly identified
    // in a trajectory source. Import at the parent level to correct a parser
    // identity, or use the actual bore when the source identity is correct.
    if(!"WELLBORE".equals(confirmed.get("_import_scope_type")))return;
    Long bore=id(confirmed.get("_import_scope_wellbore_id"));if(bore==null)return;
    var metadata=obj(db.queryForObject("SELECT metadata_json FROM "+FileSql.SOURCES+" drilling_file_source WHERE source_id=?",String.class,sourceId));
    var engineering=obj(metadata.get("engineering"));
    String parsed=Objects.toString(engineering.get("wellbore"),"");
    Long selected=id(confirmed.get("selected_extraction_id"));
    if(selected!=null){
      var payloads=db.queryForList("SELECT payload_json FROM "+FileSql.CANDIDATES+" drilling_import_candidate WHERE source_id=? AND extraction_id=?",sourceId,selected);
      if(payloads.isEmpty())throw new IllegalArgumentException("所选解析数据不属于当前来源文件");
      var payload=obj(payloads.get(0).get("payload_json"));var reference=obj(payload.get("reference"));var raw=obj(reference.get("metadata"));
      parsed=Objects.toString(reference.get("wellbore_name"),Objects.toString(raw.get("WELLBORE NAME"),parsed));
    }
    String expected=db.queryForObject("SELECT wellbore_name FROM drilling_wellbore WHERE wellbore_id=?",String.class,bore);
    if(!parsed.isBlank()&&!sameEngineeringIdentity(parsed,expected))throw new IllegalArgumentException("原件识别的井眼“"+parsed+"”与当前井眼“"+expected+"”不一致。请在正确井眼导入；若原件识别有误，请在上级井中导入并修改解析归属后确认");
  }
  static boolean sameEngineeringIdentity(String left,String right){return engineeringIdentity(left).equals(engineeringIdentity(right));}
  private static String engineeringIdentity(String value){return Objects.toString(value,"").trim().replaceFirst("(?i)^NO\\s*","").replaceFirst("(?i)^15[/_]9[-_ ]?","").replaceAll("[^\\p{L}\\p{N}]","").toLowerCase(Locale.ROOT);}

  private void attachConfirmedSource(Long sourceId, Map<String,Object> confirmed) {
    // The version dialog publishes only after its geometry and uncertainty preview.
    if (Boolean.TRUE.equals(confirmed.get("defer_trajectory"))) return;
    Long resolvedNode = id(confirmed.get("resolved_node_id"));
    Long resolvedWellGroup = id(confirmed.get("resolved_well_group_id"));
    if (resolvedNode == null || resolvedWellGroup == null) return;
    var metadataRows = db.queryForList("SELECT metadata_json FROM "+FileSql.SOURCES+" drilling_file_source WHERE source_id=?", sourceId);
    Map<String,Object> metadata = metadataRows.isEmpty() ? Map.of() : obj(metadataRows.get(0).get("metadata_json"));
    boolean categorySelectionProvided=confirmed.get("import_categories") instanceof List<?>;
    Set<String> importCategories=new LinkedHashSet<>();if(categorySelectionProvided)for(Object value:(List<?>)confirmed.get("import_categories"))importCategories.add(Objects.toString(value,""));
    if(Boolean.TRUE.equals(confirmed.get("_skip_shared_import_categories")))importCategories.retainAll(Set.of("trajectories"));
    String measurementLocator=Objects.toString(confirmed.get("measurement_locator"),"");
    Object selectedLocatorValue=confirmed.get("_selected_measurement_locators");
    Set<String> selectedMeasurementLocators=new LinkedHashSet<>();if(selectedLocatorValue instanceof List<?> list)for(Object value:list)if(value!=null)selectedMeasurementLocators.add(value.toString());
    if(!selectedMeasurementLocators.isEmpty()||!measurementLocator.isBlank()){
      metadata=new LinkedHashMap<>(metadata);var measurements=new LinkedHashMap<String,Object>(obj(metadata.get("business_measurements")));
      if(measurements.get("records") instanceof List<?> records)measurements.put("records",records.stream().filter(item->selectedMeasurementLocators.isEmpty()?measurementLocator.equals(obj(item).get("locator")):selectedMeasurementLocators.contains(Objects.toString(obj(item).get("locator"),""))).toList());
      metadata.put("business_measurements",measurements);
    }
    if(categorySelectionProvided)metadata=filterImportCategories(metadata,importCategories);
    boolean enabled="ACTIVE".equals(Objects.toString(confirmed.getOrDefault("file_usage_state","ACTIVE")));
    if(enabled&&(!categorySelectionProvided||importCategories.contains("basic")))engineeringTables.importEntityBasic(sourceId,confirmed,metadata);
    String role = Objects.toString(metadata.get("document_role"), Objects.toString(confirmed.get("document_role"), "REFERENCE"));
    String kind = Objects.toString(metadata.get("trajectory_kind"), Objects.toString(confirmed.get("trajectory_kind"), "")).toUpperCase(Locale.ROOT);
    if (!Set.of("TRAJECTORY_DATA","TRAJECTORY_REPORT","WELL_SUMMARY","ENGINEERING_REPORT","PRODUCTION_DATA","CEMENTING_DATA","ARCHIVE","REFERENCE").contains(role)) role = "REFERENCE";
    Long attachNode = resolvedNode;
    var association = new LinkedHashMap<String,Object>(); association.put("documentRole", role); association.put("trajectoryKind", Set.of("TRAJECTORY_DATA","TRAJECTORY_REPORT").contains(role)?kind:""); association.put("title", Objects.toString(metadata.get("original_name"), "工程资料")); association.put("fileLabel", Objects.toString(metadata.get("original_name"), "工程资料"));
    association.put("documentRoles",FilePurposes.normalize(confirmed.get("document_roles"),role));
    Long boreId=id(confirmed.get("resolved_wellbore_id"));
    if(boreId!=null&&enabled){
      engineeringTables.importTargets(resolvedWellGroup,boreId,sourceId,metadata);
      engineeringTables.importMeasurements(resolvedWellGroup,boreId,sourceId,null,metadata);
      boolean trajectoryImport=!categorySelectionProvided||importCategories.contains("trajectories");
      if(trajectoryImport&&Set.of("DESIGN","ACTUAL").contains(kind)&&"ACTIVE".equals(Objects.toString(confirmed.getOrDefault("file_usage_state","ACTIVE")))){
        var target=new LinkedHashMap<String,Object>();target.put("wellbore_id",boreId);target.put("well_id",confirmed.get("resolved_well_id"));
        long started=System.nanoTime();var published=autoCreateTrajectoryVersion(resolvedWellGroup,target,sourceId,kind);
        if(published==null && Set.of("TRAJECTORY_DATA","TRAJECTORY_REPORT").contains(role))throw new IllegalArgumentException("没有可发布的有效轨迹表，请检查解析结果或将用途改为对应的工程资料");
        if(published!=null){
          engineeringTables.importMeasurements(resolvedWellGroup,boreId,sourceId,id(published.get("survey_version_id")),metadata);
          confirmed.put("publication",Map.of("survey_version_id",published.get("survey_version_id"),"version_no",published.get("version_no"),"reused",Boolean.TRUE.equals(published.get("duplicate")),"publication_ms",(System.nanoTime()-started)/1_000_000.0));
          FileRecordStore.confirmation(db,sourceId,confirmed);
        }
      }
    }
    // Publication already registers the original against the business
    // version. The content-based attach below reuses that same file row.
    if(Set.of("DESIGN","ACTUAL").contains(kind))association.put("trajectoryKind",kind);
    var attached=engineeringLibrary.attachFile(attachNode,sourceId,association);
    engineeringLibrary.applyFileMetadata(id(attached.get("documentId")),id(attached.get("sourceId")),confirmed);
    if(boreId!=null&&enabled&&!"ACTUAL".equals(kind)){
      Long currentActual=trajectories.head(boreId,"ACTUAL");
      if(currentActual!=null)engineeringTables.importActualTargets(resolvedWellGroup,boreId,currentActual,metadata);
    }
    if(confirmed.get("publication")!=null){
      db.update("UPDATE data_file SET file_status='ACTIVE' WHERE file_id=? AND edition_no=?",attached.get("documentId"),attached.get("editionNo"));
    }

  }

  private static Map<String,Object> filterImportCategories(Map<String,Object> source,Set<String> selected){
    var metadata=new LinkedHashMap<String,Object>(source);var tables=new LinkedHashMap<String,Object>(obj(metadata.get("engineering_tables")));
    for(String key:new ArrayList<>(tables.keySet()))if(!Set.of("locators","unit_metadata").contains(key)&&!selected.contains(key))tables.remove(key);
    metadata.put("engineering_tables",tables);
    if(!selected.contains("business_measurements"))metadata.remove("business_measurements");
    if(!selected.contains("basic"))metadata.remove("entity_basic");
    return metadata;
  }

  /** Create missing well/wellbore directory nodes from a confirmed import. */
  @Transactional
  private void ensureConfirmedDirectory(Long wellGroupId, Map<String,Object> confirmed) {
    var currentScope = db.queryForMap("SELECT f.well_group_id,f.block_id,f.well_group_code,f.well_group_name,b.block_code,b.block_name FROM drilling_well_group f JOIN drilling_block b ON b.block_id=f.block_id WHERE f.well_group_id=?", wellGroupId);
    Map<String,Object> engineering = obj(confirmed.get("engineering"));
    String blockName = Objects.toString(confirmed.get("block"), Objects.toString(engineering.get("block"), Objects.toString(currentScope.get("block_name"), ""))).trim();
    String blockCode = Objects.toString(confirmed.get("block_code"), Objects.toString(engineering.get("block_code"), blockName)).trim();
    Long blockId = id(currentScope.get("block_id"));
    Long expectedBlockId=id(confirmed.get("_import_scope_block_id"));
    if (expectedBlockId != null) {
      var expected=db.queryForMap("SELECT block_id,block_code,block_name FROM drilling_block WHERE block_id=? AND status='0'", expectedBlockId);
      blockId=expectedBlockId; blockCode=Objects.toString(expected.get("block_code"), blockCode); blockName=Objects.toString(expected.get("block_name"), blockName);
    } else if (!blockName.isBlank() && !blockName.equals(Objects.toString(currentScope.get("block_name"), ""))) {
      var blocks = db.queryForList("SELECT block_id,block_code,block_name FROM drilling_block WHERE status='0' AND (block_code=? OR block_name=?) ORDER BY block_id LIMIT 1", blockCode, blockName);
      if (blocks.isEmpty()) {
        if (blockCode.isBlank()) blockCode = "IMPORT_BLOCK_" + NativeEngineSupport.hash(blockName).substring(0, 8);
        db.update("INSERT INTO drilling_block(block_code,block_name,basin,province,authorized_user,coordinate_system,magnetic_declination,meridian_convergence,construction_status,enabled,create_by) VALUES(?,?,?,? ,?,?,NULL,NULL,'UNPLANNED','1',?)", blockCode, blockName, "未填写", "未填写", "未填写", "UNCONFIRMED", ShiroUtils.getLoginName());
        blockId = db.queryForObject("SELECT block_id FROM drilling_block WHERE block_code=?", Long.class, blockCode);
      } else blockId = id(blocks.get(0).get("block_id"));
    }
    String wellGroupName = Objects.toString(confirmed.get("well_group"), Objects.toString(engineering.get("well_group"), Objects.toString(currentScope.get("well_group_name"), ""))).trim();
    String wellGroupCode = Objects.toString(confirmed.get("well_group_code"), Objects.toString(engineering.get("well_group_code"), wellGroupName)).trim();
    Long resolvedWellGroupId = wellGroupId;
    Long expectedWellGroupId=id(confirmed.get("_import_scope_well_group_id"));
    if (expectedWellGroupId != null) {
      var expected=db.queryForMap("SELECT well_group_id,block_id,well_group_code,well_group_name FROM drilling_well_group WHERE well_group_id=? AND status='0'", expectedWellGroupId);
      resolvedWellGroupId=expectedWellGroupId; blockId=id(expected.get("block_id")); wellGroupCode=Objects.toString(expected.get("well_group_code"), wellGroupCode); wellGroupName=Objects.toString(expected.get("well_group_name"), wellGroupName);
      var expectedBlock=db.queryForMap("SELECT block_code,block_name FROM drilling_block WHERE block_id=?", blockId); blockCode=Objects.toString(expectedBlock.get("block_code"), blockCode); blockName=Objects.toString(expectedBlock.get("block_name"), blockName);
    } else if (!wellGroupName.isBlank() && (!wellGroupName.equals(Objects.toString(currentScope.get("well_group_name"), "")) || !Objects.equals(blockId, id(currentScope.get("block_id"))))) {
      var wellGroups = db.queryForList("SELECT well_group_id,well_group_name,well_group_code FROM drilling_well_group WHERE block_id=? AND status='0' AND (well_group_code=? OR well_group_name=?) ORDER BY well_group_id LIMIT 1", blockId, wellGroupCode, wellGroupName);
      if (wellGroups.isEmpty()) {
        if (wellGroupCode.isBlank()) wellGroupCode = "IMPORT_FIELD_" + NativeEngineSupport.hash(wellGroupName).substring(0, 8);
        var parentBasic=db.queryForMap("SELECT province,authorized_user FROM drilling_block WHERE block_id=?",blockId);
        db.update("INSERT INTO drilling_well_group(block_id,well_group_code,well_group_name,province,authorized_user,coordinate_system,magnetic_declination,meridian_convergence,construction_status,enabled,create_by) VALUES(?,?,?,? ,?,?,NULL,NULL,'UNPLANNED','1',?)", blockId, wellGroupCode, wellGroupName, parentBasic.get("province"), parentBasic.get("authorized_user"), "UNCONFIRMED", ShiroUtils.getLoginName());
        resolvedWellGroupId = db.queryForObject("SELECT well_group_id FROM drilling_well_group WHERE well_group_code=?", Long.class, wellGroupCode);
        DrillingDataScope.current().initializeWellGroup(resolvedWellGroupId);
      } else resolvedWellGroupId = id(wellGroups.get(0).get("well_group_id"));
    }
    confirmed.put("resolved_well_group_id", resolvedWellGroupId);
    confirmed.put("resolved_block_id", blockId);
    confirmed.put("block", blockName); confirmed.put("well_group", wellGroupName);
    String wellCode = Objects.toString(confirmed.get("well"), "").trim();
    Long expectedWellId=id(confirmed.get("_import_scope_well_id"));
    if (expectedWellId != null) {
      var expected=db.queryForMap("SELECT well_id,well_code,well_name FROM drilling_well WHERE well_id=? AND status<>'ARCHIVED'", expectedWellId);
      wellCode=Objects.toString(expected.get("well_code"), wellCode); confirmed.put("well", Objects.toString(expected.get("well_name"), wellCode));
    }
    if (wellCode.isBlank()) {
      var folders=List.<Map<String,Object>>of(Map.of("node_id",-2000000000000L-resolvedWellGroupId));
      Long folderId;
      if (!folders.isEmpty()) folderId=id(folders.get(0).get("node_id"));
      else {
        var body=new LinkedHashMap<String,Object>(); body.put("wellGroupId",resolvedWellGroupId); body.put("parentId",-2_000_000_000_000L-resolvedWellGroupId); body.put("nodeType","INBOX"); body.put("name","井场资料"); body.put("code","INBOX-"+NativeEngineSupport.hash(sourceIdentity(confirmed)).substring(0,8));
        folderId=id(engineeringLibrary.createNode(body).get("node_id"));
      }
      confirmed.put("resolved_node_id",folderId);
      return;
    }
    String boreCode = Objects.toString(confirmed.get("wellbore"), "").trim();
    Long expectedBoreId=id(confirmed.get("_import_scope_wellbore_id"));
    if (expectedBoreId != null) {
      var expected=db.queryForMap("SELECT wellbore_id,well_id,wellbore_code,wellbore_name FROM drilling_wellbore WHERE wellbore_id=?", expectedBoreId);
      boreCode=Objects.toString(expected.get("wellbore_code"), boreCode); confirmed.put("wellbore", Objects.toString(expected.get("wellbore_name"), boreCode));
    }
    var existingWell = db.queryForList(
        "SELECT w.well_id,n.node_id,n.node_name FROM drilling_well w "
            + "LEFT JOIN "+FileSql.DIRECTORIES+" n ON n.well_group_id=w.well_group_id AND n.well_id=w.well_id "
            + "AND n.node_type='WELL' AND n.status='ACTIVE' WHERE w.well_group_id=? "
            + "AND w.status<>'ARCHIVED' AND (w.well_code=? OR w.well_name=?) ORDER BY w.well_id LIMIT 1",
        resolvedWellGroupId, wellCode, wellCode);
    Map<String,Object> wellNode;
    if (existingWell.isEmpty() || existingWell.get(0).get("node_id") == null) {
      Long parentId = -2_000_000_000_000L - wellGroupId;
      var body = new LinkedHashMap<String,Object>();
      body.put("wellGroupId", resolvedWellGroupId); body.put("parentId", -2_000_000_000_000L - resolvedWellGroupId); body.put("nodeType", "WELL");
      body.put("name", wellCode); body.put("code", wellCode); body.put("entityKind", "WELL");
      wellNode = engineeringLibrary.createNode(body);
    } else {
      wellNode = engineeringLibrary.node(id(existingWell.get(0).get("node_id")), false);
    }
    confirmed.put("resolved_well_id", wellNode.get("well_id"));
    if (boreCode.isBlank()) {
      String kind = Objects.toString(confirmed.get("trajectory_kind"), "").trim().toUpperCase(Locale.ROOT);
      String role = Objects.toString(confirmed.get("document_role"), "").trim().toUpperCase(Locale.ROOT);
      if (Set.of("DESIGN", "ACTUAL").contains(kind)
          && Set.of("TRAJECTORY_DATA", "TRAJECTORY_REPORT", "ENGINEERING_REPORT").contains(role)) {
        db.queryForObject("SELECT well_id FROM drilling_well WHERE well_id=? FOR UPDATE", Long.class, id(wellNode.get("well_id")));
        var physicalBores = db.queryForList(
            "SELECT wellbore_id,wellbore_code,wellbore_name FROM drilling_wellbore WHERE well_id=? ORDER BY wellbore_id",
            id(wellNode.get("well_id")));
        if (physicalBores.size() > 1)
          throw new IllegalArgumentException("该井存在多个井眼，请在归属信息中选择目标井眼");
        if (physicalBores.size() == 1) {
          Map<String,Object> physicalBore = physicalBores.get(0);
          boreCode = Objects.toString(physicalBore.get("wellbore_code"), "");
          confirmed.put("wellbore", Objects.toString(physicalBore.get("wellbore_name"), "主井眼"));
        } else {
          // A trajectory cannot be published without a wellbore. When the
          // source names only a physical well, create its conventional main
          // bore in the same transaction as the import confirmation.
          String code = "MAIN";
          for (int suffix = 2; db.queryForObject(
              "SELECT COUNT(*) FROM drilling_wellbore WHERE well_id=? AND wellbore_code=?",
              Integer.class, id(wellNode.get("well_id")), code) > 0; suffix++) {
            code = "MAIN-" + suffix;
          }
          var body = new LinkedHashMap<String,Object>();
          body.put("wellGroupId", resolvedWellGroupId);
          body.put("parentId", wellNode.get("node_id"));
          body.put("nodeType", "WELLBORE");
          body.put("name", "主井眼");
          body.put("code", code);
          body.put("entityKind", "UNKNOWN");
          Map<String,Object> created = engineeringLibrary.createNode(body);
          boreCode = code;
          confirmed.put("wellbore", Objects.toString(created.get("wellbore_name"), "主井眼"));
        }
      } else {
        confirmed.put("resolved_node_id", wellNode.get("node_id"));
        return;
      }
    }
    var existingBore = db.queryForList(
        "SELECT n.node_id FROM drilling_wellbore b JOIN "+FileSql.DIRECTORIES+" n "
            + "ON n.wellbore_id=b.wellbore_id AND n.node_type='WELLBORE' AND n.status='ACTIVE' "
            + "WHERE b.well_id=? AND (b.wellbore_code=? OR b.wellbore_name=?) ORDER BY b.wellbore_id LIMIT 1",
        id(wellNode.get("well_id")), boreCode, boreCode);
    Long resolvedNodeId;
    if (existingBore.isEmpty()) {
      var body = new LinkedHashMap<String,Object>();
      body.put("wellGroupId", resolvedWellGroupId); body.put("parentId", wellNode.get("node_id"));
      body.put("nodeType", "WELLBORE"); body.put("name", boreCode); body.put("code", boreCode);
      body.put("entityKind", "UNKNOWN");
      resolvedNodeId = id(engineeringLibrary.createNode(body).get("node_id"));
    } else resolvedNodeId = id(existingBore.get(0).get("node_id"));
    confirmed.put("resolved_wellbore_id", db.queryForObject("SELECT wellbore_id FROM "+FileSql.DIRECTORIES+" drilling_engineering_node WHERE node_id=?", Long.class, resolvedNodeId));
    confirmed.put("resolved_node_id", resolvedNodeId);
  }

  private static String sourceIdentity(Map<String,Object> confirmed) {
    return Objects.toString(confirmed.get("block"),"")+":"+Objects.toString(confirmed.get("well_group"),"")+":"+Objects.toString(confirmed.get("well"),"");
  }

  private Map<String, Object> previewPayload(
      Long wellGroupId, Long extractionId, Map<String, Object> body) {
    return previewPayload(wellGroupId,wellGroupId,extractionId,body);
  }

  private Map<String,Object> previewPayload(Long wellGroupId,Long sourceWellGroupId,Long extractionId,Map<String,Object> body){
    var entry = extraction(sourceWellGroupId, extractionId);
    var payload = obj(entry.get("payload_json"));
    payload.put("extracted_reference",new LinkedHashMap<>(obj(payload.get("reference"))));
    var review = sourceReview(id(entry.get("source_well_group_id")), id(entry.get("source_id")));
    if ("CONFIRMED".equalsIgnoreCase(Objects.toString(review.get("status"), ""))) {
      var confirmed = obj(review.get("confirmed"));
      if(confirmed.get("associations") instanceof List<?> associations){
        for(Object value:associations){
          var item=obj(value);
          if(extractionId.equals(id(item.get("selected_extraction_id")))){confirmed=item;break;}
        }
      }
      var confirmedReference = obj(confirmed.get("reference"));
      var sourceReference = obj(payload.get("reference"));
      sourceReference.putAll(confirmedReference);
      for (String key : List.of("crs", "depth_datum", "depth_datum_elevation_m", "origin_north", "origin_east", "origin_tvd",
          "coordinate_system_text", "coordinate_datum_name", "wellhead_north", "wellhead_east"))
        if (confirmed.get(key) != null) sourceReference.put(key, confirmed.get(key));
      payload.put("reference", sourceReference);
      payload.put("confirmed_engineering", confirmed);
    }
    String kind = required(body, "kind", 16), mode = text(body, "importMode", "FULL");
    if (!Set.of("ACTUAL", "DESIGN").contains(kind)
        || !Set.of("FULL", "INCREMENTAL", "RESURVEY", "RESURVEY_APPEND").contains(mode))
      throw new IllegalArgumentException("轨道类型或导入方式无效");
    if("DESIGN".equals(kind)){
      var sources=db.queryForList("SELECT metadata_json FROM "+FileSql.SOURCES+" drilling_file_source WHERE source_id=?",entry.get("source_id"));
      if(!sources.isEmpty()){
        var tables=obj(obj(sources.get(0).get("metadata_json")).get("engineering_tables"));var merged=new TreeMap<Double,Map<String,Object>>();
        boolean selectedDesign=obj(tables.get("locators")).containsValue(payload.get("locator"));
        if(selectedDesign)for(String role:List.of("design_details","design_nodes"))if(tables.get(role) instanceof List<?> points)for(Object item:points){var point=obj(item);if(point.get("md") instanceof Number number)merged.put(number.doubleValue(),point);}
        if(merged.size()>=2)payload.put("rows",new ArrayList<>(merged.values()));
      }
    }
    Long bid = id(body.get("wellboreId"));
    bore(wellGroupId, bid);
    var reference = obj(payload.get("reference"));
    reference.putAll(obj(body.get("reference")));
    payload.put("reference", reference);
    payload.put("kind", kind);
    if ("ACTUAL".equals(kind) && "FULL".equals(mode) && body.get("wellheadStation") instanceof Map<?,?> wellhead) {
      payload.put("wellhead_station", obj(wellhead));
    }
    payload.put("policy", obj(body.get("policy")));
    payload.put("revision_type", mode);
    payload.put("replace_from_md", body.get("replaceFromMd"));
    payload.put("replace_to_md", body.get("replaceToMd"));
    Long parent = id(body.get("parentVersionId"));
    if (parent != null) {
      var pv = version(wellGroupId, parent);
      if (!bid.equals(id(pv.get("wellbore_id"))) || !kind.equals(pv.get("trajectory_kind")))
        throw new IllegalArgumentException("父版本必须属于同一井眼和轨道类型");
      if (!"FULL".equals(mode)) {
        payload.put("existing", pv.get("stations"));
        payload.put("parent_reference", pv.get("reference"));
      }
    }
    if (!"FULL".equals(mode) && parent == null)
      throw new IllegalArgumentException("增量/复测导入必须明确父版本");
    if (Set.of("RESURVEY","RESURVEY_APPEND").contains(mode) && !"ACTUAL".equals(kind))
      throw new IllegalArgumentException("复测修订只适用于实钻数据");
    return payload;
  }

  @PostMapping("/extractions/{extractionId}/preview")
  @RequiresPermissions("drilling:well:survey:import")
  public Map<String, Object> preview(
      @PathVariable Long wellGroupId,
      @PathVariable Long extractionId,
      @RequestBody Map<String, Object> body) {
    write(wellGroupId);
    return engine.json("/source/preview", previewPayload(wellGroupId, extractionId, body));
  }

  @PostMapping("/extractions/{extractionId}/commit")
  @RequiresPermissions("drilling:well:survey:import")
  @Transactional(isolation = org.springframework.transaction.annotation.Isolation.READ_COMMITTED)
  public Map<String, Object> commit(
      @PathVariable Long wellGroupId,
      @PathVariable Long extractionId,
      @RequestBody Map<String, Object> body) {
    return commitFromSource(wellGroupId,wellGroupId,extractionId,body);
  }

  private Map<String,Object> commitFromSource(Long wellGroupId,Long sourceWellGroupId,Long extractionId,Map<String,Object> body){
    // Block imports keep the original in its staging group until publication
    // succeeds. Check source access and destination writes independently.
    write(wellGroupId);
    Long bid = id(body.get("wellboreId"));
    writeBore(wellGroupId, bid);
    var b = bore(wellGroupId, bid);
    Long well = id(b.get("well_id"));
    trajectories.lockWell(well);
    String kind = required(body, "kind", 16), mode = text(body, "importMode", "FULL");
    Long parent = id(body.get("parentVersionId"));
    var payload = previewPayload(wellGroupId, sourceWellGroupId, extractionId, body);
    String note = text(body, "note", "").trim();
    if (note.length() > 500) throw new IllegalArgumentException("修订说明最长500字");
    if (Set.of("RESURVEY","RESURVEY_APPEND").contains(mode) && note.isBlank())
      throw new IllegalArgumentException("复测修订必须填写修订原因");
    // Explicit activation and source prototype state are decided by the
    // review; saving a branch must not implicitly replace the current head.
    boolean activate = !Boolean.FALSE.equals(body.get("activate"));
    Long previous = trajectories.head(bid, kind);
    if (activate && !"FULL".equals(mode) && !Objects.equals(parent, previous))
      throw new org.springframework.web.server.ResponseStatusException(
          org.springframework.http.HttpStatus.CONFLICT, "当前版本已变化，请重新选择父版本或保存为非当前分支");
    if (activate
        && body.containsKey("expectedCurrentVersionId")
        && !Objects.equals(previous, id(body.get("expectedCurrentVersionId"))))
      throw new org.springframework.web.server.ResponseStatusException(
          org.springframework.http.HttpStatus.CONFLICT, "当前版本已变化，请刷新预览后再保存");
    // Publication consumes canonical stations; the display table is built
    // on demand by the separate preview/read endpoints.
    payload.put("include_table",false);
    var calculated = engine.json("/source/preview", payload);
    if (Boolean.TRUE.equals(calculated.get("has_error")))
      throw new IllegalArgumentException("存在冲突或非法点，请处理后提交");
    var stations = (List<Map<String, Object>>) calculated.get("stations");
    if (stations == null || stations.size() < 2) throw new IllegalArgumentException("至少需要两个有效测点");
    var entry = extraction(sourceWellGroupId, extractionId);
    var review = sourceReview(id(entry.get("source_well_group_id")), id(entry.get("source_id")));
    if (!"CONFIRMED".equalsIgnoreCase(Objects.toString(review.get("status"), "")))
      throw new IllegalArgumentException("来源资料的自动解析结果尚未完成工程人员确认，不能生成轨迹版本");
    var ref = obj(calculated.get("normalized_reference"));
    ref.put("engineering_table_role","FULL".equals(mode)?"SOURCE":"surveyData");
    var structured=db.queryForList("SELECT metadata_json FROM "+FileSql.SOURCES+" drilling_file_source WHERE source_id=?",entry.get("source_id"));
    if(!structured.isEmpty()){
      var tables=obj(obj(structured.get(0).get("metadata_json")).get("engineering_tables"));
      ref.put("source_engineering_basic",tables.getOrDefault("basic",Map.of()));
      if("DESIGN".equals(kind))ref.put("design_targets",tables.getOrDefault("targets",List.of()));
      if(tables.get("design_nodes") instanceof List<?> nodes&&!nodes.isEmpty()){ref.put("design_nodes",nodes);ref.put("design_nodes_are_offsets",SourceCoordinateSemantics.offsets(obj(payload.get("reference")),JSON.toJSONString(payload.get("headers"))));}
      if("DESIGN".equals(kind)){
        ref.put("design_details",stations);ref.put("design_details_are_offsets",false);
        ref.put("engineering_locators",tables.getOrDefault("locators",Map.of()));
        ref.put("design_business_version",true);
      }
    }
    // Survey Program is stored as a parsed source section. Keep the original
    // interval records with the immutable trajectory version so the planner
    // can display the same program that was confirmed during import.
    var programSections=db.queryForList("SELECT payload_json FROM "+FileSql.SECTIONS+" drilling_import_section WHERE section_id=(SELECT s.section_id FROM "+FileSql.SECTIONS+" s JOIN "+FileSql.MANIFEST+" p ON p.parse_id=s.parse_id WHERE p.source_id=? AND s.semantic_type='TOOL_PROGRAM' ORDER BY s.section_order,s.section_id LIMIT 1)",entry.get("source_id"));
    if(!ref.containsKey("survey_tool_program")&&!programSections.isEmpty()){
      var programPayload=obj(programSections.get(0).get("payload_json"));
      if(programPayload.get("records") instanceof List<?> records&&!records.isEmpty())ref.put("survey_tool_program",records);
    }

    var profile=obj(ref.get("uncertainty"));
    if(Objects.toString(obj(ref.get("survey_tool")).get("name"),"").isBlank()&&!Boolean.TRUE.equals(body.get("automaticPublication")))throw new IllegalArgumentException("请填写本版本的测斜工具名称");
    if(!Boolean.TRUE.equals(profile.get("confirmed")) || profile.get("settings")==null || profile.get("model_version")==null)
      throw new IllegalArgumentException("请在导入窗口核对并确认本版本的坐标、测斜工具及误差参数");
    SurveyVersionMetadata.requireCommonModel(profile,DrillingAlgorithmDefaults.merged(engine.config(wellGroupId).get("algorithm_defaults_json")));
    profile.put("confirmed_by",ShiroUtils.getLoginName());
    profile.put("confirmed_at",java.time.Instant.now().toString());
    ref.put("uncertainty",profile);
    var canonical =
        stations.stream()
            .map(r -> {var point=new LinkedHashMap<String,Object>();for(String key:List.of("md","inclination","azimuth","north","east","tvd","source_covariance_nev_m2","source_tool_name"))if(r.get(key)!=null)point.put(key,r.get(key));return point;})
            .toList();
    var frame = new TreeMap<String, Object>();
    for (String key :
        List.of(
            "crs",
            "depth_datum",
            "depth_datum_elevation_m",
            "origin_north",
            "origin_east",
            "origin_tvd",
            "coordinate_system_text",
            "coordinate_datum_name",
            "basin",
            "structural_position",
            "oilfield",
            "development_block",
            "administrative_location",
            "ground_elevation_m",
            "kelly_bushing_elevation_m",
            "latitude",
            "longitude",
            "formation")) frame.put(key, ref.get(key));
    frame.putAll(SurveyVersionMetadata.identity(ref));
    if("DESIGN".equals(kind))frame.put("design_nodes",ref.get("design_nodes"));
    String fingerprint = NativeEngineSupport.hash(SurveyVersionMetadata.canonical(List.of(canonical, frame)));
    Long duplicate = null;
    var prior =
        db.queryForList(
            "SELECT survey_version_id FROM drilling_trajectory_version WHERE wellbore_id=? AND"
                + " trajectory_kind=? AND content_sha256=?",
            bid,
            kind,
            fingerprint);
    if (!prior.isEmpty()) duplicate = id(prior.get(0).get("survey_version_id"));
    if (duplicate != null) {
      if(activate)trajectories.setHead(bid,kind,duplicate,well);
      db.update("UPDATE data_file SET file_status='ACTIVE' WHERE file_id=? AND (wellbore_id=? OR wellbore_id IS NULL) AND file_status='DRAFT'",entry.get("source_id"),bid);
      sourceContents.imported(extractionId,duplicate);
      engineeringLibrary.registerImportedTrajectory(wellGroupId,well,bid,duplicate,id(entry.get("source_id")),kind,
          Objects.toString(body.get("label"),""),Objects.toString(body.get("businessRevision"),""),
          Objects.toString(body.get("documentRole"),"TRAJECTORY_DATA"));
      logOperation(
          wellGroupId,
          "DUPLICATE_TRAJECTORY",
          Map.of("versionId", duplicate, "source", extractionId));
      var result = version(wellGroupId, duplicate);
      result.put("duplicate", true);
      return result;
    }
    int no = trajectories.nextSnapshotNumber(well);
    var config = engine.config(wellGroupId);
    double max = ((Number) stations.get(stations.size() - 1).get("md")).doubleValue();
    String label = text(body, "label", "").trim();
    if (label.isEmpty()) label=SourceImportPolicy.surveyLabel(ref,"");
    if (label.length() > 255) throw new IllegalArgumentException("版本名称最长255字");
    int trajectoryNumber=trajectories.nextNumber(bid,kind);
    if (label.isEmpty()) label = ("ACTUAL".equals(kind) ? "实钻" : "设计") + " v" + trajectoryNumber;
    db.update(
        "INSERT INTO"
            + " drilling_trajectory_version(well_id,version_no,parent_version_id,source_file_id,config_version,import_mode,source_format,max_md,is_current,quality_summary_json,config_snapshot_json,create_by)"
            + " VALUES(?,?,?,?,?,?,?,?, '0',?,?,?)",
        well,
        no,
        parent,
        entry.get("file_id"),
        config.get("config_version"),
        "RESURVEY".equals(mode) ? "REPLACE" : mode,
        entry.get("source_format"),
        max,
        JSON.toJSONString(calculated.get("issues")),
        JSON.toJSONString(config),
        ShiroUtils.getLoginName());
    Long v =
        db.queryForObject(
            "SELECT survey_version_id FROM drilling_trajectory_version WHERE well_id=? AND"
                + " version_no=?",
            Long.class,
            well,
            no);
    List<Object[]> batch = new ArrayList<>();
    for (var r : stations)
      batch.add(
          new Object[] {
            v,
            r.get("md"),
            r.get("inclination"),
            r.get("azimuth"),
            r.get("north"),
            r.get("east"),
            r.get("tvd"),
            r.get("dogleg"),
            r.get("curvature"),
            JSON.toJSONString(r)
          });
    DrillingRowInsert.insert(db,
        "INSERT INTO drilling_trajectory_station(survey_version_id,md,inclination,azimuth,north,east,tvd,dogleg,curvature,raw_json) VALUES",
        batch,"");
    String referenceStatus = referenceStatus(ref, stations);
    ref.put("reference_status", referenceStatus);
    ref.put("evaluation_eligibility", "READY".equals(referenceStatus) ? "ELIGIBLE" : "BLOCKED");
    ref.put("evaluation_message", referenceMessage(ref, referenceStatus));
    boolean ready = "READY".equals(referenceStatus);
    EngineeringBusinessStore.compactReference(db,v,parent,ref);
    db.update(
        "INSERT INTO"
            + " drilling_trajectory_version(survey_version_id,wellbore_id,trajectory_kind,trajectory_version_no,source_locator,content_sha256,reference_json,quality_status,label,revision_note)"
            + " VALUES(?,?,?,?,?,?,?,?,?,?) ON DUPLICATE KEY UPDATE wellbore_id=VALUES(wellbore_id),trajectory_kind=VALUES(trajectory_kind),trajectory_version_no=VALUES(trajectory_version_no),source_locator=VALUES(source_locator),content_sha256=VALUES(content_sha256),reference_json=VALUES(reference_json),quality_status=VALUES(quality_status),label=VALUES(label),revision_note=VALUES(revision_note)",
        v,
        bid,
        kind,
        trajectoryNumber,
        entry.get("locator"),
        fingerprint,
        JSON.toJSONString(ref),
        ready ? "READY" : "REFERENCE_REQUIRED",
        label,
        note);
    var summary = obj(calculated.get("downstream_recalculation"));
    summary.put("change_summary", calculated.get("change_summary"));
    summary.put("replacement_range", calculated.get("replacement_range"));
    db.update(
        "INSERT INTO"
            + " drilling_trajectory_revision(survey_version_id,revision_type,parent_version_id,changed_from_md,changed_to_md,summary_json)"
            + " VALUES(?,?,?,?,?,?)",
        v,
        mode,
        parent,
        calculated.get("incremental_from_md"),
        calculated.get("changed_to_md"),
        JSON.toJSONString(summary));
    if (activate) trajectories.setHead(bid, kind, v, well);
    db.update("UPDATE data_file SET file_status='ACTIVE' WHERE file_id=? AND (wellbore_id=? OR wellbore_id IS NULL) AND file_status='DRAFT'",entry.get("source_id"),bid);
    sourceContents.imported(extractionId,v);
    engineeringLibrary.registerImportedTrajectory(wellGroupId,well,bid,v,id(entry.get("source_id")),kind,label,
        Objects.toString(body.get("businessRevision"),""),Objects.toString(body.get("documentRole"),"TRAJECTORY_DATA"));
    if("ACTUAL".equals(kind)&&!structured.isEmpty())engineeringTables.importActualTargets(wellGroupId,bid,v,obj(structured.get(0).get("metadata_json")));
    for (Object item : (List<?>) calculated.getOrDefault("issues", List.of())) {
      var issue = obj(item);
      db.update(
          "INSERT INTO"
              + " drilling_data_quality_issue(well_group_id,well_id,survey_version_id,source_file_id,issue_type,severity,raw_json,create_by)"
              + " VALUES(?,?,?,?,?,?,?,?)",
          wellGroupId,
          well,
          v,
          entry.get("file_id"),
          issue.get("type"),
          issue.get("severity"),
          JSON.toJSONString(issue),
          ShiroUtils.getLoginName());
      db.update("UPDATE drilling_data_quality_issue SET wellbore_id=?,issue_message=?,issue_detail=?,processing_action=? WHERE issue_id=LAST_INSERT_ID()",bid,"数据异常："+Objects.toString(issue.get("type"),"解析校验"),Objects.toString(issue.get("message"),Objects.toString(issue.get("reason"),JSON.toJSONString(issue))),"轨迹计算器已按校验结果处理测点并记录此项；正式版本保留有效计算测点，未执行人工纠值");
    }
    var detail = new LinkedHashMap<String, Object>();
    detail.put("versionId", v);
    detail.put("kind", kind);
    detail.put("wellboreId", bid);
    detail.put("source", extractionId);
    detail.put("parentVersionId", parent);
    detail.put("revisionType", mode);
    detail.put("note", note);
    detail.put("activated", activate);
    detail.put("impact", summary);
    logOperation(wellGroupId, "COMMIT_TRAJECTORY", detail);
    return version(wellGroupId, v);
  }

  /** Correct a historical version's measuring program without re-importing or
   * rolling its stations back to an older source file. */
  @PostMapping("/versions/{versionId}/measurement-parameters")
  @RequiresPermissions("drilling:well:survey:import")
  @Transactional(isolation = org.springframework.transaction.annotation.Isolation.READ_COMMITTED)
  public Map<String,Object> reviseMeasurementParameters(@PathVariable Long wellGroupId,@PathVariable Long versionId,@RequestBody Map<String,Object> body) {
    write(wellGroupId);
    var original=version(wellGroupId,versionId);
    Long bid=id(original.get("wellbore_id")),well=id(original.get("well_id"));
    writeBore(wellGroupId,bid);trajectories.lockWell(well);
    String kind=original.get("trajectory_kind").toString();
    Long previous=trajectories.head(bid,kind);
    boolean activate=!Boolean.FALSE.equals(body.get("activate"));
    if(activate&&(!body.containsKey("expectedCurrentVersionId")||!Objects.equals(previous,id(body.get("expectedCurrentVersionId")))))
      throw new org.springframework.web.server.ResponseStatusException(org.springframework.http.HttpStatus.CONFLICT,"当前版本已变化，请刷新后重试");
    String note=required(body,"note",500);
    var tool=obj(body.get("surveyTool"));
    if(Objects.toString(tool.get("name"),"").isBlank())throw new IllegalArgumentException("请填写测斜工具名称");
    var profile=obj(body.get("uncertainty"));
    if(!Boolean.TRUE.equals(profile.get("confirmed")))throw new IllegalArgumentException("请核对并确认本版本全井段的测斜工具及误差参数");
    var defaults=DrillingAlgorithmDefaults.merged(engine.config(wellGroupId).get("algorithm_defaults_json"));
    SurveyVersionMetadata.requireCommonModel(profile,defaults);
    var ref=obj(original.get("reference"));ref.put("survey_tool",tool);ref.put("uncertainty",profile);
    for(var entry:obj(body.get("reference")).entrySet()){
      if(!Set.of("meridian_convergence","magnetic_declination").contains(entry.getKey()))throw new IllegalArgumentException("测量参数不支持修改该参考字段");
      if(entry.getValue()==null)continue;
      if(!(entry.getValue() instanceof Number n)||!Double.isFinite(n.doubleValue())||Math.abs(n.doubleValue())>180)throw new IllegalArgumentException("方位改正参数必须在 -180～180 度范围内");
      ref.put(entry.getKey(),entry.getValue());
    }
    var effective=SurveyVersionMetadata.uncertainty(ref,defaults);
    var model=new LinkedHashMap<String,Object>(NativeEngineSupport.modelPayload(defaults));
    model.put("model_version",effective.get("model_version"));model.put("settings",effective.get("settings"));
    engine.json("/engine/validate",Map.of("error_model",model));
    if(SurveyVersionMetadata.canonical(SurveyVersionMetadata.identity(obj(original.get("reference")))).equals(SurveyVersionMetadata.canonical(SurveyVersionMetadata.identity(ref)))) {
      original.put("duplicate",true);return original;
    }
    String fingerprint=NativeEngineSupport.hash(versionId+":"+SurveyVersionMetadata.canonical(SurveyVersionMetadata.identity(ref)));
    var duplicates=db.queryForList("SELECT survey_version_id FROM drilling_trajectory_version WHERE wellbore_id=? AND trajectory_kind=? AND content_sha256=?",bid,kind,fingerprint);
    if(!duplicates.isEmpty()) {
      Long existing=id(duplicates.get(0).get("survey_version_id"));
      if(activate)trajectories.setHead(bid,kind,existing,well);
      var duplicate=version(wellGroupId,existing);duplicate.put("duplicate",true);return duplicate;
    }
    profile.put("confirmed_by",ShiroUtils.getLoginName());profile.put("confirmed_at",java.time.Instant.now().toString());
    int number=trajectories.nextSnapshotNumber(well);
    int trajectoryNumber=trajectories.nextNumber(bid,kind);
    db.update("INSERT INTO drilling_trajectory_version(well_id,version_no,parent_version_id,source_file_id,config_version,import_mode,source_format,max_md,is_current,quality_summary_json,config_snapshot_json,create_by) "
        + "SELECT well_id,?,?,source_file_id,config_version,'FULL',source_format,max_md,'0',quality_summary_json,config_snapshot_json,? FROM drilling_trajectory_version WHERE survey_version_id=?",number,versionId,ShiroUtils.getLoginName(),versionId);
    Long created=db.queryForObject("SELECT survey_version_id FROM drilling_trajectory_version WHERE well_id=? AND version_no=?",Long.class,well,number);
    db.update("INSERT INTO drilling_trajectory_station(survey_version_id,md,inclination,azimuth,north,east,tvd,dogleg,curvature,raw_json) SELECT ?,md,inclination,azimuth,north,east,tvd,dogleg,curvature,raw_json FROM drilling_trajectory_station WHERE survey_version_id=?",created,versionId);
    EngineeringBusinessStore.compactReference(db,created,versionId,ref);
    db.update("INSERT INTO drilling_trajectory_version(survey_version_id,wellbore_id,trajectory_kind,trajectory_version_no,source_locator,content_sha256,reference_json,quality_status,label,revision_note) VALUES(?,?,?,?,?,?,?,?,?,?) ON DUPLICATE KEY UPDATE wellbore_id=VALUES(wellbore_id),trajectory_kind=VALUES(trajectory_kind),trajectory_version_no=VALUES(trajectory_version_no),source_locator=VALUES(source_locator),content_sha256=VALUES(content_sha256),reference_json=VALUES(reference_json),quality_status=VALUES(quality_status),label=VALUES(label),revision_note=VALUES(revision_note)",
        created,bid,kind,trajectoryNumber,original.get("source_locator"),fingerprint,JSON.toJSONString(ref),original.get("quality_status"),"测量参数修订 v"+trajectoryNumber,note);
    var stations=(List<Map<String,Object>>)original.get("stations");
    Object from=stations.isEmpty()?0:stations.get(0).get("md"),to=original.get("max_md");
    db.update("INSERT INTO drilling_trajectory_revision(survey_version_id,revision_type,parent_version_id,changed_from_md,changed_to_md,summary_json) VALUES(?,'FULL',?,?,?,?)",
        created,versionId,from,to,JSON.toJSONString(Map.of("revision_scope","MEASUREMENT_PARAMETERS","geometry_changed",false,"covariance_recalculation_from_md",from)));
    if(db.queryForObject("SELECT source_file_id FROM drilling_trajectory_version WHERE survey_version_id=?",Long.class,versionId)==null)TrajectoryProvenance.confirmedEdit(db,created,versionId,ShiroUtils.getLoginName());
    if(activate)trajectories.setHead(bid,kind,created,well);
    var sources=db.queryForList("SELECT source_id FROM "+FileSql.SOURCES+" drilling_file_source WHERE file_id=? ORDER BY source_id DESC LIMIT 1",original.get("source_file_id"));
    if(!sources.isEmpty())engineeringLibrary.registerImportedTrajectory(wellGroupId,well,bid,created,id(sources.get(0).get("source_id")),kind,"测量参数修订 v"+trajectoryNumber,"","TRAJECTORY_DATA");
    logOperation(wellGroupId,"REVISE_MEASUREMENT_PARAMETERS",Map.of("versionId",created,"parentVersionId",versionId,"before",SurveyVersionMetadata.identity(obj(original.get("reference"))),"after",SurveyVersionMetadata.identity(ref),"note",note));
    return version(wellGroupId,created);
  }

  /** Save a manually edited DESIGN or (while drilling) ACTUAL table as a new immutable version. */
  @PostMapping("/versions/{versionId}/stations")
  @RequiresPermissions("drilling:well:survey:import")
  @Transactional(isolation = org.springframework.transaction.annotation.Isolation.READ_COMMITTED)
  public Map<String,Object> saveDesignStations(@PathVariable Long wellGroupId,@PathVariable Long versionId,@RequestBody Map<String,Object> body) {
    write(wellGroupId);
    var original=version(wellGroupId,versionId);
    String kind=Objects.toString(original.get("trajectory_kind"),"");
    if (!Set.of("DESIGN","ACTUAL").contains(kind)) throw new IllegalArgumentException("轨迹类别不支持编辑");
    Long bid=id(original.get("wellbore_id")), well=id(original.get("well_id"));
    writeBore(wellGroupId,bid); trajectories.lockWell(well);
    String engineeringStatus=db.queryForObject("SELECT engineering_status FROM drilling_wellbore WHERE wellbore_id=?",String.class,bid);
    if ("ACTUAL".equals(kind) && !Set.of("DRILLING","SUSPENDED").contains(engineeringStatus))
      throw new IllegalArgumentException("只有正在钻进的井眼可以修改实测测斜数据");
    if ("DESIGN".equals(kind) && !Set.of("UNPLANNED","PLANNED","DRILLING","SUSPENDED").contains(engineeringStatus))
      throw new IllegalArgumentException("当前施工状态不允许修改设计轨道数据");
    Long expected=id(body.get("expectedCurrentVersionId"));
    if(expected!=null&&!Objects.equals(expected,trajectories.head(bid,kind)))throw new org.springframework.web.server.ResponseStatusException(org.springframework.http.HttpStatus.CONFLICT,"当前轨迹版本已变更，请刷新后修改");
    Object value=body.get("stations");
    if (!(value instanceof List<?> raw) || raw.size()<2) throw new IllegalArgumentException("设计轨道至少需要两个节点");
    var stations=new ArrayList<Map<String,Object>>(); double previous=-1d;
    for (Object item:raw) {
      Map<String,Object> row=obj(item);
      double md=finite(row.get("md"),"MD"), inc=finite(row.get("inclination"),"井斜"), azi=finite(row.get("azimuth"),"方位");
      if (md<0 || md<=previous) throw new IllegalArgumentException("节点 MD 必须严格递增");
      if (inc<0 || inc>180) throw new IllegalArgumentException("井斜必须在 0～180°");
      if (!Double.isFinite(azi)) throw new IllegalArgumentException("方位必须为有效数值");
      Map<String,Object> normalized=new LinkedHashMap<>(); normalized.put("md",md); normalized.put("inclination",inc); normalized.put("azimuth",azi);
      for (String key:List.of("north","east","tvd","dogleg","curvature")) if(row.get(key)!=null&&!Objects.toString(row.get(key),"").isBlank()) normalized.put(key,finite(row.get(key),key));
      if(!normalized.containsKey("north")||!normalized.containsKey("east")||!normalized.containsKey("tvd")) {
        throw new IllegalArgumentException("节点必须填写 N、E、TVD");
      }
      for(String key:List.of("closure_distance","closure_azimuth","horizontal_length","apparent_horizontal_length"))if(row.get(key)!=null)normalized.put(key,finite(row.get(key),key));
      normalized.put("remark",Objects.toString(row.get("remark"),""));
      if(Boolean.TRUE.equals(row.get("is_key_node")))normalized.put("is_key_node",true);
      stations.add(normalized); previous=md;
    }
    for(int i=1;i<stations.size();i++){
      var a=stations.get(i-1);var z=stations.get(i);double chord2=0;
      for(String axis:List.of("north","east","tvd")){double delta=finite(z.get(axis),axis)-finite(a.get(axis),axis);chord2+=delta*delta;}
      double length=finite(z.get("md"),"井深")-finite(a.get("md"),"井深");
      if(Math.sqrt(chord2)>length+.1)throw new IllegalArgumentException("井深 "+a.get("md")+"～"+z.get("md")+" m 的节点间距超过段长，请核对坐标和井深");
    }
    var calculation=new LinkedHashMap<String,Object>();calculation.put("stations",stations);calculation.put("canonical_coordinates",true);
    var measures=(List<Map<String,Object>>)engine.json("/survey/calculate",calculation).get("stations");
    for(int i=0;i<stations.size();i++){stations.get(i).put("dogleg",measures.get(i).get("dogleg"));stations.get(i).put("curvature",measures.get(i).get("curvature"));}
    var reference=obj(original.get("reference"));
    String tableRole=text(body,"tableRole","surveyData");reference.put("engineering_table_role",tableRole);
    if("DESIGN".equals(kind)){
      var data=engineeringTables.data(wellGroupId,bid,versionId);
      var before="designNodes".equals(tableRole)?data.get("design_nodes"):data.get("design_details");
      if(Set.of("DRILLING","SUSPENDED").contains(engineeringStatus)&&before instanceof List<?> locked){
        double drilled=((Number)data.get("drilled_md")).doubleValue();
        double n0=Objects.requireNonNullElse(numberOrNull(reference.get("wellhead_north")),Objects.requireNonNullElse(numberOrNull(reference.get("origin_north")),0d));
        double e0=Objects.requireNonNullElse(numberOrNull(reference.get("wellhead_east")),Objects.requireNonNullElse(numberOrNull(reference.get("origin_east")),0d));
        for(Object item:locked){var old=obj(item);double md=finite(old.get("md"),"井深");if(md>drilled)continue;Map<String,Object> same=null;for(var candidate:stations)if(Math.abs(finite(candidate.get("md"),"井深")-md)<1e-6){same=candidate;break;}
          if(same==null)throw new IllegalArgumentException("已钻井段的设计点不能删除");
          for(String key:List.of("inclination","azimuth","tvd","north","east")){if(old.get(key)==null)continue;boolean offsets="designNodes".equals(tableRole)?!Boolean.FALSE.equals(data.get("nodes_are_offsets")):Boolean.TRUE.equals(data.get("details_are_offsets"));double target=finite(old.get(key),key)+(offsets?("north".equals(key)?n0:"east".equals(key)?e0:0):0);if(Math.abs(finite(same.get(key),key)-target)>.002)throw new IllegalArgumentException("已钻井段的设计点不能修改");}
        }
      }
      if("designNodes".equals(tableRole)){
        reference.put("design_nodes",new ArrayList<>(stations));reference.put("design_nodes_are_offsets",false);
        var sample=new LinkedHashMap<String,Object>();sample.put("stations",stations);sample.put("canonical_coordinates",true);sample.put("step",10);sample.put("key_mds",stations.stream().map(p->p.get("md")).toList());
        stations=new ArrayList<>((List<Map<String,Object>>)engine.json("/survey/sample",sample).get("stations"));
      }else if(data.get("design_nodes") instanceof List<?> nodes&&!nodes.isEmpty()){
        var sample=new LinkedHashMap<String,Object>();sample.put("stations",stations);sample.put("canonical_coordinates",true);sample.put("step",Math.max(10,((Number)stations.get(stations.size()-1).get("md")).doubleValue()+1));sample.put("key_mds",nodes.stream().map(n->obj(n).get("md")).toList());
        var sampled=(List<Map<String,Object>>)engine.json("/survey/sample",sample).get("stations");var revisedNodes=new ArrayList<Map<String,Object>>();
        for(Object item:nodes){var old=obj(item);for(var point:sampled)if(Math.abs(finite(point.get("md"),"井深")-finite(old.get("md"),"井深"))<1e-6){var copy=new LinkedHashMap<String,Object>(old);copy.putAll(point);revisedNodes.add(copy);break;}}
        reference.put("design_nodes",revisedNodes);reference.put("design_nodes_are_offsets",false);
      }
      reference.put("design_details",new ArrayList<>(stations));reference.put("design_details_are_offsets",false);reference.put("design_business_version",true);
    }
    calculation.put("stations",stations);measures=(List<Map<String,Object>>)engine.json("/survey/calculate",calculation).get("stations");
    for(int i=0;i<stations.size();i++){stations.get(i).put("dogleg",measures.get(i).get("dogleg"));stations.get(i).put("curvature",measures.get(i).get("curvature"));}
    String revisionType="DESIGN".equals(kind)?"DESIGN_NODE_EDIT":"ACTUAL_TABLE_EDIT";
    String fingerprint=NativeEngineSupport.hash(SurveyVersionMetadata.canonical(List.of(stations,SurveyVersionMetadata.identity(reference),revisionType,reference.getOrDefault("design_nodes",List.of()))));
    var duplicate=db.queryForList("SELECT survey_version_id FROM drilling_trajectory_version WHERE wellbore_id=? AND trajectory_kind=? AND content_sha256=?",bid,kind,fingerprint);
    if(!duplicate.isEmpty()){Long existing=id(duplicate.get(0).get("survey_version_id"));trajectories.setHead(bid,kind,existing,well);return version(wellGroupId,existing);}
    int snapshot=trajectories.nextSnapshotNumber(well), trajectoryNumber=trajectories.nextNumber(bid,kind);
    var config=engine.config(wellGroupId); double max=((Number)stations.get(stations.size()-1).get("md")).doubleValue();
    String note=text(body,"note",""); if(note.length()>500)throw new IllegalArgumentException("修订说明最长500字");
    db.update("INSERT INTO drilling_trajectory_version(well_id,version_no,parent_version_id,source_file_id,config_version,import_mode,source_format,max_md,is_current,quality_summary_json,config_snapshot_json,create_by) SELECT well_id,?,?,source_file_id,config_version,'FULL',source_format,?,'0',quality_summary_json,config_snapshot_json,? FROM drilling_trajectory_version WHERE survey_version_id=?",snapshot,versionId,max,ShiroUtils.getLoginName(),versionId);
    Long created=db.queryForObject("SELECT survey_version_id FROM drilling_trajectory_version WHERE well_id=? AND version_no=?",Long.class,well,snapshot);
    var batch=new ArrayList<Object[]>(); for(var row:stations)batch.add(new Object[]{created,row.get("md"),row.get("inclination"),row.get("azimuth"),row.get("north"),row.get("east"),row.get("tvd"),row.get("dogleg"),row.get("curvature"),JSON.toJSONString(row)});
    db.batchUpdate("INSERT INTO drilling_trajectory_station(survey_version_id,md,inclination,azimuth,north,east,tvd,dogleg,curvature,raw_json) VALUES(?,?,?,?,?,?,?,?,?,?)",batch);
    EngineeringBusinessStore.compactReference(db,created,versionId,reference);
    db.update("INSERT INTO drilling_trajectory_version(survey_version_id,wellbore_id,trajectory_kind,trajectory_version_no,source_locator,content_sha256,reference_json,quality_status,label,revision_note) VALUES(?,?,?,?,?,?,?,?,?,?) ON DUPLICATE KEY UPDATE wellbore_id=VALUES(wellbore_id),trajectory_kind=VALUES(trajectory_kind),trajectory_version_no=VALUES(trajectory_version_no),source_locator=VALUES(source_locator),content_sha256=VALUES(content_sha256),reference_json=VALUES(reference_json),quality_status=VALUES(quality_status),label=VALUES(label),revision_note=VALUES(revision_note)",created,bid,kind,trajectoryNumber,original.get("source_locator"),fingerprint,JSON.toJSONString(reference),original.get("quality_status"),("DESIGN".equals(kind)?"设计轨道编辑 v":"实测测斜编辑 v")+trajectoryNumber,note);
    db.update("INSERT INTO drilling_trajectory_revision(survey_version_id,revision_type,parent_version_id,changed_from_md,changed_to_md,summary_json) VALUES(?,'FULL',?,?,?,?)",created,versionId,stations.get(0).get("md"),max,JSON.toJSONString(Map.of("revision_scope",revisionType,"station_count",stations.size())));
    trajectories.setHead(bid,kind,created,well);
    if(db.queryForObject("SELECT source_file_id FROM drilling_trajectory_version WHERE survey_version_id=?",Long.class,versionId)==null)TrajectoryProvenance.confirmedEdit(db,created,versionId,ShiroUtils.getLoginName());
    logOperation(wellGroupId,"EDIT_TRAJECTORY_TABLE",Map.of("versionId",created,"parentVersionId",versionId,"trajectoryKind",kind,"stationCount",stations.size()));
    return version(wellGroupId,created);
  }

  private static double finite(Object value,String label){
    try { double number=value instanceof Number n?n.doubleValue():Double.parseDouble(Objects.toString(value,"")); if(!Double.isFinite(number))throw new NumberFormatException(); return number; }
    catch(Exception e){throw new IllegalArgumentException(label+"必须为有效数值");}
  }

  private Map<String,Object> lockPlan(Long wellGroupId,Long planId){
    var rows=db.queryForList("SELECT p.*,t.wellbore_id FROM trajectory_plan p JOIN drilling_trajectory_version t ON t.survey_version_id=p.current_survey_version_id WHERE p.plan_id=? AND p.well_group_id=? FOR UPDATE",planId,wellGroupId);
    if(rows.isEmpty())throw new org.springframework.web.server.ResponseStatusException(org.springframework.http.HttpStatus.NOT_FOUND,"再规划方案已不存在或不属于当前井场，请刷新方案历史");
    return rows.get(0);
  }

  @PutMapping("/plans/{planId}/name")
  @RequiresPermissions("drilling:well:survey:import") @Transactional
  public Map<String,Object> renamePlan(@PathVariable Long wellGroupId,@PathVariable Long planId,@RequestBody Map<String,Object> body){
    write(wellGroupId);String name=required(body,"name",128);
    var plan=lockPlan(wellGroupId,planId);
    writeBore(wellGroupId,id(plan.get("wellbore_id")));
    db.update("UPDATE trajectory_plan SET result_json=JSON_SET(COALESCE(result_json,JSON_OBJECT()),'$.design_name',?) WHERE plan_id=?",name,planId);
    db.update("UPDATE drilling_trajectory_version SET label=? WHERE wellbore_id=? AND JSON_EXTRACT(reference_json,'$.source_plan_id')=?",name,plan.get("wellbore_id"),planId);
    logOperation(wellGroupId,"RENAME_DESIGN_PLAN",Map.of("planId",planId,"name",name));return Map.of("name",name);
  }

  @PostMapping("/plans/{planId}/publish-design")
  @RequiresPermissions("drilling:well:survey:import")
  @Transactional(isolation=org.springframework.transaction.annotation.Isolation.READ_COMMITTED)
  public Map<String,Object> publishPlan(@PathVariable Long wellGroupId,@PathVariable Long planId,@RequestBody Map<String,Object> body){
    write(wellGroupId);
    var plan=lockPlan(wellGroupId,planId);
    Long bid=id(plan.get("wellbore_id")),well=id(plan.get("well_id"));writeBore(wellGroupId,bid);trajectories.lockWell(well);
    if(!Set.of("UNPLANNED","PLANNED","DRILLING","SUSPENDED").contains(db.queryForObject("SELECT engineering_status FROM drilling_wellbore WHERE wellbore_id=?",String.class,bid)))throw new IllegalArgumentException("当前井眼施工状态不支持发布设计方案");
    var already=db.queryForList("SELECT survey_version_id FROM drilling_trajectory_version WHERE wellbore_id=? AND trajectory_kind='DESIGN' AND JSON_EXTRACT(reference_json,'$.source_plan_id')=?",bid,planId);
    if(!already.isEmpty())return version(wellGroupId,id(already.get(0).get("survey_version_id")));
    Long current=trajectories.head(bid,"DESIGN"),expected=id(body.get("expectedDesignVersionId"));
    if(!Objects.equals(current,expected))throw new org.springframework.web.server.ResponseStatusException(org.springframework.http.HttpStatus.CONFLICT,"设计版本已变更，请刷新后确认");
    Long sourceVersion=id(plan.get("current_survey_version_id"));var original=version(wellGroupId,sourceVersion);
    if(!Objects.equals(sourceVersion,trajectories.head(bid,Objects.toString(original.get("trajectory_kind")))))throw new org.springframework.web.server.ResponseStatusException(org.springframework.http.HttpStatus.CONFLICT,"计算所用轨迹版本已更新，请重新计算");
    var output=obj(plan.get("result_json"));
    if(!Set.of("SUCCESS","FEASIBLE_NOT_CONVERGED").contains(Objects.toString(plan.get("status")))||!Boolean.TRUE.equals(output.get("feasible_solution"))||(output.get("constraint_violations") instanceof List<?> violations&&!violations.isEmpty()))throw new IllegalArgumentException("此计算结果未通过约束检查，不能发布为设计方案");
    if(Boolean.FALSE.equals(output.get("input_is_current"))||"OUTDATED".equals(output.get("activation_state")))throw new IllegalArgumentException("此计算结果的输入已过期，请重新计算");
    var snapshots=db.queryForList("SELECT config_json FROM drilling_task_run WHERE task_type='REPLANNING' AND source_id=? AND well_group_id=?",planId,wellGroupId);
    if(snapshots.isEmpty())throw new IllegalArgumentException("此历史方案缺少计算时的工程配置，请重新计算后保存");
    {
      var config=obj(snapshots.get(0).get("config_json"));
      if(config.isEmpty())throw new IllegalArgumentException("此历史方案缺少计算时的工程配置，请重新计算后保存");
      var savedDefaults=config.containsKey("defaults")?obj(config.get("defaults")):DrillingAlgorithmDefaults.merged(config.get("algorithm_defaults_json"));
      if(!EngineeringComputationConfig.matches(savedDefaults,DrillingAlgorithmDefaults.merged(engine.config(wellGroupId).get("algorithm_defaults_json")),"REPLANNING"))throw new org.springframework.web.server.ResponseStatusException(org.springframework.http.HttpStatus.CONFLICT,"工程计算参数已更新，请重新计算后保存");
    }
    var constraints=obj(plan.get("constraint_json"));
    for(var link:AutomationInputs.rows(constraints.get("input_versions"))){
      Long linkedBore=id(link.get("wellbore_id")),linkedVersion=id(link.get("survey_version_id"));
      String kind=Objects.toString(link.get("trajectory_kind"),"");
      if(linkedBore!=null&&linkedVersion!=null&&Set.of("ACTUAL","DESIGN").contains(kind)&&!Objects.equals(linkedVersion,trajectories.head(linkedBore,kind)))
        throw new org.springframework.web.server.ResponseStatusException(org.springframework.http.HttpStatus.CONFLICT,"计算所用本井或邻井轨迹已更新，请重新计算");
    }
    var points=AutomationInputs.rows(output.get("trajectory"));if(points.size()<2)throw new IllegalArgumentException("此计算结果缺少有效轨迹");
    var reference=obj(original.get("reference"));var rows=new ArrayList<Map<String,Object>>();double from=finite(points.get(0).get("md"),"规划起点MD");
    for(var old:AutomationInputs.rows(original.get("stations")))if(finite(old.get("md"),"MD")<from-1e-6)rows.add(new LinkedHashMap<>(old));
    rows.addAll(points);double previous=-1;
    for(var row:rows){double md=finite(row.get("md"),"MD");if(md<=previous)throw new IllegalArgumentException("计算结果MD未严格递增");for(String key:List.of("inclination","azimuth","north","east","tvd"))finite(row.get(key),key);previous=md;}
    if(Math.abs(finite(rows.get(0).get("md"),"MD"))>1e-6)throw new IllegalArgumentException("设计方案必须包含井口及完整井段");
    reference.put("source_plan_id",planId);reference.put("trajectory_kind","DESIGN");reference.put("source_phase","PLAN");reference.put("design_business_version",true);reference.put("design_details",rows);reference.put("design_details_are_offsets",false);reference.put("design_nodes",List.of());reference.put("design_nodes_are_offsets",false);
    int snapshot=trajectories.nextSnapshotNumber(well),number=trajectories.nextNumber(bid,"DESIGN");
    db.update("INSERT INTO drilling_trajectory_version(well_id,version_no,parent_version_id,source_file_id,config_version,import_mode,source_format,max_md,is_current,quality_summary_json,config_snapshot_json,create_by) SELECT well_id,?,?,source_file_id,config_version,'FULL','REPLANNING',?,'0',quality_summary_json,config_snapshot_json,? FROM drilling_trajectory_version WHERE survey_version_id=?",snapshot,current,previous,ShiroUtils.getLoginName(),sourceVersion);
    Long created=db.queryForObject("SELECT survey_version_id FROM drilling_trajectory_version WHERE well_id=? AND version_no=?",Long.class,well,snapshot);
    var batch=new ArrayList<Object[]>();for(var row:rows)batch.add(new Object[]{created,row.get("md"),row.get("inclination"),row.get("azimuth"),row.get("north"),row.get("east"),row.get("tvd"),row.get("dogleg"),row.get("curvature"),JSON.toJSONString(row)});
    db.batchUpdate("INSERT INTO drilling_trajectory_station(survey_version_id,md,inclination,azimuth,north,east,tvd,dogleg,curvature,raw_json) VALUES(?,?,?,?,?,?,?,?,?,?)",batch);
    String name=Objects.toString(output.getOrDefault("design_name","再规划设计方案 #"+planId));
    EngineeringBusinessStore.compactReference(db,created,current,reference);
    db.update("INSERT INTO drilling_trajectory_version(survey_version_id,wellbore_id,trajectory_kind,trajectory_version_no,content_sha256,reference_json,quality_status,label,revision_note) VALUES(?,?,'DESIGN',?,?,?,'READY',?,?) ON DUPLICATE KEY UPDATE wellbore_id=VALUES(wellbore_id),trajectory_kind=VALUES(trajectory_kind),trajectory_version_no=VALUES(trajectory_version_no),content_sha256=VALUES(content_sha256),reference_json=VALUES(reference_json),quality_status=VALUES(quality_status),label=VALUES(label),revision_note=VALUES(revision_note)",created,bid,number,NativeEngineSupport.hash(SurveyVersionMetadata.canonical(rows)),JSON.toJSONString(reference),name,"确认再规划任务 #"+planId);
    db.update("INSERT INTO drilling_trajectory_revision(survey_version_id,revision_type,parent_version_id,changed_from_md,changed_to_md,summary_json) VALUES(?,'FULL',?,?,?,?)",created,current,from,previous,JSON.toJSONString(Map.of("plan_id",planId,"station_count",rows.size())));
    trajectories.setHead(bid,"DESIGN",created,well);TrajectoryProvenance.confirmedEdit(db,created,sourceVersion,ShiroUtils.getLoginName());
    logOperation(wellGroupId,"PUBLISH_DESIGN_PLAN",Map.of("planId",planId,"versionId",created,"wellboreId",bid));return version(wellGroupId,created);
  }

  @GetMapping("/versions/{versionId}/compare")
  @RequiresPermissions("drilling:well:list")
  public Map<String, Object> compare(
      @PathVariable Long wellGroupId, @PathVariable Long versionId, @RequestParam Long otherId) {
    var a = version(wellGroupId, versionId);
    var b = version(wellGroupId, otherId);
    if (!a.get("wellbore_id").equals(b.get("wellbore_id"))
        || !a.get("trajectory_kind").equals(b.get("trajectory_kind")))
      throw new IllegalArgumentException("只能比较同一井眼和类型的版本");
    var old = new TreeMap<Double, Map<String, Object>>();
    var next = new TreeMap<Double, Map<String, Object>>();
    for (var r : (List<Map<String, Object>>) a.get("stations"))
      old.put(((Number) r.get("md")).doubleValue(), r);
    for (var r : (List<Map<String, Object>>) b.get("stations"))
      next.put(((Number) r.get("md")).doubleValue(), r);
    var depths = new TreeSet<Double>(old.keySet());
    depths.addAll(next.keySet());
    List<Map<String, Object>> changes = new ArrayList<>();
    for (double md : depths) {
      var x = old.get(md);
      var y = next.get(md);
      String type =
          x == null
              ? "ADDED"
              : y == null ? "REMOVED" : measurementsDiffer(x, y) ? "RESURVEY" : "UNCHANGED";
      if (!"UNCHANGED".equals(type)) {
        var row = new LinkedHashMap<String, Object>();
        row.put("md", md);
        row.put("change", type);
        row.put("before", x);
        row.put("after", y);
        changes.add(row);
      }
    }
    var result = new LinkedHashMap<String, Object>();
    result.put("fromVersion", versionId);
    result.put("toVersion", otherId);
    result.put("changes", changes);
    Double first = changes.isEmpty() ? null : ((Number) changes.get(0).get("md")).doubleValue();
    Double previous = first == null ? null : depths.lower(first);
    result.put("affected_from_md", previous == null ? first : previous);
    result.put("affected_to_md", first == null || next.isEmpty() ? null : next.lastKey());
    result.put("added", changes.stream().filter(r -> "ADDED".equals(r.get("change"))).count());
    result.put("removed", changes.stream().filter(r -> "REMOVED".equals(r.get("change"))).count());
    result.put(
        "resurvey", changes.stream().filter(r -> "RESURVEY".equals(r.get("change"))).count());
    return result;
  }

  private boolean measurementsDiffer(Map<String, Object> a, Map<String, Object> b) {
    double da =
        Math.abs(
                ((Number) a.get("azimuth")).doubleValue()
                    - ((Number) b.get("azimuth")).doubleValue())
            % 360;
    return Math.abs(
                ((Number) a.get("inclination")).doubleValue()
                    - ((Number) b.get("inclination")).doubleValue())
            > 0.0000005
        || Math.min(da, 360 - da) > 0.0000005;
  }

  @GetMapping("/workspace/{task}")
  @RequiresPermissions("drilling:wellGroup:view")
  public Map<String, Object> draft(@PathVariable Long wellGroupId, @PathVariable String task) {
    read(wellGroupId);
    var rows =
        db.queryForList(
            "SELECT title,payload_json,update_time FROM drilling_workspace_draft WHERE well_group_id=?"
                + " AND user_id=? AND task_type=?",
            wellGroupId,
            ShiroUtils.getUserId(),
            task);
    return rows.isEmpty() ? Map.of() : rows.get(0);
  }

  private String taskSettingsKey(Long wellGroupId,String task,Long wellboreId,String scene){
    if(!Set.of("anticollision","replanning","prediction").contains(task))throw new IllegalArgumentException("无效任务");
    if(wellboreId==null||db.queryForObject("SELECT COUNT(*) FROM drilling_well_group_wellbore WHERE well_group_id=? AND wellbore_id=?",Integer.class,wellGroupId,wellboreId)!=1)
      throw new IllegalArgumentException("井眼不属于所选井组");
    if(!Set.of("DEFAULT","PENDING","DEVIATION","COLLISION").contains(scene))throw new IllegalArgumentException("任务场景无效");
    String key="cfg:"+org.apache.commons.codec.digest.DigestUtils.sha256Hex(task+":"+wellboreId+":"+scene).substring(0,28);
    return key;
  }

  @GetMapping("/task-settings/{task}")
  @RequiresPermissions("drilling:wellGroup:view")
  public Map<String,Object> taskSettings(@PathVariable Long wellGroupId,@PathVariable String task,@RequestParam Long wellboreId,@RequestParam(defaultValue="DEFAULT") String scene){
    read(wellGroupId);String key=taskSettingsKey(wellGroupId,task,wellboreId,scene);
    var rows=db.queryForList("SELECT payload_json FROM drilling_workspace_draft WHERE well_group_id=? AND user_id=? AND task_type=?",wellGroupId,ShiroUtils.getUserId(),key);
    return rows.isEmpty()?Map.of():obj(rows.get(0).get("payload_json"));
  }

  @PutMapping("/task-settings/{task}")
  @RequiresPermissions("drilling:wellGroup:view")
  public void saveTaskSettings(@PathVariable Long wellGroupId,@PathVariable String task,@RequestParam Long wellboreId,@RequestParam(defaultValue="DEFAULT") String scene,@RequestBody Map<String,Object> settings){
    write(wellGroupId);String key=taskSettingsKey(wellGroupId,task,wellboreId,scene);
    if(JSON.toJSONBytes(settings).length>65536)throw new IllegalArgumentException("任务配置内容过大");
    if("replanning".equals(task)&&settings.get("form") instanceof Map<?,?> form)ReplanningScenarios.validateRateBounds(form,"");
    db.update("INSERT INTO drilling_workspace_draft(well_group_id,user_id,task_type,title,payload_json) VALUES(?,?,?,?,?) ON DUPLICATE KEY UPDATE payload_json=VALUES(payload_json),update_time=NOW()",wellGroupId,ShiroUtils.getUserId(),key,task,EngineeringConfigPatch.json(settings));
  }

  @PutMapping("/workspace/{task}")
  @RequiresPermissions("drilling:wellGroup:view")
  public void saveDraft(
      @PathVariable Long wellGroupId,
      @PathVariable String task,
      @RequestBody Map<String, Object> body) {
    write(wellGroupId);
    if (!Set.of("anticollision", "replanning", "prediction").contains(task))
      throw new IllegalArgumentException("无效任务");
    var previous=db.queryForList("SELECT payload_json FROM drilling_workspace_draft WHERE well_group_id=? AND user_id=? AND task_type=?",wellGroupId,ShiroUtils.getUserId(),task);
    var merged=WorkspaceDraftPayload.merge(previous.isEmpty()?null:previous.get(0).get("payload_json"),body.get("payload"));
    db.update(
        "INSERT INTO drilling_workspace_draft(well_group_id,user_id,task_type,title,payload_json)"
            + " VALUES(?,?,?,?,?) ON DUPLICATE KEY UPDATE"
            + " title=VALUES(title),payload_json=VALUES(payload_json),update_time=NOW()",
        wellGroupId,
        ShiroUtils.getUserId(),
        task,
        required(body, "title", 128),
        JSON.toJSONString(merged));
  }

  // Kept as one query so the MySQL regression executes the production CTE.
  static final String NEIGHBOR_CANDIDATES_SQL =
        """
        WITH available AS (
          SELECT tv.survey_version_id,tv.wellbore_id,tv.trajectory_kind,
            tv.trajectory_version_no AS version_no,tv.quality_status,
            sv.import_mode,sv.source_format,sv.quality_summary_json AS realtime_quality_summary,
            COALESCE(sr.status,'PENDING') AS source_review_status
          FROM drilling_trajectory_version tv
          JOIN drilling_trajectory_version sv ON sv.survey_version_id=tv.survey_version_id
          LEFT JOIN @@FILE_SQL_SOURCES@@ sd ON sd.source_id=(SELECT MAX(latest.source_id)
            FROM @@FILE_SQL_SOURCES@@ latest WHERE latest.file_id=sv.source_file_id)
          LEFT JOIN @@FILE_SQL_SOURCES@@ sr ON sr.source_id=sd.source_id
          WHERE tv.quality_status='READY'
        ), selected AS (
          SELECT b.wellbore_id,w.well_id,w.well_code,w.well_name,b.wellbore_code,b.wellbore_name,
            f.well_group_id,f.well_group_name,k.block_id,k.block_name,n.included AS selection_included,
            CASE WHEN av.survey_version_id IS NOT NULL THEN 1 ELSE 0 END has_actual,
            CASE WHEN n.version_policy='PINNED' AND pv.survey_version_id IS NOT NULL
              AND (av.survey_version_id IS NULL OR pv.trajectory_kind='ACTUAL') THEN 'PINNED'
              WHEN av.survey_version_id IS NOT NULL THEN 'CURRENT_ACTUAL' ELSE 'CURRENT_DESIGN' END version_policy,
            CASE WHEN n.version_policy='PINNED' AND pv.survey_version_id IS NOT NULL
              AND (av.survey_version_id IS NULL OR pv.trajectory_kind='ACTUAL') THEN pv.survey_version_id
              ELSE COALESCE(av.survey_version_id,dv.survey_version_id) END survey_version_id
          FROM drilling_well_group_wellbore x
          JOIN drilling_wellbore b ON b.wellbore_id=x.wellbore_id
          JOIN drilling_well w ON w.well_id=b.well_id

          LEFT JOIN drilling_well_group f ON f.well_group_id=w.well_group_id
          LEFT JOIN drilling_block k ON k.block_id=f.block_id
          LEFT JOIN drilling_neighbor_selection n ON n.well_group_id=x.well_group_id
            AND n.reference_wellbore_id=? AND n.neighbor_wellbore_id=b.wellbore_id
          LEFT JOIN drilling_trajectory_head ah ON ah.wellbore_id=b.wellbore_id AND ah.trajectory_kind='ACTUAL'
          LEFT JOIN drilling_trajectory_head dh ON dh.wellbore_id=b.wellbore_id AND dh.trajectory_kind='DESIGN'
          LEFT JOIN available av ON av.survey_version_id=ah.survey_version_id
          LEFT JOIN available dv ON dv.survey_version_id=dh.survey_version_id
          LEFT JOIN available pv ON pv.survey_version_id=n.pinned_version_id
          WHERE x.well_group_id=? AND b.wellbore_id<>? AND w.status<>'ARCHIVED'
            AND LEFT(w.well_code,17)<>'__ARCHIVED_ALIAS_' AND NOT EXISTS(SELECT 1 FROM @@FILE_SQL_DIRECTORIES@@ hidden WHERE hidden.wellbore_id=b.wellbore_id AND hidden.well_group_id=x.well_group_id AND hidden.node_type='WELLBORE' AND hidden.status='ARCHIVED')
            AND NOT EXISTS(SELECT 1 FROM @@FILE_SQL_DIRECTORIES@@ en WHERE en.well_group_id=w.well_group_id
              AND en.well_id=w.well_id AND en.node_type='WELL'
              AND en.entity_kind='PLANNED_RELIEF' AND en.status='ACTIVE')
        )
        SELECT c.*,v.trajectory_kind,v.version_no,v.import_mode,v.source_format,v.realtime_quality_summary,v.quality_status,v.source_review_status
        FROM selected c JOIN available v ON v.survey_version_id=c.survey_version_id
        ORDER BY c.block_name,c.well_group_name,c.well_name,c.wellbore_name
        """ .replace("@@FILE_SQL_SOURCES@@",FileSql.SOURCES) .replace("@@FILE_SQL_DIRECTORIES@@",FileSql.DIRECTORIES);

  @GetMapping("/wellbores/{wellboreId}/neighbors")
  @RequiresPermissions("drilling:well:list")
  public List<Map<String, Object>> neighbors(
      @PathVariable Long wellGroupId, @PathVariable Long wellboreId) {
    bore(wellGroupId, wellboreId);
    var rows = db.queryForList(NEIGHBOR_CANDIDATES_SQL, wellboreId, wellGroupId, wellboreId);
    TrajectoryProvenance.reviewStatus(db,rows);
    var heads = db.queryForList("SELECT h.survey_version_id FROM drilling_trajectory_head h "
        + "JOIN drilling_trajectory_version v ON v.survey_version_id=h.survey_version_id "
        + "WHERE h.wellbore_id=? AND v.quality_status='READY' ORDER BY h.trajectory_kind", wellboreId);
    if (heads.isEmpty()) return List.of();
    var reference = trajectoryInputs.version(wellGroupId,id(heads.get(0).get("survey_version_id")));
    var target = obj(reference.get("reference"));
    var defaults = DrillingAlgorithmDefaults.merged(engine.config(wellGroupId).get("algorithm_defaults_json"));
    // The active version is the coordinate authority for neighbor discovery.
    // Discover against the entire known drilling corridor (actual plus its design continuation).
    // Each neighbor still contributes exactly one actual-preferred trajectory, never both versions.
    var referenceVersions = new ArrayList<Map<String,Object>>();
    for (var head : heads) {
      Long headId=id(head.get("survey_version_id"));
      var headVersion=trajectoryInputs.version(wellGroupId,headId);
      if(AutomationInputs.rows(headVersion.get("stations")).size()>=2&&TrajectoryReferenceFrames.incompatibility(obj(headVersion.get("reference")),target)==null)
        referenceVersions.add(headVersion);
    }
    if(referenceVersions.isEmpty())return List.of();
    double margin = NeighborSelectionPolicy.automaticMargin(defaults);
    double radius = NeighborSelectionPolicy.manualRadius(defaults);
    List<Map<String,Object>> filtered = new ArrayList<>();
    var candidateVersions=new LinkedHashMap<Long,Map<String,Object>>();
    var compatibleVersions=new ArrayList<Map<String,Object>>();
    for(var row:rows){
      RealtimeDataVersions.decorate(row);
      Long v=id(row.get("survey_version_id"));var candidate=trajectoryInputs.version(wellGroupId,v);candidateVersions.put(v,candidate);
      if(TrajectoryReferenceFrames.incompatibility(obj(candidate.get("reference")),target)==null)compatibleVersions.add(candidate);
    }
    var screened=neighborScreening.evaluate(referenceVersions,compatibleVersions,target,defaults);
    for (var row : rows) {
      Long selectedVersion = id(row.get("survey_version_id"));
      boolean explicit = row.get("selection_included") != null;
      boolean manuallyIncluded = Boolean.TRUE.equals(row.get("selection_included"))
          || "1".equals(Objects.toString(row.get("selection_included"), ""))
          || row.get("selection_included") instanceof Number n && n.intValue() != 0;
      var candidateVersion=candidateVersions.get(selectedVersion);
      String frameIssue=TrajectoryReferenceFrames.incompatibility(obj(candidateVersion.get("reference")),target);
      if(frameIssue!=null){
        row.put("coordinate_compatible",false);row.put("evaluation_message",frameIssue);
        row.put("requested_included",explicit&&manuallyIncluded);
        row.put("usable",false);row.put("included",false);row.put("auto_candidate",false);
        row.put("relationship_confirmed",explicit);row.put("relationship_source",explicit?"MANUAL":"AVAILABLE");
        row.put("within_search_range",false);row.put("manual_search_radius_m",radius);
        row.remove("selection_included");filtered.add(row);continue;
      }
      row.put("coordinate_compatible",true);
      boolean usable = "READY".equals(Objects.toString(row.get("quality_status"), ""))
          && "CONFIRMED".equals(Objects.toString(row.get("source_review_status"), ""));
      var decision = NeighborScreeningSupport.decision(screened.get(selectedVersion),defaults,
          explicit ? manuallyIncluded : null, usable);
      row.put("screening_method",NeighborSelectionPolicy.screeningSettings(defaults).get("method"));
      row.put("candidate_segment_pairs",screened.get(selectedVersion).get("candidate_segment_pairs"));
      if (!decision.visible()) continue;
      row.put("usable", usable && decision.inRange());
      row.put("included", decision.included());
      row.put("auto_candidate", decision.automatic());
      row.put("relationship_confirmed", decision.confirmed());
      row.put("relationship_source", explicit ? "MANUAL" : decision.automatic() ? "AUTO" : "AVAILABLE");
      row.put("within_search_range", decision.inRange());
      row.put("horizontal_box_distance_m", decision.distance());
      row.put("candidate_search_radius_m", margin);
      row.put("manual_search_radius_m", radius);
      row.remove("selection_included");
      filtered.add(row);
    }
    return filtered;
  }

  @PutMapping("/wellbores/{wellboreId}/neighbors")
  @RequiresPermissions("drilling:well:edit")
  @Transactional
  public void selectNeighbors(
      @PathVariable Long wellGroupId,
      @PathVariable Long wellboreId,
      @RequestBody List<Map<String, Object>> rows) {
    write(wellGroupId);
    bore(wellGroupId, wellboreId);
    if (rows.size() > 200) throw new IllegalArgumentException("最多200个邻井井眼");
    // Use the same geometric/range policy on writes; a crafted request cannot
    // select a trajectory that the neighbour tree does not permit.
    var allowed = new HashMap<Long, Map<String, Object>>();
    for (var neighbor : neighbors(wellGroupId, wellboreId))
      allowed.put(id(neighbor.get("wellbore_id")), neighbor);
    for (var r : rows) {
      Long n = id(r.get("wellboreId"));
      bore(wellGroupId, n);
      if (n.equals(wellboreId)) throw new IllegalArgumentException("不能选择当前井眼");
      if(Boolean.TRUE.equals(r.get("resetAutomatic"))){
        db.update("DELETE FROM drilling_neighbor_selection WHERE well_group_id=? AND reference_wellbore_id=? AND neighbor_wellbore_id=?",wellGroupId,wellboreId,n);
        continue;
      }
      boolean included = Boolean.TRUE.equals(r.get("included"));
      if (included && (allowed.get(n) == null || !Boolean.TRUE.equals(allowed.get(n).get("usable"))))
        throw new IllegalArgumentException("邻井超出搜索范围或没有可用轨迹版本");
      String policy = text(r, "versionPolicy", "CURRENT_ACTUAL");
      if(!Set.of("CURRENT_ACTUAL","CURRENT_DESIGN","PINNED").contains(policy))
        throw new IllegalArgumentException("无效邻井版本策略");
      boolean hasActual=db.queryForObject("SELECT COUNT(*) FROM drilling_trajectory_head h "
          + "JOIN drilling_trajectory_version t ON t.survey_version_id=h.survey_version_id "
          + "JOIN drilling_trajectory_version sv ON sv.survey_version_id=t.survey_version_id "
          + "JOIN "+FileSql.SOURCES+" sr ON sr.source_id=(SELECT MAX(sd.source_id) FROM "+FileSql.SOURCES+" sd WHERE sd.file_id=sv.source_file_id) "
          + "WHERE h.wellbore_id=? AND h.trajectory_kind='ACTUAL' AND t.quality_status='READY' AND sr.status='CONFIRMED'",Integer.class,n)>0;
      if(hasActual && "CURRENT_DESIGN".equals(policy))policy="CURRENT_ACTUAL";
      Long pinned = id(r.get("pinnedVersionId"));
      if ("PINNED".equals(policy)) {
        var pv = version(wellGroupId, pinned);
        if(hasActual && !"ACTUAL".equals(pv.get("trajectory_kind")))
          throw new IllegalArgumentException("邻井已有可用实钻轨迹，请选择实钻版本");
        if (!n.equals(id(pv.get("wellbore_id")))) throw new IllegalArgumentException("固定版本与邻井井眼不符");
        if (included) {
          var heads = db.queryForList("SELECT h.survey_version_id FROM drilling_trajectory_head h "
              + "JOIN drilling_trajectory_version v ON v.survey_version_id=h.survey_version_id "
              + "WHERE h.wellbore_id=? AND v.quality_status='READY' ORDER BY h.trajectory_kind", wellboreId);
          if (heads.isEmpty()) throw new IllegalArgumentException("当前井眼没有可用轨迹版本");
          var target = obj(trajectoryInputs.version(wellGroupId, id(heads.get(0).get("survey_version_id"))).get("reference"));
          var referenceVersions=new ArrayList<Map<String,Object>>();
          for(var head:heads){var v=trajectoryInputs.version(wellGroupId,id(head.get("survey_version_id")));if(TrajectoryReferenceFrames.incompatibility(obj(v.get("reference")),target)==null)referenceVersions.add(v);}
          var defaults = DrillingAlgorithmDefaults.merged(engine.config(wellGroupId).get("algorithm_defaults_json"));
          var pinnedVersion=trajectoryInputs.version(wellGroupId,pinned);
          String frameIssue=TrajectoryReferenceFrames.incompatibility(obj(pinnedVersion.get("reference")),target);if(frameIssue!=null)throw new IllegalArgumentException(frameIssue);
          var screened=neighborScreening.evaluate(referenceVersions,List.of(pinnedVersion),target,defaults);
          var pinnedRange = NeighborScreeningSupport.decision(screened.get(pinned),defaults,true,
              "READY".equals(pv.get("quality_status")) && "CONFIRMED".equals(pv.get("source_review_status")));
          if (!pinnedRange.included()) throw new IllegalArgumentException("所选历史版本超出搜索范围或不可用");
        }
      } else pinned = null;
      db.update(
          "INSERT INTO"
              + " drilling_neighbor_selection(well_group_id,reference_wellbore_id,neighbor_wellbore_id,included,version_policy,pinned_version_id)"
              + " VALUES(?,?,?,?,?,?) ON DUPLICATE KEY UPDATE"
              + " included=VALUES(included),version_policy=VALUES(version_policy),pinned_version_id=VALUES(pinned_version_id)",
          wellGroupId,
          wellboreId,
          n,
          included,
          policy,
          pinned);
    }
    logOperation(wellGroupId, "SELECT_NEIGHBORS", rows);
    // This relationship belongs to one reference. A field-wide reconciliation
    // would unnecessarily rescan every other well and evict their geometry.
    if(!rows.isEmpty())db.update("INSERT INTO drilling_automation_event(well_group_id,wellbore_id,survey_version_id,trajectory_kind,event_key,event_type) SELECT ?,h.wellbore_id,h.survey_version_id,h.trajectory_kind,?,'NEIGHBORS_CHANGED' FROM drilling_trajectory_head h WHERE h.wellbore_id=? ORDER BY h.trajectory_kind LIMIT 1",wellGroupId,UUID.randomUUID().toString(),wellboreId);
  }

  @GetMapping("/engine-confirmation")
  @RequiresPermissions("drilling:wellGroup:view")
  public Map<String, Object> confirmation(@PathVariable Long wellGroupId) {
    var r = new LinkedHashMap<>(engine.confirmation(wellGroupId));
    r.remove("sessionHash");
    return r;
  }

  @PostMapping("/engine-confirmation")
  @RequiresPermissions("drilling:wellGroup:view")
  public void confirm(@PathVariable Long wellGroupId, @RequestBody Map<String, Object> body) {
    write(wellGroupId);
    engine.confirm(wellGroupId, required(body, "configHash", 64));
  }
}
