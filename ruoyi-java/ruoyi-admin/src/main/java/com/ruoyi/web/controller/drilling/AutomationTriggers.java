package com.ruoyi.web.controller.drilling;

import java.sql.Timestamp;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;

/** User-configured gates share durable cursors across browser and service restarts. */
final class AutomationTriggers {
  private final JdbcTemplate db;
  private final EngineeringConfigService configs;
  AutomationTriggers(JdbcTemplate db){this(db,new EngineeringConfigService(db));}
  AutomationTriggers(JdbcTemplate db,EngineeringConfigService configs){this.db=db;this.configs=configs;}
  private boolean sameConfig(Map<String,Object> last,Map<String,Object> input,String stage){
    return configs.computationMatches(last.get("config_version"),input.get("engineering_config_version"),stage);
  }
  record Gate(boolean ready,long delayMillis,String message){}
  Gate data(Map<String,Object> input,String stage,Map<String,Object> policy){
    if(!Set.of("COLLISION","PREDICTION").contains(stage))return new Gate(true,0,"");
    // A validated result is missing; the normal data cursor cannot prove
    // that a result from an older evaluation policy is reusable.
    if("COLLISION".equals(stage)&&"COLLISION_REPAIR".equals(input.get("event_type")))return new Gate(true,0,"");
    var rows=db.queryForList("SELECT * FROM drilling_automation_trigger_state WHERE well_group_id=? AND wellbore_id=? AND stage=? AND source_key=''",input.get("well_group_id"),input.get("wellbore_id"),stage);
    if(rows.isEmpty())return new Gate(true,0,"");
    var last=rows.get(0);String prefix=stage.equals("COLLISION")?"collision":"prediction";
    double oldMd=last.get("last_md")==null?0:((Number)last.get("last_md")).doubleValue();
    double md=((Number)input.get("maximum_md")).doubleValue();
    boolean same=Objects.equals(String.valueOf(last.get("survey_version_id")),String.valueOf(input.get("survey_version_id")));
    if(same&&Objects.equals(last.get("scope_hash"),input.get("scope_hash"))&&sameConfig(last,input,stage))return new Gate(false,0,"输入未变化，复用已完成结果");
    // A neighbor update must be evaluated even if this reference has no new MD.
    if(!same&&"VERSION_CHANGED".equals(input.get("event_type"))){
      int count=db.queryForObject("SELECT COUNT(*) FROM drilling_trajectory_station WHERE survey_version_id=? AND md>?",Integer.class,input.get("survey_version_id"),oldMd);
      boolean revision=md<=oldMd||!"INCREMENTAL".equals(db.queryForObject("SELECT import_mode FROM drilling_trajectory_version WHERE survey_version_id=?",String.class,input.get("survey_version_id")));
      if(revision&&!Boolean.TRUE.equals(policy.get("recalculateOnRevision")))return new Gate(false,0,"已关闭历史修订自动重算");
      if(!revision&&(count<((Number)policy.get(prefix+"MinimumNewSamples")).intValue()||md-oldMd<((Number)policy.get(prefix+"MinimumAdvanceM")).doubleValue()))return new Gate(false,0,"尚未达到新增测点数或新增井深触发门槛");
    }
    long until=last.get("last_fired_at") instanceof Timestamp t?t.getTime()+(long)(((Number)policy.get(prefix+"MinimumIntervalSeconds")).doubleValue()*1000):0;
    long delay=until-System.currentTimeMillis();return new Gate(delay<=0,Math.max(0,delay),delay>0?"等待配置的最短处理间隔":"");
  }
  void fired(Map<String,Object> input,String stage){
    if(!Set.of("COLLISION","PREDICTION").contains(stage))return;
    db.update("INSERT INTO drilling_automation_trigger_state(well_group_id,wellbore_id,stage,source_key,survey_version_id,last_md,station_count,last_fired_at,config_version,scope_hash) VALUES(?,?,?,'',?,?,?,CURRENT_TIMESTAMP(3),?,?) ON DUPLICATE KEY UPDATE survey_version_id=VALUES(survey_version_id),last_md=VALUES(last_md),station_count=VALUES(station_count),last_fired_at=VALUES(last_fired_at),config_version=VALUES(config_version),scope_hash=VALUES(scope_hash)",input.get("well_group_id"),input.get("wellbore_id"),stage,input.get("survey_version_id"),input.get("maximum_md"),input.get("station_count"),input.get("engineering_config_version"),input.get("scope_hash"));
  }
  boolean replan(Map<String,Object> input,String source,String level,Map<String,Object> policy){
    if(!AutomationPolicy.contains(policy,"replanningSources",source))return false;
    // Missing evidence cannot clear a previously observed hazard or its latch.
    if(AutomationPolicy.rank(level)<0)return false;
    if(!Set.of("RED","ORANGE","YELLOW").contains(level)){
      db.update("UPDATE drilling_automation_trigger_state SET high_count=0,triggered=FALSE,last_level=? WHERE well_group_id=? AND wellbore_id=? AND stage='RISK' AND source_key=?",level,input.get("well_group_id"),input.get("wellbore_id"),source);return false;
    }
    db.update("INSERT IGNORE INTO drilling_automation_trigger_state(well_group_id,wellbore_id,stage,source_key) VALUES(?,?,'RISK',?)",input.get("well_group_id"),input.get("wellbore_id"),source);
    var row=db.queryForMap("SELECT * FROM drilling_automation_trigger_state WHERE well_group_id=? AND wellbore_id=? AND stage='RISK' AND source_key=? FOR UPDATE",input.get("well_group_id"),input.get("wellbore_id"),source);
    boolean sameConfig=sameConfig(row,input,"COLLISION".equals(source)||"ACTUAL".equals(source)?"COLLISION":"REPLANNING_ASSESSMENT");
    int count=sameConfig?((Number)row.get("high_count")).intValue():0;
    boolean latched=sameConfig&&(Boolean.TRUE.equals(row.get("triggered"))||"1".equals(String.valueOf(row.get("triggered"))));
    String position=Objects.toString(input.get("alarm_position"),"MEASURED");
    boolean high=AutomationPolicy.autoReplanEligible(policy,position,level);
    if(!high){count=0;latched=false;}else if(!Objects.equals(String.valueOf(row.get("survey_version_id")),String.valueOf(input.get("survey_version_id")))||!sameConfig||count==0)count++;
    boolean allow=high&&count>=((Number)policy.get("replanningConsecutiveResults")).intValue()&&(!"UPGRADE".equals(policy.get("replanningTriggerMode"))||!latched||(AutomationPolicy.rank(row.get("last_level"))>=0&&AutomationPolicy.rank(level)>AutomationPolicy.rank(row.get("last_level"))));
    if(allow)latched=true;
    db.update("UPDATE drilling_automation_trigger_state SET high_count=?,last_level=?,triggered=?,survey_version_id=?,config_version=? WHERE well_group_id=? AND wellbore_id=? AND stage='RISK' AND source_key=?",count,level,latched,input.get("survey_version_id"),input.get("engineering_config_version"),input.get("well_group_id"),input.get("wellbore_id"),source);
    return allow;
  }
  boolean deviation(Map<String,Object> input,boolean exceeded,Map<String,Object> policy){
    String position=Objects.toString(input.get("alarm_position"),"NP");
    // A deviation is recorded as a YELLOW engineering notice. It has no
    // collision severity, so only the YELLOW rule may dispatch its replanning.
    String level="YELLOW";
    if(!AutomationPolicy.enabled(policy,"replanningEnabled")||!AutomationPolicy.contains(policy,"replanningSources","PREDICTED")||!AutomationPolicy.autoReplanEligible(policy,position,level))return false;
    String source="DEVIATION";
    db.update("INSERT IGNORE INTO drilling_automation_trigger_state(well_group_id,wellbore_id,stage,source_key) VALUES(?,?,'RISK',?)",input.get("well_group_id"),input.get("wellbore_id"),source);
    var row=db.queryForMap("SELECT * FROM drilling_automation_trigger_state WHERE well_group_id=? AND wellbore_id=? AND stage='RISK' AND source_key=? FOR UPDATE",input.get("well_group_id"),input.get("wellbore_id"),source);
    boolean same=sameConfig(row,input,"REPLANNING_ASSESSMENT");
    int count=same&&exceeded?((Number)row.get("high_count")).intValue():0;
    boolean latched=same&&exceeded&&(Boolean.TRUE.equals(row.get("triggered"))||"1".equals(String.valueOf(row.get("triggered"))));
    if(exceeded&&(!Objects.equals(String.valueOf(row.get("survey_version_id")),String.valueOf(input.get("survey_version_id")))||!same||count==0))count++;
    boolean allow=exceeded&&count>=((Number)policy.get("replanningConsecutiveResults")).intValue()&&(!"UPGRADE".equals(policy.get("replanningTriggerMode"))||!latched);
    if(allow)latched=true;
    db.update("UPDATE drilling_automation_trigger_state SET high_count=?,last_level=?,triggered=?,survey_version_id=?,config_version=? WHERE well_group_id=? AND wellbore_id=? AND stage='RISK' AND source_key=?",count,exceeded?"DEVIATED":"NORMAL",latched,input.get("survey_version_id"),input.get("engineering_config_version"),input.get("well_group_id"),input.get("wellbore_id"),source);
    return allow;
  }
}
