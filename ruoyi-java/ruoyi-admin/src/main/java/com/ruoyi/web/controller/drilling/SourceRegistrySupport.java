package com.ruoyi.web.controller.drilling;

import jakarta.annotation.PostConstruct;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Map;
import org.springframework.context.annotation.DependsOn;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.init.ScriptUtils;
import org.springframework.stereotype.Service;

@Service
@DependsOn("businessCenterSupport")
public class SourceRegistrySupport {
  public final JdbcTemplate jdbc;
  public SourceRegistrySupport(JdbcTemplate jdbc) { this.jdbc=jdbc; }

  /** Keep large JSON payloads out of MySQL filesort, preserving numeric display order. */
  static List<Map<String,Object>> orderedRows(List<Map<String,Object>> rows, String column) {
    var ordered = new ArrayList<>(rows);
    ordered.sort(Comparator.comparingLong(row -> ((Number) row.get(column)).longValue()));
    return ordered;
  }
  @PostConstruct public void initialize() {
    jdbc.execute((org.springframework.jdbc.core.ConnectionCallback<Void>) c->{

      ScriptUtils.executeSqlScript(c,new ClassPathResource("drilling/source-registry.sql"));
      ScriptUtils.executeSqlScript(c,new ClassPathResource("drilling/trajectory-numbering.sql"));
      return null;
    });
    EngineeringBusinessStore.schema(jdbc);
    for(var constraint:jdbc.queryForList("SELECT t.CONSTRAINT_NAME,c.CHECK_CLAUSE FROM information_schema.TABLE_CONSTRAINTS t JOIN information_schema.CHECK_CONSTRAINTS c ON c.CONSTRAINT_SCHEMA=t.CONSTRAINT_SCHEMA AND c.CONSTRAINT_NAME=t.CONSTRAINT_NAME WHERE t.TABLE_SCHEMA=DATABASE() AND t.TABLE_NAME='drilling_trajectory_revision' AND t.CONSTRAINT_TYPE='CHECK'")){
      String clause=constraint.get("CHECK_CLAUSE").toString(),name=constraint.get("CONSTRAINT_NAME").toString();
      if(clause.contains("revision_type")&&!clause.contains("RESURVEY_APPEND")){
        if(!name.matches("[A-Za-z0-9_]+"))throw new IllegalStateException("Invalid revision constraint name");
        jdbc.execute("ALTER TABLE drilling_trajectory_revision DROP CHECK `"+name+"`, ADD CONSTRAINT `"+name+"` CHECK(revision_type IN ('FULL','INCREMENTAL','RESURVEY','RESURVEY_APPEND'))");
      }
    }
    for(var constraint:jdbc.queryForList("SELECT t.CONSTRAINT_NAME,c.CHECK_CLAUSE FROM information_schema.TABLE_CONSTRAINTS t JOIN information_schema.CHECK_CONSTRAINTS c ON c.CONSTRAINT_SCHEMA=t.CONSTRAINT_SCHEMA AND c.CONSTRAINT_NAME=t.CONSTRAINT_NAME WHERE t.TABLE_SCHEMA=DATABASE() AND t.TABLE_NAME='drilling_trajectory_version' AND t.CONSTRAINT_TYPE='CHECK'")){
      String clause=constraint.get("CHECK_CLAUSE").toString(),name=constraint.get("CONSTRAINT_NAME").toString();
      if(clause.contains("import_mode")&&!clause.contains("RESURVEY_APPEND")){
        if(!name.matches("[A-Za-z0-9_]+"))throw new IllegalStateException("Invalid import constraint name");
        jdbc.execute("ALTER TABLE drilling_trajectory_version DROP CHECK `"+name+"`, ADD CONSTRAINT `"+name+"` CHECK(import_mode IN ('FULL','INCREMENTAL','REPLACE','RESURVEY_APPEND'))");
      }
    }
    Integer cols=jdbc.queryForObject("SELECT COUNT(*) FROM information_schema.statistics WHERE table_schema=DATABASE() AND table_name='anti_collision_task_well' AND index_name='PRIMARY'",Integer.class);
    if(cols!=null&&cols==2)jdbc.execute("ALTER TABLE anti_collision_task_well DROP PRIMARY KEY, ADD PRIMARY KEY(task_id,well_id,survey_version_id)");
  }
}
