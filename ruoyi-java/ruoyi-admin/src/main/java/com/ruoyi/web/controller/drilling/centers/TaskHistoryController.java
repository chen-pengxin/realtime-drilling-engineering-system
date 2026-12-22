package com.ruoyi.web.controller.drilling.centers;

import java.util.*;
import org.apache.shiro.authz.annotation.*;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/drilling/centers/history")
@RequiresAuthentication
public class TaskHistoryController {
  public static final String SOURCE =
      """
      SELECT CONCAT('COLLISION:',t.task_id) record_key,'COLLISION' record_type,t.task_id record_id,t.well_group_id,t.reference_well_id well_id,v.wellbore_id,
        CONCAT('防碰评价 #',t.task_id) title,t.status COLLATE utf8mb4_general_ci status,t.create_by COLLATE utf8mb4_general_ci operator,t.create_time created_at,t.finish_time finished_at FROM anti_collision_task t
        LEFT JOIN drilling_trajectory_version v ON v.survey_version_id=t.reference_survey_version_id
      UNION ALL SELECT CONCAT('PREDICTION:',t.prediction_id),'PREDICTION',t.prediction_id,t.well_group_id,t.well_id,v.wellbore_id,
        CONCAT('姿态预测 #',t.prediction_id),t.status COLLATE utf8mb4_general_ci,t.create_by COLLATE utf8mb4_general_ci,t.create_time,t.update_time FROM prediction_task t
        LEFT JOIN drilling_trajectory_version v ON v.survey_version_id=t.survey_version_id
      UNION ALL SELECT CONCAT('REPLANNING:',t.plan_id),'REPLANNING',t.plan_id,t.well_group_id,t.well_id,v.wellbore_id,
        COALESCE(NULLIF(JSON_UNQUOTE(JSON_EXTRACT(t.result_json,'$.design_name')),''),CONCAT('轨迹再规划 #',t.plan_id)),t.status COLLATE utf8mb4_general_ci,t.create_by COLLATE utf8mb4_general_ci,t.create_time,t.finish_time FROM trajectory_plan t
        LEFT JOIN drilling_trajectory_version v ON v.survey_version_id=t.current_survey_version_id
      UNION ALL SELECT CONCAT('TRAINING:',t.training_task_id),'TRAINING',t.training_task_id,COALESCE(t.well_group_id,d.well_group_id),NULL,NULL,
        CONCAT('模型更新 #',t.training_task_id),t.status COLLATE utf8mb4_general_ci,t.create_by COLLATE utf8mb4_general_ci,t.create_time,t.finish_time
        FROM training_task t JOIN training_dataset d ON d.dataset_id=t.dataset_id
      UNION ALL SELECT CONCAT('NEXT_CONTROL:',execution_id),'NEXT_CONTROL',execution_id,well_group_id,well_id,
        CAST(COALESCE(JSON_UNQUOTE(JSON_EXTRACT(input_json,'$.sources.wellbore_id')),
          JSON_UNQUOTE(JSON_EXTRACT(input_json,'$.request.wellbore_id')),
          JSON_UNQUOTE(JSON_EXTRACT(input_json,'$.wellbore_id'))) AS UNSIGNED),
        CONCAT('下步控制 #',execution_id),status COLLATE utf8mb4_general_ci,create_by COLLATE utf8mb4_general_ci,create_time,finish_time
        FROM drilling_task_run WHERE source_id IS NULL AND task_type='NEXT_CONTROL'
      UNION ALL SELECT CONCAT('TARGET_HIT:',execution_id),'TARGET_HIT',execution_id,well_group_id,well_id,
        CAST(JSON_UNQUOTE(JSON_EXTRACT(input_json,'$.wellbore_id')) AS UNSIGNED),
        CONCAT('靶区入靶评价 #',execution_id),status COLLATE utf8mb4_general_ci,create_by COLLATE utf8mb4_general_ci,create_time,finish_time
        FROM drilling_task_run WHERE source_id IS NULL AND task_type='TARGET_HIT'
      UNION ALL SELECT CONCAT('EXECUTION:',execution_id),task_type,execution_id,well_group_id,well_id,NULL,
        CONCAT('算法调用 #',execution_id),status COLLATE utf8mb4_general_ci,create_by COLLATE utf8mb4_general_ci,create_time,finish_time FROM drilling_task_run WHERE source_id IS NULL AND task_type NOT IN ('NEXT_CONTROL','TARGET_HIT')
      """;
  private final BusinessCenterSupport s;

  public TaskHistoryController(BusinessCenterSupport s) {
    this.s = s;
  }

  @GetMapping
  @RequiresPermissions("drilling:history:list")
  public Map<String, Object> list(
      @RequestParam Long wellGroupId, @RequestParam Map<String, String> p) {
    return listPage(s, wellGroupId, p);
  }

  public static Map<String, Object> listPage(
      BusinessCenterSupport s, Long wellGroupId, Map<String, String> p) {
    return s.page(
        "SELECT q.*,IF(q.finished_at IS"
            + " NULL,NULL,TIMESTAMPDIFF(MICROSECOND,COALESCE(s.create_time,q.created_at),COALESCE(s.finish_time,q.finished_at))/1000000.0)"
            + " duration_seconds,JSON_EXTRACT(s.config_json,'$.config_version')"
            + " config_version FROM ("
            + SOURCE
            + ") q LEFT JOIN drilling_task_run s ON q.well_group_id=s.well_group_id AND"
            + " q.record_key=CONCAT(s.task_type,':',s.source_id)",
        wellGroupId,
        p,
        Map.of(
            "keyword",
            "CONCAT(q.title,' ',COALESCE(q.operator,''))",
            "type",
            "q.record_type",
            "status",
            "q.status",
            "wellId",
            "q.well_id",
            "wellboreId",
            "q.wellbore_id"),
        Map.of(
            "created_at",
            "q.created_at",
            "record_id",
            "q.record_id",
            "status",
            "q.status",
            "finished_at",
            "q.finished_at",
            "duration_seconds",
            "q.duration_seconds"));
  }

  @GetMapping("/{key}")
  @RequiresPermissions("drilling:history:list")
  public Map<String, Object> detail(@RequestParam Long wellGroupId, @PathVariable String key) {
    return details(s, wellGroupId, key);
  }

  public static Map<String, Object> details(BusinessCenterSupport s, Long wellGroupId, String key) {
    Map<String, Object> summary = s.row(SOURCE, wellGroupId, key, false);
    String type = key.split(":")[0];
    String table =
        Map.of(
                "COLLISION",
                "anti_collision_task",
                "PREDICTION",
                "prediction_task",
                "REPLANNING",
                "trajectory_plan",
                "TRAINING",
                "training_task",
                "NEXT_CONTROL",
                "drilling_task_run",
                "TARGET_HIT",
                "drilling_task_run",
                "EXECUTION",
                "drilling_task_run")
            .get(type);
    String id =
        Map.of(
                "COLLISION",
                "task_id",
                "PREDICTION",
                "prediction_id",
                "REPLANNING",
                "plan_id",
                "TRAINING",
                "training_task_id",
                "NEXT_CONTROL",
                "execution_id",
                "TARGET_HIT",
                "execution_id",
                "EXECUTION",
                "execution_id")
            .get(type);
    var raw =
        s.jdbc.queryForMap(
            "SELECT * FROM " + table + " WHERE " + id + "=? AND well_group_id=?",
            summary.get("record_id"),
            wellGroupId);
    Map<String, Object> r = new LinkedHashMap<>();
    r.put("summary", summary);
    r.put("record", raw);
    var snapshots = type.equals("NEXT_CONTROL") || type.equals("TARGET_HIT")
        ? s.jdbc.queryForList(
            "SELECT input_json,config_json AS config_snapshot_json,result_json,create_time AS started_at,finish_time AS finished_at FROM"
                + " drilling_task_run WHERE task_type=? AND execution_id=? AND well_group_id=?",
            type, summary.get("record_id"), wellGroupId)
        : s.jdbc.queryForList(
            "SELECT input_json,config_json AS config_snapshot_json,create_time AS started_at,finish_time AS finished_at FROM"
                + " drilling_task_run WHERE task_type=? AND source_id=? AND well_group_id=?",
            type,
            summary.get("record_id"),
            wellGroupId);
    r.put("snapshot", snapshots.isEmpty() ? null : snapshots.get(0));
    if (type.equals("COLLISION")) {
      r.put(
          "surveys",
          s.jdbc.queryForList(
              "SELECT tw.well_id,w.well_name,w.well_code,b.wellbore_name,b.wellbore_code,tw.survey_version_id,COALESCE(tv.trajectory_version_no,v.version_no) AS version_no,tv.trajectory_kind,tv.wellbore_id,tw.role FROM"
                  + " anti_collision_task_well tw JOIN drilling_trajectory_version v ON"
                  + " v.survey_version_id=tw.survey_version_id LEFT JOIN drilling_trajectory_version tv ON tv.survey_version_id=v.survey_version_id JOIN drilling_well w ON"
                  + " w.well_id=tw.well_id LEFT JOIN drilling_wellbore b ON b.wellbore_id=tv.wellbore_id WHERE tw.task_id=?",
              summary.get("record_id")));
      var riskResults=s.jdbc.queryForList("SELECT * FROM anti_collision_result WHERE task_id=? ORDER BY result_id",summary.get("record_id"));
      r.put("riskResults",riskResults);
      var resultSummary=BusinessCenterSupport.object(raw.get("result_summary_json"));
      raw.put("result_summary_json",com.alibaba.fastjson.JSON.toJSONString(
          com.ruoyi.web.controller.drilling.CollisionTiming.recover(s.jdbc,com.ruoyi.web.controller.drilling.CollisionResultStorage.restore(s.jdbc,resultSummary,riskResults))));
    }
    if (type.equals("REPLANNING"))
    {
      r.put(
          "segments",
          s.jdbc.queryForList(
              "SELECT * FROM trajectory_plan_segment WHERE plan_id=? ORDER BY segment_no",
              summary.get("record_id")));
      r.put(
          "collisionDesign",
          s.jdbc.queryForList(
              "SELECT plan_id AS design_id,plan_id,well_group_id,well_id,current_survey_version_id AS reference_survey_version_id,COALESCE(JSON_UNQUOTE(JSON_EXTRACT(result_json,'$.collision_evaluation.status')),'NO_EVALUATION') AS status,JSON_EXTRACT(result_json,'$.collision_evaluation') AS result_json,create_by,create_time FROM trajectory_plan WHERE plan_id=?",
              summary.get("record_id")));
    }
    if (type.equals("TRAINING")) {
      r.put(
          "dataset",
          s.jdbc.queryForList(
              "SELECT dataset_id,dataset_name,version_no,file_id FROM training_dataset WHERE"
                  + " dataset_id=?",
              raw.get("dataset_id")));
      r.put(
          "template",
          s.jdbc.queryForList(
              "SELECT template_id,template_name,file_id FROM training_template WHERE template_id=?",
              raw.get("template_id")));
    }
    return r;
  }

  @PostMapping("/export")
  @RequiresPermissions("drilling:history:export")
  public ResponseEntity<byte[]> export(
      @RequestParam Long wellGroupId, @RequestBody Map<String, Object> b) {
    List<Map<String, Object>> rows = new ArrayList<>();
    for (String key : BusinessCenterSupport.keys(b)) rows.add(details(s, wellGroupId, key));
    s.logOperation(wellGroupId, "EXPORT", "TASK_HISTORY", null, Map.of("ids", b.get("ids")));
    return BusinessCenterSupport.json(rows, "task-history.json");
  }
}
