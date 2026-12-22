package com.ruoyi.web.controller.drilling.centers;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class ConnectorScopeTest {
  static class Db extends JdbcTemplate {
    final List<String> queries=new ArrayList<>();
    final List<List<Object>> parameters=new ArrayList<>();
    @Override public <T>T queryForObject(String sql,Class<T> type,Object... args){queries.add(sql);parameters.add(Arrays.asList(args));return type.cast(2L);}
    @Override public List<Map<String,Object>> queryForList(String sql,Object... args){queries.add(sql);parameters.add(Arrays.asList(args));return List.of(Map.of("record_key","11","well_group_id",71L));}
  }
  @Test void allGroupsAndEachHierarchyFilterKeepPermissionPredicateAndBoundParameters(){
    for(String filter:List.of("","blockId","wellId","wellboreId")){
      var db=new Db();
      var support=new BusinessCenterSupport(db){
        @Override protected String visibleGroupPredicate(String column){assertEquals("q.well_group_id",column);return column+" IN (71,95)";}
        @Override public void access(Long id){fail("All-group reads must use the permission predicate");}
      };
      var controller=new ConnectorCenterController(support,null,null,null,null,null);
      try{
        Map<String,String> query=filter.isEmpty()?Map.of():Map.of(filter,"740");
        var page=controller.list(null,query);
        assertEquals(2L,page.get("total"));
        for(String sql:db.queries){assertTrue(sql.contains("q.well_group_id IN (71,95)"));assertTrue(sql.contains("b.status='0'"));}
        if(!filter.isEmpty()){assertTrue(db.queries.get(0).contains(" = ?"));assertEquals("740",db.parameters.get(0).get(0));}
      }finally{controller.closeWorkers();}
    }
  }
  @Test void selectedGroupStillRequiresAccessAndScopesBothCountAndPage(){
    var db=new Db();var checked=new ArrayList<Long>();
    var support=new BusinessCenterSupport(db){@Override public void access(Long id){checked.add(id);if(id!=71L)throw new org.apache.shiro.authz.UnauthorizedException();}};
    var controller=new ConnectorCenterController(support,null,null,null,null,null);
    try{
      controller.list(71L,Map.of("keyword","_%"));assertEquals(List.of(71L),checked);
      for(int i=0;i<2;i++){assertTrue(db.queries.get(i).contains("q.well_group_id=?"));assertEquals(71L,db.parameters.get(i).get(0));assertTrue(db.parameters.get(i).contains("%=_=%%"));}
      assertThrows(org.apache.shiro.authz.UnauthorizedException.class,()->controller.list(72L,Map.of()));
      assertEquals(2,db.queries.size());
    }finally{controller.closeWorkers();}
  }
}
