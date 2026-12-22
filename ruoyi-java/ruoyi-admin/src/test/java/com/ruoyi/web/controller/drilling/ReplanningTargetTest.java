package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;

class ReplanningTargetTest {
  private Map<String,Object> point(double md){return Map.of("md",md,"north",md,"east",0.,"tvd",md,"inclination",45.,"azimuth",0.);}
  private List<Map<String,Object>> design(){return List.of(point(0),point(100),point(200),point(300));}
  private Map<String,Object> target(int id,double md){return Map.of("target_id",id,"target_name","靶点"+id,"geometry",point(md));}
  @Test void choosesNearestUpcomingTargetUsingMeasuredPositionNotActualMd(){
    var start=new LinkedHashMap<>(point(90));start.put("md",280.);start.put("east",10.);
    var result=ReplanningTarget.select(start,design(),List.of(target(1,100),target(2,200),target(3,300)));
    assertEquals(1,result.get("target_id"));assertEquals(90.,result.get("progress_md"));assertEquals(100.,result.get("target_design_md"));
    assertEquals(45.,result.get("inclination"));
  }
  @Test void excludesPassedAndUnconstrainedTerminalTargets(){
    var disabled=new LinkedHashMap<>(target(2,200));disabled.put("requires_constraint",false);
    var terminal=new LinkedHashMap<>(target(3,300));terminal.put("target_name","水平段终止点，无需约束");
    assertTrue(ReplanningTarget.select(point(150),design(),List.of(target(1,100),disabled,terminal)).isEmpty());
  }
  @Test void nearestPhysicalDistanceWinsAmongUpcomingTargets(){
    var far=new LinkedHashMap<>(point(200));far.put("east",500.);
    var result=ReplanningTarget.select(point(120),design(),List.of(Map.of("target_id",1,"geometry",far),target(2,250)));
    assertEquals(2,result.get("target_id"));
  }
  @Test void legacySingleTargetEndpointDoesNotWrapAfterDrillingPastIt(){
    assertEquals(300.,ReplanningTarget.select(point(50),design(),List.of()).get("target_design_md"));
    assertTrue(ReplanningTarget.select(point(400),design(),List.of()).isEmpty());
  }
  @Test void manualPointMustBeAnOriginalStationAheadOfProjectedProgress(){
    var current=new LinkedHashMap<>(point(100));current.put("md",250.);
    assertThrows(IllegalArgumentException.class,()->ReplanningTarget.manualStation(0,current,design()));
    assertThrows(IllegalArgumentException.class,()->ReplanningTarget.manualStation(100,current,design()));
    assertThrows(IllegalArgumentException.class,()->ReplanningTarget.manualStation(150,current,design()));
    assertEquals(point(200),ReplanningTarget.manualStation(200,current,design()));
    assertThrows(IllegalArgumentException.class,()->ReplanningTarget.manualStation(300,point(400),design()));
    assertEquals(point(100),ReplanningTarget.manualStation(100,null,design()));
  }
  @Test void planningBindingUsesActiveMeasuredProgressEvenForAnOlderVersionAndSurfaceStart(){
    var db=new org.springframework.jdbc.core.JdbcTemplate(){
      @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
        assertTrue(sql.contains("drilling_trajectory_head"));assertArrayEquals(new Object[]{44L},args);
        return List.of(Map.of("trajectory_kind","ACTUAL","survey_version_id",5L),Map.of("trajectory_kind","DESIGN","survey_version_id",6L));
      }
    };
    var inputs=new TrajectoryInputSupport(db,null){
      @Override public Map<String,Object> version(Long field,Long id){
        return Map.of("survey_version_id",id,"well_id",4L,"wellbore_id",44L,"engineering_status","DRILLING","well_status","DRILLING",
            "trajectory_kind",id==6L?"DESIGN":"ACTUAL","stations",id==6L?design():List.of(point(0),point(id==5L?200:100)));
      }
      @Override public Map<String,Object> prepare(Map<String,Object> v,Map<String,Object> frame,Map<String,Object> defaults){return new HashMap<>(Map.of("stations",v.get("stations")));}
    };
    var defaults=DrillingAlgorithmDefaults.merged(null);
    for(var path:List.of("/trajectory-plan/assess","/trajectory-plan/solve")){
      var oldPoint=manualPayload(6L,200);
      assertThrows(IllegalArgumentException.class,()->inputs.bind(path,oldPoint,defaults));
      var wrongDesign=manualPayload(7L,300);
      assertThrows(IllegalArgumentException.class,()->inputs.bind(path,wrongDesign,defaults));
      var next=manualPayload(6L,300);
      inputs.bind(path,next,defaults);
      assertEquals(300.,((Map<?,?>)next.get("target")).get("north"));
      assertEquals(0.,next.get("start_md"));
    }
  }
  private Map<String,Object> manualPayload(long design,double md){
    return new HashMap<>(Map.of("well_group_id",3L,"current_survey_version_id",4L,"target",Map.of("north",999.),
        "native_options",Map.of("start_from","SURFACE","target_selection",Map.of("policy","MANUAL_ORIGINAL_DESIGN_POINT","survey_version_id",design,"target_design_md",md))));
  }
}
