package com.ruoyi.web.controller.drilling.centers;

import com.ruoyi.common.utils.ShiroUtils;
import java.util.*;
import org.apache.shiro.authz.annotation.*;
import org.springframework.http.ResponseEntity;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/drilling/centers/quality")
@RequiresAuthentication
public class QualityCenterController {
  public static final String SOURCE =
      """
      SELECT CAST(i.issue_id AS CHAR) record_key,i.issue_id record_id,i.well_group_id,i.well_id,w.well_name,
        COALESCE(i.issue_category,'DATA') record_type,COALESCE(i.issue_message,i.issue_type) title,
        i.issue_type,
        CASE WHEN i.issue_category='CONNECTOR' THEN NULL WHEN i.issue_type IN ('OUT_OF_ORDER','LATE') THEN 'OUT_OF_ORDER' WHEN i.issue_type LIKE '%DUPLICATE%' THEN 'DUPLICATE' WHEN i.issue_type LIKE '%MISSING%' THEN 'MISSING' WHEN i.issue_type IN ('INVALID','INVALID_POINT','INVALID_STATION','CONFLICT') THEN 'INVALID' ELSE NULL END data_issue_type,i.severity,i.status,i.md,i.survey_version_id,i.wellbore_id,i.connector_id,
        CONCAT_WS(' / ',k.block_name,g.well_group_name,w.well_name,b.wellbore_name) wellbore_path,
        COALESCE(i.issue_detail,JSON_UNQUOTE(JSON_EXTRACT(i.raw_json,'$.reason')),i.issue_type) issue_detail,
        COALESCE(i.processing_action,'历史记录未保存系统处理措施') processing_action,
        i.resolved_by,i.resolved_at,i.create_by operator,i.create_time created_at
        FROM drilling_data_quality_issue i LEFT JOIN drilling_well w ON w.well_id=i.well_id
        LEFT JOIN drilling_trajectory_version v ON v.survey_version_id=i.survey_version_id
        LEFT JOIN drilling_wellbore b ON b.wellbore_id=COALESCE(i.wellbore_id,v.wellbore_id)
        LEFT JOIN drilling_well_group g ON g.well_group_id=i.well_group_id
        LEFT JOIN drilling_block k ON k.block_id=g.block_id
      """;
  private final BusinessCenterSupport s;
  private final BusinessEventService events;

  public QualityCenterController(BusinessCenterSupport s, BusinessEventService events) {
    this.s = s;
    this.events = events;
  }

  @GetMapping
  @RequiresPermissions("drilling:quality:list")
  public Map<String, Object> list(
      @RequestParam Long wellGroupId, @RequestParam Map<String, String> p) {
    return s.page(
        SOURCE,
        wellGroupId,
        p,
        Map.of(
            "keyword",
            "CONCAT(q.title,' ',COALESCE(q.issue_detail,''))",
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
            "status",
            "q.status",
            "severity",
            "q.severity",
            "md",
            "q.md"));
  }

  @PostMapping("/check")
  @RequiresPermissions("drilling:quality:check")
  public Map<String, Object> check(@RequestParam Long wellGroupId) {
    s.write(wellGroupId);
    events.synchronize(wellGroupId);
    s.logOperation(wellGroupId, "CHECK", "DATA_QUALITY", null, Map.of());
    return Map.of("code", 200);
  }

  @PostMapping("/resolve")
  @RequiresPermissions("drilling:quality:resolve")
  @Transactional
  public Map<String, Object> resolve(
      @RequestParam Long wellGroupId, @RequestBody Map<String, Object> b) {
    s.write(wellGroupId);
    if (b.containsKey("note") || b.containsKey("processing_action")) throw new IllegalArgumentException("异常处理措施由系统记录，不接受人工填写");
    String status = BusinessCenterSupport.text(b, "status", 16, true);
    if (!Set.of("ACKNOWLEDGED", "RESOLVED", "IGNORED").contains(status))
      throw new IllegalArgumentException("处理状态无效");
    var keys = BusinessCenterSupport.keys(b);
    for (String id : keys) {
      s.jdbc.queryForList(
          "SELECT issue_id FROM drilling_data_quality_issue WHERE well_group_id=? AND issue_id=? FOR"
              + " UPDATE",
          wellGroupId,
          id);
      s.row(SOURCE, wellGroupId, id, false);
    }
    for (String id : keys) {
      s.jdbc.update(
          "UPDATE drilling_data_quality_issue SET"
              + " status=?,resolved_by=?,resolved_at=NOW() WHERE well_group_id=? AND"
              + " issue_id=?",
          status,
          ShiroUtils.getLoginName(),
          wellGroupId,
          id);
      s.logOperation(wellGroupId, "RESOLVE", "QUALITY", id, Map.of("status", status));
    }
    return Map.of("code", 200, "count", keys.size());
  }

  @PostMapping("/export")
  @RequiresPermissions("drilling:quality:export")
  public ResponseEntity<byte[]> export(
      @RequestParam Long wellGroupId, @RequestBody Map<String, Object> b) {
    List<Map<String, Object>> rows = new ArrayList<>();
    for (String id : BusinessCenterSupport.keys(b)) rows.add(s.row(SOURCE, wellGroupId, id, false));
    s.logOperation(wellGroupId, "EXPORT", "QUALITY", null, b);
    return BusinessCenterSupport.csv(rows, "data-quality.csv");
  }
}
