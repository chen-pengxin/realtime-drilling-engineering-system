package com.ruoyi.web.controller.drilling;
import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class EngineeringUnitsAndTargetsTest {
 @Test void changing_display_base_changes_the_unit_and_preserves_the_storage_convention(){
  assertEquals(30.,EngineeringUnits.interval(Map.of()));
  assertEquals("°/25m",EngineeringUnits.unit("dogleg",EngineeringUnits.interval(Map.of("quantityUnits",Map.of("doglegIntervalM",25)))));
  assertThrows(IllegalArgumentException.class,()->EngineeringUnits.interval(Map.of("quantityUnits",Map.of("doglegIntervalM",0))));
 }
 @Test void Chinese_survey_offsets_are_not_relabelled_projected_coordinates(){
  var result=EngineeringUnits.sourceRow(Map.of("north",-.5,"east",-.23),Map.of());
  assertEquals(-.5,result.get("north"));assertFalse(result.containsKey("northing"));
 }
 @Test void declared_UTM_coordinates_are_reduced_from_the_declared_wellhead(){
  var result=EngineeringUnits.sourceRow(Map.of("north",6478564.735,"east",435047.604,"offset_n",1.212,"offset_e",-2.418),Map.of("wellhead_north",6478564.735,"wellhead_east",435047.604));
  assertEquals(0.,result.get("north"));assertEquals(0.,result.get("east"));assertTrue(result.containsKey("_source_coordinates"));
 }
 @Test void target_zone_uses_an_engineering_radius_or_local_deviations(){
  var circle=TargetRegions.zone("CIRCLE",Map.of("north",0,"east",0,"tvd",100,"radius",70),Map.of());
  assertEquals("CIRCLE",circle.get("kind"));assertEquals(70.,circle.get("radius_m"));
  assertFalse(circle.containsKey("plane_tolerance_m"));
  var box=TargetRegions.zone("BOX",Map.of("longitudinal_tolerance_m",20,"lateral_tolerance_m",2,"vertical_tolerance_m",1,"axis_azimuth_deg",90),Map.of());
  assertEquals(2.,box.get("lateral_tolerance_m"));assertFalse(box.containsKey("tolerance_north"));
  assertThrows(IllegalArgumentException.class,()->TargetRegions.validate("SPHERE",Map.of("north",0,"east",0,"tvd",100,"radius",-1),Map.of()));
  assertThrows(IllegalArgumentException.class,()->TargetRegions.validate("SPHERE",Map.of("shape","CIRCLE","north",0,"east",0,"tvd",100,"radius",70),Map.of()));
 }
 @Test void nested_shapes_preserve_outer_target_orientation(){
  var circle=TargetRegions.zone("CIRCLE",Map.of("shape",Map.of("type","CIRCLE","radius_m",70),"dip_angle",30,"dip_direction",90),Map.of());
  assertEquals(30,circle.get("dip_angle"));assertEquals(90,circle.get("dip_direction"));
  var box=TargetRegions.zone("BOX",Map.of("shape",Map.of("type","BOX","length",40,"width",4,"height",2),"axis_azimuth_deg",75),Map.of());
  assertEquals(75,box.get("axis_azimuth_deg"));assertEquals(20.,box.get("longitudinal_tolerance_m"));
 }
 @Test void rectangle_zone_keeps_its_plane_and_two_in_plane_limits_separate_from_a_box(){
  var rectangle=TargetRegions.zone("RECTANGLE",Map.of("north",1,"east",2,"tvd",100,
      "lateral_tolerance_m",3,"vertical_tolerance_m",4,"target_plane_inclination_deg",35,
      "target_plane_azimuth_deg",120),Map.of());
  assertEquals("RECTANGLE",rectangle.get("kind"));
  assertEquals(3.,rectangle.get("lateral_tolerance_m"));assertEquals(4.,rectangle.get("vertical_tolerance_m"));
  assertEquals(35,rectangle.get("target_plane_inclination_deg"));assertEquals(120,rectangle.get("target_plane_azimuth_deg"));
  assertFalse(rectangle.containsKey("longitudinal_tolerance_m"));
  var sizedRectangle=TargetRegions.zone("RECTANGLE",Map.of("north",1,"east",2,"tvd",100,"shape",Map.of("type","RECTANGLE","width_m",8,"height_m",6,"target_plane_inclination_deg",40)),Map.of());
  assertEquals(4.,sizedRectangle.get("lateral_tolerance_m"));assertEquals(3.,sizedRectangle.get("vertical_tolerance_m"));
  assertThrows(IllegalArgumentException.class,()->TargetRegions.validate("RECTANGLE",Map.of("north",0,"east",0,"tvd",100,"lateral_tolerance_m",2,"vertical_tolerance_m",1,"target_plane_inclination_deg",181),Map.of()));
 }
}
