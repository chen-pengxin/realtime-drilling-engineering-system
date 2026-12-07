package com.ruoyi.web.controller.drilling;

import java.util.*;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.init.ScriptUtils;

/** Loss-checked migration, serialized by the schema lease before runtime writers start. */
public final class DatabaseConsolidation {
  private final JdbcTemplate db;
  public DatabaseConsolidation(JdbcTemplate db){this.db=db;}
  public void migrate(){
    db.execute((org.springframework.jdbc.core.ConnectionCallback<Void>) c->{ScriptUtils.executeSqlScript(c,new ClassPathResource("drilling/operation-log.sql"));return null;});
    if(table("drilling_schema_version")&&db.queryForObject("SELECT COUNT(*) FROM drilling_schema_version WHERE version_code='V100_CONSOLIDATION' AND status='APPLIED'",Integer.class)>0)return;
    mergeLogs();mergeTaskRuns();mergePlanCollision();cleanSourceCopies();cleanBasicFields();mergeWellOwnership();retireConfirmations();retireUnusedTables();
    if(table("drilling_schema_version"))db.update("INSERT INTO drilling_schema_version(version_code,script_name,status,applied_by,notes) VALUES('V100_CONSOLIDATION','DatabaseConsolidation','APPLIED','application','Consolidate operation logs, task context and planning results')");
  }
  private boolean table(String name){return db.queryForObject("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name=?",Integer.class,name)>0;}
  private boolean column(String table,String name){return db.queryForObject("SELECT COUNT(*) FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name=? AND column_name=?",Integer.class,table,name)>0;}
  private void requireZero(String sql,String message){if(db.queryForObject(sql,Long.class)!=0)throw new IllegalStateException(message);}
  private void copyLog(String old,String prefix,String sql){
    if(!table(old))return;
    db.update(sql+" ON DUPLICATE KEY UPDATE legacy_key=VALUES(legacy_key)");
    String id=old.equals("drilling_system_audit")?"event_id":old.equals("sys_oper_log")?"oper_id":"audit_id";
    requireZero("SELECT COUNT(*) FROM "+old+" o WHERE NOT EXISTS(SELECT 1 FROM drilling_operation_log n WHERE n.legacy_key=CONCAT('"+prefix+":',o."+id+"))","操作日志迁移不完整："+old);
    db.execute("DROP TABLE "+old);
  }
  private void mergeLogs(){
    copyLog("drilling_audit_log","BUSINESS","""
      INSERT INTO drilling_operation_log(source,user_id,action,resource_type,resource_id,request_id,detail_json,client_ip,create_time,field_id,legacy_key)
      SELECT 'BUSINESS',user_id,action,resource_type,resource_id,request_id,detail_json,client_ip,create_time,field_id,CONCAT('BUSINESS:',audit_id) FROM drilling_audit_log
      """);
    copyLog("drilling_account_audit","ACCOUNT","""
      INSERT INTO drilling_operation_log(source,user_id,target_id,action,detail_json,create_time,legacy_key)
      SELECT 'ACCOUNT',actor_id,target_id,action,detail_json,create_time,CONCAT('ACCOUNT:',audit_id) FROM drilling_account_audit
      """);
    copyLog("drilling_system_audit","REQUEST","""
      INSERT INTO drilling_operation_log(source,user_id,actor_name,action,field_id,well_id,survey_version_id,task_id,request_id,resource_type,resource_id,outcome,detail_json,client_ip,duration_ms,create_time,legacy_key)
      SELECT 'REQUEST',actor_user_id,actor_name,action,field_id,well_id,survey_version_id,task_id,request_id,http_method,resource_path,outcome,
        IF(JSON_VALID(detail_json),detail_json,JSON_OBJECT('message',detail_json)),client_ip,duration_ms,create_time,CONCAT('REQUEST:',event_id) FROM drilling_system_audit
      """);
    copyLog("sys_oper_log","LEGACY","""
      INSERT INTO drilling_operation_log(source,actor_name,action,resource_type,resource_id,outcome,detail_json,client_ip,duration_ms,create_time,legacy_key)
      SELECT 'SYSTEM',oper_name,title,'REQUEST',oper_url,IF(status=0,'SUCCESS','FAILURE'),
        JSON_OBJECT('businessType',business_type,'method',method,'requestMethod',request_method,'operatorType',operator_type,'deptName',dept_name,
        'operLocation',oper_location,'operParam',oper_param,'jsonResult',json_result,'errorMsg',error_msg),oper_ip,cost_time,oper_time,CONCAT('LEGACY:',oper_id) FROM sys_oper_log
      """);
  }
  private void mergeTaskRuns(){
    if(table("drilling_center_execution")&&!table("drilling_task_run"))db.execute("RENAME TABLE drilling_center_execution TO drilling_task_run");
    if(!table("drilling_task_run"))return;
    if(column("drilling_task_run","config_snapshot_json"))db.execute("ALTER TABLE drilling_task_run RENAME COLUMN config_snapshot_json TO config_json");
    if(table("drilling_center_snapshot")){
      requireZero("""
        SELECT COUNT(*) FROM drilling_task_run e JOIN drilling_center_snapshot s ON s.task_type=e.task_type AND s.source_id=e.source_id
        WHERE e.field_id<>s.field_id OR NOT(SHA2(CAST(e.input_json AS CHAR),256)<=>SHA2(CAST(s.input_json AS CHAR),256))
        OR NOT(SHA2(CAST(e.config_json AS CHAR),256)<=>SHA2(CAST(s.config_snapshot_json AS CHAR),256))
        ""","同一任务存在不同执行依据，迁移已停止，原始数据保留");
      db.update("""
        INSERT INTO drilling_task_run(task_type,source_id,field_id,input_json,config_json,create_time,finish_time,status,create_by)
        SELECT s.task_type,s.source_id,s.field_id,s.input_json,s.config_snapshot_json,COALESCE(s.started_at,CURRENT_TIMESTAMP(3)),s.finished_at,'LINKED','system'
        FROM drilling_center_snapshot s WHERE NOT EXISTS(SELECT 1 FROM drilling_task_run r WHERE r.task_type=s.task_type AND r.source_id=s.source_id)
        """);
      requireZero("SELECT COUNT(*) FROM drilling_center_snapshot s WHERE NOT EXISTS(SELECT 1 FROM drilling_task_run r WHERE r.task_type=s.task_type AND r.source_id=s.source_id AND r.field_id=s.field_id)","任务执行依据迁移不完整");
      db.execute("DROP TABLE drilling_center_snapshot");
    }
    if(db.queryForObject("SELECT COUNT(*) FROM information_schema.statistics WHERE table_schema=DATABASE() AND table_name='drilling_task_run' AND index_name='uk_task_run_source'",Integer.class)==0)
      db.execute("ALTER TABLE drilling_task_run ADD UNIQUE KEY uk_task_run_source(task_type,source_id)");
  }
  private void mergePlanCollision(){
    if(!table("trajectory_plan_collision_design"))return;
    db.update("""
      UPDATE trajectory_plan p JOIN trajectory_plan_collision_design d ON d.plan_id=p.plan_id
      SET p.result_json=JSON_SET(COALESCE(p.result_json,JSON_OBJECT()),'$.collision_evaluation',d.result_json)
      WHERE NOT(JSON_EXTRACT(p.result_json,'$.collision_evaluation')<=>d.result_json)
      """);
    requireZero("SELECT COUNT(*) FROM trajectory_plan_collision_design d LEFT JOIN trajectory_plan p ON p.plan_id=d.plan_id WHERE p.plan_id IS NULL OR NOT(JSON_EXTRACT(p.result_json,'$.collision_evaluation')<=>d.result_json)","规划防碰结果迁移不完整");
    db.execute("DROP TABLE trajectory_plan_collision_design");
  }
  private void cleanSourceCopies(){
    if(!table("drilling_source_review"))return;

    // The previous parser wrote a JSON string containing the same confirmation.
    // Confirmed review may include additional resolved links; it must contain every old value.
    requireZero("""
      SELECT COUNT(*) FROM drilling_source_document s LEFT JOIN drilling_source_review r ON r.source_id=s.source_id
      WHERE JSON_CONTAINS_PATH(s.metadata_json,'one','$.confirmed_engineering') AND
        (r.confirmed_json IS NULL OR NOT JSON_CONTAINS(r.confirmed_json,
          IF(JSON_TYPE(JSON_EXTRACT(s.metadata_json,'$.confirmed_engineering'))='STRING',
          CAST(JSON_UNQUOTE(JSON_EXTRACT(s.metadata_json,'$.confirmed_engineering')) AS JSON),JSON_EXTRACT(s.metadata_json,'$.confirmed_engineering'))))
      ""","文件确认内容存在未迁移信息，未清除原始副本");
    for(var row:db.queryForList("SELECT source_id,source_path FROM drilling_source_document")){
      String original=Objects.toString(row.get("source_path"),"");
      String normalized=original.replace('\\','/');
      if(normalized.startsWith("/")||normalized.matches("^[A-Za-z]:/.*"))
        db.update("UPDATE drilling_source_document SET source_path=? WHERE source_id=?",normalized.substring(normalized.lastIndexOf('/')+1),row.get("source_id"));
    }
    db.execute("ALTER TABLE drilling_source_review MODIFY proposed_json JSON NULL");
    db.update("""
      UPDATE drilling_source_review r JOIN drilling_source_document s ON s.source_id=r.source_id
      SET r.proposed_json=NULL WHERE JSON_REMOVE(r.proposed_json,'$.import_timings','$.confirmed_engineering','$.review_status','$.source_path')=JSON_REMOVE(s.metadata_json,'$.import_timings','$.confirmed_engineering','$.review_status','$.source_path')
      """);
    db.update("""
      UPDATE drilling_source_document s JOIN drilling_source_review r ON r.source_id=s.source_id
      SET s.metadata_json=JSON_REMOVE(s.metadata_json,'$.confirmed_engineering','$.review_status','$.source_path')
      WHERE JSON_CONTAINS_PATH(s.metadata_json,'one','$.confirmed_engineering','$.review_status','$.source_path')
      """);
  }
  private void cleanBasicFields(){
    for(String table:List.of("drilling_block","drilling_field")){
      if(!table(table))continue;
      String id=table.equals("drilling_block")?"block_id":"field_id";
      if(column(table,"remark"))db.update("UPDATE "+table+" SET description=LEFT(CONCAT_WS('；',NULLIF(description,''),remark),500) WHERE NULLIF(remark,'') IS NOT NULL AND COALESCE(description,'')<>remark");
      var removed=new ArrayList<String>();
      for(String col:List.of("wellhead_n","wellhead_e","source_reference","remark"))if(column(table,col))removed.add(col);
      if(!removed.isEmpty()){
        String values=String.join(",",removed.stream().map(c->"'"+c+"',"+c).toList());
        String condition=String.join(" OR ",removed.stream().map(c->"NULLIF(CAST("+c+" AS CHAR),'') IS NOT NULL").toList());
        db.update("INSERT INTO drilling_operation_log(source,action,resource_type,resource_id,detail_json,legacy_key) SELECT 'BUSINESS','MIGRATE_BASIC_FIELDS','"+table+"',CAST("+id+" AS CHAR),JSON_OBJECT("+values+"),CONCAT('BASIC:"+table+":',"+id+") FROM "+table+" WHERE "+condition+" ON DUPLICATE KEY UPDATE legacy_key=VALUES(legacy_key)");
      }
      for(String col:List.of("wellhead_n","wellhead_e","remark","source_reference"))if(column(table,col))db.execute("ALTER TABLE "+table+" DROP COLUMN "+col);
    }
  }
  private void mergeWellOwnership(){
    if(!table("drilling_well_catalog"))return;
    requireZero("SELECT COUNT(*) FROM drilling_well_catalog c LEFT JOIN drilling_well w ON w.well_id=c.well_id WHERE w.well_id IS NULL OR NOT(c.field_id<=>w.field_id) OR c.identity_key<>w.well_code","井目录归属或井号有差异，原表保留");
    // No current caller writes this column. Preserve any historical value on the physical well.
    db.update("UPDATE drilling_well w JOIN drilling_well_catalog c ON c.well_id=w.well_id SET w.metadata_json=JSON_SET(COALESCE(w.metadata_json,JSON_OBJECT()),'$.coordinate_reference',c.coordinate_reference_json) WHERE c.coordinate_reference_json IS NOT NULL");
    db.execute("DROP TABLE drilling_well_catalog");
  }
  private void retireConfirmations(){
    if(table("drilling_engine_confirmation")){
      db.update("INSERT INTO drilling_operation_log(source,field_id,user_id,action,resource_type,resource_id,detail_json,create_time,legacy_key) SELECT 'BUSINESS',field_id,user_id,'CONFIRM_ENGINEERING_CONFIG','ENGINEERING_CONFIG',CAST(config_version AS CHAR),JSON_OBJECT('configHash',config_hash,'configuration',snapshot_json),confirmed_at,CONCAT('CONFIRMATION:',confirmation_id) FROM drilling_engine_confirmation ON DUPLICATE KEY UPDATE legacy_key=VALUES(legacy_key)");
      requireZero("SELECT COUNT(*) FROM drilling_engine_confirmation c WHERE NOT EXISTS(SELECT 1 FROM drilling_operation_log l WHERE l.legacy_key=CONCAT('CONFIRMATION:',c.confirmation_id))","历史参数确认日志迁移不完整");
      db.execute("DROP TABLE drilling_engine_confirmation");
    }
    if(table("drilling_automation_approval")){
      db.update("INSERT INTO drilling_operation_log(source,field_id,actor_name,action,resource_type,detail_json,create_time,legacy_key) SELECT 'BUSINESS',field_id,approved_by,'CONFIRM_AUTOMATION_CONFIG','ENGINEERING_CONFIG',JSON_OBJECT('policyHash',policy_hash,'profiles',IF(JSON_VALID(profiles_json),CAST(profiles_json AS JSON),JSON_OBJECT('message',profiles_json))),approved_at,CONCAT('APPROVAL:',field_id) FROM drilling_automation_approval ON DUPLICATE KEY UPDATE legacy_key=VALUES(legacy_key)");
      requireZero("SELECT COUNT(*) FROM drilling_automation_approval a WHERE NOT EXISTS(SELECT 1 FROM drilling_operation_log l WHERE l.legacy_key=CONCAT('APPROVAL:',a.field_id))","历史自动控制确认日志迁移不完整");
      db.execute("DROP TABLE drilling_automation_approval");
    }
  }
  private void retireUnusedTables(){
    if(table("drilling_import_batch")){
      db.update("INSERT INTO drilling_operation_log(source,action,resource_type,resource_id,field_id,actor_name,detail_json,create_time,legacy_key) SELECT 'BUSINESS','IMPORT_BATCH','IMPORT',CAST(batch_id AS CHAR),field_id,create_by,JSON_OBJECT('status',status,'manifest',manifest_json,'summary',summary_json),create_time,CONCAT('IMPORT_BATCH:',batch_id) FROM drilling_import_batch ON DUPLICATE KEY UPDATE legacy_key=VALUES(legacy_key)");
      requireZero("SELECT COUNT(*) FROM drilling_import_batch b WHERE NOT EXISTS(SELECT 1 FROM drilling_operation_log l WHERE l.legacy_key=CONCAT('IMPORT_BATCH:',b.batch_id))","历史导入批次日志迁移不完整");
      db.execute("DROP TABLE drilling_import_batch");
    }
    if(table("drilling_automation_cursor")){
      requireZero("SELECT COUNT(*) FROM drilling_automation_cursor WHERE consumer<>'closed-loop' OR event_id<>0","旧消费游标仍有非默认内容，未删除");
      db.execute("DROP TABLE drilling_automation_cursor");
    }
    if(table("gpu_device")){
      requireZero("SELECT COUNT(*) FROM gpu_device","设备表存在记录，未删除");
      db.execute("DROP TABLE gpu_device");
    }
  }
}
