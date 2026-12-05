package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class PredictionAssessmentSupportTest {
  private static final Map<String,Object> POINT=Map.of("md",110.,"inclination",10.,"azimuth",20.,"north",1.,"east",2.,"tvd",108.);
  @Test void automaticBuiltinPredictionRejectsInvalidOutputBeforePublishingSuccess(){
    for(var invalid:List.of(Map.<String,Object>of(),Map.<String,Object>of("predicted_stations",List.of(Map.of("md",110))))){
      var builtin=new BuiltinAttitudeService(null,null){@Override public Map<String,Object> infer(Long bore,List<Map<String,Object>> rows,Map<String,Object> settings,Map<String,Object> defaults){return invalid;}};
      var support=new PredictionAssessmentSupport(new BuiltinAttitudeServiceTest.ReadOnlyDb(),builtin,null,null);
      assertThrows(IllegalArgumentException.class,()->support.predict(1L,List.of(POINT),Map.of("modelSource","ATTITUDE_V1"),Map.of()));
    }
  }
  @Test void automaticCustomPredictionUsesTheSameFiniteValueValidation(){
    var db=new JdbcTemplate(){@Override public <T>T queryForObject(String sql,Class<T> type,Object... args){return type.cast("{}");}@Override public List<Map<String,Object>> queryForList(String sql,Object... args){return List.of(Map.of("object_key","model.pt","template_id",1));}};
    var engine=new NativeEngineSupport(db){@Override public Map<String,Object> json(String path,Object payload){return Map.of("result",Map.of("predicted_stations",List.of(Map.of("md",110))));}};
    var support=new PredictionAssessmentSupport(db,null,engine,null);
    assertThrows(IllegalArgumentException.class,()->support.predict(1L,List.of(POINT),Map.of("modelVersionId",1,"templateRuntimePath","adapter.py"),Map.of()));
    assertThrows(IllegalArgumentException.class,()->support.predict(1L,List.of(),Map.of(),Map.of()));
  }
}
