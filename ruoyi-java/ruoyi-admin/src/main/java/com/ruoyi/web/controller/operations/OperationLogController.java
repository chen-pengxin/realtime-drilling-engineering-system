package com.ruoyi.web.controller.operations;

import com.ruoyi.common.core.domain.AjaxResult;
import java.util.*;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping({"/api/operations/logs","/api/operations/audit"})
public class OperationLogController {
  private final OperationsSupport ops;

  public OperationLogController(OperationsSupport ops) {
    this.ops = ops;
  }

  private static final String SOURCE = """
      (SELECT COALESCE(a.legacy_key,CONCAT(a.source,':',a.log_id)) eventKey,a.source,
        a.action,a.user_id userId,COALESCE(NULLIF(a.actor_name,''),u.login_name,'') actorName,
        a.well_group_id wellGroupId,a.well_id wellId,a.survey_version_id surveyVersionId,a.task_id taskId,
        a.request_id requestId,CONCAT(COALESCE(a.resource_type,''),':',COALESCE(a.resource_id,'')) resource,
        a.outcome,a.detail_json detailJson,a.client_ip clientIp,a.duration_ms durationMs,a.create_time createTime
        FROM drilling_operation_log a LEFT JOIN sys_user u ON u.user_id=a.user_id) events
      """;

  private String where(Map<String, String> p, List<Object> args) {
    StringBuilder w = new StringBuilder("FROM " + SOURCE + " WHERE 1=1");
    OperationsSupport.like(p, "account", "actorName", w, args);
    OperationsSupport.like(p, "action", "action", w, args);
    for (String k : List.of("source", "outcome")) {
      String v = p.get(k);
      if (v != null && !v.isBlank()) {
        if (k.equals("source") && !Set.of("ACCOUNT", "BUSINESS", "REQUEST", "SYSTEM", "LEGACY").contains(v)
            || k.equals("outcome") && !Set.of("SUCCESS", "FAILURE").contains(v))
          throw new IllegalArgumentException("筛选值无效");
        w.append(" AND ").append(k).append("=?");
        args.add(v);
      }
    }
    if (p.containsKey("wellGroupId") && !p.get("wellGroupId").isBlank()) {
      w.append(" AND wellGroupId=?");
      args.add(OperationsSupport.integer(p.get("wellGroupId"), 1, 1, Integer.MAX_VALUE));
    }
    OperationsSupport.dates(p, "createTime", w, args);
    return w.toString();
  }

  @GetMapping
  public AjaxResult list(@RequestParam Map<String, String> p) {
    ops.admin();
    List<Object> a = new ArrayList<>();
    return ops.pageQuery("SELECT *", where(p, a), a, "ORDER BY createTime DESC,eventKey DESC", p);
  }

  @GetMapping("/export")
  public ResponseEntity<byte[]> export(@RequestParam Map<String, String> p) {
    ops.admin();
    List<Object> a = new ArrayList<>();
    List<Map<String, Object>> rows =
        ops.jdbc.queryForList(
            "SELECT * " + where(p, a) + " ORDER BY createTime DESC,eventKey DESC LIMIT 10000",
            a.toArray());
    return OperationsSupport.csv(
        "operation-log.csv",
        List.of("记录", "来源", "操作账号", "操作", "井场", "井", "测斜版本", "任务", "结果", "资源", "时间"),
        rows.stream()
            .map(
                r ->
                    Arrays.asList(
                        r.get("eventKey"),
                        r.get("source"),
                        r.get("actorName"),
                        r.get("action"),
                        r.get("wellGroupId"),
                        r.get("wellId"),
                        r.get("surveyVersionId"),
                        r.get("taskId"),
                        r.get("outcome"),
                        r.get("resource"),
                        r.get("createTime")))
            .toList());
  }
}
