package com.ruoyi.web.controller.drilling.centers;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.TransactionDefinition;
import org.springframework.transaction.support.AbstractPlatformTransactionManager;
import org.springframework.transaction.support.DefaultTransactionStatus;

class BusinessEventLockOrderTest {
  @Test void qualityAndAlarmTakeParentWellBeforeGroupEvenWhenAlreadyDeduplicated(){
    var locks=new ArrayList<String>();
    var db=new JdbcTemplate(){
      @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
        assertTrue(sql.endsWith("FOR UPDATE"));locks.add(sql);return List.of();
      }
      @Override public <T>T queryForObject(String sql,Class<T> type,Object... args){return type.cast(1);}
    };
    var tx=new AbstractPlatformTransactionManager(){
      protected Object doGetTransaction(){return new Object();}
      protected void doBegin(Object t,TransactionDefinition d){}
      protected void doCommit(DefaultTransactionStatus s){}
      protected void doRollback(DefaultTransactionStatus s){}
    };
    var events=new BusinessEventService(new BusinessCenterSupport(db),tx);
    events.quality(1L,2L,null,"DUPLICATE","same",Map.of(),"duplicate");
    events.alert(1L,2L,"ANTI_COLLISION_RISK","same","risk",Map.of());
    assertEquals(4,locks.size());
    for(int offset:new int[]{0,2}){
      assertTrue(locks.get(offset).contains("FROM drilling_well WHERE well_id=?"));
      assertTrue(locks.get(offset+1).contains("FROM drilling_well_group WHERE well_group_id=?"));
    }
  }
}
