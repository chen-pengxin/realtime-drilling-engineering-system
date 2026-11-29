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

  @Test void fullTrajectoryPayloadsKeepOrderAndPaginationWithoutDatabaseJsonSorting() throws Exception {
    var stations = new ArrayList<Map<String,Object>>();
    for(int i=3000;i>=0;i--)stations.add(Map.of("md",i,"inclination",35.0,"azimuth",80.0,"remark","模拟实钻测点"));
    String large = JSON.toJSONString(Map.of("kind","ACTUAL","rows",stations));
    withScope(() -> {
      var jdbc = new JdbcTemplate() {
        @Override public List<Map<String,Object>> queryForList(String sql,Object... args) {
          if(sql.contains("SELECT metadata_json"))return List.of(Map.of("metadata_json","{}"));
          if(sql.contains("drilling_source_extraction")) {
            assertFalse(sql.toUpperCase(Locale.ROOT).contains("ORDER BY"),"大JSON不得进入数据库排序");
            return List.of(Map.of("extraction_id",20L,"payload_json",large),Map.of("extraction_id",3L,"payload_json",JSON.toJSONString(Map.of("kind","DESIGN","rows",List.of(Map.of("md",0))))));
          }
          if(sql.contains("SELECT s.section_order")) {
            assertFalse(sql.toUpperCase(Locale.ROOT).contains("ORDER BY"));
            return List.of();
          }
          throw new AssertionError("Unexpected query: "+sql);
        }
        @Override public int update(String sql,Object... args){throw new AssertionError("查看不能写入数据");}
      };
      var result = new SourceParsedDataController(new SourceRegistrySupport(jdbc)).view(1L,2L,"trajectory:20",2,2);
      assertEquals(3001,result.get("total"));
      assertEquals(List.of("trajectory:3","trajectory:20"),((List<?>)result.get("datasets")).stream().map(SourceRegistryController::obj).map(row->row.get("key")).toList());
      assertEquals(List.of(2,3),rows(result).stream().map(row->((Number)row.get("md")).intValue()).toList());
    });
  }

  @Test void storageErrorsDoNotExposeSqlOrConnectionDetails() {
    var error = new org.springframework.jdbc.UncategorizedSQLException("read","SELECT payload_json FROM private_table",new java.sql.SQLException("Out of sort memory","HY001",1038));
    var response = controller().storageError(error);
    assertEquals(503,response.getStatusCode().value());
    assertEquals("解析资料读取失败，请稍后重试",response.getBody().get("msg"));
    assertFalse(response.getBody().toString().contains("SELECT"));
  }

  @Test void drillingReportsHaveTheirOwnGroupsAndRetainBothElevationMeanings() throws Exception {
    withScope(() -> {
      String metadata=JSON.toJSONString(Map.of("engineering",Map.of("well","15/9-F-9 A","wellbore","15/9-F-9 A"),"engineering_tables",Map.of("basic",Map.of("kelly_bushing_elevation_m",54.9,"wellhead_elevation_m",20.9),"drilling_reports",List.of(Map.of("report_no","4","well","15/9-F-9 A","summary_24h","作业摘要提及F-15 D","operator_name","Maersk Drilling")),"drilling_activities",List.of(Map.of("from_time","2016-10-16T15:45:00+02:00","remark","作业记录")))));
      var jdbc=new JdbcTemplate(){
        @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
          if(sql.contains("SELECT metadata_json"))return List.of(Map.of("metadata_json",metadata,"diagnostics_json","[]","parse_status","PARSED"));
          if(sql.contains("drilling_source_extraction")||sql.contains("SELECT s.section_order"))return List.of();
          throw new AssertionError(sql);
        }
      };
      var controller=new SourceParsedDataController(new SourceRegistrySupport(jdbc));
      var basic=controller.view(1L,2L,"basic",1,20);
      assertEquals("井口海拔（m）",label(basic,"wellhead_elevation_m"));
      assertEquals(54.9,((Number)rows(basic).get(0).get("kelly_bushing_elevation_m")).doubleValue());
      var report=controller.view(1L,2L,"drilling_reports",1,20);
      assertEquals(1,report.get("total"));assertEquals("15/9-F-9 A",rows(report).get(0).get("well"));
      assertEquals("当日作业摘要",label(report,"summary_24h"));assertEquals("PARSED",report.get("parseStatus"));
      assertEquals(List.of(),report.get("diagnostics"));
    });
  }

  @Test void surveyGeometryIsDisplayedOnceWithCanonicalNames() throws Exception {
    withScope(()->{
      var point=Map.of("md",100,"inclination",20,"azimuth",30,"tvd",90);
      var metadata=JSON.toJSONString(Map.of("engineering_tables",Map.of(),"business_measurements",Map.of("records",List.of(Map.of("md",100,"values",Map.of("inclination",20,"azimuth",30,"tvd",90))))));
      var jdbc=new JdbcTemplate(){@Override public List<Map<String,Object>> queryForList(String sql,Object... args){
        if(sql.contains("SELECT metadata_json"))return List.of(Map.of("metadata_json",metadata));
        if(sql.contains("SELECT extraction_id"))return List.of(Map.of("extraction_id",7,"payload_json",JSON.toJSONString(Map.of("kind","ACTUAL","rows",List.of(point)))));
        if(sql.contains("SELECT s.section_order"))return List.of();throw new AssertionError(sql);
      }};
      var view=new SourceParsedDataController(new SourceRegistrySupport(jdbc)).view(1L,2L,"",1,20);
      var groups=((List<?>)view.get("datasets")).stream().map(SourceRegistryController::obj).toList();
      assertEquals(1,groups.size());assertEquals("实际轨迹测斜数据",groups.get(0).get("title"));assertTrue(groups.stream().noneMatch(g->"mwd".equals(g.get("key"))));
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
        if(sql.contains("SELECT s.section_order")) return List.of();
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
