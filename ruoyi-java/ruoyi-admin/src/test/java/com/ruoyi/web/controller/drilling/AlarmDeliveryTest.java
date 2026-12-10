package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.support.TransactionSynchronizationManager;

class AlarmDeliveryTest {
  private JdbcTemplate recordingDb(){return new JdbcTemplate(){
    @Override public <T>T queryForObject(String sql,Class<T> type){return type.cast("{}");}
    @Override public Map<String,Object> queryForMap(String sql,Object... args){return new HashMap<>(Map.of("alarm_id",1L,"alarm_code","ANTI_COLLISION_RISK","status","OPEN"));}
    @Override public int update(String sql,Object... args){return 1;}
  };}

  @Test void transitionsAreDeliveredOnlyAfterCommitAndKeepEachField(){
    var fields=new ArrayList<Long>();java.util.function.Consumer<Long> listener=fields::add;
    AlarmNotifications.listen(listener);
    try{
      TransactionSynchronizationManager.initSynchronization();
      AlarmNotifications.record(recordingDb(),10L,1L,"YELLOW","RED","ACTUAL");
      AlarmNotifications.record(recordingDb(),20L,2L,"RED","BLUE","PREDICTED");
      assertTrue(fields.isEmpty());
      for(var synchronization:TransactionSynchronizationManager.getSynchronizations())synchronization.afterCommit();
      assertEquals(List.of(10L,20L),fields);
      TransactionSynchronizationManager.clearSynchronization();
      TransactionSynchronizationManager.initSynchronization();
      AlarmNotifications.record(recordingDb(),30L,3L,"YELLOW","RED","ACTUAL");
      // Rollback never invokes afterCommit.
      assertEquals(2,fields.size());
    }finally{TransactionSynchronizationManager.clearSynchronization();AlarmNotifications.unlisten(listener);}
  }

  @Test void alarmDeliveryDoesNotWaitForGeometrySnapshotsAndRecoversLateCommits() throws Exception {
    var queries=new LinkedBlockingQueue<Long>();var rows=new CopyOnWriteArrayList<Map<String,Object>>();
    var geometryStarted=new CountDownLatch(1);var releaseGeometry=new CountDownLatch(1);
    var db=new JdbcTemplate(){
      @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
        if(sql.startsWith("SELECT b.wellbore_id")){
          geometryStarted.countDown();try{releaseGeometry.await(3,TimeUnit.SECONDS);}catch(InterruptedException e){Thread.currentThread().interrupt();}return List.of();
        }
        if(!sql.startsWith("SELECT n.notification_id"))return List.of();
        assertTrue(sql.contains("n.well_group_id IN (10,20)"));
        assertEquals(1L,args[0]);long cursor=((Number)args[1]).longValue();queries.add(cursor);
        return rows.stream().filter(row->((Number)row.get("notification_id")).longValue()>cursor).toList();
      }
      @Override public Map<String,Object> queryForMap(String sql,Object... args){return Map.of();}
      @Override public <T>T queryForObject(String sql,Class<T> type){return type.cast("1");}
    };
    var stream=new AutomationEventStream(db);
    try{
      stream.subscribe(10L,99L,1L,"n.well_group_id IN (10,20)");
      stream.deliver();assertTrue(geometryStarted.await(1,TimeUnit.SECONDS));
      rows.add(Map.of("notification_id",100L,"well_group_id",20L,"payload_json","{}"));
      long started=System.nanoTime();AlarmNotifications.record(recordingDb(),20L,1L,"YELLOW","RED","ACTUAL");
      assertEquals(0L,queries.poll(900,TimeUnit.MILLISECONDS));
      assertTrue((System.nanoTime()-started)/1e6<1000);
      // A smaller auto-increment ID can commit after a larger one. It must
      // still be replayed from the durable inbox, across field boundaries.
      rows.add(Map.of("notification_id",98L,"well_group_id",10L,"payload_json","{}"));
      AlarmNotifications.record(recordingDb(),10L,2L,"RED","BLUE","ACTUAL");
      // If the previous delivery is finishing, the fallback performs replay.
      for(int i=0;i<10&&queries.isEmpty();i++){stream.deliverAlarms();Thread.sleep(10);}
      assertEquals(0L,queries.poll(900,TimeUnit.MILLISECONDS));
    }finally{releaseGeometry.countDown();stream.close();}
  }
}
