package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;

class RealtimeDataVersionsTest {
  @Test void acquisitionKeepsBusinessIdentityAcrossBatchesAndReconnects() {
    var meta=RealtimeDataVersions.metadata(Map.of("source_format","CSV"),"CONNECTOR:45:wellbore:676",2);
    meta.put("data_version_no",2);
    var prior=Map.<String,Object>of("source_format","REALTIME","import_mode","INCREMENTAL","quality_summary_json",meta);
    var continued=RealtimeDataVersions.metadata(prior,"CONNECTOR:45:wellbore:676",5);
    assertEquals(meta.get("realtime_series_key"),continued.get("realtime_series_key"));
    assertEquals(2,continued.get("data_version_no"));
    assertNotEquals(meta.get("realtime_series_key"),RealtimeDataVersions.metadata(prior,"CONNECTOR:46:wellbore:676",1).get("realtime_series_key"));
    assertNotEquals(meta.get("realtime_series_key"),RealtimeDataVersions.metadata(Map.of("source_format","CSV","quality_summary_json",meta),"CONNECTOR:45:wellbore:676",1).get("realtime_series_key"));
  }

  @Test void businessListUsesLatestDataButKeepsSeparateImportsAndWellbores() {
    var meta=Map.of("realtime_series_key","A","data_version_no",2);
    var old=new LinkedHashMap<String,Object>(Map.of("survey_version_id",10,"wellbore_id",676,"version_no",2,"import_mode","INCREMENTAL","source_format","REALTIME","realtime_quality_summary",meta,"max_md",101));
    var latest=new LinkedHashMap<>(old);latest.put("survey_version_id",11);latest.put("version_no",3);latest.put("max_md",102);
    var other=new LinkedHashMap<>(old);other.put("wellbore_id",677);other.put("survey_version_id",12);
    var baseline=Map.<String,Object>of("survey_version_id",9,"wellbore_id",676,"version_no",1);
    var result=RealtimeDataVersions.businessVersions(List.of(old,latest,other,baseline));
    assertEquals(3,result.size());
    assertEquals(11,result.get(0).get("survey_version_id"));
    assertEquals(2,result.get(0).get("version_no"));
    assertEquals(102,result.get(0).get("max_md"));
    assertEquals(3,latest.get("version_no"));
  }
  @Test void detailsKeepSnapshotIdentityAndFullEditsDoNotReuseLiveBusinessVersion() {
    var metadata=Map.of("realtime_series_key","A","data_version_no",2);
    var detail=new LinkedHashMap<String,Object>(Map.of("survey_version_id",15,"version_no",8,"import_mode","INCREMENTAL","source_format","REALTIME","realtime_quality_summary",metadata));
    RealtimeDataVersions.decorate(detail);
    assertEquals(2,detail.get("version_no"));assertEquals(8,detail.get("snapshot_no"));assertEquals(15,detail.get("survey_version_id"));
    RealtimeDataVersions.decorate(detail);assertEquals(8,detail.get("snapshot_no"));
    var edited=new LinkedHashMap<String,Object>(Map.of("version_no",9,"import_mode","FULL","source_format","REALTIME","quality_summary_json",metadata));
    RealtimeDataVersions.decorate(edited);assertEquals(9,edited.get("version_no"));assertFalse(edited.containsKey("realtime_series_key"));
    assertTrue(RealtimeDataVersions.summary("[{\"issue\":\"legacy\"}]").isEmpty());
  }

  @Test void visibleSourceStatusRequiresConfirmedEvidenceIncludingRealtimeLineage() {
    var db=new org.springframework.jdbc.core.JdbcTemplate(){
      @Override public <T>List<T> queryForList(String sql,Class<T> type,Object... args) {
        return sql.startsWith("SELECT p.survey_version_id")?List.of(type.cast(15L)):List.of();
      }
    };
    var valid=new LinkedHashMap<String,Object>(Map.of("survey_version_id",15L,"source_review_status","PENDING"));
    var invalid=new LinkedHashMap<String,Object>(Map.of("survey_version_id",16L,"source_review_status","CONFIRMED"));
    TrajectoryProvenance.reviewStatus(db,List.of(valid,invalid));
    assertEquals("CONFIRMED",valid.get("source_review_status"));
    assertEquals("PENDING",invalid.get("source_review_status"));
  }

}
