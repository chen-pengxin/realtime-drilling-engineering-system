package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;

class EngineeringEquipmentMergeTest {
  private static Map<String,Object> source(int id,String group,Object... rows){return Map.of("source_id",id,"engineering_tables",Map.of(group,List.of(rows)));}
  private static List<Map<String,Object>> rows(List<Map<String,Object>> sources,Map<String,Object> reference,String group){return ((List<?>)EngineeringEquipmentMerge.merge(sources,reference).get(group)).stream().map(SourceRegistryController::obj).toList();}
  @Test void keepsNewDepthsCompletesGapsAndDeduplicatesMatchingObservations(){
    var one=source(1,"drilling_time",Map.of("md",100,"wob",50,"source_locator","table:1","source_row",2));
    var two=source(2,"drilling_time",Map.of("md",100.,"wob",50.,"rpm",60),Map.of("md",101,"rpm",60));
    var result=rows(List.of(one,two,one),Map.of(),"drilling_time");
    assertEquals(2,result.size());assertEquals(60,result.get(0).get("rpm"));assertEquals(2,result.get(0).get("_source_count"));assertFalse(EngineeringEquipmentMerge.conflicted(result.get(0)));
  }
  @Test void conflictingValuesAreQuarantinedRatherThanOverwrittenOrAveraged(){
    var result=rows(List.of(source(1,"drilling_time",Map.of("md",100,"rpm",60)),source(2,"drilling_time",Map.of("md",100,"rpm",120)),source(3,"drilling_time",Map.of("md",100,"rpm",90))),Map.of(),"drilling_time");
    assertEquals(1,result.size());assertNull(result.get(0).get("rpm"));assertTrue(EngineeringEquipmentMerge.conflicted(result.get(0)));
    assertEquals(List.of(60,120,90),SourceRegistryController.obj(result.get(0).get("_conflicts")).get("rpm"));
    assertEquals(3,result.get(0).get("_source_count"));
  }
  @Test void cachedImportCannotHideNewIntervalsAndConfirmedRevisionStaysAuthoritative(){
    var original=Map.of("md",100,"rpm",60);var incoming=source(2,"drilling_time",Map.of("md",101,"rpm",60));
    var reference=Map.<String,Object>of("engineering_equipment",Map.of("drilling_time",List.of(original)));
    assertEquals(2,rows(List.of(incoming),reference,"drilling_time").size());
    var confirmed=new HashMap<>(reference);confirmed.put("engineering_equipment_confirmed_groups",List.of("drilling_time"));
    assertEquals(List.of(original),rows(List.of(incoming),confirmed,"drilling_time"));
    assertEquals(1,rows(List.of(incoming),Map.of("engineering_equipment_import_cache",true,"engineering_equipment",Map.of("drilling_time",List.of())),"drilling_time").size());
    assertTrue(rows(List.of(incoming),Map.of("engineering_equipment",Map.of("drilling_time",List.of())),"drilling_time").isEmpty());
  }
  @Test void importedCacheDoesNotResurrectRemovedSources(){
    var reference=Map.<String,Object>of("engineering_equipment_import_cache",true,"engineering_equipment",Map.of("drilling_time",List.of(Map.of("md",100,"rpm",60))));
    assertTrue(rows(List.of(),reference,"drilling_time").isEmpty());
    assertEquals(1,rows(List.of(source(2,"drilling_time",Map.of("md",101,"rpm",90))),reference,"drilling_time").size());
  }
  @Test void missingIdentitiesDoNotInventIntervalsAndInputIsNeverMutated(){
    var a=source(1,"motors",Map.of("model","LZ185","source_locator","one"));var b=source(2,"motors",Map.of("model","LZ172","source_locator","two"));
    assertEquals(2,rows(List.of(a,b),Map.of(),"motors").size());assertFalse(a.containsKey("_provenance"));
  }
  @Test void legacyLogFunnelTimeCannotBecomeDynamicViscosityOrOverwriteAConflict(){
    var legacy=Map.<String,Object>of("date","2026-12-07","hole_depth_md",100,"viscosity",35.);
    var merged=rows(List.of(source(1,"drilling_logs",legacy),source(2,"drilling_logs",Map.of("date","2026-12-07","hole_depth_md",100,"funnel_viscosity_s",35))),Map.of(),"drilling_logs").get(0);
    assertEquals(35.,merged.get("funnel_viscosity_s"));assertFalse(merged.containsKey("viscosity"));assertFalse(EngineeringEquipmentMerge.conflicted(merged));
    var conflicting=EngineeringFieldNames.normalizeEngineering("drilling_logs",Map.of("viscosity",35,"funnel_viscosity_s",40));
    assertNull(conflicting.get("funnel_viscosity_s"));assertTrue(EngineeringEquipmentMerge.conflicted(conflicting));
    assertEquals(35,EngineeringFieldNames.normalizeMeasurements(Map.of("viscosity",35)).get("viscosity"));
    assertEquals(35.,legacy.get("viscosity"));
  }
}
