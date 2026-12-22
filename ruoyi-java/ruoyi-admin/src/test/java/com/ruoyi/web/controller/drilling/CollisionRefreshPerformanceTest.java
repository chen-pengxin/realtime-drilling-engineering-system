package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import com.alibaba.fastjson.JSON;
import com.ruoyi.web.controller.drilling.centers.*;
import java.nio.file.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Assumptions;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.support.TransactionTemplate;

/** Real ingest/outbox/worker/HTTP/MySQL/status chain on an isolated scenario F copy. */
class CollisionRefreshPerformanceTest {
  @Test void appendedFramesRefreshOneAndFiftyNeighbors() throws Exception {
    String url=System.getenv("RDES_COLLISION_PERF_JDBC");Assumptions.assumeTrue(url!=null);
    long fieldId=Long.parseLong(System.getenv().getOrDefault("RDES_COLLISION_PERF_GROUP_ID","71"));
    long referenceWellId=Long.parseLong(System.getenv().getOrDefault("RDES_COLLISION_PERF_REFERENCE_WELL_ID","496"));
    long referenceBoreId=Long.parseLong(System.getenv().getOrDefault("RDES_COLLISION_PERF_REFERENCE_BORE_ID","690"));
    var pool=new com.alibaba.druid.pool.DruidDataSource();pool.setUrl(url);pool.setUsername("root");pool.setPassword(System.getenv("MYSQL_PASSWORD"));pool.setInitialSize(4);pool.setMaxActive(12);pool.setMinIdle(4);pool.init();
    var db=new JdbcTemplate(pool);assertTrue(db.queryForObject("SELECT DATABASE()",String.class).startsWith("rdes_collision_perf_"));
    var tm=new org.springframework.jdbc.datasource.DataSourceTransactionManager(pool);var tx=new TransactionTemplate(tm);
    var outbox=new AutomationOutbox(db);outbox.initialize();
    var configs=new EngineeringConfigService(db);AutomationRuntimeTest.inject(configs,"automation",outbox);
    var engine=new NativeEngineSupport(db);AutomationRuntimeTest.inject(engine,"url",System.getenv("RDES_COLLISION_PERF_ENGINE"));AutomationRuntimeTest.inject(engine,"engineeringConfigs",configs);
    var routes=new AlgorithmServiceRoutes();AutomationRuntimeTest.inject(routes,"fallback",System.getenv("RDES_COLLISION_PERF_ENGINE"));
    AutomationRuntimeTest.inject(routes,"connector",System.getenv("RDES_COLLISION_PERF_CONNECTOR"));AutomationRuntimeTest.inject(routes,"parsing",System.getenv("RDES_COLLISION_PERF_PARSING"));AutomationRuntimeTest.inject(engine,"services",routes);
    var trajectories=new TrajectoryInputSupport(db,engine);var inputs=new AutomationInputs(db,trajectories,engine);
    var snapshots=new TaskRunStore(new BusinessCenterSupport(db));AutomationRuntimeTest.inject(snapshots,"engineeringConfigs",configs);
    var versions=new TrajectoryVersionSupport(new SourceRegistrySupport(db));AutomationRuntimeTest.inject(versions,"automation",outbox);
    var results=new AlgorithmResultStore(db,snapshots);results.initializeProfileBlocks();
    tx.executeWithoutResult(s->{
      CollisionProfileBlocks.store(db,new LinkedHashMap<>(Map.of("profile_block_data",List.of(Map.of("key","a".repeat(64),"payload",List.of(Map.of("md",0,"sf",1)))),"results",List.of(Map.of("profile_blocks",List.of(Map.of("key","a".repeat(64))))))));
      s.setRollbackOnly();
    });
    assertEquals(0,db.queryForObject("SELECT COUNT(*) FROM drilling_collision_profile_block WHERE block_key=?",Integer.class,"a".repeat(64)));
    assertThrows(IllegalArgumentException.class,()->tx.executeWithoutResult(s->CollisionProfileBlocks.store(db,new LinkedHashMap<>(Map.of("results",List.of(Map.of("profile_blocks",List.of(Map.of("key","b".repeat(64))))))))));
    var gateway=new AlgorithmGatewayController(db,tm);AutomationRuntimeTest.inject(gateway,"nativeEngine",engine);AutomationRuntimeTest.inject(gateway,"algorithmUrl",System.getenv("RDES_COLLISION_PERF_ENGINE"));AutomationRuntimeTest.inject(gateway,"trajectoryVersions",versions);AutomationRuntimeTest.inject(gateway,"trajectoryInputs",trajectories);AutomationRuntimeTest.inject(gateway,"centerSnapshots",snapshots);AutomationRuntimeTest.inject(gateway,"engineeringLibrary",new EngineeringLibraryService(new SourceRegistrySupport(db),versions));AutomationRuntimeTest.inject(gateway,"businessEvents",new BusinessEventService(new BusinessCenterSupport(db),tm));
    var coordinator=new AutomationCoordinator(db,tm,outbox,inputs,engine,configs,results,null,snapshots);
    var events=new AutomationEventStream(db);var controller=new AutomationController(db,inputs,configs,events);
    var beanFactory=new org.springframework.beans.factory.support.DefaultListableBeanFactory();
    beanFactory.registerSingleton("drillingDataScope",new com.ruoyi.framework.security.DrillingDataScope(db,new com.ruoyi.framework.security.DrillingAccountPolicy(db,null)));new com.ruoyi.common.utils.spring.SpringUtils().postProcessBeanFactory(beanFactory);
    var security=new org.apache.shiro.mgt.DefaultSecurityManager();var operator=new com.ruoyi.common.core.domain.entity.SysUser();operator.setUserId(1L);operator.setLoginName("isolated-performance-test");
    var subject=new org.apache.shiro.subject.Subject.Builder(security).principals(new org.apache.shiro.subject.SimplePrincipalCollection(operator,"test")).authenticated(true).buildSubject();org.apache.shiro.util.ThreadContext.bind(subject);
    var evidence=new ArrayList<Map<String,Object>>();
    int sampleCount=Integer.parseInt(System.getenv().getOrDefault("RDES_COLLISION_PERF_REFRESH_SAMPLES","5"));
    assertTrue(sampleCount>=1&&sampleCount<=50,"refresh sample count must be between 1 and 50");
    int waitSeconds=Integer.parseInt(System.getenv().getOrDefault("RDES_COLLISION_PERF_WAIT_SECONDS","180"));
    assertTrue(waitSeconds>=5&&waitSeconds<=300,"wait seconds must be between 5 and 300");
    try {
      var selectedNeighbors=db.queryForList("SELECT neighbor_wellbore_id FROM drilling_neighbor_selection WHERE well_group_id=? AND reference_wellbore_id=? AND included=TRUE ORDER BY neighbor_wellbore_id",Long.class,fieldId,referenceBoreId);
      assertEquals(50,selectedNeighbors.size(),"isolated F scenario must contain exactly 50 selected actual neighbors");
      var neighborCounts=sampleCount==1?List.of(1,50):List.of(50);
      for(int neighbors:neighborCounts) {
        if(neighbors==1)db.update("UPDATE drilling_neighbor_selection SET included=(neighbor_wellbore_id=?) WHERE well_group_id=? AND reference_wellbore_id=?",selectedNeighbors.get(0),fieldId,referenceBoreId);
        else for(Long neighbor:selectedNeighbors)db.update("UPDATE drilling_neighbor_selection SET included=TRUE WHERE well_group_id=? AND reference_wellbore_id=? AND neighbor_wellbore_id=?",fieldId,referenceBoreId,neighbor);
        // Initialize historical blocks outside the real-time append budget.
        var sealed=inputs.seal(fieldId,referenceBoreId,configs.current());var request=inputs.network(sealed);var wire=new LinkedHashMap<>(request);wire.remove("input_versions");
        var output=engine.json("/anti-collision/network-scan",wire);assertEquals(neighbors,((Number)output.get("neighbor_count")).intValue());
        tx.executeWithoutResult(s->results.save("COLLISION",request,output,"isolated-performance-test"));
        for(int sample=0;sample<sampleCount;sample++) {
          Long previous=versions.head(referenceBoreId,"ACTUAL");var last=db.queryForMap("SELECT md,inclination,azimuth FROM drilling_trajectory_station WHERE survey_version_id=? ORDER BY md DESC LIMIT 1",previous);
          double md=((Number)last.get("md")).doubleValue()+1;
          long began=System.nanoTime();
          var receipt=gateway.ingestConnectorBatch(Map.of("well_group_id",fieldId,"well_id",referenceWellId,"wellbore_id",referenceBoreId,"source","CONNECTOR:isolated-performance","events",List.of(Map.of("md",md,"inclination",last.get("inclination"),"azimuth",last.get("azimuth"),"sequence",String.valueOf(md)))),"isolated-performance-test");
          Long published=AutomationInputs.id(receipt.get("persisted_survey_version_id"));
          Map<String,Object> task=null;long deadline=System.nanoTime()+waitSeconds*1_000_000_000L;
          while(System.nanoTime()<deadline) {
            coordinator.dispatchLiveEvents();
            coordinator.poll();
            var failures=db.queryForList("SELECT stage,status,error_message FROM drilling_automation_job WHERE status IN ('FAILED','RETRY')");assertTrue(failures.isEmpty(),failures.toString());
            var tasks=db.queryForList("SELECT task_id,result_summary_json FROM anti_collision_task WHERE reference_survey_version_id=? ORDER BY task_id DESC LIMIT 1",published);
            if(!tasks.isEmpty()){var value=AutomationInputs.obj(tasks.get(0).get("result_summary_json"));if(Boolean.TRUE.equals(CollisionTiming.map(value).get("complete"))){task=tasks.get(0);break;}}
            Thread.sleep(50);
          }
          if(task==null){var jobs=db.queryForList("SELECT job_id,event_id,stage,status,error_message FROM drilling_automation_job ORDER BY job_id DESC LIMIT 10");var pending=db.queryForList("SELECT well_group_id,wellbore_id,event_id,event_type FROM drilling_automation_pending WHERE well_group_id=?",fieldId);var eventsState=db.queryForList("SELECT event_id,event_type,dispatched,timing_json FROM drilling_automation_event WHERE well_group_id=? ORDER BY event_id DESC LIMIT 10",fieldId);fail("automatic scan did not publish; jobs="+JSON.toJSONString(jobs)+" pending="+JSON.toJSONString(pending)+" events="+JSON.toJSONString(eventsState));}
          var visible=controller.latest(fieldId,referenceBoreId,null,false,false);var network=AutomationInputs.obj(visible.get("network"));
          double visibleSeconds=(System.nanoTime()-began)/1e9;
          assertEquals(published,AutomationInputs.id(network.get("covered_survey_version_id")));
          assertEquals(neighbors,((Number)network.get("scanned_pair_count")).intValue());
          assertTrue(AutomationInputs.rows(network.get("failed_pairs")).isEmpty());
          var record=new LinkedHashMap<String,Object>();record.put("neighbors",neighbors);record.put("sample",sample+1);record.put("arrival_to_status_seconds",visibleSeconds);record.put("timing",network.get("timing"));record.put("incremental",network.get("incremental"));record.put("task_id",network.get("task_id"));record.put("survey_version_id",published);
          evidence.add(record);System.out.println("COLLISION_PERFORMANCE_SAMPLE="+JSON.toJSONString(record));
          // Verify the same committed result is recoverable through a new
          // reader and every historical sample remains available.
          var stored=db.queryForList("SELECT result_json FROM anti_collision_result WHERE task_id=? ORDER BY result_id LIMIT 1",network.get("task_id"));
          var pair=CollisionProfileBlocks.expand(db,AutomationInputs.obj(stored.get(0).get("result_json")));
          assertEquals(md,((Number)AutomationInputs.rows(pair.get("profile")).getLast().get("md")).doubleValue(),1e-6);
          if(sample==sampleCount-1) {
            var detailed=controller.profile(fieldId,AutomationInputs.id(network.get("task_id")),AutomationInputs.id(pair.get("neighbor_survey_version_id")),false);
            assertEquals(pair.get("profile"),detailed.get("profile"));
            var taskId=AutomationInputs.id(network.get("task_id"));
            var page=controller.scanRows(fieldId,taskId,1,20);
            assertTrue(((Number)page.get("total")).intValue()>0);assertFalse(AutomationInputs.rows(page.get("rows")).isEmpty());
            var all=controller.scanRows(fieldId,taskId,1,20,true,false,null,null);
            var allRows=AutomationInputs.rows(all.get("rows"));
            assertEquals(((Number)all.get("total")).intValue(),allRows.size());
            assertEquals(AutomationInputs.rows(page.get("rows")),allRows.subList(0,AutomationInputs.rows(page.get("rows")).size()));
          }
        }
      }
      Files.writeString(Path.of(System.getenv("RDES_COLLISION_PERF_EVIDENCE")),JSON.toJSONString(evidence,com.alibaba.fastjson.serializer.SerializerFeature.PrettyFormat));
      var fiftyNeighborSamples=evidence.stream().filter(sample->((Number)sample.get("neighbors")).intValue()==50).toList();
      assertEquals(sampleCount,fiftyNeighborSamples.size(),"all requested 50-neighbor refresh samples must be recorded");
      double mean=fiftyNeighborSamples.stream().mapToDouble(sample->((Number)sample.get("arrival_to_status_seconds")).doubleValue()).average().orElseThrow();
      assertTrue(mean<=5,"50-neighbor mean refresh time exceeded 5 seconds: "+mean);
    } finally {coordinator.close();events.close();org.apache.shiro.util.ThreadContext.unbindSubject();security.destroy();pool.close();}
  }
}
