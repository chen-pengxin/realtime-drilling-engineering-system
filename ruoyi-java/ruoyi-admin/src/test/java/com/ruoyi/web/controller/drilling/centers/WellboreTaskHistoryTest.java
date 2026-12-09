package com.ruoyi.web.controller.drilling.centers;

import static org.junit.jupiter.api.Assertions.*;
import com.ruoyi.framework.security.DrillingAccountPolicy;
import java.lang.reflect.Proxy;
import java.util.*;
import org.apache.shiro.authz.UnauthorizedException;
import org.apache.shiro.subject.Subject;
import org.apache.shiro.util.ThreadContext;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class WellboreTaskHistoryTest {
  @AfterEach void clearSubject() { ThreadContext.unbindSubject(); }

  private void grant(String permission) {
    ThreadContext.bind((Subject) Proxy.newProxyInstance(getClass().getClassLoader(),
        new Class<?>[]{Subject.class}, (proxy, method, args) -> {
          if (method.getName().equals("checkPermission")) {
            if (!Objects.equals(permission, args[0])) throw new UnauthorizedException("denied");
            return null;
          }
          return method.getReturnType()==boolean.class ? false : null;
        }));
  }

  static class Db extends JdbcTemplate {
    int members=1, reads;
    @Override public <T> T queryForObject(String sql, Class<T> type, Object... args) {
      assertTrue(sql.contains("drilling_well_group_wellbore"));
      assertArrayEquals(new Object[]{60L,501L},args);
      reads++;
      return type.cast(members);
    }
    @Override public Map<String,Object> queryForMap(String sql,Object... args) {
      assertTrue(sql.contains("prediction_task"));
      return Map.of("prediction_id",12L,"survey_version_id",942L);
    }
    @Override public List<Map<String,Object>> queryForList(String sql,Object... args) {
      return List.of();
    }
  }

  static class Support extends BusinessCenterSupport {
    long summaryBore=501;
    int pages, summaries;
    Support(Db db) { super(db); }
    @Override public void access(Long wellGroupId) {
      if(wellGroupId!=60L)throw new UnauthorizedException("well_group");
    }
    @Override public Map<String,Object> page(String source,Long wellGroupId,Map<String,String> p,
        Map<String,String> filters,Map<String,String> sorts) {
      assertEquals(60L,wellGroupId);assertEquals("PREDICTION",p.get("type"));
      assertEquals("501",p.get("wellboreId"));assertEquals("q.wellbore_id",filters.get("wellboreId"));
      pages++;return Map.of("rows",List.of(),"total",0);
    }
    @Override public Map<String,Object> row(String source,Long wellGroupId,String key,boolean lock) {
      access(wellGroupId);summaries++;
      return Map.of("record_id",12L,"record_key",key,"record_type","PREDICTION","well_group_id",wellGroupId,"wellbore_id",summaryBore);
    }
  }

  @Test void engineeringUsersCanReadLiveStatusAndCatalogWithoutBroadeningUnmappedApis(){
    var policy=new com.ruoyi.framework.security.DrillingAccountPolicy(null,null);
    for(String suffix:List.of("status","latest","events","notifications"))
      assertTrue(policy.requiredModules("/api/drilling/well-groups/60/automation/"+suffix).contains("realtime"));
    assertTrue(policy.requiredModules("/api/drilling/library/tree").contains("realtime"));
    assertTrue(policy.requiredModules("/api/algorithm/engine/catalog").contains("surveys"));
    assertTrue(policy.requiredWriteModules("/api/drilling/well-groups/60/automation/ensure-collision").contains("anticollision"));
    assertEquals(List.of(),policy.requiredModules("/api/drilling/unknown"));
  }
  @Test void eachTaskUsesItsOwnModuleInsteadOfTheGlobalHistoryModule() {
    var policy=new DrillingAccountPolicy(null,null);
    for(var pair:Map.of("COLLISION","anticollision","PREDICTION","prediction","REPLANNING","replanning").entrySet()) {
      String path="/api/drilling/well-groups/60/registry/wellbores/501/task-history/"+pair.getKey();
      assertEquals(List.of(pair.getValue()),policy.requiredModules(path));
      assertEquals(List.of(pair.getValue()),policy.requiredModules(path+"/"+pair.getKey()+":12"));
    }
    assertEquals(List.of("history"),policy.requiredModules("/api/drilling/centers/history"));
    assertEquals(List.of(),policy.requiredModules("/api/drilling/well-groups/60/registry/wellbores/501/task-history/TRAINING"));
    for(String detail:List.of("collision-profile","collision-rows"))
      assertEquals(List.of("anticollision","replanning","realtime"),policy.requiredModules("/api/drilling/well-groups/60/automation/"+detail));
  }

  @Test void predictionPermissionCanReadItsHistoryAndQueryParametersCannotChangeItsScope() {
    grant("drilling:prediction:list");var support=new Support(new Db());
    var controller=new WellboreTaskHistoryController(support);
    controller.list(60L,501L,"PREDICTION",Map.of("type","COLLISION","wellboreId","500","wellGroupId","999"));
    assertEquals(1,support.pages);
    assertNotNull(controller.detail(60L,501L,"PREDICTION","PREDICTION:12").get("record"));
  }

  @Test void anotherBoreAnotherTypeAndAnUnauthorizedFieldAreRejected() {
    grant("drilling:prediction:list");var db=new Db();var support=new Support(db);
    var controller=new WellboreTaskHistoryController(support);
    assertThrows(IllegalArgumentException.class,()->controller.detail(60L,501L,"PREDICTION","REPLANNING:12"));
    assertEquals(0,support.summaries);
    support.summaryBore=500;
    assertThrows(IllegalArgumentException.class,()->controller.detail(60L,501L,"PREDICTION","PREDICTION:12"));
    db.members=0;
    assertThrows(IllegalArgumentException.class,()->controller.list(60L,501L,"PREDICTION",Map.of()));
    assertThrows(UnauthorizedException.class,()->controller.list(61L,501L,"PREDICTION",Map.of()));
  }

  @Test void missingPermissionCannotReadTheDatabase() {
    grant("drilling:wellGroup:view");var db=new Db();var controller=new WellboreTaskHistoryController(new Support(db));
    assertThrows(UnauthorizedException.class,()->controller.list(60L,501L,"PREDICTION",Map.of()));
    assertEquals(0,db.reads);
  }
}
