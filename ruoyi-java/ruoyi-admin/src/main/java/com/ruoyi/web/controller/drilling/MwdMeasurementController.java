package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import com.ruoyi.framework.security.DrillingDataScope;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.apache.shiro.authz.annotation.RequiresAuthentication;
import org.apache.shiro.authz.annotation.RequiresPermissions;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/** Latest parsed drilling channels for the realtime screen. */
@RestController
@RequestMapping("/api/drilling/well-groups/{wellGroupId}/mwd")
@RequiresAuthentication
public class MwdMeasurementController {
  private final JdbcTemplate db;

  public MwdMeasurementController(JdbcTemplate db) { this.db = db; }

  @GetMapping("/latest")
  @RequiresPermissions("drilling:well:list")
  public Map<String,Object> latest(@PathVariable Long wellGroupId, @RequestParam Long wellboreId) {
    DrillingDataScope.current().requireAccess(wellGroupId);
    if (db.queryForObject("SELECT COUNT(*) FROM drilling_well_group_wellbore WHERE well_group_id=? AND wellbore_id=?",
        Integer.class, wellGroupId, wellboreId) != 1)
      throw new IllegalArgumentException("井眼不属于当前工程范围");
    List<Map<String,Object>> rows = db.queryForList("""
        SELECT measurement_id,md,observed_at,source_name,values_json,units_json,locator,source_row
          FROM drilling_mwd_measurement
         WHERE well_group_id=? AND wellbore_id=?
         ORDER BY measurement_id DESC LIMIT 1
        """, wellGroupId, wellboreId);
    if (rows.isEmpty()) return Map.of();
    var row = rows.get(0);
    var out = new LinkedHashMap<String,Object>();
    for (String key : List.of("measurement_id", "md", "observed_at", "source_name", "locator", "source_row"))
      out.put(key, row.get(key));
    out.put("values", parseObject(row.get("values_json")));
    out.put("units", parseObject(row.get("units_json")));
    return out;
  }

  private static Object parseObject(Object raw) {
    if (raw == null) return Map.of();
    if (raw instanceof Map<?,?>) return raw;
    try { return JSON.parseObject(String.valueOf(raw), Map.class); }
    catch (RuntimeException ignored) { return Map.of(); }
  }
}
