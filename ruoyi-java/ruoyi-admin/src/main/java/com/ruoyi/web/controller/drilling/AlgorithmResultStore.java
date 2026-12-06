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
    @org.springframework.beans.factory.annotation.Autowired(required=false) private EngineeringConfigService engineeringConfigs;
    private final CenterTaskSnapshots centerSnapshots;
    private final ThreadLocal<String> actor=new ThreadLocal<>();
    private final ThreadLocal<Boolean> escalateOnly=new ThreadLocal<>();
    @org.springframework.beans.factory.annotation.Autowired(required=false)
    private org.springframework.transaction.PlatformTransactionManager timingManager;

    void completeTimingAfterCommit(Map<String,Object> input,Map<String,Object> output,CollisionTiming.Measurement measurement,Map<String,Object> job){
        Runnable finalize=()->{
            Map<String,Object> timing=measurement.complete();String json=JSON.toJSONString(timing);
            Runnable persist=()->{
                if(output.get("prediction_id")!=null)jdbc.update("UPDATE prediction_task SET result_json=JSON_SET(COALESCE(result_json,'{}'),'$.timing',CAST(? AS JSON)) WHERE prediction_id=? AND field_id=?",json,output.get("prediction_id"),input.get("field_id"));
                else if(output.get("plan_id")!=null)jdbc.update("UPDATE trajectory_plan SET result_json=JSON_SET(COALESCE(result_json,'{}'),'$.timing',CAST(? AS JSON)) WHERE plan_id=? AND field_id=?",json,output.get("plan_id"),input.get("field_id"));
                else jdbc.update("UPDATE anti_collision_task SET result_summary_json=JSON_SET(COALESCE(result_summary_json,'{}'),'$.timing',CAST(? AS JSON)) WHERE task_id=? AND field_id=?",json,output.get("task_id"),input.get("field_id"));
                if(job!=null)jdbc.update("UPDATE drilling_automation_job SET result_json=JSON_SET(COALESCE(result_json,'{}'),'$.timing',CAST(? AS JSON)) WHERE job_id=? AND event_id=?",json,job.get("job_id"),job.get("event_id"));
            };
            var manager=timingManager;
            if(manager==null&&jdbc.getDataSource()!=null)manager=new org.springframework.jdbc.datasource.DataSourceTransactionManager(jdbc.getDataSource());
            if(manager==null)persist.run();
            else {var tx=new org.springframework.transaction.support.TransactionTemplate(manager);tx.setPropagationBehavior(org.springframework.transaction.TransactionDefinition.PROPAGATION_REQUIRES_NEW);tx.executeWithoutResult(s->persist.run());}
        };
        if(org.springframework.transaction.support.TransactionSynchronizationManager.isSynchronizationActive())
            org.springframework.transaction.support.TransactionSynchronizationManager.registerSynchronization(new org.springframework.transaction.support.TransactionSynchronization(){@Override public void afterCommit(){finalize.run();}});
        else finalize.run();
    }
    public AlgorithmResultStore(JdbcTemplate jdbc,CenterTaskSnapshots snapshots){this.jdbc=jdbc;this.centerSnapshots=snapshots;}
    @jakarta.annotation.PostConstruct public void initializeProfileBlocks(){CollisionProfileBlocks.initialize(jdbc);}
    @Transactional public void save(String type,Map<String,Object> input,Map<String,Object> output,String by){
        actor.set(by);escalateOnly.set(Boolean.TRUE.equals(input.get("_escalate_only")));
        try{if("REPLANNING".equals(type))persistPlan(input,output);else persistCollisionNetwork(input,output);}
        finally{actor.remove();escalateOnly.remove();}
    }
    private void persistCollisionNetwork(Map<String, Object> payload, Map<String, Object> result)
    {
        if("COMPLETED".equals(result.get("status"))&&!AutomationInputs.rows(result.get("failed_pairs")).isEmpty())result.put("status","INCOMPLETE");
        long phase=System.nanoTime();var phases=new LinkedHashMap<String,Object>();
        // Copy the trusted gateway context, never an algorithm/client claim.
        result.put("evaluation_context",payload.getOrDefault("evaluation_context",Map.of()));
        CollisionProfileBlocks.store(jdbc,result);
        phases.put("profile_blocks_seconds",(System.nanoTime()-phase)/1e9);phase=System.nanoTime();
        Long fieldId = fieldId(payload);
        Long referenceWellId = requiredLong(payload, "reference_well_id");
        Long referenceSurveyId = requiredLong(payload, "reference_survey_version_id");
        Map<?, ?> errorModel = map(payload.get("error_model"));
        Map<?, ?> thresholds = map(payload.get("thresholds"));
        List<?> neighbors = (List<?>) payload.get("neighbors");
        String evaluationScope = evaluationScope(payload);
        result.put("evaluation_scope", evaluationScope);
        var alarmDefaults=payload.get("_alarm_defaults") instanceof Map<?,?>?SourceRegistryController.obj(payload.get("_alarm_defaults")):engineeringConfigs==null?DrillingAlgorithmDefaults.create():engineeringConfigs.defaults();
        var alarmPolicy=AutomationPolicy.from(alarmDefaults);
        boolean publishSource="DESIGN".equals(evaluationScope)||AutomationPolicy.contains(alarmPolicy,"alarmSources",evaluationScope);
        result.put("alarm_positions",alarmPolicy.get("alarmPositions"));
        String thresholdJson = JSON.toJSONString(Map.of("thresholds",thresholds,"alarm_positions",alarmPolicy.get("alarmPositions")));

        jdbc.update("""
                INSERT INTO anti_collision_task
                    (field_id, reference_well_id, reference_survey_version_id, evaluation_mode,
                     scan_step, sf_k, threshold_json, error_model, status, result_summary_json,
                     create_by, trajectory_scope, finish_time)
                VALUES (?, ?, ?, 'BOTH', ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                """, fieldId, referenceWellId, referenceSurveyId, number(payload.get("step"), 1.0),
                number(errorModel.get("k"), 1.0), JSON.toJSONString(thresholds),
                textOr(errorModel.get("mode"), "ISCWSA"), "COMPLETED".equals(result.get("status"))?"SUCCESS":"INCOMPLETE", JSON.toJSONString(CollisionResultStorage.summary(result)), actor.get(), evaluationScope);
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
        Map<Long, Map<?, ?>> screened = new HashMap<>();
        if (result.get("screened_pairs") instanceof List<?> rows)
            for (Object row : rows)
                if (row instanceof Map<?, ?> value && value.get("neighbor_survey_version_id") != null)
                    screened.put(requiredLongFromValue(value.get("neighbor_survey_version_id")), value);
        var pairRows=new ArrayList<Object[]>();var wellRows=new ArrayList<Object[]>();
        for(Object raw:neighbors) {
            var neighbor=(Map<?,?>)raw;Long neighborWell=requiredLongFromValue(neighbor.get("well_id"));Long version=requiredLongFromValue(neighbor.get("survey_version_id"));
            wellRows.add(new Object[]{taskId,neighborWell,version,"NEIGHBOR"});var scan=evaluated.get(version);if(scan==null)continue;
            String risk=textOr(scan.get("operating_risk_level"),textOr(scan.get("risk_level"),"BLUE")).toUpperCase();
            pairRows.add(new Object[]{taskId,neighborWell,number(scan.get("min_distance"),0.),nullableNumber(scan.get("horizontal_distance")),nullableNumber(scan.get("normal_distance")),nullableNumber(scan.get("reference_md")),nullableNumber(scan.get("neighbor_md")),nullableNumber(scan.get("sf")==null?scan.get("operating_sf"):scan.get("sf")),risk,JSON.toJSONString(CollisionProfileBlocks.persistedPair(scan))});
        }
        insertRows("anti_collision_task_well(task_id,well_id,survey_version_id,role)",wellRows,4);
        insertRows("anti_collision_result(task_id,neighbor_well_id,min_distance,horizontal_distance,normal_distance,reference_md,neighbor_md,sf,risk_level,result_json)",pairRows,10);
        var resultIds=new HashMap<Long,Long>();
        if(!pairRows.isEmpty())for(var row:jdbc.queryForList("SELECT result_id,JSON_UNQUOTE(JSON_EXTRACT(result_json,'$.neighbor_survey_version_id')) AS version FROM anti_collision_result WHERE task_id=?",taskId))resultIds.put(requiredLongFromValue(row.get("version")),requiredLongFromValue(row.get("result_id")));
        // Serialize notification transitions once per reference. Safe pairs
        // with no active alarm need no per-pair locks/queries or writes.
        var activeVersions=new HashSet<Long>();var activeAlarms=new HashMap<Long,Map<String,Object>>();
        if(publishSource&&!Boolean.FALSE.equals(payload.get("_publish_alarms"))&&(!evaluated.isEmpty()||(!Boolean.TRUE.equals(escalateOnly.get())&&!screened.isEmpty()))) {
            Long referenceBore=jdbc.queryForObject("SELECT wellbore_id FROM drilling_trajectory_version WHERE survey_version_id=?",Long.class,referenceSurveyId);
            jdbc.queryForList("SELECT b.wellbore_id FROM drilling_wellbore b JOIN drilling_field_wellbore x ON x.wellbore_id=b.wellbore_id WHERE x.field_id=? ORDER BY b.wellbore_id FOR UPDATE",fieldId);
            String alarmCode="DESIGN".equals(evaluationScope)?"DESIGN_COLLISION_NOTICE":"PREDICTED".equals(evaluationScope)?"PREDICTED_COLLISION":"ANTI_COLLISION_RISK";
            for(var row:jdbc.queryForList("SELECT v.survey_version_id,a.alarm_id,a.current_level,a.alarm_code,a.neighbor_wellbore_id,a.reference_wellbore_id FROM drilling_alarm a JOIN drilling_trajectory_version v ON v.wellbore_id=a.neighbor_wellbore_id AND v.trajectory_kind=a.neighbor_trajectory_kind WHERE a.field_id=? AND a.reference_wellbore_id=? AND a.status IN ('OPEN','ACKNOWLEDGED') AND (a.alarm_code=CASE WHEN ?='ANTI_COLLISION_RISK' AND a.neighbor_trajectory_kind<>'ACTUAL' THEN 'DESIGN_COLLISION_NOTICE' ELSE ? END OR (?='ANTI_COLLISION_RISK' AND a.neighbor_trajectory_kind='ACTUAL' AND a.alarm_code='ANTI_COLLISION_RED')) ORDER BY a.alarm_id DESC",fieldId,referenceBore,alarmCode,alarmCode,alarmCode)){
              Long version=requiredLongFromValue(row.get("survey_version_id"));activeVersions.add(version);activeAlarms.putIfAbsent(version,row);
            }
        }
        phases.put("task_and_pairs_seconds",(System.nanoTime()-phase)/1e9);phase=System.nanoTime();
        for (Object value : neighbors)
        {
            Map<?, ?> neighbor = (Map<?, ?>) value;
            Long neighborWellId = requiredLongFromValue(neighbor.get("well_id"));
            Long neighborSurveyId = requiredLongFromValue(neighbor.get("survey_version_id"));
            Map<?, ?> scan = evaluated.get(neighborSurveyId);
            if (scan == null) {
                Map<?, ?> safeScreen = screened.get(neighborSurveyId);
                if (safeScreen != null && !Boolean.TRUE.equals(escalateOnly.get())
                        && publishSource && !Boolean.FALSE.equals(payload.get("_publish_alarms")) && activeVersions.contains(neighborSurveyId)) {
                    Map<String, Object> evidence = new LinkedHashMap<>();
                    evidence.put("thresholds", thresholds);
                    evidence.put("screening", safeScreen);evidence.put("alarm_positions",alarmPolicy.get("alarmPositions"));evidence.put("alarm_position",AlarmEvaluationRange.selected(alarmPolicy));
                    CollisionAlarmWriter.resolveScreened(
                        jdbc, fieldId, taskId, neighborSurveyId,
                        "DESIGN".equals(evaluationScope)?"DESIGN_COLLISION_NOTICE":"PREDICTED".equals(evaluationScope) ? "PREDICTED_COLLISION" : "ANTI_COLLISION_RISK",
                        JSON.toJSONString(evidence),
                        number(safeScreen.get("lower_bound_distance"), 0.0));
                }
                continue;
            }
            Long resultId = resultIds.get(neighborSurveyId);
            // Future stations must never raise or resolve an actual-survey alarm.
            if (!publishSource || Boolean.FALSE.equals(payload.get("_publish_alarms"))) continue;
            if ("DESIGN".equals(evaluationScope)) {
                if(!"BLUE".equals(scan.get("risk_level"))||activeVersions.contains(neighborSurveyId))
                    persistCollisionAlarm(fieldId,taskId,resultId,referenceWellId,neighborWellId,String.valueOf(scan.get("risk_level")),number(scan.get("min_distance"),0),JSON.toJSONString(Map.of("thresholds",thresholds,"evaluation_scope","DESIGN")),"DESIGN_COLLISION_NOTICE");
            }
            else if ("PREDICTED".equals(evaluationScope)) {
                var audit=AlarmEvaluationRange.futureRisk(payload,scan,alarmDefaults);
                if("BLUE".equals(audit.get("risk_level"))&&!activeVersions.contains(neighborSurveyId))continue;
                persistPredictedAlarm(payload,scan,fieldId,taskId,resultId,referenceWellId,neighborWellId,thresholdJson,alarmDefaults);
            }
            else {
                var measuredAudit=AlarmEvaluationRange.measuredRisk(payload,scan,alarmDefaults);
                if(measuredAudit.isEmpty())continue;
                if("BLUE".equals(measuredAudit.get("risk_level"))&&!activeVersions.contains(neighborSurveyId))continue;
                var evidence=new LinkedHashMap<>(measuredAudit);evidence.put("thresholds",thresholds);
                var active=activeAlarms.get(neighborSurveyId);
                if(active!=null&&Objects.equals(active.get("current_level"),measuredAudit.get("risk_level"))) {
                    // No grade transition: retain the same business alarm and
                    // update its evidence once. New/changed grades still use
                    // the full transition writer and durable notification.
                    if(Boolean.TRUE.equals(escalateOnly.get()))continue;
                    int updated=jdbc.update("UPDATE drilling_alarm SET task_id=?,result_id=?,message=?,rule_snapshot_json=? WHERE alarm_id=? AND status IN ('OPEN','ACKNOWLEDGED')",taskId,resultId,
                        CollisionAlarmWriter.description(String.valueOf(active.get("alarm_code")),number(measuredAudit.get("min_distance"),0)),JSON.toJSONString(evidence),active.get("alarm_id"));
                    if(updated>0)continue;
                }
                persistCollisionAlarm(fieldId,taskId,resultId,referenceWellId,neighborWellId,measuredAudit.get("risk_level").toString(),((Number)measuredAudit.get("min_distance")).doubleValue(),JSON.toJSONString(evidence));
            }
        }
        phases.put("alarms_seconds",(System.nanoTime()-phase)/1e9);CollisionTiming.map(result).put("persistence_breakdown",phases);
    }

    private void insertRows(String table,List<Object[]> rows,int columns) {
        String tuple="("+String.join(",",Collections.nCopies(columns,"?"))+")";
        for(int start=0;start<rows.size();start+=50){var batch=rows.subList(start,Math.min(start+50,rows.size()));var args=new ArrayList<Object>();for(var row:batch)Collections.addAll(args,row);jdbc.update("INSERT INTO "+table+" VALUES "+String.join(",",Collections.nCopies(batch.size(),tuple)),args.toArray());}
    }

    static String evaluationScope(Map<String,Object> payload) {
        // input_versions was bound by the gateway to immutable source versions.
        // A pre-drill design scan must never become the latest actual scan.
        for(Object raw:listOf(payload.get("input_versions")))
            if(raw instanceof Map<?,?> version && "REFERENCE".equals(version.get("role")) && "DESIGN".equals(version.get("trajectory_kind")))return "DESIGN";
        return hasPredictedStations(payload)?"PREDICTED":"ACTUAL";
    }

    static boolean hasPredictedStations(Map<String,Object> payload) {
        for(Object raw:listOf(map(payload.get("reference")).get("stations")))
            if(raw instanceof Map<?,?> row && Set.of("TRAINED_MODEL","PREDICTED_TRAINED_MODEL").contains(String.valueOf(row.get("source"))))return true;
        return false;
    }

    private void persistPredictedAlarm(Map<String, Object> payload, Map<?, ?> scan, Long fieldId,
            Long task, Long resultId, Long well, Long neighbor, String rules,Map<String,Object> defaults)
    {
        var audit=AlarmEvaluationRange.futureRisk(payload,scan,defaults);
        if(audit.isEmpty())return;
        var snapshot=new LinkedHashMap<String,Object>(audit);snapshot.put("thresholds",JSON.parse(rules));snapshot.put("neighbor_well_id",neighbor);
        persistCollisionAlarm(fieldId,task,resultId,well,neighbor,audit.get("risk_level").toString(),
            ((Number)audit.get("min_distance")).doubleValue(),JSON.toJSONString(snapshot),"PREDICTED_COLLISION");
    }

    private void persistCollisionAlarm(Long fieldId, Long taskId, Long resultId,
            Long referenceWellId, Long neighborWellId, String risk, double distance, String thresholdJson)
    {
        persistCollisionAlarm(fieldId,taskId,resultId,referenceWellId,neighborWellId,risk,distance,thresholdJson,"ANTI_COLLISION_RISK");
    }

    private void persistCollisionAlarm(Long fieldId, Long taskId, Long resultId,
            Long referenceWellId, Long neighborWellId, String risk, double distance, String thresholdJson,String alarmCode)
    {
        CollisionAlarmWriter.write(jdbc,fieldId,taskId,resultId,referenceWellId,neighborWellId,
                risk,distance,thresholdJson,alarmCode,actor.get(),Boolean.TRUE.equals(escalateOnly.get()));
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
            if (!List.of("CIRCLE", "SPHERE", "BOX", "POINT", "RECTANGLE", "ELLIPSE").contains(kind))
                throw new IllegalArgumentException("靶区类型无效");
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
        if (!List.of("SUCCESS", "FEASIBLE_NOT_CONVERGED", "TIMEOUT", "INFEASIBLE", "BEST_EFFORT", "FAILED").contains(status))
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
