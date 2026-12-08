package com.ruoyi.web.controller.drilling;

import java.util.List;
import java.util.Map;
import org.apache.shiro.authz.annotation.RequiresPermissions;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;

import com.ruoyi.common.utils.ShiroUtils;

/** CRUD for the shared block -> well group hierarchy. */
@RestController
@RequestMapping("/api/drilling")
public class DrillingHierarchyController
{
    private final JdbcTemplate jdbc;

    public DrillingHierarchyController(JdbcTemplate jdbc) { this.jdbc = jdbc; }

    @GetMapping("/blocks")
    @RequiresPermissions("drilling:block:list")
    public List<Map<String, Object>> blocks()
    {
        return jdbc.queryForList("SELECT block_id, block_code, block_name, basin, location, operator_name, structural_position, description, province, authorized_user, coordinate_system, magnetic_declination, meridian_convergence, construction_status, enabled, status, create_time, update_time FROM drilling_block b WHERE status='0' AND ("+(ShiroUtils.isAdmin(ShiroUtils.getUserId())?"1=1":"EXISTS(SELECT 1 FROM drilling_well_group f WHERE f.block_id=b.block_id AND f.status='0' AND ("+com.ruoyi.framework.security.DrillingDataScope.current().predicate("f.well_group_id")+"))")+") ORDER BY block_name");
    }

    @PostMapping("/blocks")
    @RequiresPermissions("drilling:block:add")
    @ResponseStatus(HttpStatus.CREATED)
    public Map<String, Object> createBlock(@RequestBody Map<String, Object> body)
    {
        requireCatalogAdmin();
        String code = required(body, "blockCode");
        String name = required(body, "blockName");
        jdbc.update("INSERT INTO drilling_block(block_code, block_name, basin, location, operator_name, structural_position, description, province, authorized_user, coordinate_system, magnetic_declination, meridian_convergence, construction_status, enabled, create_by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                code, name, text(body, "basin"), text(body, "location"), text(body, "operatorName"), text(body, "structuralPosition"), text(body, "description"), required(body, "province"), required(body, "authorizedUser"), null, null, null, text(body, "constructionStatus", "UNPLANNED"), text(body, "enabled", "1"), ShiroUtils.getLoginName());
        return jdbc.queryForMap("SELECT * FROM drilling_block WHERE block_code=?", code);
    }

    @PutMapping("/blocks/{blockId}")
    @RequiresPermissions("drilling:block:edit")
    @Transactional
    public Map<String, Object> updateBlock(@PathVariable Long blockId, @RequestBody Map<String, Object> body)
    {
        requireCatalogAdmin();
        requireActiveBlock(blockId);
        jdbc.update("UPDATE drilling_block SET block_name=COALESCE(?,block_name), basin=COALESCE(?,basin), location=COALESCE(?,location), operator_name=COALESCE(?,operator_name), structural_position=COALESCE(?,structural_position), description=COALESCE(?,description), province=COALESCE(?,province), authorized_user=COALESCE(?,authorized_user), coordinate_system=COALESCE(?,coordinate_system), magnetic_declination=COALESCE(?,magnetic_declination), meridian_convergence=COALESCE(?,meridian_convergence), construction_status=COALESCE(?,construction_status), enabled=COALESCE(?,enabled), update_by=?, update_time=CURRENT_TIMESTAMP WHERE block_id=? AND status='0'",
                optional(body, "blockName"), optional(body, "basin"), optional(body, "location"), optional(body, "operatorName"), optional(body, "structuralPosition"), optional(body, "description"), optional(body, "province"), optional(body, "authorizedUser"), optional(body, "coordinateSystem"), number(body, "magneticDeclination"), number(body, "meridianConvergence"), optional(body, "constructionStatus"), optional(body, "enabled"), ShiroUtils.getLoginName(), blockId);
        return jdbc.queryForMap("SELECT * FROM drilling_block WHERE block_id=?", blockId);
    }

    @DeleteMapping("/blocks/{blockId}")
    @RequiresPermissions("drilling:block:remove")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    @Transactional
    public void archiveBlock(@PathVariable Long blockId)
    {
        requireCatalogAdmin();
        requireActiveBlock(blockId);
        List<Long> wellGroups=jdbc.queryForList("SELECT well_group_id FROM drilling_well_group WHERE block_id=? AND status='0'",Long.class,blockId);
        ensureDeletionAllowed(wellGroups);
        if(!wellGroups.isEmpty())cascadeWellGroups(wellGroups);
        jdbc.update("UPDATE drilling_block SET status='1', update_by=?, update_time=CURRENT_TIMESTAMP WHERE block_id=?", ShiroUtils.getLoginName(), blockId);
    }

    @GetMapping("/well-groups")
    @RequiresPermissions("drilling:wellGroup:list")
    public List<Map<String, Object>> wellGroups(@RequestParam(required=false) Long blockId)
    {
        return jdbc.queryForList("SELECT f.well_group_id, f.block_id, b.block_name, f.well_group_code, f.well_group_name, f.operator_name, f.location, f.structural_position, f.description, f.province, f.authorized_user, f.coordinate_system, f.magnetic_declination, f.meridian_convergence, f.construction_status, f.enabled, f.status, f.create_time, f.update_time FROM drilling_well_group f JOIN drilling_block b ON b.block_id=f.block_id WHERE f.status='0' AND b.status='0' AND (? IS NULL OR f.block_id=?) AND ("+(ShiroUtils.isAdmin(ShiroUtils.getUserId())?"1=1":com.ruoyi.framework.security.DrillingDataScope.current().predicate("f.well_group_id"))+") ORDER BY f.well_group_name", blockId, blockId);
    }

    @PostMapping("/well-groups")
    @RequiresPermissions("drilling:wellGroup:add")
    @ResponseStatus(HttpStatus.CREATED)
    @Transactional
    public Map<String, Object> createWellGroup(@RequestBody Map<String, Object> body)
    {
        requireCatalogAdmin();
        Long blockId = longValue(body.get("blockId"));
        if (blockId == null) throw new IllegalArgumentException("blockId is required");
        requireActiveBlock(blockId);
        String code = required(body, "wellGroupCode");
        jdbc.update("INSERT INTO drilling_well_group(block_id, well_group_code, well_group_name, operator_name, location, structural_position, description, province, authorized_user, coordinate_system, magnetic_declination, meridian_convergence, construction_status, enabled, create_by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                blockId, code, required(body, "wellGroupName"), text(body, "operatorName"), text(body, "location"), text(body, "structuralPosition"), text(body, "description"), required(body, "province"), required(body, "authorizedUser"), "UNCONFIRMED", null, null, text(body, "constructionStatus", "UNPLANNED"), text(body, "enabled", "1"), ShiroUtils.getLoginName());
        Long wellGroupId=jdbc.queryForObject("SELECT well_group_id FROM drilling_well_group WHERE well_group_code=?",Long.class,code);
        com.ruoyi.framework.security.DrillingDataScope.current().initializeWellGroup(wellGroupId);
        return jdbc.queryForMap("SELECT * FROM drilling_well_group WHERE well_group_id=?", wellGroupId);
    }

    @PutMapping("/well-groups/{wellGroupId}")
    @RequiresPermissions("drilling:wellGroup:edit")
    @Transactional
    public Map<String, Object> updateWellGroup(@PathVariable Long wellGroupId, @RequestBody Map<String, Object> body)
    {
        requireCatalogAdmin();
        requireActiveWellGroup(wellGroupId);
        Long blockId = longValue(body.get("blockId"));
        if (blockId != null) requireActiveBlock(blockId);
        jdbc.update("UPDATE drilling_well_group SET block_id=COALESCE(?,block_id), well_group_name=COALESCE(?,well_group_name), operator_name=COALESCE(?,operator_name), location=COALESCE(?,location), structural_position=COALESCE(?,structural_position), description=COALESCE(?,description), province=COALESCE(?,province), authorized_user=COALESCE(?,authorized_user), coordinate_system=COALESCE(?,coordinate_system), magnetic_declination=COALESCE(?,magnetic_declination), meridian_convergence=COALESCE(?,meridian_convergence), construction_status=COALESCE(?,construction_status), enabled=COALESCE(?,enabled), update_by=?, update_time=CURRENT_TIMESTAMP WHERE well_group_id=? AND status='0'",
                blockId, optional(body, "wellGroupName"), optional(body, "operatorName"), optional(body, "location"), optional(body, "structuralPosition"), optional(body, "description"), optional(body, "province"), optional(body, "authorizedUser"), optional(body, "coordinateSystem"), number(body, "magneticDeclination"), number(body, "meridianConvergence"), optional(body, "constructionStatus"), optional(body, "enabled"), ShiroUtils.getLoginName(), wellGroupId);
        return jdbc.queryForMap("SELECT * FROM drilling_well_group WHERE well_group_id=?", wellGroupId);
    }

    @DeleteMapping("/well-groups/{wellGroupId}")
    @RequiresPermissions("drilling:wellGroup:remove")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    @Transactional
    public void archiveWellGroup(@PathVariable Long wellGroupId)
    {
        requireCatalogAdmin();
        requireActiveWellGroup(wellGroupId);
        ensureDeletionAllowed(List.of(wellGroupId));
        cascadeWellGroups(List.of(wellGroupId));
        jdbc.update("UPDATE drilling_well_group SET status='1', update_by=?, update_time=CURRENT_TIMESTAMP WHERE well_group_id=?", ShiroUtils.getLoginName(), wellGroupId);
    }

    private void ensureDeletionAllowed(List<Long> wellGroups){
        if(wellGroups.isEmpty())return;
        String marks=String.join(",",java.util.Collections.nCopies(wellGroups.size(),"?"));
        Integer drilled=jdbc.queryForObject("SELECT COUNT(*) FROM drilling_well WHERE well_group_id IN ("+marks+") AND status IN ('COMPLETED','ABANDONED')",Integer.class,wellGroups.toArray());
        if(drilled!=null&&drilled>0)throw new IllegalArgumentException("下辖已有已钻井，禁止删除");
        Integer completedBores=jdbc.queryForObject("SELECT COUNT(*) FROM drilling_wellbore b JOIN drilling_well w ON w.well_id=b.well_id WHERE w.well_group_id IN ("+marks+") AND b.engineering_status='COMPLETED'",Integer.class,wellGroups.toArray());
        if(completedBores!=null&&completedBores>0)throw new IllegalArgumentException("下辖已有已钻井，禁止删除");
        Integer risky=jdbc.queryForObject("SELECT COUNT(*) FROM anti_collision_result r JOIN anti_collision_task t ON t.task_id=r.task_id WHERE r.sf<=1.5 AND (t.reference_well_id IN (SELECT well_id FROM drilling_well WHERE well_group_id IN ("+marks+")) OR r.neighbor_well_id IN (SELECT well_id FROM drilling_well WHERE well_group_id IN ("+marks+")))",Integer.class,java.util.stream.Stream.concat(wellGroups.stream(),wellGroups.stream()).toArray());
        if(risky!=null&&risky>0)throw new IllegalArgumentException("下辖井参与了分离系数≤1.5的防碰关系，禁止删除");
        for(Long bore:jdbc.queryForList("SELECT b.wellbore_id FROM drilling_wellbore b JOIN drilling_well w ON w.well_id=b.well_id WHERE w.well_group_id IN ("+marks+")",Long.class,wellGroups.toArray()))EngineeringUsageGuard.requireBoreAvailable(jdbc,bore);
    }
    private void cascadeWellGroups(List<Long> wellGroups){
        String marks=String.join(",",java.util.Collections.nCopies(wellGroups.size(),"?"));
        jdbc.update("UPDATE drilling_wellbore b JOIN drilling_well w ON w.well_id=b.well_id SET b.catalog_status='ARCHIVED' WHERE w.well_group_id IN ("+marks+")",wellGroups.toArray());
        jdbc.update("UPDATE drilling_well SET status='ARCHIVED',update_by=?,update_time=NOW() WHERE well_group_id IN ("+marks+") AND status<>'ARCHIVED'",java.util.stream.Stream.concat(java.util.stream.Stream.of(ShiroUtils.getLoginName()),wellGroups.stream()).toArray());
        jdbc.update("UPDATE drilling_well_group SET status='1',update_by=?,update_time=NOW() WHERE well_group_id IN ("+marks+")",java.util.stream.Stream.concat(java.util.stream.Stream.of(ShiroUtils.getLoginName()),wellGroups.stream()).toArray());
    }

    private void requireActiveBlock(Long blockId)
    {
        Long activeId = jdbc.query("SELECT block_id FROM drilling_block WHERE block_id=? AND status='0' FOR UPDATE",
                rs -> rs.next() ? rs.getLong(1) : null, blockId);
        if (activeId == null) throw new IllegalArgumentException("active block does not exist");
    }

    private void requireActiveWellGroup(Long wellGroupId)
    {
        Long activeId = jdbc.query("SELECT f.well_group_id FROM drilling_well_group f JOIN drilling_block b ON b.block_id=f.block_id WHERE f.well_group_id=? AND f.status='0' AND b.status='0' FOR UPDATE",
                rs -> rs.next() ? rs.getLong(1) : null, wellGroupId);
        if (activeId == null) throw new IllegalArgumentException("active well group does not exist");
    }

    /** Blocks and wellGroups are shared catalog data, so only RuoYi administrators can mutate them. */
    private void requireCatalogAdmin()
    {
        Long userId = ShiroUtils.getUserId();
        if (userId == null || !ShiroUtils.isAdmin(userId))
            throw new IllegalArgumentException("shared block and field catalogs require administrator privileges");
    }

    private static String required(Map<String,Object> body, String key)
    {
        String value = optional(body, key);
        if (value == null || value.isBlank()) throw new IllegalArgumentException(key + " is required");
        return value;
    }
    private static String text(Map<String,Object> body, String key) { return optional(body, key); }
    private static String optional(Map<String,Object> body, String key) { Object value = body.get(key); return value == null ? null : String.valueOf(value).trim(); }
    private static Object number(Map<String,Object> body, String key) { return number(body, key, null); }
    private static Object number(Map<String,Object> body, String key, Object fallback) {
        Object value=body.get(key);
        if(value==null || String.valueOf(value).isBlank()) return fallback;
        try { return new java.math.BigDecimal(String.valueOf(value)); } catch (NumberFormatException e) { throw new IllegalArgumentException(key + " 必须是数字"); }
    }
    private static String text(Map<String,Object> body, String key, String fallback) { String value=optional(body,key); return value==null?fallback:value; }
    private static Long longValue(Object value) { if (value == null || String.valueOf(value).isBlank()) return null; try { return value instanceof Number n ? n.longValue() : Long.valueOf(String.valueOf(value)); } catch (NumberFormatException e) { throw new IllegalArgumentException("numeric id is invalid"); } }
}
