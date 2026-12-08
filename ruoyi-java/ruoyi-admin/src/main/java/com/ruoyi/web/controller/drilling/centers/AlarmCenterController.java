package com.ruoyi.web.controller.drilling.centers;

import com.ruoyi.common.utils.ShiroUtils;
import java.util.*;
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
        CASE WHEN a.alarm_code='PREDICTED_COLLISION' THEN 'PREDICTED_COLLISION' WHEN a.alarm_code='DEVIATION_REPLANNING' THEN 'DEVIATION_REPLANNING' ELSE 'ACTUAL_COLLISION' END record_type,a.neighbor_trajectory_kind,a.current_level severity,a.status,a.message title,a.create_by operator,
        a.create_time created_at,a.acknowledged_by,a.acknowledged_at,a.resolved_by,a.resolved_at,
        a.reference_wellbore_id,b.wellbore_name,a.popup_requested,a.sound_requested,a.replanning_job_id,
        a.data_source,a.task_id,a.result_id,a.rule_snapshot_json,(SELECT neighbor_well_id FROM anti_collision_result r WHERE r.result_id=a.result_id) neighbor_well_id
        FROM drilling_alarm a LEFT JOIN drilling_well w ON w.well_id=a.well_id LEFT JOIN drilling_wellbore b ON b.wellbore_id=a.reference_wellbore_id
       WHERE a.alarm_code IN ('PREDICTED_COLLISION','ANTI_COLLISION_RISK','ANTI_COLLISION_RED','DESIGN_COLLISION_NOTICE','DEVIATION_REPLANNING')
      """;
  private final BusinessCenterSupport s;

  public AlarmCenterController(BusinessCenterSupport s) {
    this.s = s;
  }

  @GetMapping
  @RequiresPermissions("drilling:alerts:list")
  public Map<String, Object> list(
      @RequestParam Long wellGroupId, @RequestParam Map<String, String> p) {
    return s.page(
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
      if (action.equals("ack") && r.get("status").equals("RESOLVED"))
        throw new IllegalArgumentException("已解除告警不能再次确认");
      rows.add(r);
    }
    for (var r : rows) {
      String id = r.get("record_key").toString();
      if (action.equals("ack"))
        s.jdbc.update(
            "UPDATE drilling_alarm SET"
                + " status='ACKNOWLEDGED',acknowledged_by=?,acknowledged_at=NOW() WHERE"
                + " well_group_id=? AND alarm_id=? AND status='OPEN'",
            ShiroUtils.getLoginName(),
            wellGroupId,
            id);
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
    for (String id : BusinessCenterSupport.keys(b)) rows.add(s.row(SOURCE, wellGroupId, id, false));
    s.logOperation(wellGroupId, "EXPORT", "ALARM", null, b);
    return BusinessCenterSupport.csv(rows, "alarms.csv");
  }
}
