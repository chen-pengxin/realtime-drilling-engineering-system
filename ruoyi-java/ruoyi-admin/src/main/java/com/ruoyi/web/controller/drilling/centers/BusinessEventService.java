package com.ruoyi.web.controller.drilling.centers;

import com.ruoyi.web.controller.drilling.FileSql;
import com.alibaba.fastjson.JSON;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import org.springframework.context.event.EventListener;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

/** Collects closed-loop alarms, connection faults and data-quality defects. */
@Service
public class BusinessEventService {
  private final BusinessCenterSupport s;
  private final TransactionTemplate tx;

  public BusinessEventService(BusinessCenterSupport s, PlatformTransactionManager manager) {
    this.s = s;
    tx = new TransactionTemplate(manager);
  }

  /** Remove legacy task-fault alarms; current failures never enter this stream. */
  @EventListener(ApplicationReadyEvent.class)
  public void purgeRuntimeFaults() {
    tx.executeWithoutResult(
        status -> {
          s.jdbc.update(
              "DELETE r FROM drilling_alarm_notification_read r JOIN drilling_alarm_notification n"
                  + " ON n.notification_id=r.notification_id JOIN drilling_alarm a ON"
                  + " a.alarm_id=n.alarm_id WHERE a.alarm_code IN ('TASK_FAILURE','MODEL_FAILURE')");
          s.jdbc.update(
              "DELETE n FROM drilling_alarm_notification n JOIN drilling_alarm a ON"
                  + " a.alarm_id=n.alarm_id WHERE a.alarm_code IN ('TASK_FAILURE','MODEL_FAILURE')");
          s.jdbc.update(
              "DELETE o FROM drilling_center_origin o WHERE o.origin_type='ALARM' AND EXISTS"
                  + " (SELECT 1 FROM drilling_alarm a WHERE a.alarm_id=o.resource_id AND"
                  + " a.alarm_code IN ('TASK_FAILURE','MODEL_FAILURE'))");
          s.jdbc.update(
              "DELETE FROM drilling_alarm WHERE alarm_code IN ('TASK_FAILURE','MODEL_FAILURE')");
        });
  }

  public void quality(
      Long wellGroupId, Long well, Long survey, String type, String origin, Object raw, String note) {
    tx.executeWithoutResult(
        status -> {
          lockWellBeforeGroup(well);
          s.jdbc.queryForList(
              "SELECT well_group_id FROM drilling_well_group WHERE well_group_id=? FOR UPDATE", wellGroupId);
          String key = hash(wellGroupId + ":" + origin);
          if (s.jdbc.queryForObject(
                  "SELECT COUNT(*) FROM drilling_center_origin WHERE origin_type='QUALITY' AND"
                      + " origin_key=?",
                  Integer.class,
                  key)
              > 0) return;
          Object original = raw;
          if (raw instanceof String json) {
            try {
              original = JSON.parse(json);
            } catch (Exception ignored) {
            }
          }
          Object md = null;
          try {
            if (original instanceof Map<?, ?> m) {
              Object value = m.get("event") instanceof Map<?,?> event ? event.get("md") : m.get("md");
              if (value != null) {
                var number = new java.math.BigDecimal(value.toString());
                if (number.abs().compareTo(new java.math.BigDecimal("10000000000")) < 0)
                  md = number;
              }
            }
          } catch (Exception ignored) {
          }
          Map<String, Object> diagnostic = new LinkedHashMap<>();
          diagnostic.put("data", original);
          diagnostic.put("reason", note);
          s.jdbc.update(
              "INSERT INTO"
                  + " drilling_data_quality_issue(well_group_id,well_id,survey_version_id,issue_type,severity,status,md,raw_json,resolution_note,create_by)"
                  + " VALUES(?,?,?,?,'WARNING','ISOLATED',?,?,?,'system')",
              wellGroupId,
              well,
              survey,
              type,
              md,
              JSON.toJSONString(diagnostic),
              clip(note, 500));
          Long id = s.jdbc.queryForObject("SELECT LAST_INSERT_ID()", Long.class);
          s.jdbc.update(
              "INSERT INTO drilling_center_origin(origin_type,origin_key,well_group_id,resource_id)"
                  + " VALUES('QUALITY',?,?,?)",
              key,
              wellGroupId,
              id);
          s.jdbc.update("UPDATE drilling_data_quality_issue SET issue_category=?,issue_message=?,issue_detail=?,processing_action=?,wellbore_id=(SELECT wellbore_id FROM drilling_trajectory_version WHERE survey_version_id=?) WHERE issue_id=?",
              type.equals("CONNECTION_FAILURE")?"CONNECTOR":"DATA",type.equals("CONNECTION_FAILURE")?"连接器异常":"数据异常："+dataTypeLabel(type),clip(note,4000),original instanceof Map<?,?> detail && detail.get("processing_action")!=null?clip(detail.get("processing_action").toString(),1000):processingAction(type),survey,id);
          if(original instanceof Map<?,?> data && data.get("wellbore_id")!=null)s.jdbc.update("UPDATE drilling_data_quality_issue SET wellbore_id=? WHERE issue_id=?",data.get("wellbore_id"),id);
          if(original instanceof Map<?,?> data && data.get("connector_id")!=null)
            s.jdbc.update("UPDATE drilling_data_quality_issue SET connector_id=?,wellbore_id=COALESCE(wellbore_id,(SELECT CAST(JSON_UNQUOTE(JSON_EXTRACT(config_json,'$.wellboreId')) AS UNSIGNED) FROM drilling_realtime_connector WHERE connector_id=?)) WHERE issue_id=?",data.get("connector_id"),data.get("connector_id"),id);
        });
  }

  public void alert(
      Long wellGroupId, Long well, String code, String origin, String message, Object snapshot) {
    // Algorithm/worker execution faults are operational diagnostics, not
    // business alarms. They are returned to the caller and logged by the
    // execution service, but must never enter the persistent alarm stream.
    if (Set.of("TASK_FAILURE", "MODEL_FAILURE").contains(code)) return;
    if (Set.of("DATA_QUALITY","CONNECTION_FAILURE").contains(code)) {
      quality(wellGroupId,well,null,code,origin,snapshot,message);
      return;
    }
    if (!Set.of("PREDICTED_COLLISION","ANTI_COLLISION_RISK","DEVIATION_REPLANNING").contains(code)) return;
    tx.executeWithoutResult(
        status -> {
          lockWellBeforeGroup(well);
          s.jdbc.queryForList(
              "SELECT well_group_id FROM drilling_well_group WHERE well_group_id=? FOR UPDATE", wellGroupId);
          String key = hash(wellGroupId + ":" + origin);
          if (s.jdbc.queryForObject(
                  "SELECT COUNT(*) FROM drilling_center_origin WHERE origin_type='ALARM' AND"
                      + " origin_key=?",
                  Integer.class,
                  key)
              > 0) return;
          s.jdbc.update(
              "INSERT INTO"
                  + " drilling_alarm(well_group_id,well_id,alarm_code,current_level,message,rule_snapshot_json,create_by)"
                  + " VALUES(?,?,?,'YELLOW',?,?,'system')",
              wellGroupId,
              well,
              code,
              clip(message, 1000),
              JSON.toJSONString(snapshot));
          Long id = s.jdbc.queryForObject("SELECT LAST_INSERT_ID()", Long.class);
          s.jdbc.update(
              "INSERT INTO drilling_center_origin(origin_type,origin_key,well_group_id,resource_id)"
                  + " VALUES('ALARM',?,?,?)",
              key,
              wellGroupId,
              id);
        });
  }

  private void lockWellBeforeGroup(Long well) {
    // Realtime admission/publication already owns this parent row. Acquiring
    // it before the group lock also keeps FK checks in the same lock order.
    if(well!=null)s.jdbc.queryForList("SELECT well_id FROM drilling_well WHERE well_id=? FOR UPDATE",well);
  }

  public void versionChange(
      Long wellGroupId, String actor, String action, String type, String key, Object detail) {
    s.jdbc.update(
        "INSERT INTO drilling_operation_log(well_group_id,action,resource_type,resource_id,detail_json)"
            + " VALUES(?,?,?,?,?)",
        wellGroupId,
        action,
        type,
        key,
        JSON.toJSONString(Map.of("actor", actor, "change", detail)));
  }

  public void synchronize(Long wellGroupId) {
    for (var e :
        s.jdbc.queryForList(
            "SELECT event_id,well_id,survey_version_id,status,raw_event_json,status_message FROM"
                + " drilling_realtime_ingest_event WHERE well_group_id=? AND status IN"
                + " ('INVALID','LATE','CONFLICT','DUPLICATE')",
            wellGroupId))
      quality(
          wellGroupId,
          number(e.get("well_id")),
          number(e.get("survey_version_id")),
          "LATE".equals(e.get("status"))
              ? "OUT_OF_ORDER"
              : "DUPLICATE".equals(e.get("status")) ? "DUPLICATE" : "INVALID",
          "EVENT:" + e.get("event_id"),
          e.get("raw_event_json"),
          Objects.toString(e.get("status_message"), "接入记录已隔离"));
    for (var w :
        s.jdbc.queryForList(
            "SELECT w.well_id,v.survey_version_id,COALESCE(tv.trajectory_version_no,v.version_no) AS version_no FROM drilling_well w JOIN"
                + " drilling_trajectory_version v ON v.well_id=w.well_id AND v.is_current='1' LEFT JOIN drilling_trajectory_version tv ON tv.survey_version_id=v.survey_version_id WHERE"
                + " w.well_group_id=? AND w.status<>'ARCHIVED' AND NOT EXISTS(SELECT 1"
                + " FROM "+FileSql.DIRECTORIES+" en WHERE en.well_group_id=w.well_group_id"
                + " AND en.well_id=w.well_id AND en.node_type='WELL'"
                + " AND en.entity_kind='PLANNED_RELIEF' AND en.status='ACTIVE')",
            wellGroupId)) {
      Long well = number(w.get("well_id")), version = number(w.get("survey_version_id"));
      for (var bad :
          s.jdbc.queryForList(
              "SELECT station_id,md,inclination,azimuth,north,east,tvd FROM drilling_trajectory_station"
                  + " WHERE survey_version_id=? AND (md<0 OR inclination<0 OR inclination>180 OR"
                  + " azimuth<0 OR azimuth>=360 OR north IS NULL OR east IS NULL OR tvd IS NULL)",
              version))
        quality(
            wellGroupId,
            well,
            version,
            "INVALID_STATION",
            "STATION:" + bad.get("station_id"),
            bad,
            "测点角度、井深或坐标不完整/越界");
      for (var dup :
          s.jdbc.queryForList(
              "SELECT md,COUNT(*) station_count FROM drilling_trajectory_station WHERE"
                  + " survey_version_id=? GROUP BY md HAVING COUNT(*)>1",
              version))
        quality(
            wellGroupId,
            well,
            version,
            "DUPLICATE_MD",
            "DUPLICATE_MD:" + version + ":" + dup.get("md"),
            dup,
            "同一测斜版本存在重复井深");
    }
    for (var c :
        s.jdbc.queryForList(
            """
            SELECT connector_id,well_id,connector_name,status,last_error,last_heartbeat,cursor_json
              FROM drilling_realtime_connector
             WHERE well_group_id=? AND (
               status IN ('ERROR','RECONNECTING') OR (
                 status='CONNECTED' AND TIMESTAMPDIFF(SECOND,last_heartbeat,NOW()) >
                   GREATEST(120,COALESCE(CAST(JSON_UNQUOTE(JSON_EXTRACT(config_json,'$.pollSeconds')) AS UNSIGNED),30)*2+30)
               )
             )
            """,
            wellGroupId))
      alert(
          wellGroupId,
          number(c.get("well_id")),
          "CONNECTION_FAILURE",
          connectorFailureOrigin(c.get("connector_id"), BusinessCenterSupport.object(c.get("cursor_json")), c.get("last_heartbeat")),
          "连接异常：" + c.get("connector_name")+"；"+Objects.toString(c.get("last_error"),"心跳超过配置期限"),
          Map.of("connector_id", c.get("connector_id"), "status", c.get("status"),"error",Objects.toString(c.get("last_error"),"心跳超过配置期限")));
  }

  private static String dataTypeLabel(String type) {
    return switch(type){case "OUT_OF_ORDER","LATE" -> "乱序";case "DUPLICATE","DUPLICATE_MD","DUPLICATE_POINT" -> "重复";case "MISSING" -> "缺项";default -> "非法值";};
  }

  static String processingAction(String type) {
    return switch(type) {
      case "CONNECTION_FAILURE" -> "连接失败或心跳超时已记录；连接器运行状态和重连结果由接入服务维护";
      case "DATA_QUALITY" -> "接入质量检查未通过已记录，具体隔离、去重及回补数量见异常内容";
      case "OUT_OF_ORDER" -> "乱序事件已隔离，未写入当前轨迹；保留事件编号供核对";
      case "DUPLICATE" -> "重复输入已自动隔离并标注，保留首条记录，未重复写入正式测点";
      case "VERSION_CONFLICT" -> "版本冲突已记录，未自动切换当前版本";
      case "MISSING" -> "缺项已自动隔离并标注，未自动补齐或插值生成测点";
      case "INVALID" -> "非法接入事件已隔离，未提交正式测点";
      case "DUPLICATE_POINT","DUPLICATE_MD","INVALID_POINT","INVALID_STATION" -> "异常测点检查结果已记录，未执行自动纠值";
      default -> "异常检查结果已记录，未执行自动纠值";
    };
  }

  static String connectorFailureOrigin(Object id, Map<String,Object> cursor, Object heartbeat) {
    return "CONNECTOR:" + id + ":" + Objects.toString(cursor.get("failureEpisode"), Objects.toString(heartbeat,"INITIAL"));
  }

  @Scheduled(initialDelay = 15000, fixedDelayString="#{@runtimeParameters.integer('events.collectMs')}")
  public void collect() {
    for (Long wellGroupId :
        s.jdbc.queryForList(
            "SELECT well_group_id FROM drilling_well_group WHERE status='0'", Long.class)) {
      try {
        synchronize(wellGroupId);
      } catch (Exception e) {
        org.slf4j.LoggerFactory.getLogger(getClass())
            .warn(
                "Business event collection failed for wellGroupId {} ({}): {}",
                wellGroupId,
                e.getClass().getSimpleName(),
                e.getMessage(),
                e);
      }
    }
  }

  public static Long number(Object x) {
    return x == null ? null : Long.valueOf(x.toString());
  }

  public static String clip(String s, int n) {
    return s == null ? "" : s.substring(0, Math.min(s.length(), n));
  }

  public static String hash(String s) {
    try {
      return HexFormat.of()
          .formatHex(
              MessageDigest.getInstance("SHA-256").digest(s.getBytes(StandardCharsets.UTF_8)));
    } catch (Exception e) {
      throw new IllegalStateException(e);
    }
  }
}
