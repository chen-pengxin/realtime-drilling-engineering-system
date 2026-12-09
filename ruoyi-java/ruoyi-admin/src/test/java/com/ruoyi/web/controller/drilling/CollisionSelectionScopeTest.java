package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicBoolean;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class CollisionSelectionScopeTest {
  @Test void editingAnotherReferencesNeighborsDoesNotInvalidateThisReferencesResult() {
    var included=new AtomicBoolean(true);
    var db=new JdbcTemplate(){
      @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
        if(sql.contains("FROM drilling_well_group_wellbore"))return List.of(Map.of("wellbore_id",10L,"survey_version_id",101L),Map.of("wellbore_id",20L,"survey_version_id",102L));
        assertTrue(sql.contains("reference_wellbore_id=(SELECT wellbore_id"));
        assertEquals(13L,args[0]);
        return List.of(Map.of("neighbor_wellbore_id",30L,"included",args[1].equals(101L)?included.get():true));
      }
    };
    var a=CollisionEvaluationContext.capture(db,13L,101L,List.of(),Map.of());
    var b=CollisionEvaluationContext.capture(db,13L,102L,List.of(),Map.of());
    included.set(false);
    assertFalse(CollisionEvaluationContext.matches(a,CollisionEvaluationContext.capture(db,13L,101L,List.of(),Map.of())));
    assertTrue(CollisionEvaluationContext.matches(b,CollisionEvaluationContext.capture(db,13L,102L,List.of(),Map.of())));
  }
  @Test void inFlightPublicationRejectsChangedNeighborSelection() {
    var db=new JdbcTemplate(){
      @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
        assertTrue(sql.contains("reference_wellbore_id=?"));assertArrayEquals(new Object[]{13L,10L},args);
        return List.of(Map.of("neighbor_wellbore_id",30L,"included",false));
      }
    };
    assertFalse(new AutomationInputs(db,null,null).matchesHeads(Map.of("well_group_id",13L,"wellbore_id",10L,"relations_hash","relations","neighbor_selection_hash","old-selection"),false,"relations"));
  }
}
