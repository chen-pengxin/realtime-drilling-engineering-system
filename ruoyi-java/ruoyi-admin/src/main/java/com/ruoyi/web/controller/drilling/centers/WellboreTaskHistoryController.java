package com.ruoyi.web.controller.drilling.centers;

import com.ruoyi.common.utils.ShiroUtils;
import java.util.*;
import org.apache.shiro.authz.annotation.RequiresAuthentication;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/drilling/well-groups/{wellGroupId}/registry/wellbores/{wellboreId}/task-history/{type}")
@RequiresAuthentication
public class WellboreTaskHistoryController {
  private static final Map<String, String> PERMISSIONS = Map.of(
      "COLLISION", "drilling:wellGroup:view",
      "PREDICTION", "drilling:prediction:list",
      "REPLANNING", "drilling:wellGroup:view",
      "NEXT_CONTROL", "drilling:wellGroup:view",
      "TARGET_HIT", "drilling:wellGroup:view");
  private final BusinessCenterSupport s;

  public WellboreTaskHistoryController(BusinessCenterSupport s) {
    this.s = s;
  }

  private void access(Long wellGroupId, Long wellboreId, String type) {
    String permission = PERMISSIONS.get(type);
    if (permission == null) throw new IllegalArgumentException("不支持此任务类型");
    ShiroUtils.getSubject().checkPermission(permission);
    s.access(wellGroupId);
    if (s.jdbc.queryForObject(
        "SELECT COUNT(*) FROM drilling_well_group_wellbore WHERE well_group_id=? AND wellbore_id=?",
        Integer.class, wellGroupId, wellboreId) != 1)
      throw new IllegalArgumentException("井眼不属于当前工程范围");
  }

  @GetMapping
  public Map<String, Object> list(@PathVariable Long wellGroupId, @PathVariable Long wellboreId,
      @PathVariable String type, @RequestParam Map<String, String> parameters) {
    access(wellGroupId, wellboreId, type);
    Map<String, String> scoped = new LinkedHashMap<>(parameters);
    scoped.put("type", type);
    scoped.put("wellboreId", wellboreId.toString());
    return TaskHistoryController.listPage(s, wellGroupId, scoped);
  }

  @GetMapping("/{key}")
  public Map<String, Object> detail(@PathVariable Long wellGroupId, @PathVariable Long wellboreId,
      @PathVariable String type, @PathVariable String key) {
    access(wellGroupId, wellboreId, type);
    if (!key.matches(type + ":[1-9][0-9]*"))
      throw new IllegalArgumentException("历史任务类型不一致");
    Map<String, Object> summary = s.row(TaskHistoryController.SOURCE, wellGroupId, key, false);
    if (!(summary.get("wellbore_id") instanceof Number bore) || bore.longValue() != wellboreId)
      throw new IllegalArgumentException("该历史任务不属于当前井眼");
    return TaskHistoryController.details(s, wellGroupId, key);
  }
}
