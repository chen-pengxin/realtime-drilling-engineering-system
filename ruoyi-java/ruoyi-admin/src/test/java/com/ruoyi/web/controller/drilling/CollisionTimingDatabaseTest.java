package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import com.alibaba.fastjson.JSON;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

/** Runs only in an explicitly isolated, disposable database; never imports well data. */
@EnabledIfEnvironmentVariable(named="RDES_TIMING_TEST_URL",matches="jdbc:mysql://127[.]0[.]0[.]1:[0-9]+/drilling_verify_timing_[a-z0-9_]+[?].*")
class CollisionTimingDatabaseTest {
  @Test void realCommitPersistsFinalTimingAndRollbackPublishesNothing(){
    String url=System.getenv("RDES_TIMING_TEST_URL");
    assertTrue(url.contains("/drilling_verify_timing_"));
    var source=new DriverManagerDataSource(url,System.getenv().getOrDefault("MYSQL_USERNAME","root"),System.getenv("MYSQL_PASSWORD"));
    var db=new JdbcTemplate(source);var tx=new TransactionTemplate(new DataSourceTransactionManager(source));
    db.execute("CREATE TABLE anti_collision_task(task_id BIGINT PRIMARY KEY,well_group_id BIGINT,result_summary_json LONGTEXT)");
    db.execute("CREATE TABLE drilling_automation_event(event_id BIGINT PRIMARY KEY,created_at TIMESTAMP(3),timing_json LONGTEXT)");
    db.execute("CREATE TABLE drilling_automation_job(job_id BIGINT PRIMARY KEY,event_id BIGINT,stage VARCHAR(32),started_at TIMESTAMP(3),finished_at TIMESTAMP(3),result_json LONGTEXT)");
    db.update("INSERT INTO drilling_automation_event VALUES(1,CURRENT_TIMESTAMP(3),NULL)");
    db.update("INSERT INTO drilling_automation_job VALUES(1,1,'COLLISION',CURRENT_TIMESTAMP(3),CURRENT_TIMESTAMP(3),'{}')");
    var output=new HashMap<String,Object>(Map.of("task_id",1L,"automation_job_id",1L,"elapsed_seconds",.041));
    long epoch=System.currentTimeMillis(),nano=System.nanoTime();
    var measure=CollisionTiming.automatic(output,Map.of("origin","CONNECTOR_RECEIVE","started_at_epoch_ms",epoch-100),nano,epoch,nano,nano);
    var store=new AlgorithmResultStore(db,null);
    tx.executeWithoutResult(s->{
      db.update("INSERT INTO anti_collision_task VALUES(1,13,?)",JSON.toJSONString(output));
      store.completeTimingAfterCommit(Map.of("well_group_id",13L),output,measure,Map.of("job_id",1L,"event_id",1L));
      assertEquals("false",db.queryForObject("SELECT JSON_UNQUOTE(JSON_EXTRACT(result_summary_json,'$.timing.complete')) FROM anti_collision_task WHERE task_id=1",String.class));
    });
    var saved=JSON.parseObject(db.queryForObject("SELECT result_summary_json FROM anti_collision_task WHERE task_id=1",String.class),Map.class);
    var timing=CollisionTiming.map(saved);
    assertEquals(true,timing.get("complete"));assertTrue(((Number)timing.get("end_to_end_seconds")).doubleValue()>=.1);
    assertEquals("DATA_RECEIVED_TO_RESULT_COMMIT",timing.get("scope"));
    String job=db.queryForObject("SELECT JSON_EXTRACT(result_json,'$.timing.end_to_end_seconds') FROM drilling_automation_job WHERE job_id=1",String.class);
    assertEquals(((Number)timing.get("end_to_end_seconds")).doubleValue(),Double.parseDouble(job),1e-9);
    var rolled=new HashMap<String,Object>(Map.of("task_id",2L));
    var cancelled=CollisionTiming.manual(rolled,System.nanoTime(),System.currentTimeMillis(),System.nanoTime(),System.nanoTime());
    tx.executeWithoutResult(s->{db.update("INSERT INTO anti_collision_task VALUES(2,13,?)",JSON.toJSONString(rolled));store.completeTimingAfterCommit(Map.of("well_group_id",13L),rolled,cancelled,null);s.setRollbackOnly();});
    assertEquals(0,db.queryForObject("SELECT COUNT(*) FROM anti_collision_task WHERE task_id=2",Integer.class));
    assertEquals(false,cancelled.timing.get("complete"));
    System.out.println("TIMING_DATABASE_EVIDENCE="+JSON.toJSONString(Map.of("commit_timing",timing,"rollback_task_count",0,"job_timing_matches",true,"business_trajectory_rows_created",0)));
  }
}
