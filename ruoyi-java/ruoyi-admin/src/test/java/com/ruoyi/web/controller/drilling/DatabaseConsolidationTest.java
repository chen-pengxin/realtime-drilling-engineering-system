package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;

/** Actual MySQL migration and restart test against a disposable schema only. */
@EnabledIfEnvironmentVariable(named="RDES_CONSOLIDATION_JDBC",matches="jdbc:mysql://127[.]0[.]0[.]1:[0-9]+/drilling_verify_consolidation_[a-z0-9_]+[?].*")
class DatabaseConsolidationTest {
  @Test void preservesHistoryAndBusinessResultsWithoutDuplicateTables() {
    var db=new JdbcTemplate(new DriverManagerDataSource(System.getenv("RDES_CONSOLIDATION_JDBC"),System.getenv().getOrDefault("MYSQL_USER","root"),System.getenv("MYSQL_PASSWORD")));
    var migration=new DatabaseConsolidation(db);
    migration.migrate();
    for(String table:List.of("drilling_audit_log","drilling_account_audit","drilling_system_audit","sys_oper_log","drilling_center_execution","drilling_center_snapshot","trajectory_plan_collision_design","drilling_import_batch","drilling_automation_cursor","gpu_device","drilling_well_catalog","drilling_engine_confirmation","drilling_automation_approval"))
      assertEquals(0,db.queryForObject("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name=?",Integer.class,table),table);
    assertEquals(4,db.queryForObject("SELECT COUNT(*) FROM drilling_operation_log WHERE action='VERIFY_LOG'",Integer.class));
    assertEquals(2,db.queryForObject("SELECT COUNT(*) FROM drilling_task_run",Integer.class));
    assertEquals("0.8",db.queryForObject("SELECT JSON_EXTRACT(result_json,'$.collision_evaluation.min_sf') FROM trajectory_plan WHERE plan_id=1",String.class));
    assertEquals("1",db.queryForObject("SELECT JSON_EXTRACT(result_json,'$.geometry_preserved') FROM trajectory_plan WHERE plan_id=1",String.class));
    assertEquals(0,db.queryForObject("SELECT COUNT(*) FROM drilling_file_source WHERE proposed_json IS NOT NULL",Integer.class));
    assertEquals(0,db.queryForObject("SELECT JSON_CONTAINS_PATH(metadata_json,'one','$.confirmed_engineering','$.review_status','$.source_path') FROM drilling_file_source WHERE source_id=1",Integer.class));
    assertEquals("1",db.queryForObject("SELECT JSON_EXTRACT(confirmed_json,'$.resolved_well_id') FROM drilling_file_source WHERE source_id=1",String.class));
    assertEquals(0,db.queryForObject("SELECT COUNT(*) FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name IN('drilling_block','drilling_well_group') AND column_name IN('wellhead_n','wellhead_e','remark','source_reference')",Integer.class));
    assertTrue(db.queryForObject("SELECT description FROM drilling_block WHERE block_id=1",String.class).contains("原备注"));
    assertEquals(1,db.queryForObject("SELECT COUNT(*) FROM drilling_well WHERE well_id=1 AND well_group_id=1 AND well_code='VERIFY-W'",Integer.class));
    assertEquals("保留",db.queryForObject("SELECT JSON_UNQUOTE(JSON_EXTRACT(metadata_json,'$.coordinate_reference.label')) FROM drilling_well WHERE well_id=1",String.class));
    long logs=db.queryForObject("SELECT COUNT(*) FROM drilling_operation_log",Long.class),runs=db.queryForObject("SELECT COUNT(*) FROM drilling_task_run",Long.class);
    migration.migrate();
    assertEquals(logs,db.queryForObject("SELECT COUNT(*) FROM drilling_operation_log",Long.class));
    assertEquals(runs,db.queryForObject("SELECT COUNT(*) FROM drilling_task_run",Long.class));
    assertThrows(org.springframework.dao.DuplicateKeyException.class,()->db.update("INSERT INTO drilling_task_run(well_group_id,task_type,source_id,input_json,create_by) VALUES(1,'COLLISION',1,'{}','verify')"));
  }
}
