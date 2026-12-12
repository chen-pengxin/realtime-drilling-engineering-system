package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.beans.factory.support.DefaultListableBeanFactory;
import com.ruoyi.common.utils.spring.SpringUtils;
import com.ruoyi.framework.security.DrillingDataScope;

class DrillingTargetPolicyTest {
  private Map<String,Object> version(String status) {
    return Map.of("well_id",20L,"wellbore_id",59L,"survey_version_id",143L,
        "engineering_status",status,"well_status","ACTIVE","trajectory_kind","ACTUAL","reference",Map.of(),"stations",List.of());
  }

  @Test void onlyExplicitlyDrillingBoresAreEligible() {
    for(String status:List.of("COMPLETED","UNKNOWN","ABANDONED","PLANNED","UNPLANNED"))
      assertThrows(IllegalArgumentException.class,()->DrillingTargetPolicy.require(version(status)));
    assertDoesNotThrow(()->DrillingTargetPolicy.require(version("DRILLING")));
    assertDoesNotThrow(()->DrillingTargetPolicy.require(version("SUSPENDED")));
    assertFalse(DrillingTargetPolicy.eligible(Map.of()));
    var inconsistent=new HashMap<>(version("DRILLING"));inconsistent.put("well_status","COMPLETED");
    assertThrows(IllegalArgumentException.class,()->DrillingTargetPolicy.require(inconsistent));
  }

  @Test void designAdjustmentIsIndependentOfForecastEligibility(){
    for(String status:List.of("PLANNED","UNPLANNED")){
      var design=new HashMap<>(version(status));design.put("trajectory_kind","DESIGN");
      assertDoesNotThrow(()->DrillingTargetPolicy.requirePlanning(design));
      assertThrows(IllegalArgumentException.class,()->DrillingTargetPolicy.require(design));
      design.put("engineering_status","COMPLETED");
      assertThrows(IllegalArgumentException.class,()->DrillingTargetPolicy.requirePlanning(design));
    }
    var unresolved=new HashMap<>(version("UNKNOWN"));unresolved.put("trajectory_kind","DESIGN");
    assertThrows(IllegalArgumentException.class,()->DrillingTargetPolicy.requirePlanning(unresolved));
  }
  static class Prepared extends RuntimeException {}
  @Test void actualSurfaceDesignDoesNotRequireAForecastButLatestSurveyStillDoes() {
    var first=Map.<String,Object>of("md",0.,"inclination",0.,"azimuth",25.,"north",100.,"east",200.,"tvd",0.);
    var last=Map.<String,Object>of("md",100.,"inclination",0.,"azimuth",25.,"north",100.,"east",200.,"tvd",100.);
    var source=new HashMap<>(version("DRILLING"));source.put("stations",List.of(first,last));
    var defaults=Map.<String,Object>of("errorModel",Map.of("modelVersion","iscwsa_rev0","settings",Map.of("uncertainty_model",Map.of("type","iscwsa_rev0"))));
    var inputs=new TrajectoryInputSupport(new JdbcTemplate(),null) {
      @Override public Map<String,Object> version(Long field,Long id){return source;}
      @Override public Map<String,Object> prepare(Map<String,Object> v,Map<String,Object> frame,Map<String,Object> defaults){return new HashMap<>(Map.of("stations",List.of(first,last)));}
    };
    for(String start:List.of("SURFACE","LAST_SURVEY")) {
      var payload=new HashMap<String,Object>(Map.of("well_group_id",3L,"well_id",20L,"current_survey_version_id",143L,
          "native_options",Map.of("start_from",start,"design_adjustment",true)));
      inputs.bind("/trajectory-plan/solve",payload,defaults);
      var options=(Map<?,?>)payload.get("native_options");
      var history=(List<?>)((Map<?,?>)payload.get("history")).get("stations");
      assertEquals("SURFACE".equals(start),Boolean.TRUE.equals(options.get("design_adjustment")));
      assertEquals("SURFACE".equals(start),Boolean.TRUE.equals(options.get("surface_start")));
      assertEquals("SURFACE".equals(start)?1:2,history.size());
      assertEquals("SURFACE".equals(start)?0.:100.,payload.get("start_md"));
      assertEquals(start,options.get("start_from"));
    }
    source.put("engineering_status","PLANNED");source.put("trajectory_kind","DESIGN");
    var staleDraft=new HashMap<String,Object>(Map.of("well_group_id",3L,"well_id",20L,"current_survey_version_id",143L,
        "native_options",Map.of("start_from","LAST_SURVEY")));
    inputs.bind("/trajectory-plan/solve",staleDraft,defaults);
    assertEquals("SURFACE",((Map<?,?>)staleDraft.get("native_options")).get("start_from"));
    assertEquals(0.,staleDraft.get("start_md"));
    assertEquals("PLANNED",source.get("engineering_status"));
    assertEquals(2,((List<?>)source.get("stations")).size());
  }
  @Test void planningRejectsCompletedVersionsBeforeGeometryButCollisionStillAcceptsThem() {
    for(String status:List.of("COMPLETED","UNKNOWN","DRILLING")) {
      var inputs=new TrajectoryInputSupport(new JdbcTemplate(),null) {
        @Override public Map<String,Object> version(Long field,Long id){assertEquals(143L,id);return DrillingTargetPolicyTest.this.version(status);}
        @Override public Map<String,Object> prepare(Map<String,Object> v,Map<String,Object> frame,Map<String,Object> defaults){throw new Prepared();}
      };
      for(String path:List.of("/trajectory-plan/assess","/trajectory-plan/solve")) {
        var payload=new HashMap<String,Object>(Map.of("well_group_id",3L,"well_id",20L,"current_survey_version_id",143L));
        if("DRILLING".equals(status))assertThrows(Prepared.class,()->inputs.bind(path,payload,Map.of()));
        else assertThrows(IllegalArgumentException.class,()->inputs.bind(path,payload,Map.of()));
      }
      var payload=new HashMap<String,Object>(Map.of("well_group_id",3L,"reference_survey_version_id",143L));
      assertThrows(Prepared.class,()->inputs.bind("/anti-collision/network-scan",payload,Map.of()));
    }
  }

  @Test void activeWellIdCannotDisguiseCompletedSiblingVersionInPrediction() throws Exception {
    var beanFactory=SpringUtils.class.getDeclaredField("beanFactory");beanFactory.setAccessible(true);var previous=beanFactory.get(null);
    var factory=new DefaultListableBeanFactory();
    factory.registerSingleton("scope",new DrillingDataScope(new JdbcTemplate(),null) {
      @Override public void requireRole(Long field,String... roles){assertEquals(3L,field);}
    });
    new SpringUtils().postProcessBeanFactory(factory);
    try {
      for(String status:List.of("COMPLETED","UNKNOWN","ABANDONED","PLANNED")) {
        var db=new JdbcTemplate() {
          @Override public List<Map<String,Object>> queryForList(String sql,Object... args) {
            assertArrayEquals(new Object[]{3L,20L,143L},args);
            assertTrue(sql.contains("t.survey_version_id=?"));assertTrue(sql.contains("b.engineering_status"));
            return List.of(version(status));
          }
          @Override public int update(String sql,Object... args){throw new AssertionError("不应创建任务或历史记录");}
        };
        var controller=new PredictionTaskController(db,null);
        var error=assertThrows(IllegalArgumentException.class,()->controller.create("{\"well_group_id\":3,\"well_id\":20,\"survey_version_id\":143}"));
        assertEquals(DrillingTargetPolicy.MESSAGE,error.getMessage());
      }
    }finally{beanFactory.set(null,previous);}
  }

  @Test void queuedAutomaticStagesStopAfterCompletionWithoutCallingAlgorithms() throws Exception {
    for(String stage:List.of("PREPARE","COLLISION","PREDICTION","LEARNING","REPLANNING_ASSESSMENT","REPLANNING")) {
      var states=new ArrayList<String>();
      var db=new JdbcTemplate() {
        @Override public List<Map<String,Object>> queryForList(String sql,Object... args) {
          if(sql.startsWith("SELECT well_id FROM drilling_well"))return List.of(Map.of("well_id",20L));
          if(sql.startsWith("SELECT b.engineering_status"))return List.of(version("COMPLETED"));
          assertTrue(sql.startsWith("SELECT job_id"));return List.of(Map.of("job_id",7L));
        }
        @Override public int update(String sql,Object... args){states.add(args[0].toString());return 1;}
      };
      var coordinator=new AutomationCoordinator(db,PredictionDeviationDispatchTest.transactions(),null,null,null,null,null,null,null);
      try {
        var execute=AutomationCoordinator.class.getDeclaredMethod("execute",Map.class);execute.setAccessible(true);
        execute.invoke(coordinator,Map.of("job_id",7L,"well_group_id",3L,"wellbore_id",59L,"stage",stage,"input_json","{}"));
        assertEquals(List.of("SUPERSEDED"),states);
      }finally{coordinator.close();}
    }
  }

  @Test void predictionPublicationRechecksCompletionWithACurrentLockingRead() throws Exception {
    var beanFactory=SpringUtils.class.getDeclaredField("beanFactory");beanFactory.setAccessible(true);var previous=beanFactory.get(null);
    var factory=new DefaultListableBeanFactory();
    factory.registerSingleton("scope",new DrillingDataScope(new JdbcTemplate(),null) {
      @Override public void requireRole(Long field,String... roles){}
    });
    new SpringUtils().postProcessBeanFactory(factory);
    try {
      var reads=new ArrayList<String>();
      var db=new JdbcTemplate() {
        @Override public List<Map<String,Object>> queryForList(String sql,Object... args) {
          reads.add(sql);
          if(sql.contains("t.survey_version_id=?"))return List.of(version("DRILLING"));
          assertTrue(sql.endsWith("FOR SHARE"),"发布前必须读取最新已提交状态，不能重用事务旧快照");
          if(sql.startsWith("SELECT well_id FROM drilling_well")){assertArrayEquals(new Object[]{59L},args);return List.of(Map.of("well_id",20L));}
          assertArrayEquals(new Object[]{3L,59L},args);return List.of(version("COMPLETED"));
        }
        @Override public int update(String sql,Object... args){throw new AssertionError("完钻后的迟到结果不能发布");}
      };
      var controller=new PredictionTaskController(db,null);
      var config=PredictionTaskController.class.getDeclaredField("engineeringConfigs");config.setAccessible(true);
      config.set(controller,new EngineeringConfigService(db){@Override public Map<String,Object> defaults(){return Map.of();}});
      var engine=PredictionTaskController.class.getDeclaredField("nativeEngine");engine.setAccessible(true);
      engine.set(controller,new NativeEngineSupport(db){@Override public Map<String,Object> config(Long field){return Map.of();}});
      var error=assertThrows(IllegalArgumentException.class,()->controller.create("{\"well_group_id\":3,\"well_id\":20,\"survey_version_id\":143}"));
      assertTrue(error.getMessage().contains("不再发布"));assertEquals(3,reads.size());
    }finally{beanFactory.set(null,previous);}
  }
}
