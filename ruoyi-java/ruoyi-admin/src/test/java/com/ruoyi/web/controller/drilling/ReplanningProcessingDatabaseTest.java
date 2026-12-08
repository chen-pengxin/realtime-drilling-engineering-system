package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import com.ruoyi.web.controller.drilling.centers.*;
import com.ruoyi.common.core.domain.entity.SysUser;
import java.util.*;
import java.util.concurrent.*;
import org.junit.jupiter.api.*;
import org.springframework.aop.framework.ProxyFactory;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.*;
import org.springframework.transaction.annotation.AnnotationTransactionAttributeSource;
import org.springframework.transaction.interceptor.TransactionInterceptor;

/** Opt-in disposable MySQL schema. No engineering dataset is read or changed. */
class ReplanningProcessingDatabaseTest {
  @Test void notificationReceiptsProcessingAndConcurrentSubmission() throws Exception {
    String url=System.getenv("RDES_REPLANNING_JDBC");
    Assumptions.assumeTrue(url!=null,"disposable replanning database not requested");
    var db=new JdbcTemplate(new DriverManagerDataSource(url,System.getenv().getOrDefault("MYSQL_USER","root"),System.getenv("MYSQL_PASSWORD")));
    assertTrue(db.queryForObject("SELECT DATABASE()",String.class).startsWith("drilling_verify_replanning_"));
    db.execute("CREATE TABLE drilling_wellbore(wellbore_id BIGINT PRIMARY KEY,wellbore_name VARCHAR(80))");
    db.execute("CREATE TABLE drilling_well(well_id BIGINT PRIMARY KEY,well_name VARCHAR(80))");
    db.execute("CREATE TABLE anti_collision_result(result_id BIGINT PRIMARY KEY,neighbor_well_id BIGINT)");
    db.execute("CREATE TABLE drilling_alarm(alarm_id BIGINT PRIMARY KEY,well_group_id BIGINT,well_id BIGINT,reference_wellbore_id BIGINT,alarm_code VARCHAR(50),neighbor_trajectory_kind VARCHAR(30),current_level VARCHAR(10),status VARCHAR(30),message TEXT,create_by VARCHAR(80),create_time DATETIME(3),acknowledged_by VARCHAR(80),acknowledged_at DATETIME(3),resolved_by VARCHAR(80),resolved_at DATETIME(3),popup_requested BOOLEAN,sound_requested BOOLEAN,replanning_job_id BIGINT,data_source TEXT,task_id BIGINT,result_id BIGINT,rule_snapshot_json JSON)");
    db.execute("CREATE TABLE drilling_alarm_notification(notification_id BIGINT PRIMARY KEY,alarm_id BIGINT,eligible BOOLEAN)");
    db.execute("CREATE TABLE drilling_alarm_notification_read(notification_id BIGINT,user_id BIGINT,PRIMARY KEY(notification_id,user_id))");
    db.execute("CREATE TABLE drilling_automation_job(job_id BIGINT PRIMARY KEY,well_group_id BIGINT,wellbore_id BIGINT,stage VARCHAR(30),status VARCHAR(30),input_json JSON,result_json JSON,error_message TEXT,created_at DATETIME(3),finished_at DATETIME(3))");
    db.execute("CREATE TABLE drilling_task_run(execution_id BIGINT AUTO_INCREMENT PRIMARY KEY,well_group_id BIGINT,well_id BIGINT,task_type VARCHAR(30),input_json JSON,config_json JSON,create_by VARCHAR(80),status VARCHAR(30) DEFAULT 'RUNNING',source_id BIGINT,create_time DATETIME(3) DEFAULT CURRENT_TIMESTAMP(3),finish_time DATETIME(3))");
    db.update("INSERT INTO drilling_wellbore VALUES(11,'独立测试井眼'),(12,'另一独立测试井眼')");
    db.update("INSERT INTO drilling_alarm(alarm_id,well_group_id,well_id,reference_wellbore_id,alarm_code,current_level,status,message,replanning_job_id) VALUES(1,1,1,11,'DEVIATION_REPLANNING','YELLOW','OPEN','独立测试告警',7)");
    db.update("INSERT INTO drilling_alarm_notification VALUES(1,1,TRUE)");
    assertEquals("OPEN",db.queryForMap(AlarmCenterController.notificationSource(1)).get("status"));
    db.update("INSERT INTO drilling_alarm_notification_read VALUES(1,1)");
    assertEquals("ACKNOWLEDGED",db.queryForMap(AlarmCenterController.notificationSource(1)).get("status"));
    assertEquals("OPEN",db.queryForMap(AlarmCenterController.notificationSource(2)).get("status"));
    assertEquals("OPEN",db.queryForObject("SELECT status FROM drilling_alarm",String.class));
    db.update("INSERT INTO drilling_alarm_notification VALUES(2,1,TRUE)");
    assertEquals("OPEN",db.queryForMap(AlarmCenterController.notificationSource(1)).get("status"));
    db.update("INSERT INTO drilling_automation_job VALUES(7,1,11,'REPLANNING','QUEUED','{\"survey_version_id\":101,\"trigger_scene\":\"DEVIATION\",\"deviation_assessment\":{\"reason\":\"法平面超限\"}}',NULL,NULL,NOW(3),NULL)");
    var processing=new ReplanningProcessing(db);
    var target=new TaskRunStore(new BusinessCenterSupport(db));
    var config=new EngineeringConfigService(db){@Override public Map<String,Object> effective(){return Map.of("engineering_config_version",1);}};
    var configField=TaskRunStore.class.getDeclaredField("engineeringConfigs");configField.setAccessible(true);configField.set(target,config);
    var factory=new ProxyFactory(target);
    factory.addAdvice(new TransactionInterceptor(new DataSourceTransactionManager(db.getDataSource()),new AnnotationTransactionAttributeSource()));
    var store=(TaskRunStore)factory.getProxy();
    var input=new LinkedHashMap<String,Object>(Map.of("well_group_id",2,"wellbore_id",11,"well_id",1,"alarm_id",1));
    for(String status:List.of("QUEUED","RUNNING","RETRY")){
      db.update("UPDATE drilling_automation_job SET status=?",status);
      var state=processing.state(1L,11L,1L);
      assertEquals("PROCESSING",state.get("processing_state"));assertEquals(false,state.get("can_generate"));
      assertEquals("DEVIATION",AutomationInputs.obj(state.get("scene_audit")).get("scene"));
      assertThrows(IllegalArgumentException.class,()->store.startPlanning(input),"switching well group must not bypass the wellbore guard");
      assertFalse(ReplanningProcessing.active(db,12));
    }
    db.update("UPDATE drilling_automation_job SET status='SUCCEEDED',result_json='{\"record_key\":\"REPLANNING:70\"}',finished_at=NOW(3)");
    var done=processing.state(1L,11L,1L);assertEquals("DONE",done.get("processing_state"));assertEquals(true,done.get("can_generate"));
    assertEquals("REPLANNING:70",done.get("processing_record_key"));assertNotNull(done.get("processing_finished_at"));
    assertThrows(IllegalArgumentException.class,()->processing.state(1L,12L,1L));
    input.put("well_group_id",1);
    var security=new org.apache.shiro.mgt.DefaultSecurityManager();
    var operator=new SysUser();operator.setUserId(1L);operator.setLoginName("isolated-replanning-test");
    var barrier=new CountDownLatch(1);var workers=Executors.newFixedThreadPool(2);
    try{
      List<Future<Long>> attempts=new ArrayList<>();
      for(int i=0;i<2;i++)attempts.add(workers.submit(()->{
        var subject=new org.apache.shiro.subject.Subject.Builder(security).principals(new org.apache.shiro.subject.SimplePrincipalCollection(operator,"test")).authenticated(true).buildSubject();
        org.apache.shiro.util.ThreadContext.bind(subject);
        try{barrier.await();return store.startPlanning(input);}catch(IllegalArgumentException expected){return -1L;}finally{org.apache.shiro.util.ThreadContext.unbindSubject();}
      }));
      barrier.countDown();long a=attempts.get(0).get(15,TimeUnit.SECONDS),b=attempts.get(1).get(15,TimeUnit.SECONDS);
      assertEquals(1,(a>0?1:0)+(b>0?1:0));
      assertEquals(1,db.queryForObject("SELECT COUNT(*) FROM drilling_task_run",Integer.class));
      assertTrue(ReplanningProcessing.active(db,11));assertFalse(ReplanningProcessing.active(db,12));
      var running=processing.state(1L,11L,1L);
      assertEquals("PROCESSING",running.get("processing_state"));assertEquals(false,running.get("can_generate"));
      store.complete(Math.max(a,b),"REPLANNING",71);
      var completed=processing.state(1L,11L,1L);
      assertEquals("DONE",completed.get("processing_state"));assertEquals(true,completed.get("can_generate"));
      assertEquals("REPLANNING:71",completed.get("processing_record_key"));assertNotNull(completed.get("processing_finished_at"));
      db.update("UPDATE drilling_task_run SET create_time=(SELECT TIMESTAMPADD(SECOND,-1,created_at) FROM drilling_automation_job WHERE job_id=7) WHERE execution_id=?",Math.max(a,b));
      assertEquals("REPLANNING:70",processing.state(1L,11L,1L).get("processing_record_key"),"an older manual task must not override the trigger job result");
      assertFalse(ReplanningProcessing.active(db,11));
      var subject=new org.apache.shiro.subject.Subject.Builder(security).principals(new org.apache.shiro.subject.SimplePrincipalCollection(operator,"test")).authenticated(true).buildSubject();
      org.apache.shiro.util.ThreadContext.bind(subject);
      try{assertTrue(store.startPlanning(input)>0);}finally{org.apache.shiro.util.ThreadContext.unbindSubject();}
      assertEquals(2,db.queryForObject("SELECT COUNT(*) FROM drilling_task_run",Integer.class));
    }finally{workers.shutdownNow();security.destroy();}
  }
}
