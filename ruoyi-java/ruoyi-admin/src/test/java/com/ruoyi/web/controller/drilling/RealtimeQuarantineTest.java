package com.ruoyi.web.controller.drilling;

import com.ruoyi.web.controller.drilling.centers.BusinessEventService;
import java.lang.reflect.Method;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import static org.junit.jupiter.api.Assertions.*;

/** Admission tests: rejected data must never become a pending normalization input. */
class RealtimeQuarantineTest {
  static class Db extends JdbcTemplate {
    final Set<String> keys=new HashSet<>();
    final Map<String,Map<String,Object>> inbox=new LinkedHashMap<>();
    @Override public <T>T queryForObject(String sql,Class<T> type,Object... args){
      assertTrue(sql.startsWith("SELECT MAX(v.max_md)"));return type.cast(20.0);
    }
    @Override public int update(String sql,Object... args){
      if(sql.startsWith("INSERT IGNORE INTO drilling_realtime_event_identity"))return keys.add(args[3].toString())?1:0;
      if(sql.contains("INSERT IGNORE INTO drilling_realtime_ingest_event")){
        inbox.put(args[3].toString(),new LinkedHashMap<>(Map.of("event_id",inbox.size()+1,"raw_event_json",args[4],"status","PENDING")));return 1;
      }
      if(sql.contains("UPDATE drilling_realtime_ingest_event")){
        var row=inbox.get(args[6].toString());if(row==null)return 0;row.put("status",args[0]);return 1;
      }
      throw new AssertionError("Unexpected write: "+sql);
    }
    @Override public Map<String,Object> queryForMap(String sql,Object... args){
      assertTrue(sql.startsWith("SELECT event_id,raw_event_json"));return inbox.get(args[3].toString());
    }
  }
  @Test void four_types_are_quarantined_with_original_values_and_bore_and_replay_is_deduplicated() throws Exception {
    var db=new Db();var logs=new ArrayList<Map<String,Object>>();
    var events=new BusinessEventService(null,PredictionDeviationDispatchTest.transactions()){
      @Override public void quality(Long group,Long well,Long survey,String type,String origin,Object raw,String reason){
        logs.add(Map.of("type",type,"raw",raw,"reason",reason));
      }
    };
    var gateway=new AlgorithmGatewayController(db,PredictionDeviationDispatchTest.transactions());
    var field=AlgorithmGatewayController.class.getDeclaredField("businessEvents");field.setAccessible(true);field.set(gateway,events);
    Method admit=AlgorithmGatewayController.class.getDeclaredMethod("persistRealtimeInputs",Map.class,Long.class,Long.class,String.class);admit.setAccessible(true);
    var good=Map.<String,Object>of("md",30,"inc",3,"azi",20,"sequence","1");
    var input=Map.<String,Object>of("wellbore_id",42L,"events",List.of(good,Map.of("md",25,"inc",2,"azi",15),Map.of("md",40,"inc",4),Map.of("md",50,"inc",181,"azi",30),Map.of("md",60,"inc",3,"azi",30,"rpm","bad"),Map.of("md",70,"inc",3,"azi",30,"north","Infinity"),good));
    admit.invoke(gateway,input,1L,2L,"CONNECTOR:7:wellbore:42");
    assertEquals(Set.of("OUT_OF_ORDER","MISSING","INVALID","DUPLICATE"),new HashSet<>(logs.stream().map(x->x.get("type").toString()).toList()));
    assertEquals(1,db.inbox.values().stream().filter(x->x.get("status").equals("PENDING")).count());
    assertEquals(1,db.inbox.values().stream().filter(x->x.get("status").equals("LATE")).count());
    for(var log:logs){var raw=(Map<?,?>)log.get("raw");assertEquals(42L,raw.get("wellbore_id"));assertNotNull(raw.get("event"));assertTrue(raw.get("processing_action").toString().contains("隔离"));}
    var missing=logs.stream().filter(x->x.get("type").equals("MISSING")).findFirst().orElseThrow();
    assertTrue(missing.get("reason").toString().contains("azimuth"));
    assertTrue(logs.stream().anyMatch(x->x.get("type").equals("INVALID")&&x.get("reason").toString().contains("rpm")));
    assertTrue(logs.stream().anyMatch(x->x.get("type").equals("INVALID")&&x.get("reason").toString().contains("north")));
    admit.invoke(gateway,Map.of("wellbore_id",42L,"events",List.of(good)),1L,2L,"CONNECTOR:7:wellbore:42");
    assertEquals(2,db.inbox.size());assertEquals("DUPLICATE",logs.get(logs.size()-1).get("type"));
  }
}
