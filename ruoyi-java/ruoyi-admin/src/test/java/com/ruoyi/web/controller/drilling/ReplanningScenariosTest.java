package com.ruoyi.web.controller.drilling;
import org.junit.jupiter.api.Test;
import java.util.*;
import static org.junit.jupiter.api.Assertions.*;
class ReplanningScenariosTest {
 @Test void diffusionEciCanBeConfiguredAndRetainedInIndependentScenes(){
  var defaults=DrillingAlgorithmDefaults.create();
  var planning=(Map<String,Object>)defaults.get("planning");
  planning.put("solver","SLSQP_D2ECI");
  var profiles=(Map<String,Object>)planning.get("scenarios");
  ((Map<String,Object>)profiles.get("DEVIATION")).put("solver","SLSQP_D2ECI");
  assertDoesNotThrow(()->EngineeringConfigController.validateAlgorithmDefaults(defaults));
  var restored=(Map<?,?>)DrillingAlgorithmDefaults.merged(defaults).get("planning");
  assertEquals("SLSQP_D2ECI",ReplanningScenarios.select(restored,"DEVIATION").get("solver"));
  assertDoesNotThrow(()->ReplanningScenarios.validateProfiles(restored));
 }
 @Test void legacyDefaultsExpandToIndependentFullScenes(){
  var result=DrillingAlgorithmDefaults.merged(Map.of("planning",Map.of("maxDoglegDegPer30m",5.0,"maxIterations",700)));
  var planning=(Map<?,?>)result.get("planning");
  var build=ReplanningScenarios.select(planning,"DEVIATION");var drop=ReplanningScenarios.select(planning,"COLLISION");var obstacle=ReplanningScenarios.select(planning,"COLLISION");
  assertEquals(5.0,((Number)build.get("maxDoglegDegPer30m")).doubleValue());assertEquals(700,((Number)drop.get("maxIterations")).intValue());
  assertEquals(10.0,((Number)obstacle.get("maxDoglegDegPer30m")).doubleValue());assertEquals(8.0,((Number)obstacle.get("maxInclinationRateDegPer30m")).doubleValue());
  assertEquals(8.0,((Number)obstacle.get("maxAzimuthRateDegPer30m")).doubleValue());
  assertEquals(6.0,((Number)build.get("maxInclinationRateDegPer30m")).doubleValue());
  assertEquals(6.0,((Number)build.get("maxAzimuthRateDegPer30m")).doubleValue());
  ((Map<String,Object>)build.get("nativeOptions")).put("n_segments",5);
  assertNotEquals(5,((Map<?,?>)drop.get("nativeOptions")).get("n_segments"));
 }
 @Test void savedSceneIsAtomicAndDoesNotInheritOtherScenes(){
  var base=DrillingAlgorithmDefaults.create();var planning=(Map<String,Object>)base.get("planning");
  var profiles=(Map<String,Object>)planning.get("scenarios");var build=(Map<String,Object>)profiles.get("DEVIATION");build.put("minimumSf",2.0);
  var merged=DrillingAlgorithmDefaults.merged(base);var p=(Map<?,?>)merged.get("planning");
  assertEquals(2.,((Number)ReplanningScenarios.select(p,"DEVIATION").get("minimumSf")).doubleValue());assertEquals(1.5,((Number)ReplanningScenarios.select(p,"COLLISION").get("minimumSf")).doubleValue());
 }
 @Test void obstaclePerSegmentAndDisabledRateArePreserved(){
  var legacy=Map.of("planning",Map.of("nativeOptions",Map.of("trajectory_mode","arc","n_segments",1),"constraintMode","PER_SEGMENT","segmentBounds",List.of(Map.of("minLength",3,"maxLength",100,"minDls",0,"maxDls",5.999))));
  var planning=(Map<?,?>)DrillingAlgorithmDefaults.merged(legacy).get("planning");
  var obstacle=ReplanningScenarios.select(planning,"COLLISION");
  assertEquals(10.,((Number)((Map<?,?>)((List<?>)obstacle.get("segmentBounds")).get(0)).get("maxDls")).doubleValue());
  var saved=new LinkedHashMap<String,Object>();saved.put("maxInclinationRateDegPer30m",null);saved.put("maxAzimuthRateDegPer30m",null);
  var withNull=Map.of("planning",Map.of("scenarios",Map.of("COLLISION",saved)));
  var normalized=(Map<?,?>)DrillingAlgorithmDefaults.merged(withNull).get("planning");
  var selected=ReplanningScenarios.select(normalized,"COLLISION");
  assertTrue(selected.containsKey("maxInclinationRateDegPer30m"));assertNull(selected.get("maxInclinationRateDegPer30m"));
  var restored=(Map<?,?>)DrillingAlgorithmDefaults.merged(DrillingAlgorithmDefaults.snapshot(withNull)).get("planning");
  assertNull(ReplanningScenarios.select(restored,"COLLISION").get("maxInclinationRateDegPer30m"));
 }
 @Test void rateBoundsSurviveSceneSerializationAndRejectInvertedRanges(){
  var p=(Map<String,Object>)DrillingAlgorithmDefaults.create().get("planning");
  var profiles=(Map<String,Object>)p.get("scenarios");
  var deviation=(Map<String,Object>)profiles.get("DEVIATION");
  deviation.put("minInclinationRateDegPer30m",1.25);
  deviation.put("minAzimuthRateDegPer30m",2.5);
  deviation.put("maxAzimuthRateDegPer30m",null);
  assertDoesNotThrow(()->ReplanningScenarios.validateProfiles(p));
  var restored=(Map<?,?>)DrillingAlgorithmDefaults.merged(DrillingAlgorithmDefaults.snapshot(Map.of("planning",p))).get("planning");
  var selected=ReplanningScenarios.select(restored,"DEVIATION");
  assertEquals(1.25,((Number)selected.get("minInclinationRateDegPer30m")).doubleValue());
  assertEquals(2.5,((Number)selected.get("minAzimuthRateDegPer30m")).doubleValue());
  assertNull(selected.get("maxAzimuthRateDegPer30m"));
  assertNull(ReplanningScenarios.select(restored,"COLLISION").get("minAzimuthRateDegPer30m"));
  deviation.put("maxAzimuthRateDegPer30m",2.0);
  assertTrue(assertThrows(IllegalArgumentException.class,()->ReplanningScenarios.validateProfiles(p)).getMessage().contains("方位角变化率下限不能大于上限"));
 }
 @Test void invalidSceneIsRejectedIndependently(){
  var p=(Map<String,Object>)DrillingAlgorithmDefaults.create().get("planning");
  assertDoesNotThrow(()->ReplanningScenarios.validateProfiles(p));
  var profiles=(Map<String,Object>)p.get("scenarios");((Map<String,Object>)profiles.get("COLLISION")).put("maxInclinationRateDegPer30m",0);
  assertThrows(IllegalArgumentException.class,()->ReplanningScenarios.validateProfiles(p));
 }
 @Test void oldTrendProfileIsRemovedWithoutLosingFiveAdjustmentProfiles(){
  var p=(Map<String,Object>)DrillingAlgorithmDefaults.create().get("planning");
  ((Map<String,Object>)p.get("scenarios")).put("TREND",Map.of("solver","COBYLA"));
  var result=(Map<?,?>)DrillingAlgorithmDefaults.merged(Map.of("planning",p)).get("planning");
  var profiles=(Map<?,?>)result.get("scenarios");assertEquals(2,profiles.size());assertFalse(profiles.containsKey("TREND"));
  assertDoesNotThrow(()->ReplanningScenarios.validateProfiles(p));
 }
 @Test void storedRegionRequiresMatchingTargetAndUsesHalfBoxDimensions(){
  var db=new org.springframework.jdbc.core.JdbcTemplate(){
   @Override public List<Map<String,Object>> queryForList(String sql,Object... args){return List.of(Map.of("geometry_json","{\"north\":10,\"east\":20,\"tvd\":30,\"shape\":{\"type\":\"长方体\",\"length_m\":30,\"width_m\":40,\"height_m\":50}}","target_type","BOX","tolerance_json","{}"));}
  };
  var payload=new LinkedHashMap<String,Object>(Map.of("well_group_id",1,"well_id",2,"target",Map.of("north",10,"east",20,"tvd",30)));
  var region=ReplanningScenarios.targetZone(db,payload);
  assertEquals("BOX",region.get("kind"));assertEquals(15.,region.get("longitudinal_tolerance_m"));assertEquals(20.,region.get("lateral_tolerance_m"));assertEquals(25.,region.get("vertical_tolerance_m"));
  payload.put("target",Map.of("north",11,"east",20,"tvd",30));assertTrue(ReplanningScenarios.targetZone(db,payload).isEmpty());
 }
 @Test void selectedTargetKeepsItsIdentityAndReadsImportedNestedBoxDimensions(){
  var db=new org.springframework.jdbc.core.JdbcTemplate(){
   @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
    assertTrue(sql.contains("well_id=?"));assertTrue(sql.contains("AND target_id=?"));assertEquals(2851L,args[2]);
    return List.of(Map.of("target_id",2851L,"target_name","T1","target_type","POINT","tolerance_json","{}",
      "geometry_json","{\"north\":10,\"east\":20,\"tvd\":30,\"shape\":\"盒体\",\"geometry\":{\"length\":8,\"width\":12,\"height\":20}}"));
   }
  };
  var region=ReplanningScenarios.targetZone(db,Map.of("well_group_id",93,"well_id",877,"target_id",2851L,
      "target",Map.of("north",10,"east",20,"tvd",30)));
  assertEquals("BOX",region.get("kind"));assertEquals("T1",region.get("target_name"));
  assertEquals(4.,region.get("longitudinal_tolerance_m"));assertEquals(6.,region.get("lateral_tolerance_m"));
  assertEquals(10.,region.get("vertical_tolerance_m"));
 }
 @Test void drillingResponsesRemainIndependentOfSafetyLimitsAndSceneSnapshots(){
  var planning=(Map<String,Object>)DrillingAlgorithmDefaults.create().get("planning");
  assertEquals(10.,((Number)planning.get("slidingCurvatureDegPer30m")).doubleValue());
  var scenes=(Map<String,Object>)planning.get("scenarios");
  var deviation=(Map<String,Object>)scenes.get("DEVIATION");
  deviation.put("slidingCurvatureDegPer30m",5.);deviation.put("compositeCurvatureDegPer30m",1.);
  var restored=(Map<?,?>)DrillingAlgorithmDefaults.merged(Map.of("planning",planning)).get("planning");
  var selected=ReplanningScenarios.select(restored,"DEVIATION");
  assertEquals(5.,((Number)selected.get("slidingCurvatureDegPer30m")).doubleValue());
  assertEquals(1.,((Number)selected.get("compositeCurvatureDegPer30m")).doubleValue());
  assertEquals(6.,((Number)selected.get("maxDoglegDegPer30m")).doubleValue());
  assertEquals(10.,((Number)ReplanningScenarios.select(restored,"COLLISION").get("slidingCurvatureDegPer30m")).doubleValue());
  assertDoesNotThrow(()->ReplanningScenarios.validateProfiles(restored));
  deviation.put("compositeCurvatureDegPer30m",Double.NaN);
  assertThrows(IllegalArgumentException.class,()->ReplanningScenarios.validateProfiles(planning));
  assertThrows(IllegalArgumentException.class,()->ReplanningScenarios.validateDrillingResponse(Map.of("slidingCurvatureDegPer30m",-1)));
 }
}
