package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.TransactionDefinition;
import org.springframework.transaction.support.*;

class AutomationDispatchTest {
  @Test void queuedLegacyConfigurationJobsCannotRestartHistoricalCalculations()throws Exception{
    var states=new ArrayList<String>();
    var db=new JdbcTemplate(){
      @Override public List<Map<String,Object>> queryForList(String sql,Object... args){assertTrue(sql.contains("FOR UPDATE"));return List.of(Map.of("job_id",1L));}
      @Override public int update(String sql,Object... args){states.add(args[0].toString());return 1;}
    };
    try(var unused=new CoordinatorClose(new AutomationCoordinator(db,transactions(),null,null,null,null,null,null,null))){
      var execute=AutomationCoordinator.class.getDeclaredMethod("execute",Map.class);execute.setAccessible(true);
      for(String event:List.of("CONFIG_CHANGED","MODEL_CHANGED"))for(String stage:List.of("PREPARE","COLLISION","PREDICTION","LEARNING","REPLANNING"))
        execute.invoke(unused.coordinator,Map.of("job_id",1L,"owner","test","stage",stage,"input_json",Map.of("event_type",event)));
    }
    assertEquals(Collections.nCopies(10,"SUPERSEDED"),states);
  }
  @Test void designVersionsNeverSupplyAutomaticPredictionOrLearning(){
    assertFalse(AutomationCoordinator.hasMeasuredInput(Map.of("trajectory_kind","DESIGN","survey_version_id",2284L)));
    assertFalse(AutomationCoordinator.hasMeasuredInput(Map.of("trajectory_kind","ACTUAL")));
    assertTrue(AutomationCoordinator.hasMeasuredInput(Map.of("trajectory_kind","ACTUAL","survey_version_id",2285L)));
  }
  private static AbstractPlatformTransactionManager transactions() {
    return new AbstractPlatformTransactionManager() {
      protected Object doGetTransaction() { return new Object(); }
      protected void doBegin(Object t, TransactionDefinition d) {}
      protected void doCommit(DefaultTransactionStatus s) {}
      protected void doRollback(DefaultTransactionStatus s) {}
    };
  }

  @Test void committedNeighborChangeQueuesOnlyItsAffectedActiveReferences() {
    var pending = new ArrayList<Long>();
    var db = new JdbcTemplate() {
      @Override public List<Map<String,Object>> queryForList(String sql) { return queryForList(sql,new Object[0]); }
      @Override public <T> T queryForObject(String sql,Class<T> type,Object... args) {
        if(type==Boolean.class)return type.cast(false);
        assertTrue(sql.startsWith("SELECT COUNT(*) FROM drilling_trajectory_head"));
        assertEquals(71L,args[2]);return type.cast(1);
      }
      @Override public <T> List<T> queryForList(String sql,Class<T> type,Object... args) {assertTrue(sql.startsWith("SELECT job_id FROM drilling_automation_job"));return List.of();}
      @Override public List<Map<String,Object>> queryForList(String sql,Object... args) {
        if(sql.startsWith("SELECT * FROM drilling_automation_event"))
          return List.of(Map.of("event_id",7L,"well_group_id",13L,"wellbore_id",10L,"survey_version_id",71L,"event_type","VERSION_CHANGED","trajectory_kind","ACTUAL"));
        if(sql.startsWith("SELECT event_id FROM drilling_automation_event")) return List.of(Map.of("event_id",7L));
        if(sql.startsWith("SELECT DISTINCT reference.wellbore_id")) return List.of(Map.of("wellbore_id",20L));
        if(sql.startsWith("SELECT reference_wellbore_id")) return List.of(Map.of("reference_wellbore_id",30L));
        if(sql.contains("AND b.wellbore_id=?")) return List.of(Map.of("wellbore_id",args[1],"engineering_status","DRILLING","well_status","ACTIVE"));
        throw new AssertionError("普通测点事件不能读取整个工程的正钻井眼："+sql);
      }
      @Override public int update(String sql,Object... args) {
        if(sql.startsWith("INSERT INTO drilling_automation_pending")) pending.add((Long)args[1]);
        else assertTrue(sql.startsWith("UPDATE drilling_automation_event SET dispatched")||sql.startsWith("UPDATE drilling_automation_job SET status='SUPERSEDED'"));
        return 1;
      }
    };
    var configs = new EngineeringConfigService(db) {
      @Override public Map<String,Object> defaults() { return Map.of(); }
    };
    var inputs = new AutomationInputs(db,null,null) {
      @Override Collection<Long> newlyAffectedReferences(Long field,Long changed,Set<Long> known) {
        assertFalse(TransactionSynchronizationManager.isActualTransactionActive(),"几何初筛不能持有事件行锁");
        assertEquals(List.of(10L),pending,"当前井必须先发布，邻井几何发现不能阻塞实时处理");
        assertEquals(Set.of(20L,30L),known);return List.of();
      }
    };
    try(var unused = new CoordinatorClose(new AutomationCoordinator(db,transactions(),null,inputs,null,configs,null,null,null))) {
      unused.coordinator.dispatch();
    }
    assertEquals(List.of(10L,20L,30L),pending);
  }

  @Test void supersededVersionEventDoesNotDiscoverNeighbors() {
    var writes=new ArrayList<String>();
    var db=new JdbcTemplate(){
      @Override public List<Map<String,Object>> queryForList(String sql){
        assertTrue(sql.startsWith("SELECT * FROM drilling_automation_event"));
        return List.of(Map.of("event_id",7L,"well_group_id",13L,"wellbore_id",10L,"survey_version_id",70L,"event_type","VERSION_CHANGED","trajectory_kind","ACTUAL"));
      }
      @Override public <T> T queryForObject(String sql,Class<T> type,Object... args){return type.cast(0);}
      @Override public int update(String sql,Object... args){writes.add(sql);return 1;}
    };
    var configs=new EngineeringConfigService(db){@Override public Map<String,Object> defaults(){return Map.of();}};
    try(var unused=new CoordinatorClose(new AutomationCoordinator(db,transactions(),null,null,null,configs,null,null,null))){unused.coordinator.dispatch();}
    assertEquals(List.of("UPDATE drilling_automation_event SET dispatched=TRUE WHERE event_id=?"),writes);
  }

  @Test void neighborSelectionsForDifferentReferencesDoNotCoalesceOrScanTheField() {
    var pending=new ArrayList<Long>();
    var db=new JdbcTemplate(){
      @Override public List<Map<String,Object>> queryForList(String sql){
        return List.of(20L,10L).stream().map(bore->Map.<String,Object>of("event_id",bore,"well_group_id",13L,"wellbore_id",bore,"survey_version_id",bore+100,"event_type","NEIGHBORS_CHANGED","trajectory_kind","ACTUAL")).toList();
      }
      @Override public <T>T queryForObject(String sql,Class<T> type,Object... args){
        if(type==Boolean.class)return type.cast(false);
        assertTrue(sql.contains("AND wellbore_id=? AND event_type=?"));
        assertEquals(13L,args[0]);assertEquals("NEIGHBORS_CHANGED",args[2]);return type.cast(0);
      }
      @Override public <T> List<T> queryForList(String sql,Class<T> type,Object... args){assertTrue(sql.startsWith("SELECT job_id FROM drilling_automation_job"));return List.of();}
      @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
        if(sql.startsWith("SELECT event_id FROM drilling_automation_event"))return List.of(Map.of("event_id",args[0]));
        assertTrue(sql.contains("AND b.wellbore_id=?"),"不能查询整个井场或发现其他井的邻井");
        return List.of(Map.of("wellbore_id",args[1],"engineering_status","DRILLING","well_status","ACTIVE"));
      }
      @Override public int update(String sql,Object... args){
        if(sql.startsWith("INSERT INTO drilling_automation_pending"))pending.add((Long)args[1]);
        else {
          assertTrue(sql.startsWith("UPDATE drilling_automation_event SET dispatched")||sql.startsWith("UPDATE drilling_automation_job SET status='SUPERSEDED'"));
          if(sql.startsWith("UPDATE drilling_automation_job")){
            assertTrue(sql.contains("status IN ('QUEUED','RETRY') AND event_id<?"));
            assertArrayEquals(new Object[]{13L,args[1],args[1]},args);
          }
        }return 1;
      }
    };
    var configs=new EngineeringConfigService(db){@Override public Map<String,Object> defaults(){return Map.of();}};
    try(var unused=new CoordinatorClose(new AutomationCoordinator(db,transactions(),null,null,null,configs,null,null,null))){unused.coordinator.dispatch();}
    assertEquals(List.of(20L,10L),pending);
  }

  @Test void unchangedCommittedScopeAfterRestartDoesNotCreateStartupOrGlobalScan() {
    var writes = new ArrayList<String>();
    var db = new JdbcTemplate() {
      @Override public <T> T queryForObject(String sql,Class<T> type,Object... args) {
        assertTrue(sql.contains("IS_USED_LOCK"));return type.cast(false);
      }
      @Override public List<Map<String,Object>> queryForList(String sql) { return queryForList(sql,new Object[0]); }
      @Override public <T> List<T> queryForList(String sql,Class<T> type,Object... args) {assertTrue(sql.startsWith("SELECT job_id FROM drilling_automation_job"));return List.of();}
      @Override public List<Map<String,Object>> queryForList(String sql,Object... args) {
        return List.of(Map.of("well_group_id",13L));
      }
      @Override public Map<String,Object> queryForMap(String sql,Object... args) {
        return Map.of("scope_hash","previous-heads","relations_hash","same-relations");
      }
      @Override public int update(String sql,Object... args) { writes.add(sql);return 1; }
    };
    var inputs = new AutomationInputs(db,null,null) {
      @Override String scopeHash(Long field) { return "new-heads"; }
      @Override String relationsHash(Long field) { return "same-relations"; }
    };
    // A head update already owns a durable VERSION_CHANGED event. Reconcile
    // must not convert it to a second global event on either process instance.
    for(int restart=0;restart<2;restart++) {
      var coordinator = new AutomationCoordinator(db,transactions(),null,inputs,null,null,null,null,null);
      try { coordinator.reconcile(); } finally { coordinator.close(); }
    }
    assertTrue(writes.stream().noneMatch(sql->sql.startsWith("INSERT INTO drilling_automation_event")));
  }

  private record CoordinatorClose(AutomationCoordinator coordinator) implements AutoCloseable {
    public void close() { coordinator.close(); }
  }

  @Test void legacyDisplayEventReusesCurrentPreparedInputsButComputationalChangesDoNot(){
    var previous=new LinkedHashMap<String,Object>(Map.of("defaults",Map.of("scanStep",1,"visualization",Map.of("dash","dash")),"engineering_config_version",25L));
    var db=new JdbcTemplate(){@Override public List<Map<String,Object>> queryForList(String sql,Object... args){
      if(sql.startsWith("SELECT job_id")){assertTrue(sql.contains("stage='PREPARE' AND status='SUCCEEDED' AND event_id<?"));return List.of(Map.of("job_id",10L));}
      assertEquals("SELECT input_json FROM drilling_automation_job WHERE job_id=?",sql);return List.of(Map.of("input_json",previous));
    }};
    var defaults=new LinkedHashMap<String,Object>(Map.of("scanStep",1,"visualization",Map.of("dash","solid")));
    var configs=new EngineeringConfigService(db){@Override public Map<String,Object> defaults(){return defaults;}};
    boolean[] headsCurrent={true};
    var inputs=new AutomationInputs(db,null,null){@Override boolean matchesHeads(Map<String,Object> input,boolean append){return headsCurrent[0];}};
    try(var unused=new CoordinatorClose(new AutomationCoordinator(db,transactions(),null,inputs,null,configs,null,null,null))){
      var job=Map.<String,Object>of("well_group_id",13L,"wellbore_id",208L,"event_id",99L);
      assertTrue(unused.coordinator.unchangedConfigurationEvent(job));
      defaults.put("scanStep",2);assertFalse(unused.coordinator.unchangedConfigurationEvent(job));
      defaults.put("scanStep",1);headsCurrent[0]=false;assertFalse(unused.coordinator.unchangedConfigurationEvent(job));
    }
  }
  @Test void historicalCloseApproachDoesNotTriggerPlanningAtASafeCurrentStation(){
    var input=Map.<String,Object>of("maximum_md",1200.);
    var result=Map.<String,Object>of("operational_risk_level","RED","results",List.of(Map.of("profile",List.of(
        Map.of("md",0.,"operating_risk_level","RED"),Map.of("md",1200.,"operating_risk_level","BLUE"),
        Map.of("md",1228.,"operating_risk_level","ORANGE")))));
    assertEquals("BLUE",AutomationCoordinator.riskLevel("COLLISION",input,result));
    assertEquals("ORANGE",AutomationCoordinator.riskLevel("REPLANNING_ASSESSMENT",input,result));
    assertEquals("UNKNOWN",AutomationCoordinator.riskLevel("COLLISION",Map.of("maximum_md",1199.),result));
  }

  @Test void dependentPreparationAndLivePreparationHaveIndependentRunnableQueues() throws Exception {
    var queries=new ArrayList<String>();
    var db=new JdbcTemplate(){
      @Override public <T>T queryForObject(String sql,Class<T> type,Object... args){
        throw new AssertionError("实时等待事件不能全局阻塞其他井的准备任务");
      }
      @Override public List<Map<String,Object>> queryForList(String sql){queries.add(sql);return List.of();}
      @Override public <T> List<T> queryForList(String sql,Class<T> type,Object... args){assertTrue(sql.startsWith("SELECT job_id FROM drilling_automation_job"));return List.of();}
      @Override public List<Map<String,Object>> queryForList(String sql,Object... args){queries.add(sql);return List.of();}
    };
    try(var unused=new CoordinatorClose(new AutomationCoordinator(db,transactions(),null,null,null,null,null,null,null))){
      var claim=AutomationCoordinator.class.getDeclaredMethod("claim",boolean.class,boolean.class);claim.setAccessible(true);
      assertNull(claim.invoke(unused.coordinator,true,false));
      assertNull(claim.invoke(unused.coordinator,true,true));
      assertEquals(2,queries.size());
      assertTrue(queries.get(0).contains("NOT (e.wellbore_id=j.wellbore_id AND e.timing_json IS NOT NULL)"));
      assertTrue(queries.stream().allMatch(q->q.contains("busy.stage=j.stage AND busy.status='RUNNING'")));
    }
  }
}
