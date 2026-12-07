package com.ruoyi.web.controller.drilling;
import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicLong;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.support.TransactionSynchronizationManager;

class CollisionTimingTest {
  @Test void automaticDurationIncludesIngressQueuePreparationAlgorithmAndCommit() {
    var clock=new AtomicLong(8_000_000_000L);var output=new HashMap<String,Object>(Map.of("elapsed_seconds",4.109));
    var measurement=new CollisionTiming.Measurement(output,Map.of("origin","CONNECTOR_RECEIVE","started_at_epoch_ms",1000L,"event_at_epoch_ms",2000L),3_000_000_000L,3000L,3_500_000_000L,7_800_000_000L,clock::get);
    var timing=measurement.complete();
    assertEquals(7.,timing.get("end_to_end_seconds"));assertEquals(4.109,timing.get("algorithm_seconds"));
    assertEquals(2.,timing.get("queue_and_upstream_seconds"));assertEquals(.5,timing.get("input_preparation_seconds"));assertEquals(.2,timing.get("result_persistence_seconds"));
    assertEquals("DATA_RECEIVED_TO_RESULT_COMMIT",timing.get("scope"));assertEquals(true,timing.get("complete"));
  }
  @Test void metadataIsOnlyFinalizedAfterCommitAndKeepsBothTaskAndJobDurable() {
    var sql=new ArrayList<String>();
    var db=new JdbcTemplate(){@Override public int update(String statement,Object...args){sql.add(statement);assertTrue(args[0].toString().contains("end_to_end_seconds"));return 1;}};
    var output=new HashMap<String,Object>(Map.of("task_id",9L,"elapsed_seconds",1.));
    var measurement=new CollisionTiming.Measurement(output,Map.of("origin","MANUAL_REQUEST","started_at_epoch_ms",1000L),0,1000,100_000_000L,1_100_000_000L,()->1_200_000_000L);
    TransactionSynchronizationManager.initSynchronization();
    try {
      new AlgorithmResultStore(db,null).completeTimingAfterCommit(Map.of("well_group_id",13L),output,measurement,Map.of("job_id",2L,"event_id",1L));
      assertTrue(sql.isEmpty());assertEquals(false,measurement.timing.get("complete"));
      for(var callback:TransactionSynchronizationManager.getSynchronizations())callback.afterCommit();
      assertEquals(2,sql.size());assertTrue(sql.get(0).contains("anti_collision_task"));assertTrue(sql.get(1).contains("drilling_automation_job"));
      assertEquals(1.2,measurement.timing.get("end_to_end_seconds"));
    } finally {TransactionSynchronizationManager.clearSynchronization();}
  }
  @Test void rollbackDoesNotWriteSuccessTiming() {
    var db=new JdbcTemplate(){@Override public int update(String sql,Object...args){fail("rollback cannot publish timing");return 0;}};
    var out=new HashMap<String,Object>(Map.of("task_id",1L));
    var measure=CollisionTiming.manual(out,System.nanoTime(),System.currentTimeMillis(),System.nanoTime(),System.nanoTime());
    TransactionSynchronizationManager.initSynchronization();try{
      new AlgorithmResultStore(db,null).completeTimingAfterCommit(Map.of("well_group_id",1L),out,measure,null);
      for(var callback:TransactionSynchronizationManager.getSynchronizations())callback.afterCompletion(1);
      assertEquals(false,measure.timing.get("complete"));
    }finally{TransactionSynchronizationManager.clearSynchronization();}
  }
  @Test void predictionAndPlanningKeepTheirOwnCommittedTimingAndScope() {
    for(String kind:List.of("prediction_id","plan_id")) {
      var sql=new ArrayList<String>();
      var db=new JdbcTemplate(){@Override public int update(String statement,Object...args){sql.add(statement);return 1;}};
      var output=new HashMap<String,Object>(Map.of(kind,9L));
      var measurement=new CollisionTiming.Measurement(output,Map.of("origin",kind.equals("plan_id")?"REPLANNING_TRIGGER":"CONNECTOR_RECEIVE","started_at_epoch_ms",1000L),0,1500,100_000_000L,1_000_000_000L,()->1_200_000_000L);
      TransactionSynchronizationManager.initSynchronization();
      try {
        new AlgorithmResultStore(db,null).completeTimingAfterCommit(Map.of("well_group_id",71L),output,measurement,Map.of("job_id",2L,"event_id",1L));
        assertTrue(sql.isEmpty());
        for(var callback:TransactionSynchronizationManager.getSynchronizations())callback.afterCommit();
        assertTrue(sql.get(0).contains(kind.equals("plan_id")?"trajectory_plan":"prediction_task"));
        assertFalse(sql.get(0).contains("anti_collision_task"));
        assertEquals(kind.equals("plan_id")?"TRIGGER_TO_RESULT_COMMIT":"DATA_RECEIVED_TO_RESULT_COMMIT",measurement.timing.get("scope"));
        assertEquals(1.7,measurement.timing.get("end_to_end_seconds"));
      }finally{TransactionSynchronizationManager.clearSynchronization();}
    }
  }
  @Test void arrivalContextIsNestedAndCannotLeakAcrossBatches() {
    try(var first=CollisionTiming.received(1000,"CONNECTOR_RECEIVE")){
      assertEquals(1000L,CollisionTiming.origin().get("started_at_epoch_ms"));
      try(var second=CollisionTiming.gatewayReceived()){assertEquals(1000L,CollisionTiming.origin().get("started_at_epoch_ms"));}
      assertEquals(1000L,CollisionTiming.origin().get("started_at_epoch_ms"));
    }
    assertEquals("EVENT",CollisionTiming.origin().get("origin"));
  }
  @Test void clockSkewCannotBecomeZeroOrNegativeEndToEnd() {
    var out=new HashMap<String,Object>();
    var m=new CollisionTiming.Measurement(out,Map.of("origin","CONNECTOR_RECEIVE","started_at_epoch_ms",5000L),0,1000,0,100,()->1_000_000_000L);
    assertNull(m.complete().get("end_to_end_seconds"));assertEquals(false,m.timing.get("complete"));
  }
  @Test void historyRecoveryUsesRecordedEventAndJobTimesWithoutDatabaseWrites() {
    var db=new JdbcTemplate(){
      @Override public List<Map<String,Object>> queryForList(String sql,Object...args){return List.of(Map.of("event_created_at",new java.sql.Timestamp(1000),"started_at",new java.sql.Timestamp(2000),"finished_at",new java.sql.Timestamp(6000)));}
      @Override public int update(String sql,Object...args){fail("history recovery must be read-only");return 0;}
    };
    var out=new HashMap<String,Object>(Map.of("automation_job_id",1096L,"elapsed_seconds",4.109));
    CollisionTiming.recover(db,out);var timing=CollisionTiming.map(out);
    assertEquals(5.,timing.get("end_to_end_seconds"));assertEquals("EVENT_TO_TASK_FINISH",timing.get("scope"));assertEquals(true,timing.get("recovered_from_history"));
    var manual=new HashMap<String,Object>(Map.of("elapsed_seconds",4.109));CollisionTiming.recover(db,manual);
    assertNull(CollisionTiming.map(manual).get("end_to_end_seconds"));
  }
}
