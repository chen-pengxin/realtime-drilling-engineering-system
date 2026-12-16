package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;

class SourceImportPolicyTest {
  @Test void importedConstructionStagesUseTheSameThreeClassifications(){
    for(String value:List.of("设计井","待规划","UNPLANNED"))assertEquals("PLANNED",SourceImportPolicy.constructionStatus(value));
    for(String value:List.of("正钻井","暂停","SUSPENDED"))assertEquals("DRILLING",SourceImportPolicy.constructionStatus(value));
    for(String value:List.of("已钻井","废弃","ABANDONED"))assertEquals("COMPLETED",SourceImportPolicy.constructionStatus(value));
    assertNull(SourceImportPolicy.constructionStatus("未注明"));
  }
  @Test void constructionStateComesFromAnExplicitRecognizedSourceValue(){
    assertEquals("COMPLETED",SourceImportPolicy.constructionStatus("已完成"));
    assertEquals("DRILLING",SourceImportPolicy.constructionStatus("正钻"));
    assertEquals("PLANNED",SourceImportPolicy.constructionStatus("待钻"));
    assertEquals("DRILLING",SourceImportPolicy.constructionStatus("暂停钻进"));
    assertEquals("COMPLETED",SourceImportPolicy.constructionStatus(" completed "));
    assertNull(SourceImportPolicy.constructionStatus(null));
    assertNull(SourceImportPolicy.constructionStatus("未确认"));
    assertNull(SourceImportPolicy.constructionStatus("设计方案已完成"));
  }
  @Test void prototypeCannotActivateThroughADefaultAndExplicitApprovalCan(){
    var prototype=Map.<String,Object>of("phase","PROTOTYPE");
    assertFalse(SourceImportPolicy.activate(prototype,Map.of()));
    assertTrue(SourceImportPolicy.activate(prototype,Map.of("activate_trajectory",true)));
    assertTrue(SourceImportPolicy.activate(Map.of("phase","PLAN"),Map.of()));
  }
  @Test void sourceRevisionAndParallelScenariosDoNotBecomeFileEditionNumbers(){
    var metadata=Map.<String,Object>of("engineering",Map.of("business_revision","rev#2","outcome_name","F-2 rev#2","series_name","F-2"));
    var identity=SourceImportPolicy.identity(metadata,Map.of("file_edition_no",7));
    assertEquals("rev#2",identity.get("business_revision"));
    assertEquals("F-2",SourceImportPolicy.outcome(identity,"DESIGN"));
    assertNotEquals(SourceImportPolicy.outcome(Map.of("series_name","Injector Max"),"DESIGN"),SourceImportPolicy.outcome(Map.of("series_name","Injector Most"),"DESIGN"));
  }
  @Test void duplicateSourceTargetNamesNeedCorrectionNotSilentLoss(){
    assertThrows(IllegalArgumentException.class,()->SourceImportPolicy.requireUniqueTargetNames(List.of(Map.of("name","靶点E","md",3941),Map.of("name","靶点E","md",4241))));
    assertDoesNotThrow(()->SourceImportPolicy.requireUniqueTargetNames(List.of(Map.of("name","靶点E"),Map.of("name","靶点F"))));
  }
  @Test void changed_custom_conversion_requires_new_parse_but_display_preferences_do_not(){
    var custom=List.of(Map.of("dimension","length","symbol","span","scale",2,"offset",0));
    assertTrue(SourceImportPolicy.currentUnits(Map.of(),List.of()));
    assertFalse(SourceImportPolicy.currentUnits(Map.of(),custom));
    assertTrue(SourceImportPolicy.currentUnits(Map.of("parser_custom_units",custom),custom));
  }
  @Test void oldParsingMustNotBeReusedByAnUnchangedFileHash(){
    assertFalse(SourceImportPolicy.currentParser(Map.of()));
    assertFalse(SourceImportPolicy.currentParser(Map.of("business_parser_version","source-business-2026.12.08.3")));
    assertTrue(SourceImportPolicy.currentParser(Map.of("business_parser_version",SourceImportPolicy.PARSER_VERSION)));
  }

  @Test void differentSurveySourcesRemainDistinctEvenWhenEveryStationMatches(){
    var measured=Map.<String,Object>of("survey_source","SURVEY_RECORD","survey_source_label","测斜记录 · 无线随钻");
    var daily=Map.<String,Object>of("survey_source","DRILLING_LOG","survey_source_label","钻井日志 · 测斜点");
    assertTrue(SourceImportPolicy.fullSnapshot(measured,Map.of()));
    assertTrue(SourceImportPolicy.fullSnapshot(Map.of(),Map.of("full_snapshot",true)));
    assertFalse(SourceImportPolicy.fullSnapshot(Map.of(),Map.of()));
    assertTrue(SourceImportPolicy.independentSurvey(measured));
    assertTrue(SourceImportPolicy.independentSurvey(daily));
    assertFalse(SourceImportPolicy.independentSurvey(Map.of()));
    assertEquals("钻井日志 · 测斜点",SourceImportPolicy.surveyLabel(daily,"实钻"));
    assertNotEquals(SurveyVersionMetadata.identity(measured),SurveyVersionMetadata.identity(daily));
  }
}
