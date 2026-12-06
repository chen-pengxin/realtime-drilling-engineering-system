package com.ruoyi.web.controller.drilling;

import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** Written in the SAME transaction as the official head; a rollback removes both. */
@Service
@org.springframework.context.annotation.DependsOn("sourceRegistrySupport")
public class AutomationOutbox {
  private final JdbcTemplate db;
  public AutomationOutbox(JdbcTemplate db){this.db=db;}
  @jakarta.annotation.PostConstruct public void initialize(){
    db.execute((org.springframework.jdbc.core.ConnectionCallback<Void>) c->{
      org.springframework.jdbc.datasource.init.ScriptUtils.executeSqlScript(c,
        new org.springframework.core.io.ClassPathResource("drilling/automation.sql"));return null;
    });
    AutomationSchema.upgrade(db);
  }
  @Transactional(propagation=org.springframework.transaction.annotation.Propagation.MANDATORY)
  public void changed(Long bore,String kind,Long version){
    db.update("INSERT INTO drilling_automation_event(field_id,wellbore_id,survey_version_id,trajectory_kind,event_key,event_type,timing_json) "
      +"SELECT x.field_id,?,?,?,?,'VERSION_CHANGED',? FROM drilling_field_wellbore x JOIN drilling_field f ON f.field_id=x.field_id "
      +"WHERE x.wellbore_id=? AND f.status='0'",bore,version,kind,UUID.randomUUID().toString(),com.alibaba.fastjson.JSON.toJSONString(CollisionTiming.origin()),bore);
  }
  @Transactional(propagation=org.springframework.transaction.annotation.Propagation.MANDATORY)
  public void policyChanged(){
    policyChanged(null);
  }
  @Transactional(propagation=org.springframework.transaction.annotation.Propagation.MANDATORY)
  public void policyChanged(Long field){
    configurationEvent(field,"CONFIG_CHANGED");
  }
  @Transactional(propagation=org.springframework.transaction.annotation.Propagation.MANDATORY)
  public void modelChanged(){
    configurationEvent(null,"MODEL_CHANGED");
  }
  @Transactional(propagation=org.springframework.transaction.annotation.Propagation.MANDATORY)
  public void engineeringChanged(Long field,Long bore){
    db.update("INSERT INTO drilling_automation_event(field_id,wellbore_id,survey_version_id,trajectory_kind,event_key,event_type) SELECT ?,?,h.survey_version_id,h.trajectory_kind,?,'SCOPE_CHANGED' FROM drilling_trajectory_head h WHERE h.wellbore_id=? ORDER BY (h.trajectory_kind='ACTUAL') DESC LIMIT 1",field,bore,UUID.randomUUID().toString(),bore);
  }
  private void configurationEvent(Long field,String type){
    db.update("INSERT INTO drilling_automation_event(field_id,wellbore_id,survey_version_id,trajectory_kind,event_key,event_type) "
      +"SELECT x.field_id,MIN(h.wellbore_id),MIN(h.survey_version_id),'ACTUAL',CONCAT(?,':',x.field_id),? "
      +"FROM drilling_trajectory_head h JOIN drilling_field_wellbore x ON x.wellbore_id=h.wellbore_id "
      +"JOIN drilling_wellbore b ON b.wellbore_id=h.wellbore_id JOIN drilling_field f ON f.field_id=x.field_id "
      +"WHERE h.trajectory_kind IN ('ACTUAL','DESIGN') AND NOT EXISTS(SELECT 1 FROM drilling_engineering_node hidden WHERE hidden.wellbore_id=b.wellbore_id AND hidden.field_id=x.field_id AND hidden.node_type='WELLBORE' AND hidden.status='ARCHIVED') AND f.status='0' AND (? IS NULL OR x.field_id=?) GROUP BY x.field_id",UUID.randomUUID().toString(),type,field,field);
  }
}
