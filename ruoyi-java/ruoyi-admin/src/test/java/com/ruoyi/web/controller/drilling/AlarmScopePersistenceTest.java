package com.ruoyi.web.controller.drilling;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import static org.junit.jupiter.api.Assertions.*;
/** Execute real result persistence and notification selection against an isolated JDBC fixture. */
class AlarmScopePersistenceTest {
 @Test void replanningNoticeUsesPopupWithoutSoundWhileCollisionAlarmKeepsConfiguredSound(){
   var rule=Map.<String,Object>of("popup",true,"sound",true);
   assertTrue(AlarmNotifications.popupRequested(true,rule));
   assertFalse(AlarmNotifications.soundRequested("DEVIATION_REPLANNING",true,rule));
   assertTrue(AlarmNotifications.soundRequested("PREDICTED_COLLISION",true,rule));
   assertFalse(AlarmNotifications.soundRequested("PREDICTED_COLLISION",false,rule));
 }
 @Test void actual_reference_against_design_neighbor_publishes_notice(){
   var db=new Db(){
     @Override public Map<String,Object> queryForMap(String sql,Object... args){
       if(sql.contains("SELECT ref.wellbore_id"))return Map.of("reference_bore",10L,"neighbor_bore",20L,"neighbor_kind","DESIGN");
       return new HashMap<>(Map.of("alarm_id",1L,"alarm_code","DESIGN_COLLISION_NOTICE","status","OPEN"));
     }
   };
   CollisionAlarmWriter.write(db,1L,1L,1L,1L,2L,"RED",1.234567,"{}","ANTI_COLLISION_RISK","test",false);
   assertEquals("DESIGN_COLLISION_NOTICE",db.alarms.get(0)[4]);
   assertTrue(db.alarms.get(0)[7].toString().contains("1.23 m"));
   assertTrue(db.notification);
   assertEquals("DESIGN_COLLISION_NOTICE",CollisionAlarmWriter.notificationCode("ANTI_COLLISION_RISK","DESIGN"));
   assertEquals("ANTI_COLLISION_RISK",CollisionAlarmWriter.notificationCode("ANTI_COLLISION_RISK","ACTUAL"));
 }
 @Test void predrill_design_result_is_not_persisted_as_actual_collision(){
   var db=new Db(){
     @Override public int update(String sql,Object... args){
       if(sql.contains("INSERT INTO anti_collision_task\n"))assertEquals("DESIGN",args[args.length-1]);
       return super.update(sql,args);
     }
   };
   var payload=new LinkedHashMap<String,Object>(Map.of("well_group_id",1,"reference_well_id",1,"reference_survey_version_id",11,"neighbors",List.of(),"input_versions",List.of(Map.of("role","REFERENCE","trajectory_kind","DESIGN"))));
   var output=new LinkedHashMap<String,Object>(Map.of("status","COMPLETED","results",List.of()));
   new AlgorithmResultStore(db,null).save("COLLISION",payload,output,"isolated-test");
   assertEquals("DESIGN",output.get("evaluation_scope"));
   assertTrue(db.alarms.isEmpty());assertFalse(db.notification);
 }
 static class Db extends JdbcTemplate {
  List<Object[]> alarms=new ArrayList<>();boolean notification=false;
  @Override public <T>T queryForObject(String sql,Class<T> type){return queryForObject(sql,type,new Object[0]);}
  @Override public <T>T queryForObject(String sql,Class<T> type,Object... args){return type.cast(type==String.class?"{}":1L);}
  @Override public List<Map<String,Object>> queryForList(String sql,Object... args){return List.of();}
  @Override public Map<String,Object> queryForMap(String sql,Object... args){return sql.contains("SELECT ref.wellbore_id")?Map.of("reference_bore",10L,"neighbor_bore",20L,"neighbor_kind","ACTUAL"):new HashMap<>(Map.of("alarm_id",1L,"alarm_code","PREDICTED_COLLISION","status","OPEN"));}
  @Override public int update(String sql,Object... args){if(sql.startsWith("INSERT INTO drilling_alarm("))alarms.add(args);if(sql.startsWith("INSERT INTO drilling_alarm_notification"))notification=true;return 1;}
 }
 @Test void only_risks_inside_selected_future_range_are_written_and_recorded(){
  for(var position:List.of("MEASURED","BIT","NC","NP")){
   var db=new Db();var fixture=new AlarmEvaluationRangeTest();var payload=new LinkedHashMap<>(fixture.payload());
   payload.putAll(Map.of("well_group_id",1,"reference_well_id",1,"reference_survey_version_id",11,"neighbors",List.of(Map.of("well_id",2,"survey_version_id",22)),"_alarm_defaults",fixture.defaults(position)));
   var pair=new LinkedHashMap<String,Object>(fixture.scan());pair.put("neighbor_survey_version_id",22);pair.put("neighbor_well_id",2);pair.put("min_distance",1);
   var output=new LinkedHashMap<String,Object>(Map.of("status","COMPLETED","results",List.of(pair)));
   new AlgorithmResultStore(db,null).save("REPLANNING_ASSESSMENT",payload,output,"isolated-test");
   if(List.of("MEASURED","BIT").contains(position)){assertTrue(db.alarms.isEmpty());continue;}
   assertEquals(1,db.alarms.size());var alarm=db.alarms.get(0);assertEquals("PREDICTED_COLLISION",alarm[4]);assertEquals(position.equals("NC")?"ORANGE":"RED",alarm[6]);
   var rules=SourceRegistryController.obj(alarm[8]);assertEquals(position,rules.get("alarm_position"));assertEquals(position.equals("NC")?1020.:1040.,((Number)rules.get("alarm_end_md")).doubleValue());assertTrue(db.notification);
   assertEquals("RED",pair.get("operating_risk_level"),"较长范围的再规划扫描结果不可被报警筛选改写");
  }
 }

 @Test void npEvidenceAndConfiguredSoundReachTheCommittedNotification(){
   for(boolean sound:List.of(true,false)){
     var delivered=new ArrayList<Map<String,Object>>();
     var db=new Db(){
       @Override public <T>T queryForObject(String sql,Class<T> type){
         if(!sql.contains("algorithm_defaults_json"))return super.queryForObject(sql,type);
         return type.cast(com.alibaba.fastjson.JSON.toJSONString(Map.of("automation",Map.of(
             "alarmRules",List.of(Map.of("position","NP","level","RED","popup",true,"sound",sound))))));
       }
       @Override public Map<String,Object> queryForMap(String sql,Object... args){
         var value=super.queryForMap(sql,args);
         if(sql.contains("SELECT alarm_id,well_id,alarm_code"))value.put("rule_snapshot_json",alarms.get(0)[8]);
         return value;
       }
       @Override public int update(String sql,Object... args){
         if(sql.startsWith("INSERT INTO drilling_alarm_notification"))delivered.add(SourceRegistryController.obj(args[4]));
         return super.update(sql,args);
       }
     };
     var rules=Map.of("alarm_position","NP","measured_md",580,"bit_md",590,"avoidance_md",616,"alarm_end_md",617);
     CollisionAlarmWriter.write(db,1L,1L,1L,1L,2L,"RED",4.90,com.alibaba.fastjson.JSON.toJSONString(rules),"PREDICTED_COLLISION","test",false);
     assertEquals(1,delivered.size());
     assertEquals(sound,delivered.get(0).get("sound_requested"));
     assertEquals(true,delivered.get(0).get("popup_requested"));
     for(var key:rules.keySet())assertEquals(rules.get(key),delivered.get(0).get(key));
   }
 }
}
