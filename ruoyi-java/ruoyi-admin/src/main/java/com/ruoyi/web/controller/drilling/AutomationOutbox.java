package com.ruoyi.web.controller.drilling;

import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** Written in the SAME transaction as the official head; a rollback removes both. */
@Service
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
    db.update("INSERT INTO drilling_automation_event(field_id,wellbore_id,survey_version_id,trajectory_kind,event_key,event_type) "
      +"SELECT x.field_id,?,?,?,?,'VERSION_CHANGED' FROM drilling_field_wellbore x JOIN drilling_field f ON f.field_id=x.field_id "
      +"WHERE x.wellbore_id=? AND f.status='0'",bore,version,kind,UUID.randomUUID().toString(),bore);
  }
  @Transactional(propagation=org.springframework.transaction.annotation.Propagation.MANDATORY)
  public void policyChanged(){
    db.update("INSERT INTO drilling_automation_event(field_id,wellbore_id,survey_version_id,trajectory_kind,event_key,event_type) "
      +"SELECT x.field_id,h.wellbore_id,h.survey_version_id,h.trajectory_kind,CONCAT(?,':',h.wellbore_id),'CONFIG_CHANGED' "
      +"FROM drilling_trajectory_head h JOIN drilling_field_wellbore x ON x.wellbore_id=h.wellbore_id "
      +"JOIN drilling_wellbore b ON b.wellbore_id=h.wellbore_id WHERE h.trajectory_kind='ACTUAL' AND b.engineering_status='DRILLING'",UUID.randomUUID().toString());
  }
  /** Persist one startup event per active bore; normal policy and approval gates still apply. */
  @org.springframework.context.event.EventListener(org.springframework.boot.context.event.ApplicationReadyEvent.class)
  public void startupReconcile(){
    db.update("INSERT INTO drilling_automation_event(field_id,wellbore_id,survey_version_id,trajectory_kind,event_key,event_type) "
      +"SELECT x.field_id,b.wellbore_id,h.survey_version_id,'ACTUAL',CONCAT(?,':',x.field_id,':',b.wellbore_id),'STARTUP' "
      +"FROM drilling_field_wellbore x JOIN drilling_field f ON f.field_id=x.field_id "
      +"JOIN drilling_wellbore b ON b.wellbore_id=x.wellbore_id JOIN drilling_well w ON w.well_id=b.well_id "
      +"JOIN drilling_trajectory_head h ON h.wellbore_id=b.wellbore_id AND h.trajectory_kind='ACTUAL' "
      +"WHERE f.status='0' AND w.status<>'ARCHIVED' AND b.engineering_status='DRILLING'",UUID.randomUUID().toString());
  }
}
