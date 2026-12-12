package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class AutomationNewNeighborTest {
  @Test void aNewlyReachedUnselectedNeighborIsDiscoveredWithoutSchedulingDistantOrExcludedBores() {
    var db=new JdbcTemplate() {
      @Override public <T>T queryForObject(String sql,Class<T> type) { return type.cast("{\"neighborSearchMarginM\":100,\"neighborManualSearchRadiusM\":3000}"); }
      @Override public List<Map<String,Object>> queryForList(String sql,Object... args) {
        if(sql.startsWith("SELECT survey_version_id")) return args[0].equals(99L)?List.of(Map.of("survey_version_id",99L)):List.of();
        if(sql.startsWith("SELECT b.wellbore_id"))return List.of(
          Map.of("wellbore_id",50L,"engineering_status","COMPLETED","well_status","ACTIVE","survey_version_id",50L),
          Map.of("wellbore_id",10L,"engineering_status","DRILLING","well_status","ACTIVE","survey_version_id",10L),
          Map.of("wellbore_id",20L,"engineering_status","DRILLING","well_status","ACTIVE","survey_version_id",20L),
          Map.of("wellbore_id",30L,"engineering_status","DRILLING","well_status","ACTIVE","survey_version_id",30L,"included",false),
          Map.of("wellbore_id",40L,"engineering_status","DRILLING","well_status","ACTIVE","survey_version_id",40L,"version_policy","PINNED"));
        throw new AssertionError(sql);
      }
    };
    var engine=new NativeEngineSupport(db) {
      @Override public Map<String,Object> json(String path,Object body) {
        var input=(Map<?,?>)body;
        if(path.endsWith("/describe")){
          var rows=AutomationInputs.rows(((Map<?,?>)input.get("survey")).get("stations"));
          double n=((Number)rows.get(0).get("north")).doubleValue();return Map.of("north",n);
        }
        assertEquals("/anti-collision/screening/candidates",path);
        var reference=AutomationInputs.rows(input.get("references")).get(0);
        double own=((Number)reference.get("north")).doubleValue();
        var neighbor=AutomationInputs.rows(input.get("neighbors")).get(0);
        double other=((Number)((Map<?,?>)neighbor.get("descriptor")).get("north")).doubleValue();
        double gap=Math.max(0,Math.abs(own-other)-10);
        return Map.of("decisions",List.of(Map.of("id",neighbor.get("id"),"automatic",gap<=100,"horizontal_box_distance_m",gap)));
      }
    };
    var trajectories=new TrajectoryInputSupport(db,engine){
      @Override public Map<String,Object> prepareNeighbor(Map<String,Object> version,Map<String,Object> target,Map<String,Object> defaults){return Map.of("stations",version.get("stations"));}
    };
    var inputs=new AutomationInputs(db,trajectories,engine) {
      @Override Map<String,Object> version(Long field,Long id) {
        assertFalse(Set.of(30L,40L,50L).contains(id),"人工排除、固定版本或已钻主体不应加载轨迹");
        double n=id.equals(20L)?5000.:id.equals(99L)?30.:0.;
        var stations=List.of(Map.of("md",0.,"north",n,"east",0.,"tvd",0.),Map.of("md",100.,"north",n+10,"east",0.,"tvd",100.));
        return Map.of("survey_version_id",id,"reference",Map.of("local_frame_id","same"),"stations",stations);
      }
    };
    assertEquals(List.of(10L),new ArrayList<>(inputs.newlyAffectedReferences(13L,99L,Set.of())));
  }
}
