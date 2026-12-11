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
}
