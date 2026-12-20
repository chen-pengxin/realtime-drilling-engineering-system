package com.ruoyi.web.controller.drilling;
import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
class EngineeringEquipmentDataTest {
 @Test void currentBhaChangesAtBoundaryAndManualOverrideIsRespected(){
  var ref=Map.<String,Object>of("engineering_equipment",Map.of("bha_runs",List.of(Map.of("from_md",0,"to_md",300,"sensor_offset_m",8),Map.of("from_md",300,"to_md",1000,"sensor_offset_m",12))));
  assertEquals(8.,EngineeringEquipmentData.effectivePrediction(Map.of("sensorOffsetM",10),ref,299).get("sensorOffsetM"));
  assertEquals(12.,EngineeringEquipmentData.effectivePrediction(Map.of("sensorOffsetM",10),ref,300).get("sensorOffsetM"));
  assertEquals(9,EngineeringEquipmentData.effectivePrediction(Map.of("sensorOffsetSource","MANUAL","sensorOffsetM",9),ref,500).get("sensorOffsetM"));
  assertEquals(10,EngineeringEquipmentData.effectivePrediction(Map.of("sensorOffsetM",10),ref,1200).get("sensorOffsetM"));
 }
 @Test void unknownRunDepthsAndDesignRecommendationsDoNotChangePredictionOffset(){
  var data=Map.of("components",List.of(),"l1_m",8.63);
  assertEquals(1,EngineeringEquipmentData.validate("bha_runs",List.of(data)).size());
  var ref=Map.<String,Object>of("engineering_equipment",Map.of("bha_runs",List.of(data,Map.of("data_role","DESIGN","from_md",0,"to_md",1000,"sensor_offset_m",12))));
  assertEquals(10,EngineeringEquipmentData.effectivePrediction(Map.of("sensorOffsetM",10),ref,500).get("sensorOffsetM"));
 }
 @Test void overlappingRunsAndInvalidSensorOffsetsAreRejected(){
  assertThrows(IllegalArgumentException.class,()->EngineeringEquipmentData.validate("bha_runs",List.of(Map.of("from_md",0,"to_md",300),Map.of("from_md",200,"to_md",400))));
  assertThrows(IllegalArgumentException.class,()->EngineeringEquipmentData.validate("bha_runs",List.of(Map.of("from_md",0,"to_md",300,"sensor_offset_m",2))));
  assertThrows(IllegalArgumentException.class,()->EngineeringEquipmentData.validate("motors",List.of(Map.of("from_md",100,"to_md",50))));
 }
 @Test void caliperRecordsAreSortedAndKeepDrillBitSeparate(){
  var first=Map.of("md",1700,"hole_diameter_m",.18475,"bit_diameter_m",.1651);
  var second=Map.of("md",1725,"hole_diameter_m",.18777);
  var rows=EngineeringEquipmentData.validate("borehole_diameters",List.of(second,first));
  assertEquals(1700.,rows.get(0).get("md"));
  assertEquals(.18475,rows.get(0).get("hole_diameter_m"));
  assertEquals(.1651,rows.get(0).get("bit_diameter_m"));
  assertThrows(IllegalArgumentException.class,()->EngineeringEquipmentData.validate("borehole_diameters",List.of(first,first)));
  assertThrows(IllegalArgumentException.class,()->EngineeringEquipmentData.validate("borehole_diameters",List.of(Map.of("md",1700,"bit_diameter_m",.1651))));
 }
}
