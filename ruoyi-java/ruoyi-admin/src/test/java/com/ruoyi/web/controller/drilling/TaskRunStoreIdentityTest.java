package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;

import com.alibaba.fastjson.JSON;
import com.ruoyi.common.core.domain.entity.SysUser;
import com.ruoyi.web.controller.drilling.centers.BusinessCenterSupport;
import com.ruoyi.web.controller.drilling.centers.TaskRunStore;
import java.sql.Timestamp;
import java.util.*;
import org.apache.shiro.mgt.DefaultSecurityManager;
import org.apache.shiro.subject.*;
import org.apache.shiro.util.ThreadContext;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class TaskRunStoreIdentityTest {
  static class Db extends JdbcTemplate {
    final List<Object[]> writes = new ArrayList<>();
    @Override public int update(String sql, Object... args) {
      assertTrue(sql.startsWith("INSERT INTO drilling_task_run("));
      writes.add(args);
      return 1;
    }
  }

  private TaskRunStore store(Db db) throws Exception {
    var store = new TaskRunStore(new BusinessCenterSupport(db));
    AutomationRuntimeTest.inject(store, "engineeringConfigs", new EngineeringConfigService(db) {
      @Override public Map<String,Object> effective() { return Map.of("engineering_config_version", 3); }
    });
    return store;
  }

  @Test void backgroundResultsUseExplicitIdentityWithoutWebSecurityContext() throws Exception {
    assertNull(ThreadContext.getSubject());
    assertNull(ThreadContext.getSecurityManager());
    var db = new Db();
    var store = store(db);
    var started = new Timestamp(1700000000000L);
    store.capture("PREDICTION", 11, 7L, Map.of("survey_version_id", 101), "closed-loop");
    for (String type : List.of("COLLISION", "REPLANNING"))
      store.capture(type, 12, 7L, Map.of("survey_version_id", 101),
          Map.of("engineering_config_version", 3), started, "closed-loop");
    store.capture("TRAINING", 13, 7L, Map.of("dataset_id", 8), "incremental-learning");
    assertEquals(4, db.writes.size());
    for (int i = 0; i < 4; i++) {
      var args = db.writes.get(i);
      assertEquals(7L, args[2]);
      assertEquals(3, JSON.parseObject((String) args[4]).getIntValue("engineering_config_version"));
      assertEquals(i == 3 ? "incremental-learning" : "closed-loop", args[6]);
    }
    assertEquals(started, db.writes.get(1)[5]);
    assertNull(ThreadContext.getSubject());
    assertNull(ThreadContext.getSecurityManager());
  }

  @Test void manualResultsKeepTheAuthenticatedOperator() throws Exception {
    var db = new Db();
    var store = store(db);
    var security = new DefaultSecurityManager();
    var user = new SysUser();
    user.setUserId(42L);
    user.setLoginName("manual-engineer");
    var subject = new Subject.Builder(security)
        .principals(new SimplePrincipalCollection(user, "test"))
        .authenticated(true).buildSubject();
    ThreadContext.bind(subject);
    try {
      store.capture("PREDICTION", 1, 7L, Map.of("survey_version_id", 101));
      store.capture("COLLISION", 2, 7L, Map.of(), Map.of(), new Timestamp(1700000000000L));
      assertEquals(2, db.writes.size());
      assertTrue(db.writes.stream().allMatch(args -> "manual-engineer".equals(args[6])));
      assertSame(subject, ThreadContext.getSubject());
    } finally {
      ThreadContext.unbindSubject();
      security.destroy();
    }
  }

  @Test void blankServiceIdentityCannotCreateAnUnattributedRecord() throws Exception {
    var db = new Db();
    var store = store(db);
    for (String actor : Arrays.asList(null, "", " "))
      assertThrows(IllegalArgumentException.class,
          () -> store.capture("PREDICTION", 1, 7L, Map.of(), actor));
    assertTrue(db.writes.isEmpty());
  }

  @Test void explicitWorkerIdentityDoesNotBorrowTheCallingUser() throws Exception {
    var db = new Db();
    var store = store(db);
    var security = new DefaultSecurityManager();
    ThreadContext.bind(new Subject.Builder(security).buildSubject());
    try {
      store.capture("PREDICTION", 1, 7L, Map.of(), "closed-loop");
      assertEquals("closed-loop", db.writes.get(0)[6]);
    } finally {
      ThreadContext.unbindSubject();
      security.destroy();
    }
  }
}
