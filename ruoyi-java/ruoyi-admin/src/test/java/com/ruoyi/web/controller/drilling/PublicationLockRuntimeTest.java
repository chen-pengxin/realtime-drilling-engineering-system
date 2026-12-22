package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import java.util.concurrent.*;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Assumptions;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.transaction.TransactionDefinition;
import org.springframework.transaction.support.TransactionTemplate;

/** Publication locks on an empty, explicitly disposable MySQL database. */
class PublicationLockRuntimeTest {
  @Test void batchedGuardsCoverAllRowsAndAllowConcurrentPublishers() throws Exception {
    String url=System.getenv("RDES_PUBLICATION_TEST_JDBC");
    Assumptions.assumeTrue(url!=null,"disposable publication database not requested");
    try(var ds=new com.alibaba.druid.pool.DruidDataSource()){
      ds.setUrl(url);ds.setUsername("root");ds.setPassword(System.getenv("MYSQL_PASSWORD"));
      ds.setInitialSize(4);ds.setMaxActive(24);ds.init();var db=new JdbcTemplate(ds);
      assertTrue(db.queryForObject("SELECT DATABASE()",String.class).startsWith("drilling_verify_publication_"));
      db.execute("CREATE TABLE drilling_well(well_id BIGINT PRIMARY KEY,status VARCHAR(32))");
      db.execute("CREATE TABLE drilling_wellbore(wellbore_id BIGINT PRIMARY KEY,well_id BIGINT)");
      db.execute("CREATE TABLE drilling_well_group_wellbore(well_group_id BIGINT,wellbore_id BIGINT,PRIMARY KEY(well_group_id,wellbore_id))");
      db.execute("CREATE TABLE drilling_trajectory_head(wellbore_id BIGINT,trajectory_kind VARCHAR(32),survey_version_id BIGINT,PRIMARY KEY(wellbore_id,trajectory_kind))");
      db.execute("CREATE TABLE drilling_engineering_config(config_version BIGINT PRIMARY KEY)");
      db.update("INSERT INTO drilling_engineering_config VALUES(1)");
      for(long id=1;id<=60;id++){
        db.update("INSERT INTO drilling_well VALUES(?,'DRILLING')",id);
        db.update("INSERT INTO drilling_wellbore VALUES(?,?)",id,id);
        db.update("INSERT INTO drilling_well_group_wellbore VALUES(100,?)",id);
        db.update("INSERT INTO drilling_trajectory_head VALUES(?,'ACTUAL',1),(?,'DESIGN',2)",id,id);
      }
      db.update("INSERT INTO drilling_well VALUES(1000,'DRILLING')");
      var tx=new TransactionTemplate(new DataSourceTransactionManager(ds));tx.setIsolationLevel(TransactionDefinition.ISOLATION_READ_COMMITTED);
      var inputs=new AutomationInputs(db,null,null);var entered=new CountDownLatch(2);var release=new CountDownLatch(1);
      try(var pool=Executors.newFixedThreadPool(20)){
        var publishers=new ArrayList<Future<?>>();
        for(int i=0;i<2;i++)publishers.add(pool.submit(()->tx.executeWithoutResult(s->{
          inputs.lockPublication(100L);entered.countDown();
          try{assertTrue(release.await(10,TimeUnit.SECONDS));}catch(InterruptedException e){throw new RuntimeException(e);}
        })));
        try{
          assertTrue(entered.await(5,TimeUnit.SECONDS),"independent publishers must share the complete guard");
          var attempted=new CountDownLatch(10);var writers=new ArrayList<Future<?>>();
          for(long id:List.of(1L,60L))for(String sql:List.of(
              "UPDATE drilling_well SET status='CHANGED' WHERE well_id=?",
              "UPDATE drilling_wellbore SET well_id=well_id WHERE wellbore_id=?",
              "UPDATE drilling_trajectory_head SET survey_version_id=3 WHERE wellbore_id=? AND trajectory_kind='ACTUAL'",
              "UPDATE drilling_trajectory_head SET survey_version_id=4 WHERE wellbore_id=? AND trajectory_kind='DESIGN'",
              "DELETE FROM drilling_well_group_wellbore WHERE well_group_id=100 AND wellbore_id=?"))
            writers.add(pool.submit(()->{attempted.countDown();db.update(sql,id);}));
          assertTrue(attempted.await(2,TimeUnit.SECONDS));
          // An unrelated well remains writable while both publishers hold locks.
          pool.submit(()->db.update("UPDATE drilling_well SET status='CHANGED' WHERE well_id=1000")).get(2,TimeUnit.SECONDS);
          Thread.sleep(150);
          assertTrue(writers.stream().noneMatch(Future::isDone),"every selected well, bore, head and membership must remain protected");
          release.countDown();for(var call:writers)call.get(5,TimeUnit.SECONDS);
        }finally{release.countDown();for(var call:publishers)call.get(5,TimeUnit.SECONDS);}
      }
    }
  }
}
