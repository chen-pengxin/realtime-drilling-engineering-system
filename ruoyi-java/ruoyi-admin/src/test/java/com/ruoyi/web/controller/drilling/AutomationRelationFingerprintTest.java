package com.ruoyi.web.controller.drilling;

import java.util.*;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import static org.junit.jupiter.api.Assertions.*;

class AutomationRelationFingerprintTest {
  @Test void largeDocumentContentDoesNotEnterTheOrderedRelationshipRows(){
    var reference=new AtomicReference<>("a".repeat(64));
    var inputs=new AutomationInputs(database(reference),null,null);
    String first=inputs.relationsHash(63L);
    assertEquals(first,inputs.relationsHash(63L));
    reference.set("b".repeat(64));
    assertNotEquals(first,inputs.relationsHash(63L),"reference edits must still invalidate saved inputs");
  }

  private static JdbcTemplate database(AtomicReference<String> digest){
    return new JdbcTemplate(){
      @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
        assertArrayEquals(new Object[]{63L},args);
        if(sql.contains("FROM drilling_field_wellbore")){
          assertTrue(sql.contains("SHA2(t.reference_json,256) AS reference_sha256"));
          assertFalse(sql.contains("t.quality_status,t.reference_json FROM"),"full document JSON exhausts MySQL sort memory");
          assertTrue(sql.contains("ORDER BY x.wellbore_id,h.trajectory_kind"));
          return List.of(Map.of("wellbore_id",531L,"engineering_status","COMPLETED","status","ACTIVE","trajectory_kind","DESIGN","design_version",1000L,"quality_status","READY","reference_sha256",digest.get()));
        }
        if(sql.contains("FROM drilling_neighbor_selection"))return List.of();
        throw new AssertionError(sql);
      }
      @Override public int update(String sql,Object... args){throw new AssertionError("fingerprinting must be read-only");}
    };
  }
}
