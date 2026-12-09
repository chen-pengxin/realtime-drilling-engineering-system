package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class EngineeringLibraryNodeScopeTest {
  private static final long NODE_ID=3342L;

  @Test void contextFreeLookupPrefersTheOwningGroupForASharedNode(){
    var fixture=new Fixture();
    fixture.jdbc.rows=List.of(row(7,30,true),row(30,30,false));

    var selected=fixture.node(NODE_ID,false);

    assertEquals(30L,selected.get("well_group_id"));
    assertEquals("[30, false]",fixture.accessCalls.get(0).toString());
    assertTrue(fixture.jdbc.lastSql.contains("ORDER BY CASE WHEN n.well_group_id=w.well_group_id THEN 0 ELSE 1 END"));
  }

  @Test void resolvesTheDirectoryMappingForTheRequestedNeighborGroup(){
    var fixture=new Fixture();
    fixture.jdbc.rows=List.of(row(30,30,false),row(7,30,true));

    var selected=fixture.nodeInWellGroup(7L,NODE_ID,false);

    assertEquals(7L,selected.get("well_group_id"));
    assertEquals(30L,selected.get("owner_well_group_id"));
    assertEquals("[7, false]",fixture.accessCalls.get(0).toString());
    assertTrue(fixture.jdbc.lastSql.contains("WHERE n.node_id=? AND n.well_group_id=?"));
    assertEquals(List.of(NODE_ID,7L),Arrays.asList(fixture.jdbc.lastArgs));
  }

  @Test void neighborMappingIsReadableButCannotBeModified(){
    var fixture=new Fixture();
    fixture.jdbc.rows=List.of(row(30,30,false),row(7,30,true));

    var error=assertThrows(IllegalArgumentException.class,()->fixture.nodeInWellGroup(7L,NODE_ID,true));

    assertEquals("邻井引用节点为只读，不能修改",error.getMessage());
    assertEquals("[7, true]",fixture.accessCalls.get(0).toString());
  }

  @Test void rejectsAGroupWithoutItsOwnDirectoryMapping(){
    var fixture=new Fixture();
    fixture.jdbc.rows=List.of(row(30,30,false),row(7,30,true));

    var error=assertThrows(IllegalArgumentException.class,()->fixture.nodeInWellGroup(8L,NODE_ID,false));

    assertEquals("节点不属于所选井组",error.getMessage());
    assertEquals("[8, false]",fixture.accessCalls.get(0).toString());
  }

  @Test void owningGroupCanReadAndModifyItsDirectoryMapping(){
    var fixture=new Fixture();
    fixture.jdbc.rows=List.of(row(30,30,false),row(7,30,true));

    var selected=fixture.nodeInWellGroup(30L,NODE_ID,true);

    assertEquals(30L,selected.get("well_group_id"));
    assertEquals("[30, true]",fixture.accessCalls.get(0).toString());
  }

  private static Map<String,Object> row(long group,long owner,boolean referenceOnly){
    return Map.of("node_id",NODE_ID,"well_group_id",group,"owner_well_group_id",owner,
        "node_type","WELLBORE","status","ACTIVE","properties_json",referenceOnly?"{\"reference_only\":true}":"{}");
  }

  private static final class Fixture extends EngineeringLibraryService {
    final RecordingJdbc jdbc;
    final List<List<Object>> accessCalls=new ArrayList<>();
    Fixture(){this(new RecordingJdbc());}
    private Fixture(RecordingJdbc jdbc){super(new SourceRegistrySupport(jdbc),null);this.jdbc=jdbc;}
    @Override void access(Long group,boolean write){accessCalls.add(Arrays.asList(group,write));}
  }

  private static final class RecordingJdbc extends JdbcTemplate {
    List<Map<String,Object>> rows=List.of();
    String lastSql="";
    Object[] lastArgs=new Object[0];
    @Override public List<Map<String,Object>> queryForList(String sql,Object...args){
      lastSql=sql;lastArgs=args;
      if(sql.contains("WHERE n.node_id=? AND n.well_group_id=?"))
        return rows.stream().filter(row->same(row.get("node_id"),args[0])&&same(row.get("well_group_id"),args[1])).toList();
      if(sql.contains("WHERE n.node_id=? ORDER BY CASE WHEN n.well_group_id=w.well_group_id"))
        return rows.stream().filter(row->same(row.get("node_id"),args[0]))
            .sorted(Comparator.comparingInt(row->same(row.get("well_group_id"),row.get("owner_well_group_id"))?0:1)).toList();
      if(!sql.contains("WHERE n.node_id=?"))
        throw new AssertionError("Unexpected node lookup: "+sql);
      return rows.stream().filter(row->same(row.get("node_id"),args[0])).toList();
    }
    private static boolean same(Object left,Object right){return left instanceof Number a&&right instanceof Number b&&a.longValue()==b.longValue();}
  }
}
