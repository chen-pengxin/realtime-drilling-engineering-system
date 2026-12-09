package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.beans.factory.support.DefaultListableBeanFactory;
import com.ruoyi.common.utils.spring.SpringUtils;
import com.ruoyi.framework.security.DrillingDataScope;

class BatchTrajectoryInputTest {
  @Test void boundedCacheEvictionCannotRemoveThisRequestsStations() throws Exception {
    var beanFactory=SpringUtils.class.getDeclaredField("beanFactory");beanFactory.setAccessible(true);
    var previous=beanFactory.get(null);var factory=new DefaultListableBeanFactory();int[] access={0},reads={0};
    factory.registerSingleton("scope",new DrillingDataScope(new JdbcTemplate(),null){
      @Override public void requireAccess(Long field){assertEquals(13L,field);access[0]++;}
    });
    new SpringUtils().postProcessBeanFactory(factory);
    try {
      var db=new JdbcTemplate(){
        @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
          reads[0]++;
          if(sql.contains("FROM drilling_trajectory_version"))return List.of(1L,2L,3L).stream().map(id->new HashMap<String,Object>(Map.of("survey_version_id",id,"reference_json","{}"))).map(row->(Map<String,Object>)row).toList();
          assertTrue(sql.contains("FROM drilling_trajectory_station"));assertArrayEquals(new Object[]{2L,3L},args);
          var rows=new ArrayList<Map<String,Object>>();
          for(Long id:List.of(2L,3L))for(int md:List.of(0,10))rows.add(new HashMap<>(Map.of("survey_version_id",id,"md",md,"north",md,"east",0,"tvd",md,"inclination",0,"azimuth",0)));
          return rows;
        }
      };
      var inputs=new TrajectoryInputSupport(db,null);var cache=new TrajectoryStationCache(1,10);
      cache.put("1",List.of(Map.of("md",0),Map.of("md",10)));
      var stored=TrajectoryInputSupport.class.getDeclaredField("storedCache");stored.setAccessible(true);stored.set(inputs,cache);
      var versions=inputs.versions(13L,List.of(1L,2L,3L));
      for(var v:versions.values())assertEquals(2,AutomationInputs.rows(v.get("stations")).size());
      assertEquals(1,access[0]);assertEquals(2,reads[0]);assertEquals(1,cache.size());
    } finally {beanFactory.set(null,previous);}
  }
}
