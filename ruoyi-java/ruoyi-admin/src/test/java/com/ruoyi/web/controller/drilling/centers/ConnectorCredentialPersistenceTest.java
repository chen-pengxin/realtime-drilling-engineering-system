package com.ruoyi.web.controller.drilling.centers;

import static org.junit.jupiter.api.Assertions.*;

import com.ruoyi.common.core.domain.entity.SysUser;
import com.ruoyi.common.utils.spring.SpringUtils;
import com.ruoyi.framework.security.DrillingDataScope;
import java.lang.reflect.Field;
import java.util.*;
import org.apache.shiro.mgt.DefaultSecurityManager;
import org.apache.shiro.subject.*;
import org.apache.shiro.util.ThreadContext;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Assumptions;
import org.springframework.beans.factory.support.DefaultListableBeanFactory;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.jdbc.datasource.SingleConnectionDataSource;

class ConnectorCredentialPersistenceTest {
  private static final String KEY = "00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff";
  private static final String SECRET = "credential-persistence-test-secret";

  @Test
  void saveWritesCiphertextAndDetailNeverReturnsIt() throws Exception {
    var db = new RecordingJdbc();
    var controller = controller(db, KEY);
    bindOperator();
    try {
      controller.save(13L, Map.of(
          "name", "isolated-credential-test",
          "type", "WITS_TCP",
          "endpoint", "tcp://127.0.0.1:19000",
          "credential", SECRET,
          "wellId", 42L,
          "config", Map.of("wellboreId", 84L)));

      assertNotNull(db.storedCredential, "保存接口必须写入连接器记录");
      assertNotEquals(SECRET, db.storedCredential);
      assertTrue(db.storedCredential.startsWith("enc:v1:"));
      assertEquals(SECRET, ConnectorCredentialVault.resolve(db.storedCredential, KEY));

      Map<String, Object> detail = controller.detail(13L, 77L);
      assertEquals(true, detail.get("credentialConfigured"));
      assertFalse(detail.containsKey("credential_ref"));
      assertFalse(detail.toString().contains(SECRET));
      assertFalse(detail.toString().contains(db.storedCredential));
    } finally {
      ThreadContext.unbindSubject();
    }
  }

  @Test
  void saveRejectsCredentialBeforeWritingWhenServerKeyIsMissing() throws Exception {
    var db = new RecordingJdbc();
    var controller = controller(db, "");
    bindOperator();
    try {
      assertThrows(IllegalArgumentException.class, () -> controller.save(13L, Map.of(
          "name", "isolated-credential-test",
          "type", "WITS_TCP",
          "endpoint", "tcp://127.0.0.1:19000",
          "credential", SECRET,
          "wellId", 42L,
          "config", Map.of("wellboreId", 84L))));
      assertNull(db.storedCredential, "密钥缺失时不得写入明文凭据");
    } finally {
      ThreadContext.unbindSubject();
    }
  }

  @Test
  void realMySqlSessionPersistsCiphertextAndKeepsItOutOfDetail() throws Exception {
    String url = System.getenv("RDES_CREDENTIAL_TEST_JDBC");
    Assumptions.assumeTrue(url != null, "isolated-session MySQL credential verification not requested");
    var physical = new DriverManagerDataSource(url,
        System.getenv().getOrDefault("MYSQL_USER", "root"), System.getenv("MYSQL_PASSWORD"));
    var session = new SingleConnectionDataSource(physical.getConnection(), true);
    var db = new JdbcTemplate(session);
    try {
      db.execute("CREATE TEMPORARY TABLE drilling_well (well_group_id BIGINT,well_id BIGINT,well_name VARCHAR(100),status VARCHAR(20))");
      db.execute("CREATE TEMPORARY TABLE drilling_wellbore (wellbore_id BIGINT,well_id BIGINT,wellbore_name VARCHAR(100))");
      db.execute("CREATE TEMPORARY TABLE drilling_well_group (well_group_id BIGINT,block_id BIGINT,well_group_name VARCHAR(100),status VARCHAR(1))");
      db.execute("CREATE TEMPORARY TABLE drilling_block (block_id BIGINT,block_name VARCHAR(100),status VARCHAR(1))");
      db.execute("CREATE TEMPORARY TABLE drilling_well_group_wellbore (well_group_id BIGINT,wellbore_id BIGINT)");
      db.execute("CREATE TEMPORARY TABLE drilling_realtime_connector (connector_id BIGINT AUTO_INCREMENT PRIMARY KEY,well_group_id BIGINT,well_id BIGINT,connector_name VARCHAR(128),connector_type VARCHAR(32),endpoint_uri VARCHAR(512),credential_ref VARCHAR(4096),config_json TEXT,cursor_json TEXT,status VARCHAR(20),last_heartbeat DATETIME,last_error TEXT,create_by VARCHAR(64),create_time DATETIME DEFAULT CURRENT_TIMESTAMP,update_by VARCHAR(64),update_time DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP)");
      db.execute("CREATE TEMPORARY TABLE drilling_connector_run (run_id BIGINT AUTO_INCREMENT PRIMARY KEY,connector_id BIGINT,well_group_id BIGINT,outcome VARCHAR(20),record_count INT,received_count INT,sent_count INT,acknowledged_count INT,parsed_count INT,invalid_count INT,duplicate_count INT,isolated_count INT,backfill_count INT,completeness_ratio DOUBLE,parse_success_ratio DOUBLE,latency_avg_ms DOUBLE,latency_p50_ms DOUBLE,latency_p95_ms DOUBLE,reconnect_count INT,source_time_skew_ms BIGINT,memory_start_bytes BIGINT,memory_end_bytes BIGINT,memory_growth_ratio DOUBLE,retention_until DATETIME,survey_version_id BIGINT,message TEXT,timings_json TEXT,create_by VARCHAR(64),create_time DATETIME)");
      db.execute("CREATE TEMPORARY TABLE drilling_operation_log (well_group_id BIGINT,user_id BIGINT,action VARCHAR(32),resource_type VARCHAR(32),resource_id VARCHAR(64),detail_json TEXT)");
      db.update("INSERT INTO drilling_well VALUES(13,42,'isolated-well','ACTIVE')");
      db.update("INSERT INTO drilling_wellbore VALUES(84,42,'isolated-bore')");
      db.update("INSERT INTO drilling_block VALUES(6,'isolated-block','0')");
      db.update("INSERT INTO drilling_well_group VALUES(13,6,'isolated-group','0')");
      db.update("INSERT INTO drilling_well_group_wellbore VALUES(13,84)");

      var controller = controller(db, KEY);
      bindOperator();
      try {
        var saved = controller.save(13L, Map.of(
            "name", "isolated-real-mysql-credential-test",
            "type", "WITS_TCP",
            "endpoint", "tcp://127.0.0.1:19000",
            "credential", SECRET,
            "wellId", 42L,
            "config", Map.of("wellboreId", 84L)));
        Long id = ((Number) saved.get("id")).longValue();
        String stored = db.queryForObject(
            "SELECT credential_ref FROM drilling_realtime_connector WHERE connector_id=?", String.class, id);
        assertNotEquals(SECRET, stored);
        assertTrue(stored.startsWith("enc:v1:"));
        assertEquals(SECRET, ConnectorCredentialVault.resolve(stored, KEY));

        var detail = controller.detail(13L, id);
        assertEquals(true, detail.get("credentialConfigured"));
        assertFalse(detail.containsKey("credential_ref"));
        assertFalse(detail.toString().contains(SECRET));
        assertFalse(detail.toString().contains(stored));
        for(int i=0;i<125;i++) db.update("INSERT INTO drilling_connector_run(connector_id,well_group_id,outcome,create_time) VALUES(?,13,'SUCCESS',NOW())",id);
        db.update("INSERT INTO drilling_connector_run(connector_id,well_group_id,outcome,create_time) VALUES(?,99,'FAILED',NOW())",id);
        var first=controller.runs(13L,id,Map.of("pageNum","1","pageSize","100"));
        var second=controller.runs(13L,id,Map.of("pageNum","2","pageSize","100"));
        assertEquals(125L,first.get("total"));
        assertEquals(100,((List<?>)first.get("rows")).size());
        assertEquals(25,((List<?>)second.get("rows")).size());
        assertEquals(0L,controller.runs(13L,id,Map.of("status","FAILED")).get("total"));
        // A shorter configured period must never remove evidence younger than 90 days.
        db.execute("CREATE TEMPORARY TABLE sys_config(config_key VARCHAR(100),config_value VARCHAR(100))");
        db.update("INSERT INTO sys_config VALUES('drilling.connector.logRetentionDays','1')");
        db.update("INSERT INTO drilling_connector_run(connector_id,well_group_id,outcome,create_time) VALUES(?,13,'AGE_89',DATE_SUB(NOW(),INTERVAL 89 DAY)),(?,13,'AGE_91',DATE_SUB(NOW(),INTERVAL 91 DAY))",id,id);
        controller.cleanupConnectorRunLedger();
        assertEquals(1,db.queryForObject("SELECT COUNT(*) FROM drilling_connector_run WHERE outcome='AGE_89'",Integer.class));
        assertEquals(0,db.queryForObject("SELECT COUNT(*) FROM drilling_connector_run WHERE outcome='AGE_91'",Integer.class));
      } finally {
        ThreadContext.unbindSubject();
      }
    } finally {
      session.destroy();
    }
  }

  private static ConnectorCenterController controller(JdbcTemplate db, String key) throws Exception {
    var scope = new DrillingDataScope(new JdbcTemplate(), null) {
      @Override public void requireAccess(Long id) {}
      @Override public void requireRole(Long id, String... roles) {}
    };
    var beans = new DefaultListableBeanFactory();
    beans.registerSingleton("drillingDataScope", scope);
    new SpringUtils().postProcessBeanFactory(beans);

    var controller = new ConnectorCenterController(new BusinessCenterSupport(db), null, null, null, null, null);
    Field credentialKey = ConnectorCenterController.class.getDeclaredField("credentialKey");
    credentialKey.setAccessible(true);
    credentialKey.set(controller, key);
    return controller;
  }

  private static void bindOperator() {
    var operator = new SysUser();
    operator.setUserId(91L);
    operator.setLoginName("isolated-credential-test");
    var manager = new DefaultSecurityManager();
    var subject = new Subject.Builder(manager)
        .principals(new SimplePrincipalCollection(operator, "isolated-credential-test"))
        .authenticated(true)
        .buildSubject();
    ThreadContext.bind(subject);
  }

  private static final class RecordingJdbc extends JdbcTemplate {
    private String storedCredential;
    private Map<String, Object> storedRow;

    @Override
    public <T> T queryForObject(String sql, Class<T> type, Object... args) {
      if (sql.startsWith("SELECT COUNT(*) FROM drilling_well WHERE")) return type.cast(1);
      if (sql.startsWith("SELECT COUNT(*) FROM drilling_well_group_wellbore")) return type.cast(1);
      if (sql.startsWith("SELECT connector_id FROM drilling_realtime_connector")) return type.cast(77L);
      throw new AssertionError("Unexpected query: " + sql);
    }

    @Override
    public List<Map<String, Object>> queryForList(String sql, Object... args) {
      if (sql.startsWith("SELECT b.wellbore_id")) return List.of(Map.of("wellbore_id", 84L));
      if (sql.startsWith("SELECT * FROM (")) return List.of(Map.of("record_key", "77", "well_group_id", 13L));
      if (sql.startsWith("SELECT * FROM drilling_realtime_connector"))
        return storedRow == null ? List.of() : List.of(storedRow);
      if (sql.startsWith("SELECT r.run_id")) return List.of();
      throw new AssertionError("Unexpected query: " + sql);
    }

    @Override
    public int update(String sql, Object... args) {
      if (sql.startsWith("INSERT INTO drilling_realtime_connector")) {
        storedCredential = Objects.toString(args[5]);
        var row = new LinkedHashMap<String, Object>();
        row.put("connector_id", 77L);
        row.put("well_group_id", 13L);
        row.put("well_id", 42L);
        row.put("connector_name", "isolated-credential-test");
        row.put("connector_type", "WITS_TCP");
        row.put("endpoint_uri", "tcp://127.0.0.1:19000");
        row.put("credential_ref", storedCredential);
        row.put("config_json", "{}");
        row.put("cursor_json", "{}");
        storedRow = row;
      }
      return 1;
    }
  }
}
