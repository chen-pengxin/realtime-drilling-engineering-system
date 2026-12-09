package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;

import java.lang.reflect.InvocationTargetException;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;

class SourceAutoWellboreImportTest {
  @Test
  void trajectoryImportWithoutWellboreCreatesOneNamedMainBore() throws Exception {
    var db = new ImportJdbc();
    var support = new SourceRegistrySupport(db);
    var versions = new TrajectoryVersionSupport(support);
    var library = new StubLibrary(support, versions);
    var controller = new SourceRegistryController(
        support, null, null, null, null, library, null, null, new DataSourceTransactionManager());
    var confirmed = new LinkedHashMap<String, Object>();
    confirmed.put("well", "TEST-WELL");
    confirmed.put("trajectory_kind", "ACTUAL");
    confirmed.put("document_role", "TRAJECTORY_DATA");

    invokeEnsureDirectory(controller, confirmed);

    assertEquals(66L, confirmed.get("resolved_wellbore_id"));
    assertEquals(55L, confirmed.get("resolved_node_id"));
    assertEquals("主井眼", confirmed.get("wellbore"));
    assertEquals(1, library.createdBores.size());
    assertEquals("WELLBORE", library.createdBores.get(0).get("nodeType"));
    assertEquals("主井眼", library.createdBores.get(0).get("name"));
    assertEquals("MAIN", library.createdBores.get(0).get("code"));
  }

  @Test
  void trajectoryImportReusesTheOnlyExistingWellbore() throws Exception {
    var db = new ImportJdbc();
    db.bores = List.of(Map.of("wellbore_id", 66L, "wellbore_code", "MAIN", "wellbore_name", "原主井眼"));
    var support = new SourceRegistrySupport(db);
    var library = new StubLibrary(support, new TrajectoryVersionSupport(support));
    var controller = new SourceRegistryController(
        support, null, null, null, null, library, null, null, new DataSourceTransactionManager());
    var confirmed = new LinkedHashMap<String, Object>(Map.of(
        "well", "TEST-WELL", "trajectory_kind", "ACTUAL", "document_role", "TRAJECTORY_DATA"));

    invokeEnsureDirectory(controller, confirmed);

    assertEquals(66L, confirmed.get("resolved_wellbore_id"));
    assertEquals("原主井眼", confirmed.get("wellbore"));
    assertTrue(library.createdBores.isEmpty());
  }

  @Test
  void trajectoryImportRejectsAmbiguousExistingWellbores() {
    var db = new ImportJdbc();
    db.bores = List.of(Map.of("wellbore_id", 66L), Map.of("wellbore_id", 67L));
    var support = new SourceRegistrySupport(db);
    var library = new StubLibrary(support, new TrajectoryVersionSupport(support));
    var controller = new SourceRegistryController(
        support, null, null, null, null, library, null, null, new DataSourceTransactionManager());
    var confirmed = new LinkedHashMap<String, Object>(Map.of(
        "well", "TEST-WELL", "trajectory_kind", "ACTUAL", "document_role", "TRAJECTORY_DATA"));

    var error = assertThrows(IllegalArgumentException.class, () -> invokeEnsureDirectory(controller, confirmed));

    assertTrue(error.getMessage().contains("多个井眼"));
    assertTrue(library.createdBores.isEmpty());
    assertFalse(confirmed.containsKey("resolved_wellbore_id"));
  }

  @Test
  void nonTrajectoryImportWithoutWellboreDoesNotCreateABore() throws Exception {
    var support = new SourceRegistrySupport(new ImportJdbc());
    var versions = new TrajectoryVersionSupport(support);
    var library = new StubLibrary(support, versions);
    var controller = new SourceRegistryController(
        support, null, null, null, null, library, null, null, new DataSourceTransactionManager());
    var confirmed = new LinkedHashMap<String, Object>();
    confirmed.put("well", "TEST-WELL");
    confirmed.put("trajectory_kind", "DESIGN");
    confirmed.put("document_role", "ENGINEERING_DOCUMENT");

    invokeEnsureDirectory(controller, confirmed);

    assertEquals(33L, confirmed.get("resolved_node_id"));
    assertFalse(confirmed.containsKey("resolved_wellbore_id"));
    assertTrue(library.createdBores.isEmpty());
  }

  private static void invokeEnsureDirectory(SourceRegistryController controller, Map<String, Object> confirmed)
      throws Exception {
    var method = SourceRegistryController.class.getDeclaredMethod("ensureConfirmedDirectory", Long.class, Map.class);
    method.setAccessible(true);
    try {
      method.invoke(controller, 7L, confirmed);
    } catch (InvocationTargetException error) {
      if (error.getCause() instanceof Exception cause) throw cause;
      throw error;
    }
  }

  static class StubLibrary extends EngineeringLibraryService {
    final List<Map<String, Object>> createdBores = new ArrayList<>();
    StubLibrary(SourceRegistrySupport support, TrajectoryVersionSupport versions) { super(support, versions); }
    @Override public Map<String, Object> node(Long id, boolean write) {
      assertEquals(33L, id);
      return Map.of("node_id", 33L, "well_id", 22L, "well_group_id", 7L);
    }
    @Override public Map<String, Object> createNode(Map<String, Object> body) {
      createdBores.add(new LinkedHashMap<>(body));
      return Map.of("node_id", 55L, "wellbore_id", 66L, "wellbore_code", "MAIN", "wellbore_name", "主井眼");
    }
  }

  static class ImportJdbc extends JdbcTemplate {
    List<Map<String, Object>> bores = List.of();
    @Override public Map<String, Object> queryForMap(String sql, Object... args) {
      assertTrue(sql.startsWith("SELECT f.well_group_id,f.block_id"));
      return Map.of("well_group_id", 7L, "block_id", 3L,
          "well_group_code", "TEST-GROUP", "well_group_name", "TEST-GROUP",
          "block_code", "TEST-BLOCK", "block_name", "TEST-BLOCK");
    }
    @Override public List<Map<String, Object>> queryForList(String sql, Object... args) {
      if (sql.startsWith("SELECT w.well_id,n.node_id,n.node_name FROM drilling_well w"))
        return List.of(Map.of("well_id", 22L, "node_id", 33L, "node_name", "TEST-WELL"));
      if (sql.startsWith("SELECT wellbore_id,wellbore_code,wellbore_name FROM drilling_wellbore"))
        return bores;
      if (sql.startsWith("SELECT n.node_id FROM drilling_wellbore b JOIN"))
        return List.of(Map.of("node_id", 55L));
      throw new AssertionError(sql);
    }
    @Override public <T> T queryForObject(String sql, Class<T> type, Object... args) {
      if (sql.startsWith("SELECT well_id FROM drilling_well WHERE well_id=? FOR UPDATE")) return type.cast(22L);
      if (sql.startsWith("SELECT COUNT(*) FROM drilling_wellbore")) return type.cast(0);
      if (sql.startsWith("SELECT wellbore_id FROM "+FileSql.DIRECTORIES+" drilling_engineering_node")) return type.cast(66L);
      throw new AssertionError(sql);
    }
  }
}
