package com.ruoyi.web.controller.drilling.centers;

import com.alibaba.fastjson.JSON;
import com.ruoyi.common.utils.ShiroUtils;
import java.sql.*;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.*;

@Service
public class TaskRunStore {
  private final JdbcTemplate jdbc;
  @org.springframework.beans.factory.annotation.Autowired private com.ruoyi.web.controller.drilling.EngineeringConfigService engineeringConfigs;

  public TaskRunStore(BusinessCenterSupport s) {
    jdbc = s.jdbc;
  }

  @jakarta.annotation.PostConstruct
  public void recoverInterrupted() {
    jdbc.update("DELETE FROM drilling_task_run WHERE status='RUNNING' AND source_id IS NULL");
  }

  @Transactional(propagation = Propagation.REQUIRES_NEW)
  public long start(String type, Map<String, Object> input) {
    Long wellGroupId = Long.valueOf(input.get("well_group_id").toString());
    Object well = input.getOrDefault("reference_well_id", input.get("well_id"));
    GeneratedKeyHolder key = new GeneratedKeyHolder();
    Map<String, Object> operationInput = operationInput(type, input);
    jdbc.update(
        c -> {
          PreparedStatement ps =
              c.prepareStatement(
                  "INSERT INTO"
                      + " drilling_task_run(well_group_id,well_id,task_type,input_json,config_json,create_by)"
                      + " VALUES(?,?,?,?,?,?)",
                  Statement.RETURN_GENERATED_KEYS);
          ps.setObject(1, wellGroupId);
          ps.setObject(2, well);
          ps.setString(3, type);
          ps.setString(4, JSON.toJSONString(operationInput));
          ps.setString(5, JSON.toJSONString(engineeringConfigs.effective()));
          ps.setString(6, ShiroUtils.getLoginName());
          return ps;
        },
        key);
    return key.getKey().longValue();
  }

  @Transactional(propagation = Propagation.REQUIRES_NEW)
  public long startPlanning(Map<String,Object> input){
    Object bore=input.get("wellbore_id");
    if(bore==null)throw new IllegalArgumentException("再规划必须明确井眼");
    jdbc.queryForMap("SELECT wellbore_id FROM drilling_wellbore WHERE wellbore_id=? FOR UPDATE",bore);
    if(com.ruoyi.web.controller.drilling.ReplanningProcessing.active(jdbc,bore))throw new IllegalArgumentException("该井眼已有再规划任务已提交且尚未结束，请等待处理完成后查看结果");
    return start("REPLANNING",input);
  }

  /** Save synchronous next-control requests and solver output in the task history. */
  @Transactional(propagation = Propagation.REQUIRES_NEW)
  public long recordNextControl(Long wellGroupId, Long wellId, Map<String,Object> input,
                                Object config, Map<String,Object> result) {
    GeneratedKeyHolder key = new GeneratedKeyHolder();
    Object rawStatus = result == null ? null : result.get("status");
    String status = rawStatus == null ? "COMPLETED" : rawStatus.toString();
    jdbc.update(c -> {
      PreparedStatement ps = c.prepareStatement(
          "INSERT INTO drilling_task_run(well_group_id,well_id,task_type,status,input_json,config_json,result_json,create_by,finish_time) "
              + "VALUES(?,?,'NEXT_CONTROL',?,?,?,?,?,CURRENT_TIMESTAMP(3))",
          Statement.RETURN_GENERATED_KEYS);
      ps.setObject(1, wellGroupId);
      ps.setObject(2, wellId);
      ps.setString(3, status);
      ps.setString(4, JSON.toJSONString(input));
      ps.setString(5, JSON.toJSONString(config));
      ps.setString(6, JSON.toJSONString(result));
      ps.setString(7, ShiroUtils.getLoginName());
      return ps;
    }, key);
    return key.getKey().longValue();
  }

  /** Persist a synchronous target evaluation and its numerical result. */
  @Transactional(propagation = Propagation.REQUIRES_NEW)
  public long recordTargetEvaluation(Long wellGroupId, Long wellId, Long wellboreId,
                                     Map<String,Object> input, Object config, Map<String,Object> result) {
    GeneratedKeyHolder key = new GeneratedKeyHolder();
    String status = Objects.toString(result == null ? null : result.get("status"), "COMPLETED");
    jdbc.update(c -> {
      PreparedStatement ps = c.prepareStatement(
          "INSERT INTO drilling_task_run(well_group_id,well_id,task_type,status,input_json,config_json,result_json,create_by,finish_time) "
              + "VALUES(?,?,'TARGET_HIT',?,?,?,?,?,CURRENT_TIMESTAMP(3))",
          Statement.RETURN_GENERATED_KEYS);
      ps.setObject(1, wellGroupId); ps.setObject(2, wellId); ps.setString(3, status);
      ps.setString(4, JSON.toJSONString(Map.of("wellbore_id", wellboreId, "request", input)));
      ps.setString(5, JSON.toJSONString(config)); ps.setString(6, JSON.toJSONString(result));
      ps.setString(7, ShiroUtils.getLoginName()); return ps;
    }, key);
    return key.getKey().longValue();
  }

  public void notRequired(long execution) {
    jdbc.update("UPDATE drilling_task_run SET status='NOT_REQUIRED',finish_time=CURRENT_TIMESTAMP(3) WHERE execution_id=?",execution);
  }

  public void complete(long execution, String type, long source) {
    jdbc.update(
        "UPDATE drilling_task_run SET"
            + " source_id=?,status='LINKED',finish_time=CURRENT_TIMESTAMP(3) WHERE execution_id=?",
        source,
        execution);
  }

  @Transactional(propagation = Propagation.REQUIRES_NEW)
  public void fail(long execution, String message) {
    jdbc.update("DELETE FROM drilling_task_run WHERE execution_id=? AND source_id IS NULL", execution);
  }

  public void capture(String type, long source, Long wellGroupId, Object input) {
    capture(type, source, wellGroupId, input, ShiroUtils.getLoginName());
  }

  /** Background workers supply their service identity without creating a web Subject. */
  public void capture(String type, long source, Long wellGroupId, Object input, String actor) {
    capture(
        type,
        source,
        wellGroupId,
        input,
        engineeringConfigs.effective(),
        new Timestamp(System.currentTimeMillis()),
        actor);
  }

  public void capture(
      String type, long source, Long wellGroupId, Object input, Object config, Timestamp started) {
    capture(type, source, wellGroupId, input, config, started, ShiroUtils.getLoginName());
  }

  public void capture(
      String type, long source, Long wellGroupId, Object input, Object config, Timestamp started,
      String actor) {
    if (actor == null || actor.isBlank()) throw new IllegalArgumentException("任务执行者不能为空");
    jdbc.update("INSERT INTO drilling_task_run(task_type,source_id,well_group_id,input_json,config_json,create_time,finish_time,status,create_by) "
        +"VALUES(?,?,?,?,?,?,CURRENT_TIMESTAMP(3),'LINKED',?) ON DUPLICATE KEY UPDATE source_id=VALUES(source_id)",
        type,source,wellGroupId,JSON.toJSONString(input instanceof Map<?,?> map ? operationInput(type,(Map<String,Object>)map):input),
        JSON.toJSONString(config),started,actor);
  }

  /**
   * Keep task history reproducible without duplicating the complete geometry
   * payload. Immutable trajectory versions and their station tables are the
   * source of truth; the center record only needs the selected version IDs,
   * configuration and operator inputs. This keeps the synchronous database
   * commit bounded when a real-time request contains nine neighbor tracks.
   */
  @SuppressWarnings("unchecked")
  private Map<String, Object> operationInput(String type, Map<String, Object> input) {
    if (input == null || !("REPLANNING".equalsIgnoreCase(type) || "COLLISION".equalsIgnoreCase(type))) return input;
    // Standalone/pair scans without immutable version links still need their
    // literal input. Never discard geometry that cannot be recovered.
    if (!(input.get("input_versions") instanceof List<?> links) || links.isEmpty()) return input;
    Map<String, Object> out = new LinkedHashMap<>();
    for (var entry : input.entrySet()) {
      String key = entry.getKey();
      if (Set.of("history", "obstacles", "neighbors", "reference", "neighbor").contains(key)) continue;
      if ("input_versions".equals(key) && entry.getValue() instanceof List<?> versions) {
        List<Map<String, Object>> compact = new ArrayList<>();
        for (Object item : versions) {
          if (!(item instanceof Map<?, ?> row)) continue;
          Map<String, Object> v = new LinkedHashMap<>();
          for (String field : List.of("role", "wellbore_id", "survey_version_id", "trajectory_kind", "uncertainty")) {
            if (row.get(field) != null) v.put(field, row.get(field));
          }
          compact.add(v);
        }
        out.put(key, compact);
      } else {
        out.put(key, entry.getValue());
      }
    }
    out.put("snapshot_kind", "VERSION_REFERENCES");
    // Model-produced future points do not exist in the measured station table.
    // Preserve this suffix plus its anchor for reproducible predicted scans.
    if (input.get("reference") instanceof Map<?,?> ref && ref.get("stations") instanceof List<?> stations) {
      List<Object> extension = new ArrayList<>(); Object previous = null;
      for (Object item : stations) {
        if (item instanceof Map<?,?> row && Boolean.TRUE.equals(row.get("predicted"))) {
          if (extension.isEmpty() && previous != null) extension.add(previous);
          extension.add(item);
        }
        previous = item;
      }
      if (!extension.isEmpty()) out.put("predicted_extension", extension);
    }
    return out;
  }
}
