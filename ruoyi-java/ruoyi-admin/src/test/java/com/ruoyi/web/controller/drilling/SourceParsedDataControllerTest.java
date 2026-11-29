package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import com.alibaba.fastjson.JSON;
import com.ruoyi.common.utils.spring.SpringUtils;
import com.ruoyi.framework.security.DrillingDataScope;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.support.DefaultListableBeanFactory;
import org.springframework.jdbc.core.JdbcTemplate;

/** Exercise the parsed-data API without a connection to any business database. */
class SourceParsedDataControllerTest {
  @Test void elevationsAndTargetLimitsReachTheirOwnColumns() throws Exception {
    withScope(() -> {
      var controller = controller();
      var basic = controller.view(1L, 2L, "basic", 1, 20);
      assertEquals("地面海拔（m）", label(basic, "elevation"));
      assertEquals("补心海拔（m）", label(basic, "kelly_bushing_elevation_m"));
      var row = rows(basic).get(0);
      assertEquals(1470.5, ((Number) row.get("elevation")).doubleValue());
      assertEquals(1478.5, ((Number) row.get("kelly_bushing_elevation_m")).doubleValue());
      assertFalse(row.containsKey("kelly_height"));
      assertEquals(3916.0, ((Number) row.get("design_tvd_m")).doubleValue());
      var targets = controller.view(1L, 2L, "targets", 1, 20);
      assertEquals("海拔高度（m）", label(targets, "elevation"));
      assertEquals(-2288.5, ((Number) rows(targets).get(0).get("elevation")).doubleValue());
      assertEquals("≤", rows(targets).get(0).get("radius_operator"));
      assertEquals(50.0, ((Number) rows(targets).get(0).get("radius")).doubleValue());
    });
  }

  @Test void nodeRowsKeepStationNamesAndPageInMeasuredDepthOrder() throws Exception {
    withScope(() -> {
      var result = controller().view(1L, 2L, "design_nodes", 2, 1);
      assertEquals(3, result.get("total"));
      assertEquals(460.0, ((Number) rows(result).get(0).get("md")).doubleValue());
      assertEquals("调整完", rows(result).get(0).get("remark"));
      assertEquals(2, rows(result).get(0).get("_source_index"));
      var groups = (List<?>) result.get("datasets");
      assertEquals(1, groups.stream().filter(item -> "design_nodes".equals(((Map<?, ?>) item).get("key"))).count());
      assertTrue(groups.stream().noneMatch(item -> ((Map<?, ?>) item).get("key").toString().startsWith("trajectory:")));
    });
  }

  private static List<Map<String,Object>> rows(Map<String,Object> result) {
    return ((List<?>) result.get("rows")).stream().map(SourceRegistryController::obj).toList();
  }
  private static String label(Map<String,Object> result, String key) {
    return ((List<?>) result.get("columns")).stream().map(SourceRegistryController::obj)
        .filter(column -> key.equals(column.get("key"))).findFirst().orElseThrow().get("label").toString();
  }
  private static SourceParsedDataController controller() {
    var nodes = List.of(Map.of("md",3986.77,"remark","井底"), Map.of("md",0,"remark","井口"), Map.of("md",460,"remark","调整完"));
    var tables = Map.of("basic",Map.of("elevation",1470.5,"kelly_bushing_elevation_m",1478.5,"design_tvd_m",3916),
        "targets",List.of(Map.of("name","靶心","elevation",-2288.5,"radius",50,"radius_operator","≤")),
        "design_nodes",nodes,"locators",Map.of("design_nodes","nodes:header:1"));
    var metadata = JSON.toJSONString(Map.of("engineering_tables",tables));
    var jdbc = new JdbcTemplate() {
      @Override public List<Map<String,Object>> queryForList(String sql,Object... args) {
        if(sql.contains("SELECT metadata_json")) return List.of(Map.of("metadata_json",metadata));
        if(sql.contains("SELECT extraction_id")) return List.of(Map.of("extraction_id",3L,"payload_json",JSON.toJSONString(Map.of("locator","nodes:header:1","kind","DESIGN","rows",nodes))));
        if(sql.contains("SELECT s.semantic_type")) return List.of();
        throw new AssertionError("Unexpected database query: " + sql);
      }
      @Override public int update(String sql,Object... args) { throw new AssertionError("A preview must not write data"); }
    };
    return new SourceParsedDataController(new SourceRegistrySupport(jdbc));
  }
  private static void withScope(Runnable body) throws Exception {
    var field = SpringUtils.class.getDeclaredField("beanFactory");field.setAccessible(true);var previous = field.get(null);
    var factory = new DefaultListableBeanFactory();
    factory.registerSingleton("scope",new DrillingDataScope(new JdbcTemplate(),null) {
      @Override public void requireAccess(Long fieldId) { assertEquals(1L,fieldId); }
    });
    new SpringUtils().postProcessBeanFactory(factory);
    try { body.run(); } finally { field.set(null,previous); }
  }
}
