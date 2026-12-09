package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class SourceUnitEvidenceTest {
  @Test void noWellCannotBorrowAnotherWellsUnits(){
    var jdbc=new JdbcTemplate(){@Override public List<Map<String,Object>> queryForList(String sql,Object... args){fail("未确定井时不能读取单位依据");return List.of();}};
    assertTrue(SourceUnitEvidence.forWell(jdbc,null,1L).isEmpty());
  }
  @Test void bothCachedAndFormalDeclarationsStayScopedToTheWellAndExcludeCurrentFile(){
    var jdbc=new JdbcTemplate(){@Override public List<Map<String,Object>> queryForList(String sql,Object... args){
      if(sql.contains("drilling_file_parse_cache")){
        assertArrayEquals(new Object[]{7L,7L,7L,7L,12L},args);
        assertTrue(sql.contains("f.well_group_id=(SELECT well_group_id"));
        return List.of(Map.of("file_id",13L,"original_name","井史.doc","declarations","[{\"field\":\"wob\",\"unit\":\"kN\",\"locator\":\"a\"},{\"field\":\"drilling_time\",\"unit\":\"min/m\",\"file_id\":12,\"locator\":\"self\"}]"));
      }
      assertEquals(7L,args[1]);assertEquals(12L,args[2]);assertTrue(sql.contains("WHERE b.well_id=?"));
      return List.of(Map.of("file_id",13L,"original_name","井史.doc","evidence","{\"wob\":{\"unit\":\"kN\",\"locator\":\"a\"}}"));
    }};
    var units=SourceUnitEvidence.forWell(jdbc,7L,12L);
    assertEquals(1,units.size());assertEquals("wob",units.get(0).get("field"));assertEquals(13L,units.get(0).get("file_id"));
  }
}
