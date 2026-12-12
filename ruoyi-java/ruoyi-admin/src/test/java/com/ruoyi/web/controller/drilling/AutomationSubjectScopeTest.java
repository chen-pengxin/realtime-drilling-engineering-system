package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class AutomationSubjectScopeTest {
  /** One drilling reference, one completed offset and one undrilled design. */
  static class Db extends JdbcTemplate {
    final List<Long> pending=new ArrayList<>();
    final List<String> states=new ArrayList<>();
    String eventType="VERSION_CHANGED",kind="ACTUAL",changedStatus="COMPLETED";
    Map<String,Object> event(){return Map.of("event_id",7L,"well_group_id",13L,"wellbore_id",10L,
        "survey_version_id",71L,"event_type",eventType,"trajectory_kind",kind);}
    Map<String,Object> bore(Object id){return Map.of("wellbore_id",id,"engineering_status",
        id.equals(20L)?"DRILLING":id.equals(30L)?"PLANNED":changedStatus,"well_status","ACTIVE");}
    @Override public List<Map<String,Object>> queryForList(String sql){return queryForList(sql,new Object[0]);}
    @Override public <T>T queryForObject(String sql,Class<T> type,Object... args){
      if(type==Boolean.class)return type.cast(false);
      if(sql.contains("event_id>?"))return type.cast(0);
      return type.cast(1);
    }
    @Override public <T>List<T> queryForList(String sql,Class<T> type,Object... args){return List.of();}
    @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
      if(sql.contains("FROM drilling_automation_event e")||sql.startsWith("SELECT * FROM drilling_automation_event"))return List.of(event());
      if(sql.startsWith("SELECT event_id FROM drilling_automation_event"))return List.of(Map.of("event_id",7L));
      if(sql.startsWith("SELECT well_id FROM drilling_well"))return List.of(Map.of("well_id",1L));
      if(sql.startsWith("SELECT b.engineering_status"))return List.of(bore(args[1]));
      if(sql.startsWith("SELECT DISTINCT reference.wellbore_id"))return List.of(Map.of("wellbore_id",20L),Map.of("wellbore_id",30L));
      if(sql.startsWith("SELECT reference_wellbore_id"))return List.of();
      if(sql.startsWith("SELECT b.wellbore_id"))return args.length>1?List.of(bore(args[1])):List.of(bore(10L),bore(20L),bore(30L));
      if(sql.startsWith("SELECT job_id"))return List.of(Map.of("job_id",1L));
      if(sql.startsWith("SELECT * FROM drilling_automation_pending"))return List.of(Map.of("well_group_id",13L,"wellbore_id",10L,"event_id",7L,"event_type",eventType));
      throw new AssertionError(sql);
    }
    @Override public int update(String sql,Object... args){
      if(sql.startsWith("INSERT INTO drilling_automation_pending"))pending.add((Long)args[1]);
      else if(sql.startsWith("UPDATE drilling_automation_job SET status=?"))states.add(args[0].toString());
      else assertTrue(sql.startsWith("UPDATE drilling_automation_event")||sql.startsWith("DELETE FROM drilling_automation_pending"),sql);
      return 1;
    }
  }
  static AutomationCoordinator coordinator(Db db){
    var configs=new EngineeringConfigService(db){@Override public Map<String,Object> defaults(){return Map.of();}};
    var inputs=new AutomationInputs(db,null,null){
      @Override Collection<Long> newlyAffectedReferences(Long field,Long changed,Set<Long> known){return List.of();}
    };
    return new AutomationCoordinator(db,PredictionDeviationDispatchTest.transactions(),null,inputs,null,configs,null,null,null);
  }
  @Test void completedAndDesignImportsRefreshDrillingReferencesWithoutScanningEachOther(){
    for(String kind:List.of("ACTUAL","DESIGN")){
      var db=new Db();db.kind=kind;
      var c=coordinator(db);try{c.dispatch();assertEquals(List.of(20L),db.pending);}finally{c.close();}
    }
  }
  @Test void drillingCommitKeepsThePrimaryAndAffectedDrillingReferences(){
    var db=new Db();db.changedStatus="DRILLING";
    var c=coordinator(db);try{c.dispatch();assertEquals(List.of(10L,20L),db.pending);}finally{c.close();}
  }
  @Test void scopeAndStartupFilterSubjectsButRetainTheDrillingReference(){
    for(String type:List.of("STARTUP","SCOPE_CHANGED")){
      var db=new Db();db.eventType=type;
      var c=coordinator(db);try{c.dispatch();assertEquals(List.of(20L),db.pending);}finally{c.close();}
    }
  }
  @Test void changingACompletedSubjectsSelectionDoesNotStartAutomaticScanning(){
    var db=new Db();db.eventType="NEIGHBORS_CHANGED";
    var c=coordinator(db);try{c.dispatch();assertTrue(db.pending.isEmpty());}finally{c.close();}
  }
  @Test void liveDispatchCannotBypassTheSubjectFilter(){
    var db=new Db();var c=coordinator(db);
    try{c.dispatchLiveEvents();assertTrue(db.pending.isEmpty());}finally{c.close();}
  }
  @Test void pollingCompletedHistoryDoesNotCreateRepairTasks(){
    var db=new Db();var c=coordinator(db);
    try{assertEquals("NOT_DRILLING",c.ensureCollision(13L,10L).get("status"));assertTrue(db.pending.isEmpty());}finally{c.close();}
  }
  @Test void aDrillingLabelWithOnlyDesignInputCannotRunAutomaticAlgorithms()throws Exception{
    var db=new Db();db.changedStatus="DRILLING";var c=coordinator(db);
    try{
      var execute=AutomationCoordinator.class.getDeclaredMethod("execute",Map.class);execute.setAccessible(true);
      for(String stage:List.of("COLLISION","PREDICTION","LEARNING","REPLANNING_ASSESSMENT","REPLANNING"))
        execute.invoke(c,Map.of("job_id",1L,"owner","test","well_group_id",13L,"wellbore_id",10L,"stage",stage,
            "input_json",Map.of("trajectory_kind","DESIGN","survey_version_id",71L)));
      assertEquals(Collections.nCopies(5,"WAITING_INPUT"),db.states);
    }finally{c.close();}
  }
  @Test void pendingCompletedInputsDoNotProducePreparationJobs()throws Exception{
    var db=new Db();var c=coordinator(db);
    try{
      var release=AutomationCoordinator.class.getDeclaredMethod("releasePending");release.setAccessible(true);release.invoke(c);
      assertTrue(db.pending.isEmpty());
    }finally{c.close();}
  }
  @Test void completionDuringComputationStopsPublication()throws Exception{
    var db=new Db();var c=coordinator(db);
    try{
      var stop=AutomationCoordinator.class.getDeclaredMethod("stopNonDrilling",Map.class);stop.setAccessible(true);
      var job=Map.<String,Object>of("job_id",1L,"owner","test","well_group_id",13L,"wellbore_id",10L);
      db.changedStatus="DRILLING";assertEquals(false,stop.invoke(c,job));assertTrue(db.states.isEmpty());
      db.changedStatus="COMPLETED";assertEquals(true,stop.invoke(c,job));assertEquals(List.of("SUPERSEDED"),db.states);
    }finally{c.close();}
  }
}
