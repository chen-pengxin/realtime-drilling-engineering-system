package com.ruoyi.web.controller.drilling;

import java.util.*;
import java.util.concurrent.atomic.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import static org.junit.jupiter.api.Assertions.*;

class AutomationRelationFingerprintTest {
  @Test void immutableReferenceDigestsAreReadOnceAndNewReferenceVersionsStillInvalidateInputs(){
    var version=new AtomicLong(1000);var digest=new AtomicReference<>("a".repeat(64));var reads=new AtomicInteger();
    var inputs=new AutomationInputs(database(version,digest,reads),null,null);
    String first=inputs.relationsHash(63L);
    assertEquals(first,inputs.relationsHash(63L));assertEquals(1,reads.get());
    version.incrementAndGet();digest.set("b".repeat(64));
    assertNotEquals(first,inputs.relationsHash(63L),"参考或误差参数编辑应发布新版本并使旧输入失效");
    assertEquals(2,reads.get());
  }
  @Test void appendingMeasurementsWithTheSameReferenceDoesNotBecomeAFieldRelationshipChange(){
    var version=new AtomicLong(1000);var digest=new AtomicReference<>("a".repeat(64));var reads=new AtomicInteger();
    var inputs=new AutomationInputs(database(version,digest,reads),null,null);
    String first=inputs.relationsHash(63L);version.incrementAndGet();
    assertEquals(first,inputs.relationsHash(63L));assertEquals(2,reads.get());
  }
  @Test void editingABhaRunInvalidatesSealedInputs(){
    var run=new AtomicReference<>("c".repeat(64));
    var inputs=new AutomationInputs(database(new AtomicLong(1000),new AtomicReference<>("a".repeat(64)),new AtomicInteger(),run),null,null);
    String relations=inputs.relationsHash(63L),scope=inputs.scopeHash(63L);
    assertEquals(relations,inputs.relationsHash(63L));run.set("d".repeat(64));
    assertNotEquals(relations,inputs.relationsHash(63L));assertNotEquals(scope,inputs.scopeHash(63L));
  }
  private static JdbcTemplate database(AtomicLong version,AtomicReference<String> digest,AtomicInteger reads){return database(version,digest,reads,new AtomicReference<>(""));}
  private static JdbcTemplate database(AtomicLong version,AtomicReference<String> digest,AtomicInteger reads,AtomicReference<String> run){
    return new JdbcTemplate(){
      @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
        assertArrayEquals(new Object[]{63L},args);
        if(sql.contains("FROM drilling_bha_run"))return List.of(Map.of("wellbore_id",531L,"row_order",0,"run_sha256",run.get()));
        if(sql.contains("FROM drilling_well_group_wellbore")){
          assertFalse(sql.contains("SHA2(b.reference_json"),"轮询排序不能读取或重新散列完整原件");
          assertTrue(sql.contains("ORDER BY x.wellbore_id,h.trajectory_kind"));
          return List.of(new HashMap<>(Map.of("wellbore_id",531L,"engineering_status","COMPLETED","status","ACTIVE","trajectory_kind","ACTUAL","quality_status","READY","reference_version",version.get())));
        }
        if(sql.contains("FROM drilling_neighbor_selection"))return List.of();
        throw new AssertionError(sql);
      }
      @Override public <T>T queryForObject(String sql,Class<T> type,Object... args){
        assertEquals("SELECT SHA2(reference_json,256) FROM drilling_trajectory_version WHERE survey_version_id=?",sql);
        assertArrayEquals(new Object[]{version.get()},args);reads.incrementAndGet();return type.cast(digest.get());
      }
      @Override public int update(String sql,Object... args){throw new AssertionError("fingerprinting must be read-only");}
    };
  }
}
