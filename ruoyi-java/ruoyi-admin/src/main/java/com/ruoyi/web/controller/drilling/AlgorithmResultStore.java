package com.ruoyi.web.controller.drilling;
import com.alibaba.fastjson.JSON;
import java.util.*;
import java.math.BigDecimal;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import com.ruoyi.web.controller.drilling.centers.CenterTaskSnapshots;

/** Shared task persistence, invoked only after manual or worker input binding. */
@Service
public class AlgorithmResultStore {
    private final JdbcTemplate jdbc;
    private final CenterTaskSnapshots centerSnapshots;
    private final ThreadLocal<String> actor=new ThreadLocal<>();
    public AlgorithmResultStore(JdbcTemplate jdbc,CenterTaskSnapshots snapshots){this.jdbc=jdbc;this.centerSnapshots=snapshots;}
    @Transactional public void save(String type,Map<String,Object> input,Map<String,Object> output,String by){
        actor.set(by);
        try{if("REPLANNING".equals(type))persistPlan(input,output);else persistCollisionNetwork(input,output);}
        finally{actor.remove();}
    }
    private void persistCollisionNetwork(Map<String, Object> payload, Map<String, Object> result)
    {
        Long fieldId = fieldId(payload);
        Long referenceWellId = requiredLong(payload, "reference_well_id");
        Long referenceSurveyId = requiredLong(payload, "reference_survey_version_id");
        Map<?, ?> errorModel = map(payload.get("error_model"));
        Map<?, ?> thresholds = map(payload.get("thresholds"));
        List<?> neighbors = (List<?>) payload.get("neighbors");
        jdbc.update("""
                INSERT INTO anti_collision_task
                    (field_id, reference_well_id, reference_survey_version_id, evaluation_mode,
                     scan_step, sf_k, threshold_json, error_model, status, result_summary_json,
                     create_by, finish_time)
                VALUES (?, ?, ?, 'BOTH', ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                """, fieldId, referenceWellId, referenceSurveyId, number(payload.get("step"), 1.0),
                number(errorModel.get("k"), 1.0), JSON.toJSONString(thresholds),
                textOr(errorModel.get("mode"), "ISCWSA"), "COMPLETED".equals(result.get("status"))?"SUCCESS":"INCOMPLETE", JSON.toJSONString(CollisionResultStorage.summary(result)), actor.get());
        Long taskId = jdbc.queryForObject("SELECT LAST_INSERT_ID()", Long.class);
        result.put("task_id", taskId);
        result.put("history_record_key", "COLLISION:" + taskId);
        if (payload.get("_center_execution_id") instanceof Number execution) centerSnapshots.complete(execution.longValue(), "COLLISION", taskId);
        jdbc.update("INSERT INTO anti_collision_task_well(task_id, well_id, survey_version_id, role) VALUES (?, ?, ?, 'REFERENCE')",
                taskId, referenceWellId, referenceSurveyId);

        Map<Long, Map<?, ?>> evaluated = new HashMap<>();
        if (result.get("results") instanceof List<?> rows)
            for (Object row : rows)
                if (row instanceof Map<?, ?> value)
                    evaluated.put(requiredLongFromValue(value.get("neighbor_survey_version_id")), value);
        String thresholdJson = JSON.toJSONString(thresholds);
        for (Object value : neighbors)
        {
            Map<?, ?> neighbor = (Map<?, ?>) value;
            Long neighborWellId = requiredLongFromValue(neighbor.get("well_id"));
            Long neighborSurveyId = requiredLongFromValue(neighbor.get("survey_version_id"));
            jdbc.update("INSERT INTO anti_collision_task_well(task_id, well_id, survey_version_id, role) VALUES (?, ?, ?, 'NEIGHBOR')",
                    taskId, neighborWellId, neighborSurveyId);
            Map<?, ?> scan = evaluated.get(neighborSurveyId);
            if (scan == null) continue;
            String risk = textOr(scan.get("operating_risk_level"), textOr(scan.get("risk_level"), "BLUE")).toUpperCase();
            jdbc.update("""
                    INSERT INTO anti_collision_result
                        (task_id, neighbor_well_id, min_distance, horizontal_distance, normal_distance,
                         reference_md, neighbor_md, sf, risk_level, result_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, taskId, neighborWellId, number(scan.get("min_distance"), 0.0),
                    nullableNumber(scan.get("horizontal_distance")), nullableNumber(scan.get("normal_distance")),
                    nullableNumber(scan.get("reference_md")), nullableNumber(scan.get("neighbor_md")),
                    nullableNumber(scan.get("sf") == null ? scan.get("operating_sf") : scan.get("sf")),
                    risk, JSON.toJSONString(scan));
            Long resultId = jdbc.queryForObject("SELECT LAST_INSERT_ID()", Long.class);
            // Future stations must never raise or resolve an actual-survey alarm.
            if (hasPredictedStations(payload))
                persistPredictedAlarm(payload,scan,fieldId,taskId,resultId,referenceWellId,neighborWellId,thresholdJson);
            else persistCollisionAlarm(fieldId, taskId, resultId, referenceWellId, neighborWellId,
                    risk, number(scan.get("min_distance"), 0.0), thresholdJson);
        }
    }

    static boolean hasPredictedStations(Map<String,Object> payload) {
        for(Object raw:listOf(map(payload.get("reference")).get("stations")))
            if(raw instanceof Map<?,?> row && Set.of("TRAINED_MODEL","PREDICTED_TRAINED_MODEL").contains(String.valueOf(row.get("source"))))return true;
        return false;
    }

    private void persistPredictedAlarm(Map<String, Object> payload, Map<?, ?> scan, Long fieldId,
            Long task, Long resultId, Long well, Long neighbor, String rules)
    {
        Map<?, ?> reference = map(payload.get("reference"));
        double measuredMd = -1;
        double predictedMd = -1;
        // Only the configured model is allowed to create a future-risk alarm.
        // Geometric extrapolation labels from pre-production payloads are not
        // treated as predicted drilling positions.
        Set<String> predictionSources = Set.of("TRAINED_MODEL", "PREDICTED_TRAINED_MODEL");
        for (Object raw : listOf(reference.get("stations")))
        {
            if (!(raw instanceof Map<?, ?> station)) continue;
            double md = number(station.get("md"), -1);
            if (predictionSources.contains(textOr(station.get("source"), "")))
                predictedMd = Math.max(predictedMd, md);
            else measuredMd = Math.max(measuredMd, md);
        }
        if (predictedMd <= measuredMd || measuredMd < 0) return;
        String risk = "BLUE";
        double distance = Double.POSITIVE_INFINITY;
        boolean evaluated = false;
        for (Object raw : listOf(scan.get("profile")))
        {
            if (!(raw instanceof Map<?, ?> row) || number(row.get("md"), -1) <= measuredMd) continue;
            evaluated = true;
            String level = textOr(row.get("operating_risk_level"), textOr(row.get("risk_level"), "BLUE")).toUpperCase();
            if (riskRank(level) > riskRank(risk)) risk = level;
            distance = Math.min(distance, number(row.get("center_distance"), Double.POSITIVE_INFINITY));
        }
        if (!evaluated) return;
        Map<String, Object> snapshot = new LinkedHashMap<>();
        snapshot.put("thresholds", JSON.parse(rules));
        snapshot.put("measured_md", measuredMd);
        snapshot.put("predicted_md", predictedMd);
        snapshot.put("neighbor_well_id", neighbor);
        persistCollisionAlarm(fieldId, task, resultId, well, neighbor, risk,
                Double.isFinite(distance) ? distance : 0, JSON.toJSONString(snapshot), "PREDICTED_COLLISION");
    }

    private void persistCollisionAlarm(Long fieldId, Long taskId, Long resultId,
            Long referenceWellId, Long neighborWellId, String risk, double distance, String thresholdJson)
    {
        persistCollisionAlarm(fieldId,taskId,resultId,referenceWellId,neighborWellId,risk,distance,thresholdJson,"ANTI_COLLISION_RISK");
    }

    private void persistCollisionAlarm(Long fieldId, Long taskId, Long resultId,
            Long referenceWellId, Long neighborWellId, String risk, double distance, String thresholdJson,String alarmCode)
    {
        // Serialize scans for this pair, including the first scan where no alarm row exists yet.
        long firstWell = Math.min(referenceWellId, neighborWellId);
        long secondWell = Math.max(referenceWellId, neighborWellId);
        jdbc.queryForList("SELECT well_id FROM drilling_well WHERE well_id IN (?, ?) ORDER BY well_id FOR UPDATE",
                Long.class, firstWell, secondWell);

        List<Map<String, Object>> latestRows = jdbc.queryForList("""
                SELECT a.alarm_id, a.current_level, a.status
                  FROM drilling_alarm a
                  JOIN anti_collision_task_well r ON r.task_id=a.task_id AND r.role='REFERENCE'
                  JOIN anti_collision_result n ON n.result_id=a.result_id
                 WHERE a.field_id=? AND ((?='ANTI_COLLISION_RISK' AND a.alarm_code IN ('ANTI_COLLISION_RISK','ANTI_COLLISION_RED')) OR a.alarm_code=?)
                   AND ((r.well_id=? AND n.neighbor_well_id=?) OR (r.well_id=? AND n.neighbor_well_id=?))
                 ORDER BY a.alarm_id DESC LIMIT 1 FOR UPDATE
                """, fieldId, alarmCode, alarmCode, referenceWellId, neighborWellId, neighborWellId, referenceWellId);
        List<Map<String, Object>> activeRows = jdbc.queryForList("""
                SELECT a.alarm_id, a.current_level, a.status
                  FROM drilling_alarm a
                  JOIN anti_collision_task_well r ON r.task_id=a.task_id AND r.role='REFERENCE'
                  JOIN anti_collision_result n ON n.result_id=a.result_id
                 WHERE a.field_id=? AND ((?='ANTI_COLLISION_RISK' AND a.alarm_code IN ('ANTI_COLLISION_RISK','ANTI_COLLISION_RED')) OR a.alarm_code=?)
                   AND a.status IN ('OPEN', 'ACKNOWLEDGED')
                   AND ((r.well_id=? AND n.neighbor_well_id=?) OR (r.well_id=? AND n.neighbor_well_id=?))
                 ORDER BY a.alarm_id DESC LIMIT 1 FOR UPDATE
                """, fieldId, alarmCode, alarmCode, referenceWellId, neighborWellId, neighborWellId, referenceWellId);
        Map<String, Object> latest = latestRows.isEmpty() ? null : latestRows.get(0);
        Map<String, Object> active = activeRows.isEmpty() ? null : activeRows.get(0);
        String previous = latest == null ? null : String.valueOf(latest.get("current_level"));
        String message = (alarmCode.equals("PREDICTED_COLLISION")?"预测井段与邻井最近中心距 ":"正钻井与邻井最近中心距 ") + distance + " m";

        if ("BLUE".equals(risk))
        {
            if (active != null)
            {
                jdbc.update("""
                        UPDATE drilling_alarm
                           SET previous_level=current_level, current_level='BLUE', status='RESOLVED',
                               task_id=?, result_id=?, well_id=?, message=?, resolved_by='system',
                               resolved_at=CURRENT_TIMESTAMP
                         WHERE alarm_id=?
                        """, taskId, resultId, referenceWellId, message + "；风险已解除", active.get("alarm_id"));
            }
            return;
        }

        if (active != null && risk.equalsIgnoreCase(String.valueOf(active.get("current_level"))))
        {
            // Repeated scans refresh the evidence but do not reopen an acknowledged alarm.
            jdbc.update("""
                    UPDATE drilling_alarm SET task_id=?, result_id=?, well_id=?, message=?, rule_snapshot_json=?
                     WHERE alarm_id=?
                    """, taskId, resultId, referenceWellId, message, thresholdJson, active.get("alarm_id"));
            return;
        }

        if (active != null)
        {
            jdbc.update("""
                    UPDATE drilling_alarm SET status='RESOLVED', resolved_by='system',
                           resolved_at=CURRENT_TIMESTAMP
                     WHERE alarm_id=?
                    """, active.get("alarm_id"));
            previous = String.valueOf(active.get("current_level"));
        }

        jdbc.update("""
                INSERT INTO drilling_alarm
                    (field_id, task_id, result_id, well_id, alarm_code, previous_level,
                     current_level, status, message, rule_snapshot_json, create_by)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'OPEN', ?, ?, ?)
                """, fieldId, taskId, resultId, referenceWellId, alarmCode, previous, risk,
                message, thresholdJson, actor.get());
    }

    private void persistPlan(Map<String, Object> payload, Map<String, Object> result)
    {
        Long fieldId = fieldId(payload);
        Long wellId = requiredLong(payload, "well_id");
        Long surveyId = requiredLong(payload, "current_survey_version_id");
        Long targetId = optionalLong(payload.get("target_id"));
        Map<?, ?> target = map(payload.get("target"));
        if (targetId == null)
        {
            String kind = textOr(target.get("kind"), "POINT").toUpperCase();
            if (!List.of("POINT", "RECTANGLE", "ELLIPSE").contains(kind))
                throw new IllegalArgumentException("target kind must be POINT, RECTANGLE or ELLIPSE");
            Map<String, Object> tolerance = new LinkedHashMap<>();
            for (String key : List.of("tolerance_north", "tolerance_east", "tolerance_tvd",
                    "shape_north", "shape_east", "shape_tvd"))
                if (target.get(key) != null) tolerance.put(key, target.get(key));
            jdbc.update("""
                    INSERT INTO drilling_target
                        (field_id, target_name, target_type, geometry_json, tolerance_json, create_by)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """, fieldId, "规划请求-" + java.util.UUID.randomUUID().toString().substring(0, 8),
                    kind, JSON.toJSONString(target), JSON.toJSONString(tolerance), actor.get());
            targetId = jdbc.queryForObject("SELECT LAST_INSERT_ID()", Long.class);
        }

        String status = textOr(result.get("status"), "BEST_EFFORT").toUpperCase();
        // The native worker reports a feasible incumbent separately from
        // solver convergence, and reports a configured patience stop as
        // TIMEOUT. Both are valid terminal planning records and must remain
        // visible to the operator instead of becoming a gateway error.
        if (!List.of("SUCCESS", "FEASIBLE_NOT_CONVERGED", "TIMEOUT", "INFEASIBLE", "BEST_EFFORT").contains(status))
            throw new IllegalArgumentException("algorithm returned an unsupported planning status: " + status);
        String solver = textOr(payload.get("solver"), "SLSQP").toUpperCase();
        jdbc.update("""
                INSERT INTO trajectory_plan
                    (field_id, well_id, current_survey_version_id, target_id, solver,
                     constraint_json, objective_value, terminal_error, status, result_json, create_by, finish_time)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                """, fieldId, wellId, surveyId, targetId, solver,
                JSON.toJSONString(planConstraintSnapshot(payload)), nullableNumber(result.get("total_length")),
                nullableNumber(result.get("target_error")), status, JSON.toJSONString(result),
                actor.get());
        Long planId = jdbc.queryForObject("SELECT LAST_INSERT_ID()", Long.class);
        result.put("plan_id", planId);
        result.put("history_record_key", "REPLANNING:" + planId);
        if (payload.get("_center_execution_id") instanceof Number execution) centerSnapshots.complete(execution.longValue(), "REPLANNING", planId);
        persistPlanCollisionDesign(fieldId, wellId, surveyId, planId, result);
        Object segmentValue = result.get("segments");
        if (!(segmentValue instanceof List<?> segments)) return;
        List<?> trajectory = result.get("trajectory") instanceof List<?> points ? points : List.of();
        for (Object item : segments)
        {
            if (!(item instanceof Map<?, ?> segment)) continue;
            int segmentNo = (int) number(segment.get("segment_no"), 0);
            // Dense output contains many rows per segment; array indices are
            // not segment numbers. Bind persisted endpoints by their true MD.
            double startMd=number(segment.get("start_md"),Double.NaN),endMd=number(segment.get("end_md"),Double.NaN);
            Map<?,?> start=Map.of(),end=Map.of();
            double sd=Double.POSITIVE_INFINITY,ed=Double.POSITIVE_INFINITY;
            for(Object point:trajectory) {
                Map<?,?> row=map(point);double md=number(row.get("md"),Double.NaN);
                if(Math.abs(md-startMd)<sd){sd=Math.abs(md-startMd);start=row;}
                if(Math.abs(md-endMd)<ed){ed=Math.abs(md-endMd);end=row;}
            }
            jdbc.update("""
                    INSERT INTO trajectory_plan_segment
                        (plan_id, segment_no, segment_length, curvature, toolface, start_md, end_md,
                         start_north, start_east, start_tvd, end_north, end_east, end_tvd, dogleg, sliding_ratio)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, planId, segmentNo, number(segment.get("segment_length"), 0.0),
                    number(segment.get("curvature"),number(segment.get("curvature_signed_rad_per_m"), number(segment.get("curvature_rad_per_m"), 0.0))),
                    number(segment.get("toolface_deg"), 0.0), nullableNumber(segment.get("start_md")),
                    nullableNumber(segment.get("end_md")), nullableNumber(start.get("north")),
                    nullableNumber(start.get("east")), nullableNumber(start.get("tvd")),
                    nullableNumber(end.get("north")), nullableNumber(end.get("east")), nullableNumber(end.get("tvd")),
                    nullableNumber(segment.get("dogleg_deg_per_30m")), nullableNumber(segment.get("sliding_ratio")));
        }
    }

    private void persistPlanCollisionDesign(Long fieldId, Long wellId, Long surveyId,
                                            Long planId, Map<String, Object> result)
    {
        Map<String, Object> collision = new LinkedHashMap<>();
        if (result.get("collision_evaluation") instanceof Map<?, ?> raw)
            raw.forEach((key, value) -> collision.put(String.valueOf(key), value));
        String status = collision.isEmpty()
                ? "NO_EVALUATION"
                : textOr(collision.get("operational_risk_level"),
                    textOr(collision.get("status"), "COMPLETED")).toUpperCase();
        jdbc.update("""
                INSERT INTO trajectory_plan_collision_design
                    (plan_id, field_id, well_id, reference_survey_version_id, status,
                     result_json, create_by)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """, planId, fieldId, wellId, surveyId, status,
                JSON.toJSONString(collision), actor.get());
    }

    private Map<String,Object> planConstraintSnapshot(Map<String,Object> payload)
    {
        Map<String,Object> out = new LinkedHashMap<>();
        if (payload == null) return out;
        for (Map.Entry<String,Object> entry : payload.entrySet())
        {
            String key = entry.getKey();
            if (Set.of("history", "obstacles", "neighbors", "reference", "neighbor").contains(key)) continue;
            if ("input_versions".equals(key) && entry.getValue() instanceof List<?> versions)
            {
                List<Map<String,Object>> compact = new ArrayList<>();
                for (Object item : versions)
                {
                    if (!(item instanceof Map<?,?> row)) continue;
                    Map<String,Object> v = new LinkedHashMap<>();
                    for (String field : List.of("role", "wellbore_id", "survey_version_id", "trajectory_kind", "uncertainty"))
                        if (row.get(field) != null) v.put(field, row.get(field));
                    compact.add(v);
                }
                out.put(key, compact);
            }
            else out.put(key, entry.getValue());
        }
        out.put("snapshot_kind", "VERSION_REFERENCES");
        return out;
    }

    private static int riskRank(String level)
    {
        return switch (String.valueOf(level).toUpperCase()) { case "RED" -> 3; case "ORANGE" -> 2; case "YELLOW" -> 1; default -> 0; };
    }

    private static List<?> listOf(Object value) { return value instanceof List<?> list ? list : List.of(); }

    private static Map<String, Object> stringMap(Map<?, ?> source)
    {
        Map<String, Object> target = new LinkedHashMap<>(); source.forEach((key, value) -> target.put(String.valueOf(key), value)); return target;
    }

    private static Long fieldId(Map<String, Object> payload)
    {
        Object raw = payload.get("field_id");
        if (raw == null) raw = payload.get("fieldId");
        if (raw == null) throw new IllegalArgumentException("field_id is required");
        try { return raw instanceof Number n ? n.longValue() : Long.valueOf(String.valueOf(raw)); }
        catch (NumberFormatException ex) { throw new IllegalArgumentException("field_id must be an integer"); }
    }

    private static Long requiredLong(Map<String, Object> payload, String key)
    {
        Long value = optionalLong(payload.get(key));
        if (value == null || value <= 0) throw new IllegalArgumentException(key + " is required and must be positive");
        return value;
    }

    private static Long requiredLongFromValue(Object value)
    {
        Long parsed = optionalLong(value);
        if (parsed == null || parsed <= 0) throw new IllegalArgumentException("event well_id must be a positive numeric well id");
        return parsed;
    }

    private static Long optionalLong(Object value)
    {
        if (value == null || String.valueOf(value).isBlank()) return null;
        try
        {
            BigDecimal decimal = value instanceof BigDecimal b ? b : new BigDecimal(String.valueOf(value));
            if (decimal.stripTrailingZeros().scale() > 0
                    || decimal.compareTo(BigDecimal.valueOf(Long.MIN_VALUE)) < 0
                    || decimal.compareTo(BigDecimal.valueOf(Long.MAX_VALUE)) > 0)
                throw new IllegalArgumentException("numeric identifier must be an integer");
            return decimal.longValueExact();
        }
        catch (NumberFormatException | ArithmeticException ex)
        {
            throw new IllegalArgumentException("numeric identifier is invalid");
        }
    }

    private static String textOr(Object value, String fallback)
    {
        return value == null || String.valueOf(value).isBlank() ? fallback : String.valueOf(value);
    }

    private static Object value(Map<?, ?> map, String key, Object fallback)
    {
        return map.get(key) == null ? fallback : map.get(key);
    }

    private static double number(Object value, double fallback)
    {
        if (value == null) return fallback;
        try { return value instanceof Number n ? n.doubleValue() : Double.parseDouble(String.valueOf(value)); }
        catch (NumberFormatException ex) { throw new IllegalArgumentException("numeric algorithm value is invalid"); }
    }

    private static Double nullableNumber(Object value)
    {
        return value == null ? null : number(value, 0.0);
    }

    private static Map<?, ?> map(Object value)
    {
        return value instanceof Map<?, ?> result ? result : Map.of();
    }
}
