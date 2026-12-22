package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;

import java.util.*;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.SingleConnectionDataSource;

/** Executes the production MySQL CTE in an explicitly disposable, initially empty schema. */
@EnabledIfEnvironmentVariable(named="RDES_NEIGHBORS_TEST_URL",matches="jdbc:mysql://127[.]0[.]0[.]1:[0-9]+/drilling_verify_neighbors_[a-z0-9_]+[?].*")
class NeighborCandidatesDatabaseTest {
  @Test void mergedVersionColumnsRemainUniqueAndSelectionKeepsItsBusinessSemantics() {
    var source = new SingleConnectionDataSource(System.getenv("RDES_NEIGHBORS_TEST_URL"),
        System.getenv().getOrDefault("MYSQL_USER", "root"), System.getenv("MYSQL_PASSWORD"), true);
    try {
      var db = new JdbcTemplate(source);
      assertEquals(0,db.queryForObject("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE()",Integer.class),
          "测试仅允许使用空的独立数据库");
      for (String ddl : List.of(
          "drilling_trajectory_version(survey_version_id BIGINT PRIMARY KEY,wellbore_id BIGINT,trajectory_kind VARCHAR(16),version_no INT,trajectory_version_no INT,quality_status VARCHAR(32),import_mode VARCHAR(16),source_format VARCHAR(32),quality_summary_json JSON,source_file_id BIGINT)",
          "data_file(file_id BIGINT PRIMARY KEY,owner_user_id BIGINT,file_category TEXT,business_type TEXT,original_name TEXT,system_name TEXT,object_key TEXT,content_type TEXT,file_size BIGINT,sha256 TEXT,edition_no INT,is_template BOOLEAN,status TEXT,create_by TEXT,create_time DATETIME,updated_at DATETIME,file_status TEXT,file_format TEXT,revision_reason TEXT,parse_status TEXT,confirmed_at DATETIME,confirmed_by TEXT,well_group_id BIGINT,block_id BIGINT,well_id BIGINT,wellbore_id BIGINT)",
          "drilling_file_parse_cache(file_id BIGINT,parse_result_json JSON,expires_at DATETIME)",
          "drilling_file_purpose(file_id BIGINT,purpose_code VARCHAR(32))",
          "drilling_well_group_wellbore(well_group_id BIGINT,wellbore_id BIGINT)",
          "drilling_wellbore(wellbore_id BIGINT PRIMARY KEY,well_id BIGINT,wellbore_code VARCHAR(64),wellbore_name VARCHAR(64),catalog_status VARCHAR(32) DEFAULT 'ACTIVE',catalog_row_version INT,create_time DATETIME,update_time DATETIME)",
          "drilling_well(well_id BIGINT PRIMARY KEY,well_group_id BIGINT,well_code VARCHAR(64),well_name VARCHAR(64),status VARCHAR(32),engineering_category VARCHAR(32),catalog_row_version INT,create_by TEXT,create_time DATETIME,update_time DATETIME)",
          "drilling_well_group(well_group_id BIGINT PRIMARY KEY,well_group_name VARCHAR(64),block_id BIGINT)",
          "drilling_block(block_id BIGINT PRIMARY KEY,block_name VARCHAR(64))",
          "drilling_neighbor_selection(well_group_id BIGINT,reference_wellbore_id BIGINT,neighbor_wellbore_id BIGINT,included BOOLEAN,version_policy VARCHAR(32),pinned_version_id BIGINT,PRIMARY KEY(well_group_id,reference_wellbore_id,neighbor_wellbore_id))",
          "drilling_trajectory_head(wellbore_id BIGINT,trajectory_kind VARCHAR(16),survey_version_id BIGINT)"))
        db.execute("CREATE TABLE " + ddl);
      db.update("INSERT INTO drilling_block VALUES(1,'回归区块')");
      db.update("INSERT INTO drilling_well_group VALUES(7,'回归井组',1),(8,'其他井组',1)");
      db.update("INSERT INTO data_file(file_id,confirmed_at) VALUES(10,NOW())");
      for (int bore = 1; bore <= 11; bore++) {
        int group = bore == 10 ? 8 : 7;
        int well = bore == 11 ? 1 : bore;
        if (bore != 11) db.update("INSERT INTO drilling_well(well_id,well_group_id,well_code,well_name,status) VALUES(?,?,?,?,?)", well, group,
            "W" + well, "回归井" + well, bore == 7 ? "ARCHIVED" : "DRILLING");
        db.update("INSERT INTO drilling_wellbore(wellbore_id,well_id,wellbore_code,wellbore_name) VALUES(?,?,?,?)", bore, well, "B" + bore, "井眼" + bore);
        db.update("INSERT INTO drilling_well_group_wellbore VALUES(?,?)", group, bore);
      }
      version(db,101,1,"ACTUAL",1,true);
      version(db,201,2,"ACTUAL",3,true);
      version(db,202,2,"DESIGN",4,true);
      version(db,301,3,"DESIGN",2,true);
      version(db,401,4,"ACTUAL",3,false);
      version(db,402,4,"ACTUAL",4,true);
      version(db,501,5,"DESIGN",1,true);
      version(db,502,5,"ACTUAL",2,true);
      for (int bore = 6; bore <= 11; bore++) version(db,bore * 100 + 1,bore,"ACTUAL",1,true);
      db.update("UPDATE drilling_trajectory_version SET quality_status='REVIEW_REQUIRED' WHERE wellbore_id=6");
      db.update("UPDATE drilling_wellbore SET catalog_status='ARCHIVED' WHERE wellbore_id=8");
      db.update("UPDATE drilling_well SET engineering_category='PLANNED_RELIEF' WHERE well_id=9");
      db.update("INSERT INTO drilling_neighbor_selection VALUES(7,1,2,FALSE,'CURRENT_ACTUAL',NULL),(7,1,3,TRUE,'CURRENT_DESIGN',NULL)");
      db.update("INSERT INTO drilling_neighbor_selection VALUES(7,1,4,TRUE,'PINNED',401),(7,1,5,TRUE,'PINNED',501)");

      // MySQL rejects a CTE containing duplicate labels even if the table has no data.
      db.query(SourceRegistryController.NEIGHBOR_CANDIDATES_SQL, rs -> {
        var metadata = rs.getMetaData();
        var names = new HashSet<String>();
        for (int column = 1; column <= metadata.getColumnCount(); column++)
          assertTrue(names.add(metadata.getColumnLabel(column).toLowerCase(Locale.ROOT)),
              "重复返回列：" + metadata.getColumnLabel(column));
        return null;
      }, 1L, 7L, 1L);
      var rows = db.queryForList(SourceRegistryController.NEIGHBOR_CANDIDATES_SQL,1L,7L,1L);
      var byBore = new HashMap<Long,Map<String,Object>>();
      rows.forEach(row -> assertNull(byBore.put(((Number)row.get("wellbore_id")).longValue(),row)));
      assertEquals(Set.of(2L,3L,4L,5L,11L),byBore.keySet());
      assertEquals(201L,((Number)byBore.get(2L).get("survey_version_id")).longValue());
      assertEquals(3,((Number)byBore.get(2L).get("version_no")).intValue());
      assertEquals("CURRENT_ACTUAL",byBore.get(2L).get("version_policy"));
      assertEquals(301L,((Number)byBore.get(3L).get("survey_version_id")).longValue());
      assertEquals("CURRENT_DESIGN",byBore.get(3L).get("version_policy"));
      assertEquals(false,byBore.get(2L).get("selection_included"));
      assertEquals(true,byBore.get(3L).get("selection_included"));
      assertEquals(401L,((Number)byBore.get(4L).get("survey_version_id")).longValue());
      assertEquals("PINNED",byBore.get(4L).get("version_policy"));
      assertEquals(502L,((Number)byBore.get(5L).get("survey_version_id")).longValue());
      assertEquals("CURRENT_ACTUAL",byBore.get(5L).get("version_policy"));
      assertTrue(rows.stream().allMatch(row -> "CONFIRMED".equals(row.get("source_review_status"))));
    } finally {
      source.destroy(); // The test runner drops the disposable schema in its finally block.
    }
  }

  private static void version(JdbcTemplate db,long id,int bore,String kind,int number,boolean head) {
    // The internal counter intentionally differs from the displayed business version.
    db.update("INSERT INTO drilling_trajectory_version VALUES(?,?,?,?,?,'READY','FULL','xlsx','{}',10)",
        id,bore,kind,number + 30,number);
    if (head) db.update("INSERT INTO drilling_trajectory_head VALUES(?,?,?)",bore,kind,id);
  }
}
