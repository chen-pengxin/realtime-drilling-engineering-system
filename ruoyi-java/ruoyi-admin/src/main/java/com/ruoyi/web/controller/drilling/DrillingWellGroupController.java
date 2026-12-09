package com.ruoyi.web.controller.drilling;

import java.util.Map;
import org.apache.shiro.authz.annotation.RequiresPermissions;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** Read access to the wellGroup scope used by engineering APIs. */
@RestController
@RequestMapping("/api/drilling/well-groups")
public class DrillingWellGroupController {
  private final JdbcTemplate jdbc;

  public DrillingWellGroupController(JdbcTemplate jdbc) {
    this.jdbc = jdbc;
  }

  @GetMapping("/{wellGroupId}")
  @RequiresPermissions("drilling:wellGroup:view")
  public Map<String, Object> get(@PathVariable Long wellGroupId) {
    com.ruoyi.framework.security.DrillingDataScope.current().requireAccess(wellGroupId);
    return jdbc.queryForMap(
        "SELECT f.well_group_id,f.block_id,b.block_name,f.well_group_code,f.well_group_name,f.operator_name,"
            + "f.location,f.structural_position,f.description,f.province,f.authorized_user,f.coordinate_system,f.magnetic_declination,f.meridian_convergence,f.construction_status,f.enabled,f.status FROM drilling_well_group f JOIN drilling_block b ON"
            + " b.block_id=f.block_id WHERE f.well_group_id=? AND f.status='0' AND b.status='0'",
        wellGroupId);
  }
}
