package com.ruoyi.web.controller.drilling.centers;

import static org.junit.jupiter.api.Assertions.*;

import com.alibaba.fastjson.JSON;
import com.ruoyi.web.controller.drilling.AlgorithmGatewayController;
import com.ruoyi.web.controller.drilling.TrajectoryInputSupport;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class ConnectorReceiveRunTest {
  static class Db extends JdbcTemplate {
    final Map<String,Object> connector = new LinkedHashMap<>(Map.of(
        "well_id", 2L, "status", "CONNECTED", "connector_name", "isolated-receive",
        "connector_type", "WITS_TCP", "config_json", "{\"wellboreId\":42}"));
    Object[] ledger;
    @Override public List<Map<String,Object>> queryForList(String sql,Object... args) {
      if(sql.startsWith("SELECT * FROM drilling_realtime_connector"))return List.of(connector);
      if(sql.startsWith("SELECT survey_version_id"))return List.of(Map.of("survey_version_id",10L));
      if(sql.startsWith("SELECT memory_end_bytes"))return List.of();
      throw new AssertionError(sql);
    }
    @Override public int update(String sql,Object... args) {
      if(sql.startsWith("INSERT INTO drilling_connector_run"))ledger=args.clone();
      return 1;
    }
  }

  @Test void committedReceiveWithDecimalJsonCountsWritesQualityLedgerAndAcknowledgesInbox() throws Exception {
    // The gateway adds normalizer counts as JSON numbers. In particular 0.0
    // must have the same meaning as 0 after a successful survey transaction.
    for(double samples:new double[]{0.0,7.0}) receive(samples,false);
  }

  @Test void disablingDuringInFlightReceiveDoesNotRecreateFailureOrDiscardPendingData() throws Exception {
    receive(0,true);
  }

  private void receive(double samples,boolean disableDuringReceive) throws Exception {
      var db=new Db();
      var point=Map.of("md",0.,"inclination",0.,"azimuth",20.,
          "_connector_received_at_epoch_ms",System.currentTimeMillis());
      db.connector.put("cursor_json",JSON.toJSONString(Map.of("pendingRecords",List.of(point),
          "nextCursor",Map.of("sequence",3),"nextTransport","CONNECTED")));
      var gateway=new AlgorithmGatewayController(db,null) {
        @Override public Map<String,Object> ingestConnectorBatch(Map<String,Object> payload,String actor,long receivedAt) {
          if(disableDuringReceive) {
            db.connector.put("status","DISABLED");
            throw new IllegalArgumentException("connector worker returned HTTP 422");
          }
          assertEquals(42,((Number)payload.get("wellbore_id")).intValue());
          assertEquals(1,((List<?>)payload.get("events")).size());
          assertTrue(receivedAt>0);
          return JSON.parseObject("{\"accepted\":[{\"md\":0}],\"flushed\":[],\"duplicate_events\":0.0,"
              +"\"gateway_invalid_count\":0,\"gateway_out_of_order_count\":0,"
              +"\"timestamp_alignment_samples\":"+samples+",\"timestamp_skew_ms\":0,"
              +"\"persisted_survey_version_id\":11}",Map.class);
        }
      };
      var trajectories=new TrajectoryInputSupport(db,null) {
        @Override public Map<String,Object> version(Long group,Long version) {return Map.of("reference",Map.of());}
      };
      var events=new BusinessEventService(null,null) {
        @Override public void alert(Long group,Long well,String code,String origin,String message,Object snapshot) {}
      };
      var controller=new ConnectorCenterController(new BusinessCenterSupport(db),events,gateway,null,null,trajectories);
      var lease=new ConnectorRunLease(db) {
        @Override public String acquire(Long group,Long id,boolean reading) {return "isolated-lease";}
        @Override public void checkpoint(Long id,String token,String sql,Object... values) {
          if(sql.contains("cursor_json")) db.connector.put("cursor_json",values[1]);
        }
        @Override public void release(Long id,String token) {}
      };
      var field=ConnectorCenterController.class.getDeclaredField("leases");field.setAccessible(true);field.set(controller,lease);
      var run=ConnectorCenterController.class.getDeclaredMethod("run",Long.class,Long.class,String.class);run.setAccessible(true);
      try {
        var result=(Map<?,?>)run.invoke(controller,1L,7L,"operator");
        if(disableDuringReceive) {
          assertEquals("DISABLED",result.get("outcome"));
          assertNull(db.ledger,"An operator stop must not log a connection failure");
          assertTrue(JSON.parseObject(String.valueOf(db.connector.get("cursor_json"))).containsKey("pendingRecords"));
          return;
        }
        assertEquals("OBSERVING",result.get("outcome"),String.valueOf(result));
        assertNotNull(db.ledger);
        assertEquals("OBSERVING",db.ledger[2]);
        assertEquals(1,db.ledger[3]);
        assertEquals(11,((Number)db.ledger[22]).intValue());
        var timings=JSON.parseObject(String.valueOf(db.ledger[24]));
        assertEquals((int)samples,timings.getIntValue("timestamp_alignment_samples"));
        var cursor=JSON.parseObject(String.valueOf(db.connector.get("cursor_json")));
        assertEquals(3,cursor.getIntValue("sequence"));
        assertFalse(cursor.containsKey("pendingRecords"));
      } finally {controller.closeWorkers();}
  }
}
