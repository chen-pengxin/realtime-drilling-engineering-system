package com.ruoyi.web.controller.drilling;
import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
class QuantityUnitPolicyTest {
 @Test void common_petroleum_units_and_temperature_offsets_are_correct(){
  assertEquals(25.4,QuantityUnitPolicy.convert(1,"length","in","mm",Map.of()),1e-12);
  assertEquals(9.80665,QuantityUnitPolicy.convert(1,"force","tf","kN",Map.of()),1e-12);
  assertEquals(.001,QuantityUnitPolicy.convert(1,"dynamicViscosity","cP","Pa.s",Map.of()),1e-12);
  assertEquals(0,QuantityUnitPolicy.convert(32,"temperature","°F","°C",Map.of()),1e-12);
  assertEquals(.101325,QuantityUnitPolicy.convert(1,"pressure","atm","MPa",Map.of()),1e-12);
  assertEquals(.1,QuantityUnitPolicy.convert(1,"pressure","bar","MPa",Map.of()),1e-12);
  assertThrows(IllegalArgumentException.class,()->QuantityUnitPolicy.convert(1,"force","t","kN",Map.of()));
 }
 @Test void every_catalog_entry_round_trips_and_unknown_dimensions_fail(){
  assertEquals(30,QuantityUnitPolicy.CANONICAL.size());assertEquals(128,QuantityUnitPolicy.UNITS.size());
  for(var u:QuantityUnitPolicy.UNITS){double n=QuantityUnitPolicy.convert(125.25,u.dimension(),u.symbol(),u.canonical(),Map.of());assertEquals(125.25,QuantityUnitPolicy.convert(n,u.dimension(),u.canonical(),u.symbol(),Map.of()),1e-8,u.dimension()+u.symbol());}
  assertThrows(IllegalArgumentException.class,()->QuantityUnitPolicy.validate(Map.of("displayUnits",Map.of("pressure","ft"))));
 }
 @Test void system_configuration_preserves_values_and_rejects_custom_unit_collisions(){
  var policy=Map.<String,Object>of("displayUnits",Map.of("length","ft","temperature","°F"));
  assertEquals(30/.3048,QuantityUnitPolicy.display(30,"md",policy));assertEquals(68.,QuantityUnitPolicy.display(20,"temperature",policy));
  assertThrows(IllegalArgumentException.class,()->QuantityUnitPolicy.validate(Map.of("customUnits",List.of(Map.of("dimension","length","symbol","feet","scale",2,"offset",0)))));
 }
 @Test void valid_defaults_do_not_require_session_confirmation_or_approval_queries(){
  var engine=new NativeEngineSupport(new org.springframework.jdbc.core.JdbcTemplate()){
   @Override public Map<String,Object> config(Long field){return Map.of("algorithm_defaults_json",DrillingAlgorithmDefaults.create());}
  };
  assertDoesNotThrow(()->engine.requireConfiguration(1L));
 }
 @Test void old_prediction_plane_settings_are_read_under_replanning_only(){
  var defaults=DrillingAlgorithmDefaults.merged(Map.of("prediction",Map.of("trajectoryAssessment",Map.of("trendRods",5,"planes",Map.of("normal",Map.of("enabled",false,"thresholdM",12))))));
  var prediction=SourceRegistryController.obj(defaults.get("prediction"));assertFalse(SourceRegistryController.obj(prediction.get("trajectoryAssessment")).containsKey("planes"));
  assertEquals(false,SourceRegistryController.obj(ReplanningDeviationPolicy.planes(SourceRegistryController.obj(defaults.get("planning"))).get("normal")).get("enabled"));
  assertEquals(Set.of("DEVIATION","COLLISION"),SourceRegistryController.obj(SourceRegistryController.obj(defaults.get("planning")).get("scenarios")).keySet());
 }
}
