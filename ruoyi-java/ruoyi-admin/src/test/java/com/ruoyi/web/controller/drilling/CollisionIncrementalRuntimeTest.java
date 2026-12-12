package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import com.alibaba.fastjson.JSON;
import com.ruoyi.web.controller.drilling.centers.*;
import java.nio.file.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Assumptions;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.*;
import org.springframework.transaction.support.TransactionTemplate;

/** Real receive/commit/outbox/scheduler/RPC/persistence on a disposable copy. */
class CollisionIncrementalRuntimeTest {
  @Test void oneMetreLiveAppendFinishesBeforeDependentFanout() throws Exception {
    String url=System.getenv("RDES_INCREMENTAL_TEST_JDBC");
    Assumptions.assumeTrue(url!=null,"disposable database not requested");
    // Match application-druid.yml: avoid timing a new TCP/auth handshake on
    // every SQL statement when production keeps these connections pooled.
    var ds=new com.alibaba.druid.pool.DruidDataSource();ds.setUrl(url);ds.setUsername("root");ds.setPassword(System.getenv("MYSQL_PASSWORD"));
    ds.setInitialSize(4);ds.setMinIdle(8);ds.setMaxActive(32);ds.setMaxWait(10000);ds.init();
    var db=new JdbcTemplate(ds);
    assertTrue(db.queryForObject("SELECT DATABASE()",String.class).startsWith("rdes_incremental_verify_"));
    var tm=new DataSourceTransactionManager(ds);var tx=new TransactionTemplate(tm);
    var outbox=new AutomationOutbox(db);outbox.initialize();var configs=new EngineeringConfigService(db);
    var engine=new NativeEngineSupport(db);AutomationRuntimeTest.inject(engine,"url",System.getenv("RDES_INCREMENTAL_TEST_ENGINE"));
    if("true".equals(System.getenv("RDES_INCREMENTAL_TEST_MANAGED"))||"true".equals(System.getenv("RDES_INCREMENTAL_TEST_SPLIT"))){
      var routes=new AlgorithmServiceRoutes();
      AutomationRuntimeTest.inject(routes,"fallback",System.getenv("RDES_INCREMENTAL_TEST_ENGINE"));
      for(String role:List.of("collision","parsing","connector","prediction","planning","training"))
        if(System.getenv("DRILLING_"+role.toUpperCase()+"_URL")!=null)
          AutomationRuntimeTest.inject(routes,role,System.getenv("DRILLING_"+role.toUpperCase()+"_URL"));
      AutomationRuntimeTest.inject(engine,"services",routes);
    }
    var trajectories=new TrajectoryInputSupport(db,engine);var inputs=new AutomationInputs(db,trajectories,engine);
    var snapshots=new TaskRunStore(new BusinessCenterSupport(db));AutomationRuntimeTest.inject(snapshots,"engineeringConfigs",configs);
    var results=new AlgorithmResultStore(db,snapshots);results.initializeProfileBlocks();AutomationRuntimeTest.inject(results,"engineeringConfigs",configs);
    AutomationRuntimeTest.inject(results,"timingManager",tm);
    var versions=new TrajectoryVersionSupport(new SourceRegistrySupport(db));AutomationRuntimeTest.inject(versions,"automation",outbox);
    var gateway=new AlgorithmGatewayController(db,tm);AutomationRuntimeTest.inject(gateway,"nativeEngine",engine);AutomationRuntimeTest.inject(gateway,"algorithmUrl",System.getenv("RDES_INCREMENTAL_TEST_ENGINE"));AutomationRuntimeTest.inject(gateway,"trajectoryVersions",versions);AutomationRuntimeTest.inject(gateway,"trajectoryInputs",trajectories);AutomationRuntimeTest.inject(gateway,"centerSnapshots",snapshots);
    AutomationRuntimeTest.inject(gateway,"engineeringLibrary",new EngineeringLibraryService(new SourceRegistrySupport(db),versions));
    AutomationRuntimeTest.inject(gateway,"businessEvents",new BusinessEventService(new BusinessCenterSupport(db),tm));
    new com.ruoyi.common.config.RuoYiConfig().setProfile(System.getenv("RDES_INCREMENTAL_TEST_PROFILE"));
    var beanFactory=new org.springframework.beans.factory.support.DefaultListableBeanFactory();
    beanFactory.registerSingleton("drillingDataScope",new com.ruoyi.framework.security.DrillingDataScope(db,new com.ruoyi.framework.security.DrillingAccountPolicy(db,null)));
    new com.ruoyi.common.utils.spring.SpringUtils().postProcessBeanFactory(beanFactory);
    var security=new org.apache.shiro.mgt.DefaultSecurityManager();
    var operator=new com.ruoyi.common.core.domain.entity.SysUser();operator.setUserId(1L);operator.setLoginName("isolated-performance");operator.setUserName("隔离验证操作者");
    var subject=new org.apache.shiro.subject.Subject.Builder(security).principals(new org.apache.shiro.subject.SimplePrincipalCollection(operator,"isolated-performance")).authenticated(true).buildSubject();org.apache.shiro.util.ThreadContext.bind(subject);
    Map<String,Object> fixture=System.getenv("RDES_INCREMENTAL_TEST_FIXTURE")==null?Map.of():JSON.parseObject(System.getenv("RDES_INCREMENTAL_TEST_FIXTURE"),Map.class);
    Long field=AutomationInputs.id(fixture.getOrDefault("field",71L));
    Long bore=AutomationInputs.id(fixture.getOrDefault("bore",740L));
    Long well=AutomationInputs.id(fixture.getOrDefault("well",546L));
    int expectedNeighbors=((Number)fixture.getOrDefault("neighbor_count",55)).intValue();
    double limit=((Number)fixture.getOrDefault("limit_seconds",5.)).doubleValue();
    assertFalse(db.queryForList("SELECT h.survey_version_id FROM drilling_trajectory_head h JOIN drilling_well_group_wellbore x ON x.wellbore_id=h.wellbore_id WHERE x.well_group_id=? AND h.wellbore_id=? AND h.trajectory_kind='ACTUAL'",field,bore).isEmpty(),"Missing copied fixture: "+fixture);
    // Establish a complete preceding baseline with every selected neighbor.
    var sealed=inputs.seal(field,bore,configs.current());var request=inputs.network(sealed);
    ActualCollisionCoverage.bind(db,sealed,request);
    assertEquals(expectedNeighbors,AutomationInputs.rows(request.get("neighbors")).size());
    var baseline=engine.json("/anti-collision/network-scan",request);
    request.put("_publish_alarms",false);tx.executeWithoutResult(s->results.save("COLLISION",request,baseline,"isolated-performance"));
    var target=AutomationInputs.obj(System.getenv("RDES_INCREMENTAL_TEST_STATION"));
    var coordinator=new AutomationCoordinator(db,tm,outbox,inputs,engine,configs,results,null,snapshots);
    var dispatcher=java.util.concurrent.Executors.newSingleThreadExecutor();
    var backgroundPool=java.util.concurrent.Executors.newFixedThreadPool(2);
    var background=new ArrayList<java.util.concurrent.Future<Map<String,Object>>>();
    try {
      if("true".equals(System.getenv("RDES_INCREMENTAL_TEST_BACKGROUND"))){
        for(int i=0;i<2;i++){
          var cold=JSON.parseObject(JSON.toJSONString(request,com.alibaba.fastjson.serializer.SerializerFeature.DisableCircularReferenceDetect),Map.class);
          var thresholds=new LinkedHashMap<String,Object>(AutomationInputs.obj(cold.get("thresholds")));
          thresholds.put("red_distance",5.001+i*.001);cold.put("thresholds",thresholds);
          background.add(backgroundPool.submit(()->engine.json("/anti-collision/network-scan",cold)));
        }
        long ready=System.nanoTime()+10_000_000_000L;
        var probe=java.net.http.HttpClient.newHttpClient();boolean saturated=false;
        while(System.nanoTime()<ready){
          var health=JSON.parseObject(probe.send(java.net.http.HttpRequest.newBuilder(java.net.URI.create(System.getenv("RDES_INCREMENTAL_TEST_ENGINE")+"/health")).GET().build(),java.net.http.HttpResponse.BodyHandlers.ofString()).body(),Map.class);
          if(((Number)AutomationInputs.obj(AutomationInputs.obj(health.get("concurrency")).get("collision")).get("active")).intValue()==2){saturated=true;break;}
          Thread.sleep(10);
        }
        assertTrue(saturated,"ordinary collision capacity must be saturated before ingest");
        assertTrue(background.stream().noneMatch(java.util.concurrent.Future::isDone),"background scans must still occupy ordinary capacity");
      }
      long received=System.currentTimeMillis();
      String testSource="CONNECTOR:isolated-performance-"+System.nanoTime();
      var receipt=gateway.ingestConnectorBatch(Map.of("well_group_id",field,"well_id",well,"wellbore_id",bore,"source",testSource,"events",List.of(Map.of("md",target.get("md"),"inclination",target.get("inclination"),"azimuth",target.get("azimuth"),"sequence","append-1m"))),"isolated-performance",received);
      Long version=AutomationInputs.id(receipt.get("persisted_survey_version_id"));
      assertNotNull(version);var dispatch=dispatcher.submit(coordinator::dispatch);var jobs=new ArrayList<Map<String,Object>>();Map<String,Object> done=null;
      long deadline=System.nanoTime()+30_000_000_000L;
      while(System.nanoTime()<deadline){
        coordinator.dispatchLiveEvents();coordinator.poll();
        jobs=new ArrayList<>(db.queryForList("SELECT job_id,event_id,wellbore_id,stage,status,started_at,finished_at,result_json FROM drilling_automation_job ORDER BY job_id"));
        for(var j:jobs)if(bore.equals(AutomationInputs.id(j.get("wellbore_id")))&&"COLLISION".equals(j.get("stage"))&&"SUCCEEDED".equals(j.get("status"))){done=j;break;}
        if(done!=null&&AutomationInputs.obj(AutomationInputs.obj(done.get("result_json")).get("timing")).get("complete")!=null)break;
        Thread.sleep(20);
      }
      assertNotNull(done,JSON.toJSONString(jobs));
      int backgroundAtCommit=(int)background.stream().filter(call->!call.isDone()).count();
      var result=AutomationInputs.obj(db.queryForObject("SELECT result_summary_json FROM anti_collision_task WHERE reference_survey_version_id=? AND trajectory_scope='ACTUAL' ORDER BY task_id DESC LIMIT 1",String.class,version));
      var timing=AutomationInputs.obj(result.get("timing"));
      Files.writeString(Path.of(System.getenv("RDES_INCREMENTAL_TEST_EVIDENCE")),JSON.toJSONString(Map.of("timing",timing,"receipt",receipt,"result",result),com.alibaba.fastjson.serializer.SerializerFeature.PrettyFormat,com.alibaba.fastjson.serializer.SerializerFeature.DisableCircularReferenceDetect));
      assertEquals("DATA_RECEIVED_TO_RESULT_COMMIT",timing.get("scope"));assertEquals(true,timing.get("complete"));
      var coverage=AutomationInputs.obj(result.get("actual_coverage"));
      assertEquals("DELTA",coverage.get("mode"));assertEquals(true,coverage.get("complete"));
      double covered=((Number)sealed.get("maximum_md")).doubleValue();
      assertEquals(covered,((Number)result.get("evaluation_from_md")).doubleValue());
      assertEquals(covered,((Number)coverage.get("from_md")).doubleValue());
      for(String key:List.of("reused_md_ranges","recomputed_md_ranges"))for(var range:AutomationInputs.rows(result.get(key)))assertTrue(((Number)range.get("from_md")).doubleValue()>=covered,"old intervals cannot enter the evaluation domain, even on a cache miss");
      dispatch.get(30,java.util.concurrent.TimeUnit.SECONDS);
      jobs=new ArrayList<>(db.queryForList("SELECT job_id,event_id,wellbore_id,stage,status,started_at,finished_at,result_json FROM drilling_automation_job ORDER BY job_id"));
      var dependents=jobs.stream().filter(j->!bore.equals(AutomationInputs.id(j.get("wellbore_id")))).toList();
      int pending=db.queryForObject("SELECT COUNT(*) FROM drilling_automation_pending WHERE wellbore_id<>?",Integer.class,bore);
      for(var dependent:dependents)assertTrue(DrillingTargetPolicy.current(db,field,dependent.get("wellbore_id")),"completed neighbors cannot become automatic scan subjects");
      long primaryFinished=((java.sql.Timestamp)done.get("finished_at")).getTime();
      assertTrue(dependents.stream().allMatch(j->j.get("started_at")==null||((java.sql.Timestamp)j.get("started_at")).getTime()>=primaryFinished),"background fanout must wait until live result is committed");
      var evidence=new LinkedHashMap<String,Object>();evidence.put("neighbor_count",expectedNeighbors);evidence.put("fixture",fixture);evidence.put("receipt",receipt);evidence.put("result",result);evidence.put("timing",timing);evidence.put("dependent_jobs",dependents);evidence.put("dependent_pending_count",pending);evidence.put("database_is_disposable",true);evidence.put("datasource","DRUID_4_8_32");
      evidence.put("background_at_live_commit",backgroundAtCommit);
      var completedBackground=new ArrayList<Map<String,Object>>();
      for(var call:background){var scan=call.get(90,java.util.concurrent.TimeUnit.SECONDS);
        assertEquals("COMPLETED",scan.get("status"));assertEquals(expectedNeighbors,((Number)scan.get("neighbor_count")).intValue());
        assertTrue(AutomationInputs.rows(scan.get("failed_pairs")).isEmpty());
        completedBackground.add(Map.of("status",scan.get("status"),"neighbor_count",scan.get("neighbor_count"),"elapsed_seconds",scan.get("elapsed_seconds")));
      }
      evidence.put("background_scans",completedBackground);
      Files.writeString(Path.of(System.getenv("RDES_INCREMENTAL_TEST_EVIDENCE")),JSON.toJSONString(evidence,com.alibaba.fastjson.serializer.SerializerFeature.PrettyFormat,com.alibaba.fastjson.serializer.SerializerFeature.DisableCircularReferenceDetect));
      assertTrue(((Number)timing.get("end_to_end_seconds")).doubleValue()<limit,"receive-to-commit exceeded "+limit+"s: "+JSON.toJSONString(timing));
    }finally{dispatcher.shutdownNow();backgroundPool.shutdownNow();coordinator.close();org.apache.shiro.util.ThreadContext.unbindSubject();security.destroy();ds.close();}
  }
}
