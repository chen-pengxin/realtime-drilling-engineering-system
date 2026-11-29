package com.ruoyi.web.controller.drilling;
import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
class FilePurposesTest {
 @Test void oneFileKeepsSeveralValidatedPurposes(){assertEquals(List.of("PRODUCTION_DATA","TRAJECTORY_DATA"),FilePurposes.normalize(List.of("PRODUCTION_DATA","TRAJECTORY_DATA","TRAJECTORY_DATA"),"PRODUCTION_DATA"));}
 @Test void oldSinglePurposeRemainsCompatible(){assertEquals(List.of("ENGINEERING_REPORT"),FilePurposes.normalize(null,"ENGINEERING_REPORT"));}
 @Test void unsupportedOrEmptyPurposesAreRejected(){assertThrows(IllegalArgumentException.class,()->FilePurposes.normalize(List.of("CASING"),"ENGINEERING_REPORT"));assertThrows(IllegalArgumentException.class,()->FilePurposes.normalize(List.of(),""));}
 @Test void suppliedModelIsSelectedExplicitly(){assertTrue(BuiltinAttitudeService.selected(Map.of("modelSource","ATTITUDE_V1")));assertFalse(BuiltinAttitudeService.selected(Map.of("modelSource","CUSTOM")));}
}
