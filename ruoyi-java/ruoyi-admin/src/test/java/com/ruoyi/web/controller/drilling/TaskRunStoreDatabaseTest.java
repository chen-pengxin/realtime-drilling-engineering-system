package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;

import com.alibaba.fastjson.JSON;
import com.ruoyi.web.controller.drilling.centers.*;
import java.nio.charset.StandardCharsets;
import java.sql.Timestamp;
import java.util.*;
import java.util.concurrent.*;
import org.apache.shiro.util.ThreadContext;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.*;
import org.springframework.transaction.support.TransactionTemplate;

/** Real task-history writes from an unauthenticated worker in an empty disposable database. */
@EnabledIfEnvironmentVariable(named="RDES_TASK_RUN_TEST_URL",matches="jdbc:mysql://127[.]0[.]0[.]1:[0-9]+/drilling_verify_taskrun_[a-z0-9_]+[?].*")
class TaskRunStoreDatabaseTest {
  @Test void automaticResultAndHistoryCommitTogetherWithoutABrowserSession() throws Exception {
    var source = new DriverManagerDataSource(System.getenv("RDES_TASK_RUN_TEST_URL"),
        System.getenv().getOrDefault("MYSQL_USER", "root"), System.getenv("MYSQL_PASSWORD"));
    var db = new JdbcTemplate(source);
    assertEquals(0, db.queryForObject("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE()", Integer.class));
    var ddl = new ClassPathResource("drilling/business-centers.sql").getContentAsString(StandardCharsets.UTF_8);
    db.execute(ddl.substring(0, ddl.indexOf(';') + 1)); // The actual task-run table definition.
    db.execute("CREATE TABLE verification_result(id BIGINT PRIMARY KEY,task_type VARCHAR(32),result_json JSON) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci");
    var config = new EngineeringConfigService(db) {
      @Override public Map<String,Object> effective() { return Map.of("engineering_config_version", 3); }
    };
    var store = new TaskRunStore(new BusinessCenterSupport(db));
    AutomationRuntimeTest.inject(store, "engineeringConfigs", config);
    var tx = new TransactionTemplate(new DataSourceTransactionManager(source));
    var worker = Executors.newSingleThreadExecutor();
    try {
      worker.submit(() -> {
        assertNull(ThreadContext.getSubject());
        assertNull(ThreadContext.getSecurityManager());
        long id = 0;
        for (String type : List.of("PREDICTION", "COLLISION", "REPLANNING", "TRAINING")) {
          final long resultId = ++id;
          String actor = type.equals("TRAINING") ? "incremental-learning" : "closed-loop";
          tx.executeWithoutResult(s -> {
            db.update("INSERT INTO verification_result VALUES(?,?,?)", resultId, type, "{\"status\":\"SUCCEEDED\"}");
            if (type.equals("PREDICTION") || type.equals("TRAINING"))
              store.capture(type, resultId, 7L, Map.of("survey_version_id", 101), actor);
            else
              store.capture(type, resultId, 7L, Map.of("survey_version_id", 101),
                  Map.of("engineering_config_version", 3), new Timestamp(1700000000000L), actor);
          });
        }
        assertThrows(IllegalArgumentException.class, () -> tx.executeWithoutResult(s -> {
          db.update("INSERT INTO verification_result VALUES(99,'PREDICTION','{}')");
          store.capture("PREDICTION", 99, 7L, Map.of(), " ");
        }));
        assertEquals(0, db.queryForObject("SELECT COUNT(*) FROM verification_result WHERE id=99", Integer.class));
        assertNull(ThreadContext.getSubject());
        assertNull(ThreadContext.getSecurityManager());
      }).get(30, TimeUnit.SECONDS);
      new TaskRunStore(new BusinessCenterSupport(db)).recoverInterrupted();
      var rows = db.queryForList("SELECT r.task_type,r.status,r.create_by,r.input_json,r.config_json,v.result_json FROM drilling_task_run r JOIN verification_result v ON v.id=r.source_id AND v.task_type=r.task_type ORDER BY r.execution_id");
      assertEquals(4, rows.size());
      for (var row : rows) {
        assertEquals("LINKED", row.get("status"));
        assertEquals("TRAINING".equals(row.get("task_type")) ? "incremental-learning" : "closed-loop", row.get("create_by"));
        assertEquals(101, JSON.parseObject(row.get("input_json").toString()).getIntValue("survey_version_id"));
        assertEquals(3, JSON.parseObject(row.get("config_json").toString()).getIntValue("engineering_config_version"));
      }
      System.out.println("TASK_RUN_WORKER_DATABASE_RESULTS=" + JSON.toJSONString(rows));
    } finally {
      worker.shutdownNow(); // The runner physically drops this schema even on failure.
    }
  }
}
