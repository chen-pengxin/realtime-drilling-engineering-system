package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import com.alibaba.fastjson.JSON;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import com.ruoyi.web.controller.drilling.centers.CenterTaskSnapshots;

/** Only invoked against the disposable runtime database; no working data is written. */
final class AutomationControlScenarios {
  static Map<String,Object> verify(JdbcTemplate db,PlatformTransactionManager tm,AutomationInputs inputs,
      EngineeringConfigService configs,TrajectoryVersionSupport versions,AlgorithmGatewayController gateway,
      IncrementalLearningService learning,CenterTaskSnapshots snapshots,Long field,Long well,Long bore,
      String numerical,Map<String,Object> routes)throws Exception{
    var proof=new LinkedHashMap<String,Object>();var tx=new TransactionTemplate(tm);
    var before=inputs.seal(field,bore,configs.current());before.put("event_type","VERSION_CHANGED");
    var last=db.queryForMap("SELECT md,inclination,azimuth FROM drilling_survey_station WHERE survey_version_id=? ORDER BY md DESC LIMIT 1",before.get("survey_version_id"));
    var point=new LinkedHashMap<>(last);point.put("md",((Number)last.get("md")).doubleValue()+1);
    AutomationRuntimeTest.ingest(gateway,field,well,bore,point);
    var after=inputs.seal(field,bore,configs.current());after.put("event_type","VERSION_CHANGED");
    var triggers=new AutomationTriggers(db);triggers.fired(before,"COLLISION");
    var policy=AutomationPolicy.defaults();policy.put("collisionMinimumNewSamples",2);
    assertFalse(triggers.data(after,"COLLISION",policy).ready());
    policy.put("collisionMinimumNewSamples",1);policy.put("collisionMinimumAdvanceM",2.);
    assertFalse(triggers.data(after,"COLLISION",policy).ready());
    policy.put("collisionMinimumAdvanceM",0.);policy.put("collisionMinimumIntervalSeconds",60.);
    assertTrue(triggers.data(after,"COLLISION",policy).delayMillis()>0);
    policy.put("collisionMinimumIntervalSeconds",0.);assertTrue(triggers.data(after,"COLLISION",policy).ready());
    proof.put("data_gates",Map.of("sample_count_enforced",true,"md_advance_enforced",true,"minimum_interval_enforced",true));
    db.update("DELETE FROM drilling_automation_trigger_state WHERE field_id=? AND wellbore_id=? AND stage='RISK'",field,bore);
    policy.put("replanningTriggerMode","UPGRADE");policy.put("replanningConsecutiveResults",2);
    assertFalse(Boolean.TRUE.equals(tx.execute(s->triggers.replan(before,"ACTUAL","RED",policy))));
    assertTrue(Boolean.TRUE.equals(tx.execute(s->triggers.replan(after,"ACTUAL","RED",policy))));
    assertFalse(Boolean.TRUE.equals(tx.execute(s->triggers.replan(after,"ACTUAL","RED",policy))));
    assertFalse(Boolean.TRUE.equals(tx.execute(s->triggers.replan(after,"ACTUAL","BLUE",policy))));
    policy.put("replanningSources",List.of("PREDICTED"));
    assertFalse(Boolean.TRUE.equals(tx.execute(s->triggers.replan(after,"ACTUAL","RED",policy))));
    proof.put("replanning_gates",Map.of("consecutive_results",2,"upgrade_latch_enforced",true,"source_filter_enforced",true));

    // Round-trip trigger settings, then roll back both the config and event.
    long eventCount=db.queryForObject("SELECT COUNT(*) FROM drilling_automation_event",Long.class);
    var original=configs.current();
    tx.executeWithoutResult(s->{var d=configs.defaults();var a=AutomationPolicy.from(d);a.put("alarmTransitions",List.of("RESOLVED"));a.put("triggerEvents",List.of("VERSION_CHANGED"));d.put("automation",a);configs.save(d,AutomationInputs.id(original.get("config_version")),"isolated-policy-roundtrip");assertEquals(List.of("RESOLVED"),AutomationPolicy.from(configs.defaults()).get("alarmTransitions"));s.setRollbackOnly();});
    assertEquals(eventCount,db.queryForObject("SELECT COUNT(*) FROM drilling_automation_event",Long.class));
    proof.put("configuration_roundtrip_and_rollback",true);

    proof.put("continuous_updates",burst(db,tm,inputs,configs,versions,gateway,learning,snapshots,field,well,bore,numerical,routes));
    var store=new AlgorithmResultStore(db,snapshots);
    Long current=versions.head(bore,"ACTUAL");
    var neighbor=db.queryForMap("SELECT t.survey_version_id,t.wellbore_id,s.well_id FROM drilling_field_wellbore x JOIN drilling_trajectory_head h ON h.wellbore_id=x.wellbore_id AND h.trajectory_kind='ACTUAL' JOIN drilling_trajectory_version t ON t.survey_version_id=h.survey_version_id JOIN drilling_survey_version s ON s.survey_version_id=t.survey_version_id WHERE x.field_id=? AND t.wellbore_id<>? ORDER BY t.wellbore_id LIMIT 1",field,bore);
    Long neighborBore=AutomationInputs.id(neighbor.get("wellbore_id")),neighborWell=AutomationInputs.id(neighbor.get("well_id")),neighborVersion=AutomationInputs.id(neighbor.get("survey_version_id"));
    var branch=db.queryForMap("SELECT * FROM drilling_wellbore WHERE wellbore_id=?",neighborBore);branch.remove("wellbore_id");branch.put("wellbore_code","QA-ALARM-BRANCH");branch.put("wellbore_name","隔离报警测试分支");insert(db,"drilling_wellbore",branch);Long branchId=db.queryForObject("SELECT wellbore_id FROM drilling_wellbore WHERE well_id=? AND wellbore_code='QA-ALARM-BRANCH'",Long.class,neighborWell);
    db.update("INSERT INTO drilling_field_wellbore(field_id,wellbore_id) VALUES(?,?)",field,branchId);
    var v=db.queryForMap("SELECT * FROM drilling_survey_version WHERE survey_version_id=?",neighborVersion);v.remove("survey_version_id");v.put("version_no",versions.nextSnapshotNumber(neighborWell));v.put("is_current","0");insert(db,"drilling_survey_version",v);Long branchVersion=db.queryForObject("SELECT survey_version_id FROM drilling_survey_version WHERE well_id=? AND version_no=?",Long.class,neighborWell,v.get("version_no"));
    var t=db.queryForMap("SELECT * FROM drilling_trajectory_version WHERE survey_version_id=?",neighborVersion);t.put("survey_version_id",branchVersion);t.put("wellbore_id",branchId);t.put("trajectory_version_no",1);t.put("content_sha256",NativeEngineSupport.hash("isolated-alarm-branch:"+branchId));insert(db,"drilling_trajectory_version",t);
    var request=new LinkedHashMap<String,Object>();request.put("field_id",field);request.put("reference_well_id",well);request.put("reference_survey_version_id",current);request.put("neighbors",List.of(Map.of("well_id",neighborWell,"survey_version_id",neighborVersion),Map.of("well_id",neighborWell,"survey_version_id",branchVersion)));
    tx.executeWithoutResult(s->store.save("COLLISION",request,result(List.of(pair(neighborVersion,"RED"),pair(branchVersion,"ORANGE"))),"isolated-alarm-fixture"));
    assertEquals(2,db.queryForObject("SELECT COUNT(*) FROM drilling_alarm WHERE field_id=? AND reference_wellbore_id=? AND neighbor_wellbore_id IN (?,?) AND alarm_code='ANTI_COLLISION_RISK' AND status='OPEN'",Integer.class,field,bore,neighborBore,branchId));
    var branchOnly=new LinkedHashMap<>(request);branchOnly.put("neighbors",List.of(Map.of("well_id",neighborWell,"survey_version_id",branchVersion)));
    tx.executeWithoutResult(s->store.save("COLLISION",branchOnly,result(List.of(pair(branchVersion,"BLUE"))),"isolated-alarm-fixture"));
    assertEquals("RED",db.queryForObject("SELECT current_level FROM drilling_alarm WHERE field_id=? AND reference_wellbore_id=? AND neighbor_wellbore_id=? AND alarm_code='ANTI_COLLISION_RISK' AND status='OPEN' ORDER BY alarm_id DESC LIMIT 1",String.class,field,bore,neighborBore));
    proof.put("wellbore_alarm_isolation",Map.of("same_physical_neighbor_well",neighborWell,"neighbor_bores",List.of(neighborBore,branchId),"resolving_one_does_not_resolve_other",true,"numeric_values_are_synthetic_state_test",true));
    Long alarm=db.queryForObject("SELECT MAX(alarm_id) FROM drilling_alarm WHERE field_id=?",Long.class,field);
    for(int i=0;i<305;i++)db.update("INSERT INTO drilling_alarm_notification(alarm_id,field_id,transition_type,eligible,payload_json) VALUES(?,?,'UPGRADE',TRUE,?)",alarm,field,JSON.toJSONString(Map.of("alarm_id",alarm,"message","隔离分页测试 "+i)));
    int initial=((Number)AlarmNotifications.unread(db,field,9999L,100).get("total")).intValue(),read=0;
    long previous=0;
    while(true){var page=AlarmNotifications.unread(db,field,9999L,100);var items=AutomationInputs.rows(page.get("items"));if(items.isEmpty())break;assertTrue(items.size()<=100);for(var item:items){long id=AutomationInputs.id(item.get("notification_id"));assertTrue(id>previous);previous=id;AlarmNotifications.read(db,field,9999L,id);read++;}}
    assertEquals(initial,read);assertTrue(read>=305);assertEquals(0,AlarmNotifications.unread(db,field,9999L,100).get("total"));assertEquals(initial,AlarmNotifications.unread(db,field,9998L,100).get("total"));
    proof.put("durable_unread_paging",Map.of("generated_test_notifications",305,"read_without_truncation",read,"page_size",100,"other_user_remains_unread",true));
    return proof;
  }

  private static Map<String,Object> burst(JdbcTemplate db,PlatformTransactionManager tm,AutomationInputs inputs,EngineeringConfigService configs,TrajectoryVersionSupport versions,AlgorithmGatewayController gateway,IncrementalLearningService learning,CenterTaskSnapshots snapshots,Long field,Long well,Long bore,String numerical,Map<String,Object> routes)throws Exception{
    var tx=new TransactionTemplate(tm);learning.save(field,Map.of("enabled",false));
    tx.executeWithoutResult(s->{var d=configs.defaults();var a=AutomationPolicy.from(d);a.put("predictionEnabled",false);a.put("replanningEnabled",false);a.put("eventBatchWindowMs",0);d.put("automation",a);configs.save(d,AutomationInputs.id(configs.current().get("config_version")),"isolated-burst-test");});
    var defaults=configs.defaults();db.update("UPDATE drilling_automation_approval SET policy_hash=? WHERE field_id=?",NativeEngineSupport.automationPolicyHash(defaults),field);
    class DelayedEngine extends NativeEngineSupport {
      final AtomicBoolean hold=new AtomicBoolean(true);final CountDownLatch entered=new CountDownLatch(1),release=new CountDownLatch(1);
      DelayedEngine(){super(db);}
      @Override public Map<String,Object> json(String path,Object body){if(path.equals("/anti-collision/network-scan")&&hold.compareAndSet(true,false)){entered.countDown();try{assertTrue(release.await(45,TimeUnit.SECONDS));}catch(InterruptedException e){throw new RuntimeException(e);}}return super.json(path,body);}
    }
    var engine=new DelayedEngine();AutomationRuntimeTest.inject(engine,"url",numerical);
    if(!routes.isEmpty()){var router=new AlgorithmServiceRoutes();AutomationRuntimeTest.inject(router,"fallback",numerical);for(var entry:routes.entrySet())AutomationRuntimeTest.inject(router,entry.getKey(),entry.getValue());AutomationRuntimeTest.inject(engine,"services",router);}
    var coordinator=new AutomationCoordinator(db,tm,new AutomationOutbox(db),inputs,engine,configs,new AlgorithmResultStore(db,snapshots),learning,snapshots);
    long startJob=db.queryForObject("SELECT COALESCE(MAX(job_id),0) FROM drilling_automation_job",Long.class);var committed=new ArrayList<Long>();int maximumPending=0;
    try{
      long wait=System.currentTimeMillis()+20000;
      while(engine.entered.getCount()>0&&System.currentTimeMillis()<wait){coordinator.poll();Thread.sleep(40);}
      assertEquals(0,engine.entered.getCount(),"real scan did not enter the deterministic overlap window");
      for(int i=0;i<8;i++){
        var station=db.queryForMap("SELECT md,inclination,azimuth FROM drilling_survey_station WHERE survey_version_id=? ORDER BY md DESC LIMIT 1",versions.head(bore,"ACTUAL"));station.put("md",((Number)station.get("md")).doubleValue()+1);
        committed.add(AutomationRuntimeTest.ingest(gateway,field,well,bore,station));coordinator.poll();maximumPending=Math.max(maximumPending,db.queryForObject("SELECT COUNT(*) FROM drilling_automation_pending WHERE field_id=? AND wellbore_id=?",Integer.class,field,bore));
      }
      engine.release.countDown();wait=System.currentTimeMillis()+45000;boolean fresh=false;
      while(System.currentTimeMillis()<wait){coordinator.poll();fresh=db.queryForObject("SELECT COUNT(*) FROM drilling_automation_job WHERE job_id>? AND stage='COLLISION' AND status='SUCCEEDED' AND JSON_UNQUOTE(JSON_EXTRACT(input_json,'$.survey_version_id'))=?",Integer.class,startJob,versions.head(bore,"ACTUAL").toString())>0;if(fresh)break;Thread.sleep(80);}
      assertTrue(fresh,"latest data did not catch up after the burst");
      int lagging=db.queryForObject("SELECT COUNT(*) FROM drilling_automation_job WHERE job_id>? AND stage='COLLISION' AND status='LAGGING'",Integer.class,startJob);assertTrue(lagging>0);assertTrue(maximumPending<=1);
      return Map.of("actual_frames",8,"committed_versions",committed,"maximum_pending_waves_per_bore",maximumPending,"saved_lagging_results",lagging,"fresh_result_after_quiet",true,"delay_is_deliberate_not_a_performance_measurement",true);
    }finally{engine.release.countDown();coordinator.close();}
  }
  private static Map<String,Object> pair(Long version,String risk){return Map.of("neighbor_survey_version_id",version,"risk_level",risk,"operating_risk_level",risk,"min_distance",risk.equals("RED")?2.:20.,"sf",risk.equals("RED")?.5:risk.equals("ORANGE")?1.2:4.);}
  private static Map<String,Object> result(List<Map<String,Object>> pairs){return new LinkedHashMap<>(Map.of("status","COMPLETED","operational_risk_level","RED","results",pairs));}
  private static void insert(JdbcTemplate db,String table,Map<String,Object> row){db.update("INSERT INTO "+table+" (`"+String.join("`,`",row.keySet())+"`) VALUES("+String.join(",",Collections.nCopies(row.size(),"?"))+")",row.values().toArray());}
}
