package com.ruoyi.web.controller.drilling;
import static org.junit.jupiter.api.Assertions.*;
import com.alibaba.fastjson.JSON;
import com.ruoyi.common.config.RuoYiConfig;
import com.ruoyi.web.controller.drilling.centers.*;
import java.nio.file.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Assumptions;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.*;
import org.springframework.transaction.support.TransactionTemplate;

/** Opt-in real MySQL + HTTP numerical service test, never uses the working ry database. */
class AutomationRuntimeTest {
 static void inject(Object target,String name,Object value)throws Exception{var f=target.getClass().getDeclaredField(name);f.setAccessible(true);f.set(target,value);}
 @Test void officialCommitDrivesDurableScansPredictionLearningAlarmAndPlanning()throws Exception{
  String url=System.getenv("RDES_AUTOMATION_TEST_JDBC");Assumptions.assumeTrue(url!=null,"isolated runtime fixture not requested");
  var ds=new DriverManagerDataSource(url,System.getenv().getOrDefault("MYSQL_USER","root"),System.getenv("MYSQL_PASSWORD"));
  var db=new JdbcTemplate(ds);assertTrue(db.queryForObject("SELECT DATABASE()",String.class).startsWith("rdes_automation_verify_"));
  var tm=new DataSourceTransactionManager(ds);var tx=new TransactionTemplate(tm);
  String numerical=System.getenv("RDES_AUTOMATION_TEST_ENGINE"),profile=System.getenv("RDES_AUTOMATION_TEST_PROFILE");new RuoYiConfig().setProfile(profile);
  var outbox=new AutomationOutbox(db);outbox.initialize();var configs=new EngineeringConfigService(db);inject(configs,"automation",outbox);
  var engine=new NativeEngineSupport(db);inject(engine,"url",numerical);
  var routes=AutomationInputs.obj(System.getenv("RDES_AUTOMATION_TEST_ROUTES"));
  if(!routes.isEmpty()){
   var router=new AlgorithmServiceRoutes();inject(router,"fallback",numerical);
   for(var entry:routes.entrySet())inject(router,entry.getKey(),entry.getValue());inject(engine,"services",router);
  }
  var trajectories=new TrajectoryInputSupport(db,engine);var inputs=new AutomationInputs(db,trajectories,engine);
  var snapshots=new CenterTaskSnapshots(new BusinessCenterSupport(db));inject(snapshots,"engineeringConfigs",configs);
  var versions=new TrajectoryVersionSupport(new SourceRegistrySupport(db));inject(versions,"automation",outbox);
  var learning=new IncrementalLearningService(db,tm,new TrainingTaskCallbackController(db));inject(learning,"engineeringConfigs",configs);inject(learning,"centerSnapshots",snapshots);inject(learning,"algorithmUrl",String.valueOf(routes.getOrDefault("training",numerical)));learning.initialize();
  var coordinator=new AutomationCoordinator(db,tm,outbox,inputs,engine,configs,new AlgorithmResultStore(db,snapshots),learning,snapshots);
  try{
   Long bore=208L,well=68L,field=13L,old=versions.head(bore,"ACTUAL");long design=versions.head(bore,"DESIGN");
   var defaults=configs.defaults();var profiles=new TreeMap<String,Map<String,Object>>();
   for(var row:db.queryForList("SELECT t.reference_json FROM drilling_trajectory_version t JOIN drilling_field_wellbore x ON x.wellbore_id=t.wellbore_id WHERE x.field_id=?",field)){
    var p=SurveyVersionMetadata.uncertainty(AutomationInputs.obj(row.get("reference_json")),defaults);profiles.put(SurveyVersionMetadata.canonical(p),p);
   }
   // This explicit approval belongs ONLY to the isolated synthetic QA setup.
   db.update("INSERT INTO drilling_automation_approval(field_id,policy_hash,profiles_json,approved_by) VALUES(?,?,?,'isolated-test-fixture')",field,NativeEngineSupport.automationPolicyHash(defaults),JSON.toJSONString(profiles.values()));
   long template=db.queryForObject("SELECT template_id FROM training_template WHERE template_name='闭环验证训练适配器'",Long.class);
   learning.save(field,Map.of("enabled",true,"wellboreId",bore,"templateId",template,"minimumNewSamples",1,"windowSize",80,"intervalSeconds",10,"autoActivate",true,"maximumValidationLoss",1e12,"maximumRegressionRatio",10));
   var last=db.queryForMap("SELECT md,inclination,azimuth,north,east,tvd FROM drilling_survey_station WHERE survey_version_id=? ORDER BY md DESC LIMIT 1",old);
   double md=((Number)last.get("md")).doubleValue();
   var next=new LinkedHashMap<>(last);next.put("md",md+10);
   var stationResponse=engine.json("/survey/calculate",Map.of("stations",List.of(last,next),"origin_north",last.get("north"),"origin_east",last.get("east"),"origin_tvd",last.get("tvd")));
   var station=AutomationInputs.rows(stationResponse.get("stations")).get(1);
   int before=db.queryForObject("SELECT COUNT(*) FROM drilling_automation_event",Integer.class);
   tx.executeWithoutResult(s->{long v=append(db,versions,old,well,station,md);assertNotEquals(old,v);s.setRollbackOnly();});
   assertEquals(old,versions.head(bore,"ACTUAL"));assertEquals(before,db.queryForObject("SELECT COUNT(*) FROM drilling_automation_event",Integer.class));
   Long current=tx.execute(s->append(db,versions,old,well,station,md));
   assertEquals(before+1,db.queryForObject("SELECT COUNT(*) FROM drilling_automation_event",Integer.class));
   tx.executeWithoutResult(s->versions.setHead(bore,"ACTUAL",current,well));
   assertEquals(before+1,db.queryForObject("SELECT COUNT(*) FROM drilling_automation_event",Integer.class));
   long started=System.nanoTime(),deadline=System.currentTimeMillis()+150000,lastLearning=0;
   while(System.currentTimeMillis()<deadline){
    coordinator.poll();if(System.currentTimeMillis()-lastLearning>1000){learning.poll();lastLearning=System.currentTimeMillis();}
    int stages=db.queryForObject("SELECT COUNT(DISTINCT stage) FROM drilling_automation_job WHERE status='SUCCEEDED' AND stage IN ('COLLISION','PREDICTION','PREDICTED_COLLISION','REPLANNING','LEARNING')",Integer.class);
    boolean trained=AutomationInputs.obj(learning.get(field).get("state")).get("latestModelVersionId")!=null;
    if(stages==5&&trained)break;Thread.sleep(100);
   }
   var jobs=db.queryForList("SELECT job_id,event_id,stage,status,attempts,error_message,result_json,created_at,finished_at FROM drilling_automation_job ORDER BY job_id");
   System.out.println("AUTOMATION_RUNTIME_JOBS="+JSON.toJSONString(jobs));
   for(String stage:List.of("COLLISION","PREDICTION","PREDICTED_COLLISION","REPLANNING","LEARNING"))assertTrue(jobs.stream().anyMatch(j->stage.equals(j.get("stage"))&&"SUCCEEDED".equals(j.get("status"))),stage+" did not finish: "+JSON.toJSONString(jobs));
   assertTrue(db.queryForObject("SELECT COUNT(*) FROM anti_collision_task",Integer.class)>0);
   assertTrue(db.queryForObject("SELECT COUNT(*) FROM drilling_alarm",Integer.class)>0);
   assertTrue(db.queryForObject("SELECT COUNT(*) FROM trajectory_plan_collision_design",Integer.class)>0);
   assertEquals(design,versions.head(bore,"DESIGN"));
   var state=AutomationInputs.obj(learning.get(field).get("state"));assertEquals(true,state.get("validationPassed"));assertNotNull(state.get("latestModelVersionId"));
   assertEquals(String.valueOf(state.get("latestModelVersionId")),String.valueOf(AutomationInputs.obj(configs.defaults().get("prediction")).get("modelVersionId")));
   var evidence=new LinkedHashMap<String,Object>();evidence.put("fixture","Volve-free native case A + one synthetic new station; isolated copied database");evidence.put("old_version",old);evidence.put("new_version",current);evidence.put("design_head_unchanged",design);evidence.put("elapsed_seconds",(System.nanoTime()-started)/1e9);evidence.put("station",station);evidence.put("database_station",db.queryForMap("SELECT survey_version_id,md,inclination,azimuth,north,east,tvd FROM drilling_survey_station WHERE survey_version_id=? ORDER BY md DESC LIMIT 1",current));evidence.put("database_heads",db.queryForList("SELECT * FROM drilling_trajectory_head WHERE wellbore_id=?",bore));evidence.put("model_pointer",AutomationInputs.obj(configs.defaults().get("prediction")).get("modelVersionId"));evidence.put("jobs",jobs);evidence.put("learning",learning.get(field));evidence.put("alarms",db.queryForList("SELECT alarm_id,alarm_code,previous_level,current_level,status,message FROM drilling_alarm"));evidence.put("plans",db.queryForList("SELECT plan_id,status,result_json FROM trajectory_plan"));
   Files.writeString(Path.of(System.getenv("RDES_AUTOMATION_TEST_EVIDENCE")),JSON.toJSONString(evidence,com.alibaba.fastjson.serializer.SerializerFeature.PrettyFormat));
  }finally{coordinator.close();}
 }
 private static long append(JdbcTemplate db,TrajectoryVersionSupport versions,Long old,Long well,Map<String,Object> point,double md){
  versions.lockWell(well);var row=db.queryForMap("SELECT * FROM drilling_survey_version WHERE survey_version_id=?",old);row.remove("survey_version_id");row.put("version_no",versions.nextSnapshotNumber(well));row.put("is_current","0");row.put("max_md",point.get("md"));
  insert(db,"drilling_survey_version",row);long id=db.queryForObject("SELECT LAST_INSERT_ID()",Long.class);
  db.update("INSERT INTO drilling_survey_station(survey_version_id,md,inclination,azimuth,north,east,tvd) SELECT ?,md,inclination,azimuth,north,east,tvd FROM drilling_survey_station WHERE survey_version_id=?",id,old);
  var p=new LinkedHashMap<String,Object>();for(var k:List.of("md","inclination","azimuth","north","east","tvd"))p.put(k,point.get(k));p.put("survey_version_id",id);insert(db,"drilling_survey_station",p);
  versions.registerActualSnapshot(id,old,"INCREMENTAL",md);return id;
 }
 private static void insert(JdbcTemplate db,String table,Map<String,Object> row){db.update("INSERT INTO "+table+" (`"+String.join("`,`",row.keySet())+"`) VALUES("+String.join(",",Collections.nCopies(row.size(),"?"))+")",row.values().toArray());}
}
