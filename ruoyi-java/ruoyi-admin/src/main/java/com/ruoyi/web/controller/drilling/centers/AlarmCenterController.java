package com.ruoyi.web.controller.drilling.centers;

import com.ruoyi.common.utils.ShiroUtils;
import com.ruoyi.web.controller.drilling.CollisionAlarmEvidenceSql;
import java.util.*;
import java.time.LocalDate;
import java.sql.Timestamp;
import org.apache.shiro.authz.annotation.*;
import org.springframework.http.ResponseEntity;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/drilling/centers/alerts")
@RequiresAuthentication
public class AlarmCenterController {
  public static final String SOURCE =
      """
      SELECT CAST(a.alarm_id AS CHAR) record_key,a.alarm_id record_id,a.well_group_id,a.well_id,w.well_name,
        CASE WHEN a.alarm_code='PREDICTED_COLLISION' THEN 'PREDICTED_COLLISION' WHEN a.alarm_code='DEVIATION_REPLANNING' THEN 'DEVIATION_REPLANNING' ELSE 'ACTUAL_COLLISION' END record_type,a.neighbor_trajectory_kind,a.current_level severity,a.status AS status,a.status alarm_status,a.message title,a.create_by operator,
        a.create_time created_at,a.acknowledged_by,a.acknowledged_at,a.resolved_by,a.resolved_at,
        a.reference_wellbore_id,b.wellbore_name,a.popup_requested,a.sound_requested,a.replanning_job_id,
        a.data_source,a.task_id,a.result_id,a.rule_snapshot_json,COALESCE((SELECT neighbor_well_id FROM anti_collision_result r WHERE r.result_id=a.result_id),%s) neighbor_well_id
        FROM drilling_alarm a LEFT JOIN drilling_well w ON w.well_id=a.well_id LEFT JOIN drilling_wellbore b ON b.wellbore_id=a.reference_wellbore_id
       WHERE a.alarm_code IN ('PREDICTED_COLLISION','ANTI_COLLISION_RISK','ANTI_COLLISION_RED','DESIGN_COLLISION_NOTICE','DEVIATION_REPLANNING')
      """.formatted(CollisionAlarmEvidenceSql.NEIGHBOR_WELL_ID);
  private final BusinessCenterSupport s;
  @org.springframework.beans.factory.annotation.Autowired private com.ruoyi.web.controller.drilling.ReplanningProcessing processing;

  private String source(){
    return notificationSource(ShiroUtils.getUserId());
  }
  public static String notificationSource(long user){
    return SOURCE.replace("a.status AS status","CASE WHEN EXISTS(SELECT 1 FROM drilling_alarm_notification n LEFT JOIN drilling_alarm_notification_read r ON r.notification_id=n.notification_id AND r.user_id="+user+" WHERE n.alarm_id=a.alarm_id AND n.eligible=TRUE AND r.notification_id IS NULL) THEN 'OPEN' WHEN EXISTS(SELECT 1 FROM drilling_alarm_notification n JOIN drilling_alarm_notification_read r ON r.notification_id=n.notification_id AND r.user_id="+user+" WHERE n.alarm_id=a.alarm_id) OR a.status IN ('ACKNOWLEDGED','RESOLVED') THEN 'ACKNOWLEDGED' ELSE 'OPEN' END AS status");
  }

  public AlarmCenterController(BusinessCenterSupport s) {
    this.s = s;
  }

  @GetMapping
  @RequiresPermissions("drilling:alerts:list")
  public Map<String, Object> list(
      @RequestParam Long wellGroupId, @RequestParam Map<String, String> p) {
    var page=s.page(
        source(),
        wellGroupId,
        p,
        Map.of(
            "keyword",
            "q.title",
            "type",
            "q.record_type",
            "status",
            "q.status",
            "severity",
            "q.severity",
            "wellId",
            "q.well_id"),
        Map.of(
            "created_at",
            "q.created_at",
            "record_id",
            "q.record_id",
            "severity",
            "q.severity",
            "status",
            "q.status"));
    for(var row:(List<Map<String,Object>>)page.get("rows"))if(row.get("reference_wellbore_id") instanceof Number bore)row.putAll(processing.state(wellGroupId,bore.longValue(),((Number)row.get("record_id")).longValue()));
    return page;
  }

  @GetMapping("/daily-report")
  @RequiresPermissions("drilling:alerts:list")
  public Map<String,Object> dailyReport(@RequestParam Long wellGroupId, @RequestParam String date) {
    s.access(wellGroupId);
    final LocalDate reportDate;
    try { reportDate = LocalDate.parse(date); }
    catch (RuntimeException error) { throw new IllegalArgumentException("日报日期格式应为 YYYY-MM-DD"); }
    Timestamp from = Timestamp.valueOf(reportDate.atStartOfDay());
    Timestamp to = Timestamp.valueOf(reportDate.plusDays(1).atStartOfDay());
    List<Map<String,Object>> rows = s.jdbc.queryForList(
        "SELECT a.alarm_id,a.well_group_id,a.well_id,w.well_code,w.well_name,"
            + "a.reference_wellbore_id,b.wellbore_code,b.wellbore_name,a.alarm_code,"
            + "a.current_level severity,a.status,a.message,a.create_time created_at,"
            + "a.acknowledged_by,a.acknowledged_at,a.resolved_by,a.resolved_at,"
            + "a.popup_requested,a.sound_requested,a.replanning_job_id,a.data_source,a.task_id "
            + "FROM drilling_alarm a LEFT JOIN drilling_well w ON w.well_id=a.well_id "
            + "LEFT JOIN drilling_wellbore b ON b.wellbore_id=a.reference_wellbore_id "
            + "WHERE a.well_group_id=? AND a.alarm_code IN "
            + "('PREDICTED_COLLISION','ANTI_COLLISION_RISK','ANTI_COLLISION_RED','DESIGN_COLLISION_NOTICE','DEVIATION_REPLANNING') "
            + "AND a.create_time>=? AND a.create_time<? ORDER BY a.create_time,a.alarm_id",
        wellGroupId, from, to);
    Map<String,Object> result = new LinkedHashMap<>();
    result.put("date", reportDate.toString());
    result.put("total", rows.size());
    result.put("rows", rows);
    return result;
  }

  @GetMapping("/daily-report-range")
  @RequiresPermissions("drilling:alerts:list")
  public Map<String,Object> dailyReportRange(@RequestParam Long wellGroupId,@RequestParam Long wellboreId,
      @RequestParam Long surveyVersionId,@RequestParam String date){
    s.access(wellGroupId);final LocalDate reportDate;
    try{reportDate=LocalDate.parse(date);}catch(RuntimeException error){throw new IllegalArgumentException("日报日期格式应为 YYYY-MM-DD");}
    Integer eligible=s.jdbc.queryForObject("SELECT COUNT(*) FROM drilling_well_group_wellbore x JOIN drilling_trajectory_version v ON v.wellbore_id=x.wellbore_id WHERE x.well_group_id=? AND x.wellbore_id=? AND v.survey_version_id=? AND v.trajectory_kind='ACTUAL'",Integer.class,wellGroupId,wellboreId,surveyVersionId);
    if(eligible==null||eligible!=1)throw new IllegalArgumentException("日报范围必须是所选井组内的实钻轨迹版本");
    Timestamp from = Timestamp.valueOf(reportDate.atStartOfDay());
    Timestamp to = Timestamp.valueOf(reportDate.plusDays(1).atStartOfDay());
    var rows=s.jdbc.queryForList("""
        SELECT st.md FROM drilling_trajectory_station st WHERE st.survey_version_id=? AND (
          (st.source_timestamp>=? AND st.source_timestamp<?) OR
          (st.source_timestamp IS NULL AND LEFT(COALESCE(
            NULLIF(NULLIF(JSON_UNQUOTE(JSON_EXTRACT(st.raw_json,'$.observed_at')),'null'),''),
            NULLIF(NULLIF(JSON_UNQUOTE(JSON_EXTRACT(st.raw_json,'$.timestamp')),'null'),''),
            NULLIF(NULLIF(JSON_UNQUOTE(JSON_EXTRACT(st.raw_json,'$.date')),'null'),''),
            JSON_UNQUOTE(JSON_EXTRACT(st.raw_json,'$.realtime.timestamp'))),10)=?))
        ORDER BY st.md
        """,surveyVersionId,from,to,reportDate.toString());
    var depths=rows.stream().map(row->row.get("md")).toList();
    Map<String,Object> result=new LinkedHashMap<>();result.put("date",reportDate.toString());result.put("wellboreId",wellboreId);result.put("surveyVersionId",surveyVersionId);
    result.put("pointCount",depths.size());result.put("stationMds",depths);
    if(!depths.isEmpty()){result.put("fromMd",depths.get(0));result.put("toMd",depths.get(depths.size()-1));}
    return result;
  }

  @GetMapping("/processing")
  @RequiresPermissions(value={"drilling:alerts:list","drilling:plan:run"},logical=Logical.OR)
  public Map<String,Object> processing(@RequestParam Long wellGroupId,@RequestParam Long wellboreId,@RequestParam(required=false) Long alarmId){
    s.access(wellGroupId);
    if(s.jdbc.queryForObject("SELECT COUNT(*) FROM drilling_well_group_wellbore WHERE well_group_id=? AND wellbore_id=?",Integer.class,wellGroupId,wellboreId)!=1)throw new IllegalArgumentException("井眼不属于当前工程范围");
    return processing.state(wellGroupId,wellboreId,alarmId);
  }

  @PostMapping("/{action}")
  @Transactional
  public Map<String, Object> batch(
      @RequestParam Long wellGroupId,
      @PathVariable String action,
      @RequestBody Map<String, Object> b) {
    if (!Set.of("ack", "resolve").contains(action)) throw new IllegalArgumentException("操作无效");
    ShiroUtils.getSubject().checkPermission("drilling:alerts:" + action);
    s.write(wellGroupId);
    var keys = BusinessCenterSupport.keys(b);
    List<Map<String, Object>> rows = new ArrayList<>();
    for (String key : keys) {
      s.jdbc.queryForList(
          "SELECT alarm_id FROM drilling_alarm WHERE well_group_id=? AND alarm_id=? FOR UPDATE",
          wellGroupId,
          key);
      var r = s.row(SOURCE, wellGroupId, key, false);
      rows.add(r);
    }
    for (var r : rows) {
      String id = r.get("record_key").toString();
      if (action.equals("ack")){
        s.jdbc.update("INSERT IGNORE INTO drilling_alarm_notification_read(notification_id,user_id) SELECT notification_id,? FROM drilling_alarm_notification WHERE well_group_id=? AND alarm_id=?",ShiroUtils.getUserId(),wellGroupId,id);
        s.jdbc.update(
            "UPDATE drilling_alarm SET"
                + " status='ACKNOWLEDGED',acknowledged_by=?,acknowledged_at=NOW() WHERE"
                + " well_group_id=? AND alarm_id=? AND status='OPEN'",
            ShiroUtils.getLoginName(),
            wellGroupId,
            id);
      }
      else
        s.jdbc.update(
            "UPDATE drilling_alarm SET status='RESOLVED',resolved_by=?,resolved_at=NOW() WHERE"
                + " well_group_id=? AND alarm_id=? AND status IN ('OPEN','ACKNOWLEDGED')",
            ShiroUtils.getLoginName(),
            wellGroupId,
            id);
      s.logOperation(wellGroupId, action.toUpperCase(), "ALARM", id, Map.of("before", r.get("status")));
    }
    return Map.of("code", 200, "count", rows.size());
  }

  @PostMapping("/export")
  @RequiresPermissions("drilling:alerts:export")
  public ResponseEntity<byte[]> export(
      @RequestParam Long wellGroupId, @RequestBody Map<String, Object> b) {
    List<Map<String, Object>> rows = new ArrayList<>();
    for (String id : BusinessCenterSupport.keys(b)) {var row=s.row(source(),wellGroupId,id,false);if(row.get("reference_wellbore_id") instanceof Number bore)row.putAll(processing.state(wellGroupId,bore.longValue(),Long.valueOf(id)));rows.add(row);}
    s.logOperation(wellGroupId, "EXPORT", "ALARM", null, b);
    return BusinessCenterSupport.csv(rows, "alarms.csv");
  }
}
