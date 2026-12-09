package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import java.util.concurrent.*;
import java.lang.reflect.Method;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Assumptions;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.*;
import com.ruoyi.web.controller.drilling.centers.ConnectorRunLease;

/** Opt-in isolated MySQL tests with real competing schedulers and lease fencing. */
class ConcurrentRuntimeTest {
  static JdbcTemplate db(){
    String url=System.getenv("RDES_CONCURRENCY_JDBC");Assumptions.assumeTrue(url!=null);
    var db=new JdbcTemplate(new DriverManagerDataSource(url,System.getenv().getOrDefault("MYSQL_USER","root"),System.getenv("MYSQL_PASSWORD")));
    assertTrue(db.queryForObject("SELECT DATABASE()",String.class).startsWith("drilling_verify_concurrency_"));return db;
  }
  @Test void schemaStartupWaitsForPreviousInstanceAndReleasesOnReady() throws Exception {
    var db=db();var first=new DrillingSchemaInitialization.SchemaLease(db.getDataSource());
    try(var pool=Executors.newSingleThreadExecutor()){
      var entered=new CountDownLatch(1);
      var pending=pool.submit(()->{entered.countDown();return new DrillingSchemaInitialization.SchemaLease(db.getDataSource());});
      assertTrue(entered.await(2,TimeUnit.SECONDS));
      assertThrows(TimeoutException.class,()->pending.get(150,TimeUnit.MILLISECONDS));
      first.ready();var second=pending.get(5,TimeUnit.SECONDS);second.close();first.close();
    }finally{first.close();}
  }
  @Test void concurrentlyPersistedProfileRemainsVisibleAfterRepeatableReadSnapshot() throws Exception {
    var db=db();CollisionProfileBlocks.initialize(db);
    var manager=new DataSourceTransactionManager(db.getDataSource());
    var tx=new org.springframework.transaction.support.TransactionTemplate(manager);
    var snapshot=new CountDownLatch(1);var committed=new CountDownLatch(1);
    String key="a".repeat(64);
    var output=Map.<String,Object>of("profile_block_data",List.of(Map.of("key",key,"payload",List.of(Map.of("md",10)))),"results",List.of(Map.of("profile_blocks",List.of(Map.of("key",key)))));
    try(var pool=Executors.newFixedThreadPool(2)){
      var older=pool.submit(()->tx.executeWithoutResult(status->{
        assertEquals(0,db.queryForObject("SELECT COUNT(*) FROM drilling_collision_profile_block",Integer.class));snapshot.countDown();
        try{assertTrue(committed.await(5,TimeUnit.SECONDS));}catch(InterruptedException e){throw new RuntimeException(e);}
        CollisionProfileBlocks.store(db,new HashMap<>(output));
      }));
      assertTrue(snapshot.await(5,TimeUnit.SECONDS));
      tx.executeWithoutResult(status->CollisionProfileBlocks.store(db,new HashMap<>(output)));committed.countDown();
      older.get(5,TimeUnit.SECONDS);
    }
    assertEquals(1,db.queryForObject("SELECT COUNT(*) FROM drilling_collision_profile_block",Integer.class));
  }
  @Test void competingConnectorNodesHaveOneOwnerAndExpiredAttemptsCannotPublish() throws Exception {
    var db=db();var one=new ConnectorRunLease(db);one.initialize();var two=new ConnectorRunLease(db);
    db.update("INSERT INTO drilling_realtime_connector(connector_id,well_group_id,well_id,connector_name,connector_type,endpoint_uri,status,create_by) VALUES(99001,99001,99001,'并发接入','WITS_TCP','tcp://127.0.0.1:29999','ENABLED','qa')");
    var gate=new CountDownLatch(1);var tokens=new CopyOnWriteArrayList<String>();
    try(var pool=Executors.newFixedThreadPool(32)){
      var calls=new ArrayList<Future<?>>();
      for(int i=0;i<32;i++){var node=i%2==0?one:two;calls.add(pool.submit(()->{try{gate.await();var token=node.acquire(99001L,99001L,true);if(token!=null)tokens.add(token);}catch(InterruptedException e){throw new RuntimeException(e);}}));}
      gate.countDown();for(var call:calls)call.get(15,TimeUnit.SECONDS);
    }
    assertEquals(1,tokens.size());String old=tokens.get(0);
    db.update("UPDATE drilling_realtime_connector SET run_lease_until=TIMESTAMPADD(SECOND,-1,CURRENT_TIMESTAMP(3)) WHERE connector_id=99001");
    one.heartbeat();two.heartbeat();
    String fresh=two.acquire(99001L,99001L,true);assertNotNull(fresh);assertNotEquals(old,fresh);
    assertThrows(ConnectorRunLease.Lost.class,()->one.checkpoint(99001L,old,"UPDATE drilling_realtime_connector SET cursor_json='{}' WHERE connector_id=?",99001L));
    one.release(99001L,old);assertTrue(two.busy(99001L));
    two.checkpoint(99001L,fresh,"UPDATE drilling_realtime_connector SET cursor_json=? WHERE connector_id=?","{\"sequence\":10}",99001L);
    assertEquals(fresh,db.queryForObject("SELECT run_owner FROM drilling_realtime_connector WHERE connector_id=99001",String.class));
    two.release(99001L,fresh);assertFalse(two.busy(99001L));
  }
  @Test void configurationGuardUsesCurrentLeaseInsteadOfTransactionSnapshot() throws Exception {
    var db=db();var leases=new ConnectorRunLease(db);leases.initialize();
    db.update("INSERT INTO drilling_realtime_connector(connector_id,well_group_id,well_id,connector_name,connector_type,status) VALUES(99008,99008,99008,'配置竞争','WITS_TCP','DISABLED')");
    var tx=new org.springframework.transaction.support.TransactionTemplate(new DataSourceTransactionManager(db.getDataSource()));
    var snapshot=new CountDownLatch(1);var acquired=new CountDownLatch(1);
    try(var pool=Executors.newSingleThreadExecutor()){
      var save=pool.submit(()->tx.executeWithoutResult(s->{
        assertNull(db.queryForObject("SELECT run_owner FROM drilling_realtime_connector WHERE connector_id=99008",String.class));snapshot.countDown();
        try{assertTrue(acquired.await(5,TimeUnit.SECONDS));}catch(InterruptedException e){throw new RuntimeException(e);}
        assertThrows(IllegalArgumentException.class,()->leases.lockConfiguration(99008L,99008L),"保存配置不能依据事务旧快照绕过其他节点的新租约");
      }));
      assertTrue(snapshot.await(2,TimeUnit.SECONDS));String token=leases.acquire(99008L,99008L,false);assertNotNull(token);acquired.countDown();
      save.get(5,TimeUnit.SECONDS);leases.release(99008L,token);
      tx.executeWithoutResult(s->assertEquals("DISABLED",leases.lockConfiguration(99008L,99008L).get("status")));
    }
  }
  @Test void numericalSaturationKeepsDurableWorkWithoutConsumingFailureRetries(){
    var db=db();var coordinator=new AutomationCoordinator(db,new DataSourceTransactionManager(db.getDataSource()),null,null,null,null,null,null,null);
    db.update("INSERT INTO drilling_automation_job(event_id,well_group_id,wellbore_id,stage,status,owner,attempts,lease_until) VALUES(997000,99007,99700,'REPLANNING','RUNNING','old',1,TIMESTAMPADD(SECOND,60,CURRENT_TIMESTAMP(3)))");
    Long id=db.queryForObject("SELECT job_id FROM drilling_automation_job WHERE event_id=997000",Long.class);
    try{
      for(int i=0;i<8;i++){
        db.update("UPDATE drilling_automation_job SET status='RUNNING',owner='current',attempts=1,lease_until=TIMESTAMPADD(SECOND,60,CURRENT_TIMESTAMP(3)) WHERE job_id=?",id);
        coordinator.deferCapacity(Map.of("job_id",id,"owner","old"));
        assertEquals("RUNNING",db.queryForObject("SELECT status FROM drilling_automation_job WHERE job_id=?",String.class,id));
        coordinator.deferCapacity(Map.of("job_id",id,"owner","current"));
        var saved=db.queryForMap("SELECT status,attempts,owner FROM drilling_automation_job WHERE job_id=?",id);
        assertEquals("QUEUED",saved.get("status"));assertEquals(0,((Number)saved.get("attempts")).intValue());assertNull(saved.get("owner"));
      }
    }finally{coordinator.close();db.update("DELETE FROM drilling_automation_job WHERE job_id=?",id);}
  }
  @Test void eligibilityReadDoesNotHoldBoreWhileWaitingForIngestWellLock() throws Exception {
    var db=db();db.execute("CREATE TABLE IF NOT EXISTS drilling_well(well_id BIGINT PRIMARY KEY,status VARCHAR(32))");
    if(db.queryForObject("SELECT COUNT(*) FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='drilling_wellbore' AND column_name='engineering_status'",Integer.class)==0)
      db.execute("ALTER TABLE drilling_wellbore ADD COLUMN engineering_status VARCHAR(32)");
    db.execute("CREATE TABLE IF NOT EXISTS drilling_well_group_wellbore(well_group_id BIGINT,wellbore_id BIGINT,PRIMARY KEY(well_group_id,wellbore_id))");
    db.update("INSERT INTO drilling_well VALUES(99600,'DRILLING')");
    db.update("INSERT INTO drilling_wellbore(wellbore_id,well_id,wellbore_code,wellbore_name,engineering_status) VALUES(99600,99600,'LOCK','锁顺序验证','DRILLING')");
    db.update("INSERT INTO drilling_well_group_wellbore VALUES(99006,99600)");
    var tx=new org.springframework.transaction.support.TransactionTemplate(new DataSourceTransactionManager(db.getDataSource()));
    try(var pool=Executors.newSingleThreadExecutor()){
      var pending=new java.util.concurrent.atomic.AtomicReference<Future<Boolean>>();
      tx.executeWithoutResult(status->{
        db.queryForList("SELECT well_id FROM drilling_well WHERE well_id=99600 FOR UPDATE");
        pending.set(pool.submit(()->tx.execute(s->DrillingTargetPolicy.current(db,99006L,99600L))));
        try{Thread.sleep(150);}catch(InterruptedException e){throw new RuntimeException(e);}
        db.queryForList("SELECT wellbore_id FROM drilling_wellbore WHERE wellbore_id=99600 FOR UPDATE");
      });
      assertTrue(pending.get().get(5,TimeUnit.SECONDS));
    }
  }
  @Test void browserCollisionRepairCannotReplacePendingReceivePredictionTrigger(){
    var db=db();var coordinator=new AutomationCoordinator(db,new DataSourceTransactionManager(db.getDataSource()),null,null,null,null,null,null,null);
    try{
      db.update("INSERT INTO drilling_automation_pending(well_group_id,wellbore_id,event_id,event_type) VALUES(99005,99500,995000,'VERSION_CHANGED')");
      coordinator.queueCollisionRepair(99005L,99500L,995001L);
      var pending=db.queryForMap("SELECT event_id,event_type FROM drilling_automation_pending WHERE well_group_id=99005 AND wellbore_id=99500");
      assertEquals("VERSION_CHANGED",pending.get("event_type"));assertEquals(995000L,((Number)pending.get("event_id")).longValue());
      db.update("DELETE FROM drilling_automation_pending WHERE well_group_id=99005");
      coordinator.queueCollisionRepair(99005L,99500L,995002L);
      assertEquals("COLLISION_REPAIR",db.queryForObject("SELECT event_type FROM drilling_automation_pending WHERE well_group_id=99005",String.class));
    }finally{db.update("DELETE FROM drilling_automation_pending WHERE well_group_id=99005");coordinator.close();}
  }
  @Test void supersedingOneWellDoesNotLockAnotherWellQueuedForClaim() throws Exception {
    var db=db();var manager=new DataSourceTransactionManager(db.getDataSource());
    var coordinator=new AutomationCoordinator(db,manager,null,null,null,null,null,null,null);
    db.update("INSERT INTO drilling_automation_job(event_id,well_group_id,wellbore_id,stage) VALUES(994000,99004,99400,'COLLISION'),(994001,99004,99401,'PREPARE')");
    Long first=db.queryForObject("SELECT job_id FROM drilling_automation_job WHERE event_id=994000",Long.class);
    var tx=new org.springframework.transaction.support.TransactionTemplate(manager);
    var entered=new CountDownLatch(1);var release=new CountDownLatch(1);
    try(var pool=Executors.newFixedThreadPool(2)){
      var holding=pool.submit(()->tx.executeWithoutResult(s->{
        db.queryForList("SELECT job_id FROM drilling_automation_job WHERE job_id=? FOR UPDATE",first);entered.countDown();
        try{assertTrue(release.await(5,TimeUnit.SECONDS));}catch(InterruptedException e){throw new RuntimeException(e);}
        db.update("UPDATE drilling_automation_job SET status='RUNNING' WHERE job_id=?",first);
      }));
      try{
        assertTrue(entered.await(2,TimeUnit.SECONDS));
        var superseding=pool.submit(()->tx.executeWithoutResult(s->coordinator.supersedeQueued(99004L,99401L,"PREPARE",994002L)));
        superseding.get(2,TimeUnit.SECONDS);
        assertEquals("SUPERSEDED",db.queryForObject("SELECT status FROM drilling_automation_job WHERE event_id=994001",String.class));
      }finally{release.countDown();holding.get(5,TimeUnit.SECONDS);}
    }finally{db.update("DELETE FROM drilling_automation_job WHERE well_group_id=99004");coordinator.close();}
  }
  @Test void alarmReferencesCanPublishTogetherAndSameReferenceRemainsSerialized() throws Exception {
    var db=db();
    db.execute("CREATE TABLE IF NOT EXISTS drilling_well_group(well_group_id BIGINT PRIMARY KEY)");
    db.update("INSERT INTO drilling_well_group VALUES(99003)");
    db.update("INSERT INTO drilling_wellbore(wellbore_id,well_id,wellbore_code,wellbore_name) VALUES(99300,99300,'A','并发报警A'),(99301,99301,'B','并发报警B')");
    CollisionAlarmWriter.initialize(db);
    var tx=new org.springframework.transaction.support.TransactionTemplate(new DataSourceTransactionManager(db.getDataSource()));
    var entered=new CountDownLatch(2);var release=new CountDownLatch(1);
    try(var pool=Executors.newFixedThreadPool(3)){
      var calls=new ArrayList<Future<?>>();
      for(long bore:List.of(99300L,99301L))calls.add(pool.submit(()->tx.executeWithoutResult(s->{
        db.queryForList("SELECT wellbore_id FROM drilling_wellbore ORDER BY wellbore_id FOR SHARE");
        CollisionAlarmWriter.lockReference(db,99003L,bore);entered.countDown();
        try{assertTrue(release.await(5,TimeUnit.SECONDS));}catch(InterruptedException e){throw new RuntimeException(e);}
      })));
      try{
        assertTrue(entered.await(5,TimeUnit.SECONDS),"不同参考井的报警发布不能因邻井共享读锁而相互升级死锁");
        var same=pool.submit(()->tx.executeWithoutResult(s->CollisionAlarmWriter.lockReference(db,99003L,99300L)));
        assertThrows(TimeoutException.class,()->same.get(150,TimeUnit.MILLISECONDS));
        release.countDown();same.get(5,TimeUnit.SECONDS);for(var call:calls)call.get(5,TimeUnit.SECONDS);
      }finally{release.countDown();}
    }
    db.update("DELETE FROM drilling_well_group WHERE well_group_id=99003");
    assertEquals(0,db.queryForObject("SELECT COUNT(*) FROM drilling_alarm_reference_guard WHERE well_group_id=99003",Integer.class));
  }
  @Test void livePendingBehindDependentPreparationCannotDeadlockBothQueues() throws Exception {
    var db=db();var manager=new DataSourceTransactionManager(db.getDataSource());
    var configs=new EngineeringConfigService(db){@Override public Map<String,Object> defaults(){return Map.of();}};
    var coordinator=new AutomationCoordinator(db,manager,null,null,null,configs,null,null,null);
    Method claim=AutomationCoordinator.class.getDeclaredMethod("claim",boolean.class,boolean.class);claim.setAccessible(true);
    Method complete=AutomationCoordinator.class.getDeclaredMethod("complete",Map.class,String.class,Map.class);complete.setAccessible(true);
    Method release=AutomationCoordinator.class.getDeclaredMethod("releasePending");release.setAccessible(true);
    db.update("INSERT INTO drilling_wellbore(wellbore_id,well_id,wellbore_code,wellbore_name) VALUES(99200,99200,'PENDING','排队验证井')");
    db.update("INSERT INTO drilling_automation_event(event_id,well_group_id,wellbore_id,survey_version_id,trajectory_kind,event_key,timing_json) VALUES(992000,99002,99201,1,'ACTUAL','dependent',NULL),(992001,99002,99200,2,'ACTUAL','live','{}')");
    db.update("INSERT INTO drilling_automation_job(event_id,well_group_id,wellbore_id,stage) VALUES(992000,99002,99200,'PREPARE')");
    db.update("INSERT INTO drilling_automation_pending(well_group_id,wellbore_id,event_id,event_type,first_seen_at) VALUES(99002,99200,992001,'VERSION_CHANGED',TIMESTAMPADD(SECOND,-10,CURRENT_TIMESTAMP(3)))");
    try{
      release.invoke(coordinator);
      assertEquals(1,db.queryForObject("SELECT COUNT(*) FROM drilling_automation_pending WHERE well_group_id=99002",Integer.class));
      var dependent=(Map<String,Object>)claim.invoke(coordinator,true,false);
      assertNotNull(dependent,"依赖准备任务必须能释放实时事件所等待的井眼");
      assertEquals(992000L,((Number)dependent.get("event_id")).longValue());
      complete.invoke(coordinator,dependent,"SUPERSEDED",Map.of());
      release.invoke(coordinator);
      assertEquals(0,db.queryForObject("SELECT COUNT(*) FROM drilling_automation_pending WHERE well_group_id=99002",Integer.class));
      var live=(Map<String,Object>)claim.invoke(coordinator,true,true);assertNotNull(live);
      assertEquals(992001L,((Number)live.get("event_id")).longValue());
      complete.invoke(coordinator,live,"SUCCEEDED",Map.of());
    }finally{coordinator.close();}
  }
  @Test void twoSchedulersProcessEachWellStageOnceAndOldAttemptCannotFinishTheNewOne() throws Exception {
    var db=db();var manager=new DataSourceTransactionManager(db.getDataSource());
    var configs=new EngineeringConfigService(db){@Override public Map<String,Object> defaults(){return Map.of();}};
    var one=new AutomationCoordinator(db,manager,null,null,null,configs,null,null,null);
    var two=new AutomationCoordinator(db,manager,null,null,null,configs,null,null,null);
    Method claim=AutomationCoordinator.class.getDeclaredMethod("claim",boolean.class,boolean.class);claim.setAccessible(true);
    Method complete=AutomationCoordinator.class.getDeclaredMethod("complete",Map.class,String.class,Map.class);complete.setAccessible(true);
    Method recover=AutomationCoordinator.class.getDeclaredMethod("recoverExpired");recover.setAccessible(true);
    for(long i=0;i<16;i++){
      long bore=99100+i;
      db.update("INSERT INTO drilling_wellbore(wellbore_id,well_id,wellbore_code,wellbore_name) VALUES(?,?,?,?)",bore,bore,"C"+i,"并发井眼"+i);
      for(int j=0;j<3;j++){
        long event=991000+i*3+j;
        db.update("INSERT INTO drilling_automation_event(event_id,well_group_id,wellbore_id,survey_version_id,trajectory_kind,event_key,timing_json) VALUES(?,99001,?,1,'ACTUAL',?,'{}')",event,bore,"concurrency-"+event);
        db.update("INSERT INTO drilling_automation_job(event_id,well_group_id,wellbore_id,stage) VALUES(?,99001,?,'COLLISION')",event,bore);
      }
    }
    Set<Long> all=new HashSet<>();
    try(var pool=Executors.newFixedThreadPool(16)){
      for(int round=0;round<3;round++){
        var calls=new ArrayList<Future<Map<String,Object>>>();
        for(int i=0;i<32;i++){var node=i%2==0?one:two;calls.add(pool.submit(()->(Map<String,Object>)claim.invoke(node,true,true)));}
        var held=new ArrayList<Map<String,Object>>();Set<Object> bores=new HashSet<>();
        for(var call:calls){var job=call.get(20,TimeUnit.SECONDS);if(job==null)continue;assertTrue(bores.add(job.get("wellbore_id")));assertTrue(all.add(((Number)job.get("job_id")).longValue()));held.add(job);}
        assertEquals(16,held.size(),"independent wells must make progress despite earlier jobs of busy wells");
        if(round==0){
          var stale=held.get(0);db.update("UPDATE drilling_automation_job SET lease_until=TIMESTAMPADD(SECOND,-1,CURRENT_TIMESTAMP(3)) WHERE job_id=?",stale.get("job_id"));recover.invoke(one);
          var fresh=(Map<String,Object>)claim.invoke(one,true,true);assertNotNull(fresh);assertEquals(stale.get("job_id"),fresh.get("job_id"));assertNotEquals(stale.get("owner"),fresh.get("owner"));
          complete.invoke(one,stale,"SUCCEEDED",Map.of());assertEquals("RUNNING",db.queryForObject("SELECT status FROM drilling_automation_job WHERE job_id=?",String.class,stale.get("job_id")));
          held.set(0,fresh);
        }
        for(var job:held)complete.invoke(one,job,"SUCCEEDED",Map.of());
      }
    }finally{one.close();two.close();}
    assertEquals(48,all.size());
    assertEquals(48,db.queryForObject("SELECT COUNT(*) FROM drilling_automation_job WHERE well_group_id=99001 AND status='SUCCEEDED'",Integer.class));
  }
}
