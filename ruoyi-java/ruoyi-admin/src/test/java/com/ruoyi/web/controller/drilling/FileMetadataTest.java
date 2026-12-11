package com.ruoyi.web.controller.drilling;
import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;

class FileMetadataTest {
  @Test void unconfirmedSourcesCannotBeEnabledByTheStatusEndpoint(){
    assertThrows(IllegalArgumentException.class,()->FileMetadata.requireConfirmedForActivation(Map.of(),"ACTIVE"));
    assertDoesNotThrow(()->FileMetadata.requireConfirmedForActivation(Map.of(),"DRAFT"));
    assertDoesNotThrow(()->FileMetadata.requireConfirmedForActivation(Map.of(),"FORBIDDEN"));
    assertDoesNotThrow(()->FileMetadata.requireConfirmedForActivation(Map.of("confirmed_at",new java.util.Date()),"ACTIVE"));
  }
  @Test void designAndActualLegacyPurposesBecomeTheFiveBusinessPurposes(){
    assertEquals("ENGINEERING_REPORT",FileMetadata.normalizeRole(Map.of("document_role","TRAJECTORY_DATA","properties_json","{\"trajectory_kind\":\"DESIGN\"}")));
    assertEquals("TRAJECTORY_DATA",FileMetadata.normalizeRole(Map.of("document_role","TRAJECTORY_REPORT")));
    assertEquals("CEMENTING_DATA",FileMetadata.normalizeRole(Map.of("document_role","REFERENCE","original_name","固井日报.pdf")));
    assertEquals("WELL_SUMMARY",FileMetadata.normalizeRole(Map.of("document_role","ARCHIVE","original_name","完井卡片.doc")));
  }
  @Test void fileNamesAndEditionsHaveExplicitValidation(){
    assertEquals("15_9-19_测斜数据_2",FileMetadata.defaultName("15/9-19","TRAJECTORY_DATA",2));
    assertThrows(IllegalArgumentException.class,()->FileMetadata.name("  "));
    assertThrows(IllegalArgumentException.class,()->FileMetadata.name("a\nb"));
    for(Object value:List.of(0,-1,1.5,"NaN","Infinity","abc"))assertThrows(IllegalArgumentException.class,()->FileMetadata.edition(value,1));
    assertEquals(7,FileMetadata.edition(7,1));
  }
  @Test void wellboreNamesDistinguishBranchFilesWhileWellSummariesKeepTheirWellName(){
    var a=Map.<String,Object>of("node_type","WELLBORE","node_name","F-1 A","well_name","F-1");
    var b=Map.<String,Object>of("node_type","WELLBORE","node_name","F-1 B","well_name","F-1");
    assertEquals("F-1 A_测斜数据_1",FileMetadata.defaultName(FileMetadata.ownerName(a),"TRAJECTORY_DATA",1));
    assertEquals("F-1 B_测斜数据_1",FileMetadata.defaultName(FileMetadata.ownerName(b),"TRAJECTORY_DATA",1));
    assertEquals("F-1",FileMetadata.ownerName(Map.of("node_type","WELL","node_name","F-1","well_name","F-1")));
    assertEquals("井1_主井眼",FileMetadata.ownerName(Map.of("node_type","WELLBORE","node_name","主井眼","well_name","井1")));
    assertEquals("井2_主井眼",FileMetadata.ownerName(Map.of("node_type","WELLBORE","node_name","主井眼","well_name","井2")));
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
