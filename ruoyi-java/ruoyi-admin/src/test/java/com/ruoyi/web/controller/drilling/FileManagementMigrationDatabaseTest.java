package com.ruoyi.web.controller.drilling;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import static org.junit.jupiter.api.Assertions.*;

@EnabledIfEnvironmentVariable(named="FILE_REDESIGN_TEST_DB",matches="drilling_file_verify_[a-zA-Z0-9_]+")
class FileManagementMigrationDatabaseTest {
  @Test void preservesFilesAndFormalVersionsAndCanRestart(){
    var source=new DriverManagerDataSource("jdbc:mysql://127.0.0.1:3306/"+System.getenv("FILE_REDESIGN_TEST_DB")+"?allowPublicKeyRetrieval=true&useSSL=false", "root",System.getenv("MYSQL_PASSWORD"));
    var db=new JdbcTemplate(source);
    long files=db.queryForObject("SELECT COUNT(*) FROM data_file",Long.class),versions=db.queryForObject("SELECT COUNT(*) FROM drilling_trajectory_version",Long.class);
    new FileManagementMigration(db).migrate();new FileManagementMigration(db).migrate();
    assertEquals(files,db.queryForObject("SELECT COUNT(*) FROM data_file",Long.class));
    assertEquals(versions,db.queryForObject("SELECT COUNT(*) FROM drilling_trajectory_version",Long.class));
    assertEquals(0,db.queryForObject("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name IN ('drilling_file_source','drilling_engineering_document','drilling_engineering_document_file','drilling_engineering_revision','drilling_engineering_revision_data','drilling_engineering_file_identity','drilling_engineering_head','drilling_engineering_node','drilling_import_buffer','drilling_import_candidate','drilling_import_manifest','drilling_import_section')",Integer.class));
    assertEquals(files,db.queryForObject("SELECT COUNT(*) FROM "+FileSql.FILES+" f",Long.class));
    assertEquals(files,db.queryForObject("SELECT COUNT(*) FROM "+FileSql.SOURCES+" s",Long.class));
    db.queryForList("SELECT * FROM "+FileSql.DIRECTORIES+" n LIMIT 3");
    db.queryForList("SELECT * FROM "+FileSql.CANDIDATES+" c LIMIT 3");
    db.queryForList("SELECT * FROM "+FileSql.MANIFEST+" m LIMIT 3");
    db.queryForList("SELECT * FROM "+FileSql.SECTIONS+" s LIMIT 3");
    IncidentLogSchema.migrate(db);IncidentLogSchema.migrate(db);
    assertEquals(0,db.queryForObject("SELECT COUNT(*) FROM drilling_alarm WHERE alarm_code IN ('DATA_QUALITY','CONNECTION_FAILURE')",Integer.class));
    db.queryForList(com.ruoyi.web.controller.drilling.centers.QualityCenterController.SOURCE+" LIMIT 2");
    db.queryForList(com.ruoyi.web.controller.drilling.centers.AlarmCenterController.SOURCE+" LIMIT 2");
  }
}
