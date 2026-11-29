package com.ruoyi.web.controller.drilling;
import org.junit.jupiter.api.Test;
import java.util.*;
import static org.junit.jupiter.api.Assertions.*;
class ReplanningScenariosTest {
 @Test void legacyDefaultsExpandToIndependentFullScenes(){
  var result=DrillingAlgorithmDefaults.merged(Map.of("planning",Map.of("maxDoglegDegPer30m",5.0,"maxIterations",700)));
  var planning=(Map<?,?>)result.get("planning");
  var build=ReplanningScenarios.select(planning,"BUILD");var drop=ReplanningScenarios.select(planning,"DROP");var obstacle=ReplanningScenarios.select(planning,"OBSTACLE");
  assertEquals(5.0,((Number)build.get("maxDoglegDegPer30m")).doubleValue());assertEquals(700,((Number)drop.get("maxIterations")).intValue());
  assertEquals(10.0,((Number)obstacle.get("maxDoglegDegPer30m")).doubleValue());assertEquals(8.0,((Number)obstacle.get("maxInclinationRateDegPer30m")).doubleValue());
  ((Map<String,Object>)build.get("nativeOptions")).put("n_segments",5);
  assertNotEquals(5,((Map<?,?>)drop.get("nativeOptions")).get("n_segments"));
 }
 @Test void savedSceneIsAtomicAndDoesNotInheritOtherScenes(){
  var base=DrillingAlgorithmDefaults.create();var planning=(Map<String,Object>)base.get("planning");
  var profiles=(Map<String,Object>)planning.get("scenarios");var build=(Map<String,Object>)profiles.get("BUILD");build.put("minimumSf",2.0);
  var merged=DrillingAlgorithmDefaults.merged(base);var p=(Map<?,?>)merged.get("planning");
  assertEquals(2.,((Number)ReplanningScenarios.select(p,"BUILD").get("minimumSf")).doubleValue());assertEquals(1.5,((Number)ReplanningScenarios.select(p,"DROP").get("minimumSf")).doubleValue());
 }
 @Test void obstaclePerSegmentAndDisabledRateArePreserved(){
  var legacy=Map.of("planning",Map.of("nativeOptions",Map.of("trajectory_mode","arc","n_segments",1),"constraintMode","PER_SEGMENT","segmentBounds",List.of(Map.of("minLength",3,"maxLength",100,"minDls",0,"maxDls",5.999))));
  var planning=(Map<?,?>)DrillingAlgorithmDefaults.merged(legacy).get("planning");
  var obstacle=ReplanningScenarios.select(planning,"OBSTACLE");
  assertEquals(10.,((Number)((Map<?,?>)((List<?>)obstacle.get("segmentBounds")).get(0)).get("maxDls")).doubleValue());
  var saved=new LinkedHashMap<String,Object>();saved.put("maxInclinationRateDegPer30m",null);saved.put("maxAzimuthRateDegPer30m",null);
  var withNull=Map.of("planning",Map.of("scenarios",Map.of("OBSTACLE",saved)));
  var normalized=(Map<?,?>)DrillingAlgorithmDefaults.merged(withNull).get("planning");
  var selected=ReplanningScenarios.select(normalized,"OBSTACLE");
  assertTrue(selected.containsKey("maxInclinationRateDegPer30m"));assertNull(selected.get("maxInclinationRateDegPer30m"));
  var restored=(Map<?,?>)DrillingAlgorithmDefaults.merged(DrillingAlgorithmDefaults.snapshot(withNull)).get("planning");
  assertNull(ReplanningScenarios.select(restored,"OBSTACLE").get("maxInclinationRateDegPer30m"));
 }
 @Test void invalidSceneIsRejectedIndependently(){
  var p=(Map<String,Object>)DrillingAlgorithmDefaults.create().get("planning");
  assertDoesNotThrow(()->ReplanningScenarios.validateProfiles(p));
  var profiles=(Map<String,Object>)p.get("scenarios");((Map<String,Object>)profiles.get("DROP")).put("maxInclinationRateDegPer30m",0);
  assertThrows(IllegalArgumentException.class,()->ReplanningScenarios.validateProfiles(p));
 }
}