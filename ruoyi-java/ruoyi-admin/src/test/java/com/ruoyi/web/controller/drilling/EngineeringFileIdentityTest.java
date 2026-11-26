package com.ruoyi.web.controller.drilling;
import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;

class EngineeringFileIdentityTest {
  @Test void designAndActualLegacyPurposesBecomeTheFiveBusinessPurposes(){
    assertEquals("ENGINEERING_REPORT",EngineeringFileIdentity.normalizeRole(Map.of("document_role","TRAJECTORY_DATA","properties_json","{\"trajectory_kind\":\"DESIGN\"}")));
    assertEquals("TRAJECTORY_DATA",EngineeringFileIdentity.normalizeRole(Map.of("document_role","TRAJECTORY_REPORT")));
    assertEquals("CEMENTING_DATA",EngineeringFileIdentity.normalizeRole(Map.of("document_role","REFERENCE","original_name","固井日报.pdf")));
    assertEquals("WELL_SUMMARY",EngineeringFileIdentity.normalizeRole(Map.of("document_role","ARCHIVE","original_name","完井卡片.doc")));
  }
  @Test void fileNamesAndEditionsHaveExplicitValidation(){
    assertEquals("15_9-19_测斜数据_2",EngineeringFileIdentity.defaultName("15/9-19","TRAJECTORY_DATA",2));
    assertThrows(IllegalArgumentException.class,()->EngineeringFileIdentity.name("  "));
    assertThrows(IllegalArgumentException.class,()->EngineeringFileIdentity.name("a\nb"));
    for(Object value:List.of(0,-1,1.5,"NaN","Infinity","abc"))assertThrows(IllegalArgumentException.class,()->EngineeringFileIdentity.edition(value,1));
    assertEquals(7,EngineeringFileIdentity.edition(7,1));
  }
  @Test void wellboreNamesDistinguishBranchFilesWhileWellSummariesKeepTheirWellName(){
    var a=Map.<String,Object>of("node_type","WELLBORE","node_name","F-1 A","well_name","F-1");
    var b=Map.<String,Object>of("node_type","WELLBORE","node_name","F-1 B","well_name","F-1");
    assertEquals("F-1 A_测斜数据_1",EngineeringFileIdentity.defaultName(EngineeringFileIdentity.ownerName(a),"TRAJECTORY_DATA",1));
    assertEquals("F-1 B_测斜数据_1",EngineeringFileIdentity.defaultName(EngineeringFileIdentity.ownerName(b),"TRAJECTORY_DATA",1));
    assertEquals("F-1",EngineeringFileIdentity.ownerName(Map.of("node_type","WELL","node_name","F-1","well_name","F-1")));
    assertEquals("井1_主井眼",EngineeringFileIdentity.ownerName(Map.of("node_type","WELLBORE","node_name","主井眼","well_name","井1")));
    assertEquals("井2_主井眼",EngineeringFileIdentity.ownerName(Map.of("node_type","WELLBORE","node_name","主井眼","well_name","井2")));
  }
  @Test void aliasesMatchButDifferentBranchesDoNot(){
    assertTrue(SourceRegistryController.sameEngineeringIdentity("15/9-F-15A","F-15 A"));
    assertTrue(SourceRegistryController.sameEngineeringIdentity("NO 15/9-F-10","F-10"));
    assertFalse(SourceRegistryController.sameEngineeringIdentity("F-1 A","F-1 B"));
    assertFalse(SourceRegistryController.sameEngineeringIdentity("Relief well 508m West","Relief well 1049m West"));
  }
  @Test void historicalServiceSettingsCannotReviveExternalGeomagneticCalls(){
    var defaults=DrillingAlgorithmDefaults.merged(Map.of("geomagneticReference",Map.of("source","bgs","endpoint","https://example.com","model","igrf")));
    var config=(Map<?,?>)defaults.get("geomagneticReference");
    assertEquals("local",config.get("source"));assertEquals("igrf",config.get("model"));assertFalse(config.containsKey("endpoint"));
  }
}
