package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class SourceConstructionStatusImportTest {
  @Test void confirmedBoreGetsSourceStateWithoutChangingAnEstablishedState(){
    for(String initial:List.of("UNPLANNED","UNKNOWN","DRILLING","COMPLETED")){
      var db=new StateJdbc(initial);
      var service=new EngineeringTableService(new SourceRegistrySupport(db));
      service.importEntityBasic(Map.of("resolved_wellbore_id",7L),Map.of("engineering_tables",Map.of("basic",Map.of("construction_status","已完成"))));
      assertEquals(Set.of("UNPLANNED","UNKNOWN").contains(initial)?"COMPLETED":initial,db.state);
    }
  }

  @Test void missingUnknownAndUnresolvedStatesDoNotWrite(){
    var db=new StateJdbc("UNPLANNED");var service=new EngineeringTableService(new SourceRegistrySupport(db));
    for(Object source:List.of("未确认","设计方案已完成",""))
      service.importEntityBasic(Map.of("resolved_wellbore_id",7L),Map.of("engineering_tables",Map.of("basic",Map.of("construction_status",source))));
    service.importEntityBasic(Map.of(),Map.of("engineering_tables",Map.of("basic",Map.of("construction_status","已完成"))));
    assertEquals(0,db.writes);assertEquals("UNPLANNED",db.state);
  }

  static class StateJdbc extends JdbcTemplate {
    String state;int writes;
    StateJdbc(String state){this.state=state;}
    @Override public int update(String sql,Object... args){
      writes++;
      assertTrue(sql.contains("engineering_status IN ('UNPLANNED','UNKNOWN')"));
      assertEquals(7L,args[1]);
      if(!Set.of("UNPLANNED","UNKNOWN").contains(state))return 0;
      state=args[0].toString();return 1;
    }
  }
}
