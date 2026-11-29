package com.ruoyi.web.controller.drilling;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
class DrillingRowInsertTest {
 @Test void chunksKeepEveryValueNullAndRowOrder(){
  var received=new ArrayList<Object>();var widths=new ArrayList<Integer>();
  var db=new JdbcTemplate(){@Override public int update(String sql,Object... args){assertTrue(sql.startsWith("INSERT VALUES"));assertTrue(sql.endsWith(" ON DUPLICATE KEY UPDATE v=VALUES(v)"));assertEquals(args.length,sql.chars().filter(x->x=='?').count());widths.add(args.length);Collections.addAll(received,args);return 1;}};
  var rows=new ArrayList<Object[]>();var expected=new ArrayList<Object>();
  for(int i=0;i<451;i++){Object[] row={i,null,"中文 "+i};rows.add(row);Collections.addAll(expected,row);}
  DrillingRowInsert.insert(db,"INSERT VALUES",rows," ON DUPLICATE KEY UPDATE v=VALUES(v)");
  assertEquals(List.of(600,600,153),widths);assertEquals(expected,received);
 }
 @Test void emptyIsANoOpAndMismatchedColumnsFailBeforeWriting(){
  var db=new JdbcTemplate(){@Override public int update(String s,Object...a){fail("不得写库");return 0;}};
  DrillingRowInsert.insert(db,"x",List.of(),"");
  assertThrows(IllegalArgumentException.class,()->DrillingRowInsert.insert(db,"x",List.of(new Object[]{1},new Object[]{1,2}),""));
 }
}
