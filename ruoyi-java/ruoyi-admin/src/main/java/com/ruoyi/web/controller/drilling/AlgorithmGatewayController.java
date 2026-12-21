package com.ruoyi.web.controller.drilling;

import java.io.IOException;
import java.io.ByteArrayOutputStream;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.sql.Timestamp;
import java.time.Duration;
import java.time.Instant;
import java.time.LocalDateTime;
import java.time.OffsetDateTime;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.TreeMap;
import java.util.Comparator;
import java.util.Set;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Collections;
import java.util.Objects;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.bind.annotation.RequestPart;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;
import org.apache.shiro.authz.annotation.RequiresAuthentication;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.transaction.annotation.Transactional;
import com.alibaba.fastjson.JSON;
import com.ruoyi.common.utils.ShiroUtils;
import jakarta.servlet.http.HttpServletRequest;

/**
 * Java 业务层的算法服务网关。
 *
 * Java 负责认证、井场数据权限和操作记录；轨迹计算与训练进程始终留在 FastAPI。
 * Nginx 可以直接转发 /api/algorithm，在需要统一鉴权的部署中则使用此网关。
 */
@RestController
@RequestMapping("/api/algorithm")
@RequiresAuthentication
public class AlgorithmGatewayController
{
    @org.springframework.beans.factory.annotation.Autowired private AlgorithmResultStore resultStore;
    private final HttpClient httpClient = HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1).connectTimeout(Duration.ofSeconds(5)).build();
    private final JdbcTemplate jdbc;
    @org.springframework.beans.factory.annotation.Autowired private TrajectoryVersionSupport trajectoryVersions;
    @org.springframework.beans.factory.annotation.Autowired private EngineeringLibraryService engineeringLibrary;
    private final TransactionTemplate transactions;
    @org.springframework.beans.factory.annotation.Autowired private com.ruoyi.web.controller.drilling.centers.TaskRunStore centerSnapshots;
    @org.springframework.beans.factory.annotation.Autowired private com.ruoyi.web.controller.drilling.centers.BusinessEventService businessEvents;
    @org.springframework.beans.factory.annotation.Autowired private ReplanningProcessing replanningProcessing;

    public AlgorithmGatewayController(JdbcTemplate jdbc, PlatformTransactionManager transactionManager)
    {
        this.jdbc = jdbc;
        this.transactions = new TransactionTemplate(transactionManager);
    }

    @Value("${drilling.algorithm.url:http://localhost:8000}")
    private String algorithmUrl;

    @org.springframework.beans.factory.annotation.Autowired private NativeEngineSupport nativeEngine;
    @org.springframework.beans.factory.annotation.Autowired private TrajectoryInputSupport trajectoryInputs;
    @org.springframework.beans.factory.annotation.Autowired private PredictionAssessmentSupport predictionAssessment;

    @GetMapping("/**")
    public ResponseEntity<byte[]> get(HttpServletRequest request, @RequestHeader(value = "Authorization", required = false) String authorization)
            throws IOException, InterruptedException
    {
        return forward(request, "GET", null, authorization);
    }

    @GetMapping("/anti-collision/tasks")
    @RequiresAuthentication
    public List<Map<String, Object>> collisionTasks(@RequestParam Long wellGroupId)
    {
        ShiroUtils.getSubject().checkPermission("drilling:wellGroup:view");
        requireWellGroupAccess(wellGroupId);
        return jdbc.queryForList("""
                SELECT task_id, well_group_id, reference_well_id, reference_survey_version_id,
                       evaluation_mode, scan_step, sf_k, threshold_json, error_model, status,
                       result_summary_json, create_by, create_time, finish_time
                  FROM anti_collision_task WHERE well_group_id=? ORDER BY task_id DESC
                """, wellGroupId);
    }

    @GetMapping("/anti-collision/alarms")
    public List<Map<String, Object>> collisionAlarms(@RequestParam Long wellGroupId,
            @RequestParam(required = false) String status)
    {
        ShiroUtils.getSubject().checkPermission("drilling:alarm:list");
        requireWellGroupAccess(wellGroupId);
        String normalizedStatus = status == null || status.isBlank() ? "ALL" : status.trim().toUpperCase();
        if (!List.of("ALL", "ACTIVE", "OPEN", "ACKNOWLEDGED", "RESOLVED").contains(normalizedStatus))
            throw new IllegalArgumentException("status must be ALL, ACTIVE, OPEN, ACKNOWLEDGED or RESOLVED");
        String statusClause = switch (normalizedStatus)
        {
            case "ACTIVE" -> " AND a.status IN ('OPEN', 'ACKNOWLEDGED')";
            case "ALL" -> "";
            default -> " AND a.status=?";
        };
        String sql = """
                SELECT a.alarm_id, a.well_group_id, a.task_id, a.result_id, a.well_id,
                       a.alarm_code, a.previous_level, a.current_level, a.status, a.message,
                       a.acknowledged_by, a.acknowledged_at, a.resolved_by, a.resolved_at,
                       a.rule_snapshot_json, a.create_by, a.create_time,
                       ref.well_code AS reference_well_code, neighbor.well_code AS neighbor_well_code,
                       COALESCE(r.min_distance, %s) AS min_distance,
                       COALESCE(r.sf, %s) AS sf,
                       COALESCE(r.reference_md, %s) AS reference_md,
                       COALESCE(r.neighbor_md, %s) AS neighbor_md
                  FROM drilling_alarm a
                  LEFT JOIN anti_collision_result r ON r.result_id=a.result_id
                  LEFT JOIN drilling_well ref ON ref.well_id=a.well_id
                  LEFT JOIN drilling_well neighbor ON neighbor.well_id=COALESCE(r.neighbor_well_id, %s)
                 WHERE a.well_group_id=? AND a.alarm_code IN ('ANTI_COLLISION_RISK', 'ANTI_COLLISION_RED')
                """.formatted(CollisionAlarmEvidenceSql.MIN_DISTANCE, CollisionAlarmEvidenceSql.SF,
                        CollisionAlarmEvidenceSql.REFERENCE_MD, CollisionAlarmEvidenceSql.NEIGHBOR_MD,
                        CollisionAlarmEvidenceSql.NEIGHBOR_WELL_ID) + statusClause + " ORDER BY a.create_time DESC, a.alarm_id DESC LIMIT 500";
        return "ALL".equals(normalizedStatus) || "ACTIVE".equals(normalizedStatus)
                ? jdbc.queryForList(sql, wellGroupId) : jdbc.queryForList(sql, wellGroupId, normalizedStatus);
    }

    @PostMapping("/anti-collision/alarms/{alarmId}/acknowledge")
    @Transactional
    public Map<String, Object> acknowledgeCollisionAlarm(@PathVariable Long alarmId)
    {
        ShiroUtils.getSubject().checkPermission("drilling:alarm:ack");
        Map<String, Object> alarm = lockCollisionAlarm(alarmId);
        Long wellGroupId = ((Number) alarm.get("well_group_id")).longValue();
        requireWellGroupRole(wellGroupId, "OWNER", "ENGINEER");
        String status = String.valueOf(alarm.get("status"));
        if ("OPEN".equals(status))
        {
            jdbc.update("""
                    UPDATE drilling_alarm SET status='ACKNOWLEDGED', acknowledged_by=?,
                           acknowledged_at=CURRENT_TIMESTAMP WHERE alarm_id=? AND status='OPEN'
                    """, ShiroUtils.getLoginName(), alarmId);
            writeAlarmAudit(wellGroupId, alarmId, "ACKNOWLEDGE", "OPEN", "ACKNOWLEDGED");
            status = "ACKNOWLEDGED";
        }
        else if (!"ACKNOWLEDGED".equals(status))
            throw new IllegalArgumentException("only an open collision alarm can be acknowledged");
        return Map.of("alarm_id", alarmId, "status", status);
    }

    @PostMapping("/anti-collision/alarms/{alarmId}/resolve")
    @Transactional
    public Map<String, Object> resolveCollisionAlarm(@PathVariable Long alarmId)
    {
        ShiroUtils.getSubject().checkPermission("drilling:alarm:resolve");
        Map<String, Object> alarm = lockCollisionAlarm(alarmId);
        Long wellGroupId = ((Number) alarm.get("well_group_id")).longValue();
        requireWellGroupRole(wellGroupId, "OWNER", "ENGINEER");
        String status = String.valueOf(alarm.get("status"));
        if ("OPEN".equals(status) || "ACKNOWLEDGED".equals(status))
        {
            jdbc.update("""
                    UPDATE drilling_alarm SET status='RESOLVED', resolved_by=?,
                           resolved_at=CURRENT_TIMESTAMP WHERE alarm_id=? AND status IN ('OPEN', 'ACKNOWLEDGED')
                    """, ShiroUtils.getLoginName(), alarmId);
            writeAlarmAudit(wellGroupId, alarmId, "RESOLVE", status, "RESOLVED");
            status = "RESOLVED";
        }
        return Map.of("alarm_id", alarmId, "status", status);
    }

    private Map<String, Object> lockCollisionAlarm(Long alarmId)
    {
        if (alarmId == null || alarmId <= 0) throw new IllegalArgumentException("alarm_id must be positive");
        List<Map<String, Object>> rows = jdbc.queryForList(
                "SELECT alarm_id, well_group_id, status FROM drilling_alarm WHERE alarm_id=? FOR UPDATE", alarmId);
        if (rows.isEmpty()) throw new IllegalArgumentException("collision alarm was not found");
        return rows.get(0);
    }

    private void writeAlarmAudit(Long wellGroupId, Long alarmId, String action, String from, String to)
    {
        jdbc.update("""
                INSERT INTO drilling_operation_log
                    (well_group_id, user_id, action, resource_type, resource_id, detail_json)
                VALUES (?, ?, ?, 'DRILLING_ALARM', ?, ?)
                """, wellGroupId, ShiroUtils.getUserId(), action, String.valueOf(alarmId),
                JSON.toJSONString(Map.of("from", from, "to", to)));
    }

    @GetMapping("/trajectory-plan/tasks")
    @RequiresAuthentication
    public List<Map<String, Object>> planningTasks(@RequestParam Long wellGroupId,
            @RequestParam(defaultValue="1") int pageNum,
            @RequestParam(defaultValue="20") int pageSize)
    {
        ShiroUtils.getSubject().checkPermission("drilling:wellGroup:view");
        requireWellGroupAccess(wellGroupId);
        if(pageNum<1 || pageNum>1000000 || pageSize<1 || pageSize>100)
            throw new IllegalArgumentException("任务页码必须为正数，每页数量须为1～100");
        // Sort only compact IDs. MySQL filesort over whole trajectory JSON
        // can exhaust sort_buffer even when the field has just a few plans.
        var ids=jdbc.queryForList("SELECT plan_id FROM trajectory_plan WHERE well_group_id=? ORDER BY plan_id DESC LIMIT ? OFFSET ?",
                Long.class,wellGroupId,pageSize,(long)(pageNum-1)*pageSize);
        if(ids.isEmpty())return List.of();
        var args=new ArrayList<Object>();args.add(wellGroupId);args.addAll(ids);
        var rows=jdbc.queryForList("""
                SELECT plan_id, well_group_id, well_id, current_survey_version_id, target_id,
                       solver, constraint_json, objective_value, terminal_error,
                       status, result_json, create_by, create_time, finish_time
                  FROM trajectory_plan WHERE well_group_id=? AND plan_id IN (
                """+String.join(",",java.util.Collections.nCopies(ids.size(),"?"))+")", args.toArray());
        rows.sort(Comparator.comparingLong((Map<String,Object> row)->((Number)row.get("plan_id")).longValue()).reversed());
        return rows;
    }

    /**
     * Persist accepted live stations as a new immutable survey version. Raw
     * events are first recorded as PENDING so a FastAPI restart or a failed
     * calculation can be recovered by replaying the same source stream.
     */
    @PostMapping("/realtime/ingest")
    public ResponseEntity<byte[]> ingestRealtime(HttpServletRequest request,
            @RequestBody(required = false) byte[] body,
            @RequestHeader(value = "Authorization", required = false) String authorization)
            throws IOException, InterruptedException
    {
        Map<String, Object> payload = parseJsonBody(body);
        authorizePath("/realtime/ingest", "POST", body, null);
        return ingestRealtimePayload(payload, outbound -> forward(request, "POST", outbound, authorization), ShiroUtils.getLoginName());
    }

    @FunctionalInterface
    private interface RealtimeSender { ResponseEntity<byte[]> send(byte[] body) throws IOException, InterruptedException; }

    private record RealtimeInputCounts(int invalid, int duplicates, int late, int alignmentSamples, double timestampSkewMs) {}

    /** Internal connector worker entry; callers enforce connector/wellGroupId authorization first. */
    public Map<String,Object> ingestConnectorBatch(Map<String,Object> payload, String actor) throws IOException, InterruptedException {
        ResponseEntity<byte[]> response=ingestRealtimePayload(payload, outbound -> {
            HttpRequest call=com.ruoyi.web.controller.drilling.AlgorithmServiceAuth.request(URI.create(nativeEngine==null?algorithmBaseUrl()+"/realtime/ingest":nativeEngine.endpoint("/realtime/ingest")))
                .timeout(Duration.ofSeconds(30)).header("Content-Type","application/json")
                .POST(HttpRequest.BodyPublishers.ofByteArray(outbound)).build();
            HttpResponse<byte[]> answer=httpClient.send(call,HttpResponse.BodyHandlers.ofByteArray());
            return ResponseEntity.status(answer.statusCode()).body(answer.body());
        }, actor);
        if(!response.getStatusCode().is2xxSuccessful())throw new IOException("realtime normalization failed");
        return parseJsonBody(response.getBody());
    }

    public Map<String,Object> ingestConnectorBatch(Map<String,Object> payload,String actor,long receivedAt) throws IOException,InterruptedException {
        try(var scope=CollisionTiming.received(receivedAt>0?receivedAt:System.currentTimeMillis(),receivedAt>0?"CONNECTOR_RECEIVE":"GATEWAY_RECEIVE")){return ingestConnectorBatch(payload,actor);}
    }

    private ResponseEntity<byte[]> ingestRealtimePayload(Map<String,Object> supplied, RealtimeSender sender, String actor)
        throws IOException, InterruptedException {
        // Connector batches may be immutable maps. Resolve the authenticated
        // wellbore on an owned copy without changing the caller's request.
        Map<String,Object> payload = new LinkedHashMap<>(supplied);
        try(var timingScope=CollisionTiming.gatewayReceived()){
        long ingestionStarted=System.nanoTime();
        Long wellGroupId = wellGroupId(payload);
        Long wellId = requiredLong(payload, "well_id");
        Long requestedBore=optionalLong(payload.get("wellbore_id"));
        if(requestedBore!=null&&requestedBore<=0)requestedBore=null;
        final Long boreId;
        if(requestedBore==null){
            List<Long> available=jdbc.queryForList("SELECT b.wellbore_id FROM drilling_well_group_wellbore x JOIN drilling_wellbore b ON b.wellbore_id=x.wellbore_id WHERE x.well_group_id=? AND b.well_id=?",Long.class,wellGroupId,wellId);
            if(available.size()!=1)throw new IllegalArgumentException("实时接入必须明确 wellbore_id；当前井场可接入井眼数为 "+available.size());
            boreId=available.get(0);
        }else boreId=requestedBore;
        if(boreId!=null) {
            Integer bound=jdbc.queryForObject("SELECT COUNT(*) FROM drilling_well_group_wellbore x JOIN drilling_wellbore b ON b.wellbore_id=x.wellbore_id WHERE x.well_group_id=? AND b.well_id=? AND b.wellbore_id=?",Integer.class,wellGroupId,wellId,boreId);
            if(bound==null||bound!=1)throw new IllegalArgumentException("实时接入必须绑定当前井场下的井眼");
        }
        String source = textOr(payload.get("source"), "").trim();
        if (source.isEmpty()) throw new IllegalArgumentException("source is required");
        if(boreId!=null)source += ":wellbore:"+boreId;
        if (source.length() > 255) throw new IllegalArgumentException("source must be at most 255 characters");
        payload.put("wellbore_id",boreId);
        final String streamSource=source;
        RealtimeInputCounts inputCounts = transactions.execute(tx -> {requireConnectorLease(payload,wellGroupId);return persistRealtimeInputs(payload, wellGroupId, wellId, streamSource);});

        List<Map<String, Object>> pendingEvents = jdbc.queryForList("""
                SELECT raw_event_json FROM drilling_realtime_ingest_event
                 WHERE well_group_id=? AND well_id=? AND source_name=? AND status='PENDING'
                 ORDER BY event_id
                """, wellGroupId, wellId, source);
        List<Map<String, Object>> events = new ArrayList<>();
        for (Map<String, Object> row : pendingEvents)
            events.add(JSON.parseObject(jsonText(row.get("raw_event_json")), Map.class));

        Map<String, Object> outbound = new LinkedHashMap<>(payload);
        outbound.remove("wellbore_id");
        outbound.remove("_connector_lease");
        outbound.put("source",source);
        outbound.put("events", events);
        // The inbox is the durable source of truth.  Ask FastAPI to replay
        // this complete pending batch with a fresh ordering window so a
        // previous request that buffered only part of the batch cannot make
        // a retry look like a duplicate forever.
        outbound.put("replay", true);
        outbound.put("flush", true);
        byte[] outboundBody = JSON.toJSONBytes(outbound);
        long normalizerStarted=System.nanoTime();
        ResponseEntity<byte[]> response = sender.send(outboundBody);
        long normalizerFinished=System.nanoTime();
        if (!response.getStatusCode().is2xxSuccessful()) return response;

        Map<String, Object> result = parseJsonBody(response.getBody());
        markRealtimeRejectedEvents(result, wellGroupId, wellId, source, events);
        if(result.get("missing") instanceof List<?> gaps)for(Object item:gaps){var gap=stringMap((Map<?,?>)item);realtimeIssue(wellGroupId,wellId,boreId,"MISSING","MISSING:"+source+":"+JSON.toJSONString(gap),gap,"数据序号缺项："+gap.get("from_sequence")+"～"+gap.get("to_sequence"),"缺失序号已自动标注并登记待回补范围；未伪造或插值生成缺失测点");}
        List<Map<String, Object>> accepted = realtimeEvents(result);
        markRealtimeEventsReady(wellGroupId, wellId, source, accepted);
        accepted.addAll(loadRealtimeReadyEvents(wellGroupId, wellId, source));
        List<Map<String, Object>> eventsToCommit = uniqueRealtimeEvents(accepted, source, wellId);
        long persistenceStarted=System.nanoTime();
        Long committedVersion = eventsToCommit.isEmpty() ? null : transactions.execute(status -> {
                requireConnectorLease(payload,wellGroupId);
                return persistRealtimeSurvey(wellGroupId, wellId, boreId, streamSource, eventsToCommit, actor);
        });
        result.put("timings",Map.of("gateway_validation_and_inbox_ms",(normalizerStarted-ingestionStarted)/1_000_000.0,"normalization_roundtrip_ms",(normalizerFinished-normalizerStarted)/1_000_000.0,"deduplication_ms",(persistenceStarted-normalizerFinished)/1_000_000.0,"version_transaction_commit_ms",(System.nanoTime()-persistenceStarted)/1_000_000.0,"gateway_total_ms",(System.nanoTime()-ingestionStarted)/1_000_000.0));
        result.put("duplicate_events", number(result.get("duplicates"), 0.0) + inputCounts.duplicates());
        result.put("gateway_invalid_count", inputCounts.invalid());
        result.put("gateway_out_of_order_count",inputCounts.late());
        result.put("timestamp_alignment_samples",realtimeCount(result.get("timestamp_alignment_samples"))+inputCounts.alignmentSamples());
        if(inputCounts.alignmentSamples()>0)result.put("timestamp_skew_ms",Math.max(number(result.get("timestamp_skew_ms"),0),inputCounts.timestampSkewMs()));
        result.put("persisted_survey_version_id", committedVersion);
        result.put("persistence_status", accepted.isEmpty() ? "BUFFERED" :
                committedVersion == null ? "NO_NEW_STATIONS" : "COMMITTED");
        byte[] resultBytes=JSON.toJSONBytes(result);
        HttpHeaders resultHeaders=new HttpHeaders();resultHeaders.putAll(response.getHeaders());resultHeaders.setContentLength(resultBytes.length);
        return ResponseEntity.status(response.getStatusCode()).headers(resultHeaders).body(resultBytes);
        }
    }

    private void requireConnectorLease(Map<String,Object> payload,Long wellGroupId){
        if(!(payload.get("_connector_lease") instanceof Map<?,?> lease))return;
        if(jdbc.queryForList("SELECT connector_id FROM drilling_realtime_connector WHERE connector_id=? AND well_group_id=? AND run_owner=? AND run_lease_until>CURRENT_TIMESTAMP(3) FOR SHARE",lease.get("id"),wellGroupId,lease.get("owner")).isEmpty())
            throw new com.ruoyi.web.controller.drilling.centers.ConnectorRunLease.Lost();
    }

    private static int realtimeCount(Object value) {
        if(value==null)return 0;
        if(value instanceof Number n) {
            double count=n.doubleValue();
            if(Double.isFinite(count)&&count>=0&&count<=2_000_000&&count==Math.rint(count))return (int)count;
        }
        throw new IllegalArgumentException("接入计数必须为非负整数");
    }

    @PostMapping("/target/evaluate")
    public Map<String,Object> evaluateTarget(@RequestBody Map<String,Object> request) {
        Long field=requiredLongFromValue(request.get("well_group_id"));
        Long bore=requiredLongFromValue(request.get("wellbore_id"));
        Long targetId=requiredLongFromValue(request.get("target_id"));
        Object planValue=request.get("plan_id");
        Long planId=planValue==null?null:requiredLongFromValue(planValue);
        Object versionValue=request.get("survey_version_id");
        Long versionId=versionValue==null?null:requiredLongFromValue(versionValue);
        authorizePath("/target/evaluate","POST",request,null);
        ShiroUtils.getSubject().checkPermission("drilling:wellGroup:view");
        Map<String,Object> version=null;
        Long wellId;
        List<?> stations;
        Map<String,Object> uncertainty=Map.of();
        if(request.get("design_stations") instanceof List<?> designStations && designStations.size()>=2){
            stations=designStations;
            uncertainty=Map.of("settings",NativeEngineSupport.modelPayload(loadFieldDefaults(field)).get("settings"));
            var boreRows=jdbc.queryForList("SELECT b.well_id FROM drilling_wellbore b JOIN drilling_well_group_wellbore m ON m.wellbore_id=b.wellbore_id WHERE b.wellbore_id=? AND m.well_group_id=?",bore,field);
            if(boreRows.size()!=1)throw new IllegalArgumentException("井眼不属于当前井组");
            wellId=requiredLongFromValue(boreRows.get(0).get("well_id"));
        }else{
            if(versionId==null)throw new IllegalArgumentException("缺少设计轨迹测点");
            version=trajectoryInputs.version(field,versionId);
            if(!"ACTUAL".equalsIgnoreCase(Objects.toString(version.get("trajectory_kind"),""))
                    || !Objects.equals(requiredLongFromValue(version.get("wellbore_id")),bore))
                throw new IllegalArgumentException("请选择当前井眼的实测轨迹版本");
            var prepared=trajectoryInputs.prepare(version,SourceRegistryController.obj(version.get("reference")),loadFieldDefaults(field));
            stations=(List<?>)prepared.get("stations");uncertainty=SourceRegistryController.obj(prepared.get("uncertainty"));
            wellId=requiredLongFromValue(version.get("well_id"));
        }
        var targets=jdbc.queryForList("SELECT target_id,target_name,target_type,geometry_json,tolerance_json FROM drilling_target WHERE target_id=? AND well_group_id=? AND well_id=? AND status='ACTIVE'",targetId,field,wellId);
        if(targets.size()!=1)throw new IllegalArgumentException("靶区不存在或不属于当前井");
        var stored=targets.get(0);var geometry=SourceRegistryController.obj(stored.get("geometry_json"));
        var tolerance=SourceRegistryController.obj(stored.get("tolerance_json"));
        var target=new LinkedHashMap<String,Object>(geometry);target.putAll(tolerance);var normalizedTarget=TargetRegions.zone(stored.get("target_type"),geometry,tolerance);if(!normalizedTarget.isEmpty())target.putAll(normalizedTarget);target.put("target_type",normalizedTarget.getOrDefault("kind",stored.get("target_type")));
        var defaults=loadFieldDefaults(field);
        var payload=new LinkedHashMap<String,Object>();payload.put("stations",stations);payload.put("uncertainty",uncertainty);payload.put("target",target);
        var result=nativeEngine.json("/target/evaluate",payload,Duration.ofSeconds(RuntimeParameters.integer("http.requestSeconds")));
        result.put("target_id",targetId);result.put("target_name",stored.get("target_name"));
        if(planId!=null){
            var planRows=jdbc.queryForList("SELECT result_json FROM trajectory_plan WHERE plan_id=? AND well_group_id=? AND well_id=?",planId,field,wellId);
            if(planRows.size()!=1)throw new IllegalArgumentException("再规划方案不存在或不属于当前井");
            var saved=SourceRegistryController.obj(planRows.get(0).get("result_json"));
            var evaluations=new ArrayList<Map<String,Object>>();
            Object previous=saved.get("target_evaluations");
            if(previous instanceof List<?> list)for(Object item:list)if(item instanceof Map<?,?> row&&!Objects.equals(String.valueOf(row.get("target_id")),String.valueOf(targetId)))evaluations.add(stringMap(row));
            evaluations.add(new LinkedHashMap<>(result));saved.put("target_evaluations",evaluations);
            int updated=jdbc.update("UPDATE trajectory_plan SET result_json=? WHERE plan_id=? AND well_group_id=? AND well_id=?",JSON.toJSONString(saved),planId,field,wellId);
            if(updated!=1)throw new IllegalArgumentException("再规划方案不存在或不属于当前井");
            result.put("plan_id",planId);
        }else if(versionId!=null){
            result.put("survey_version_id",versionId);
            centerSnapshots.recordTargetEvaluation(field,wellId,bore,
                    Map.of("target_id",targetId,"survey_version_id",versionId,"wellbore_id",bore),defaults,result);
        }
        return result;
    }

    /** Backfill a missing design audit from immutable plan/version data. Never
     * re-run the optimizer or replace the saved geometry with browser points. */
    @org.springframework.beans.factory.annotation.Autowired private NextControlService nextControl;

    @PostMapping("/trajectory-plan/next-control")
    public Map<String,Object> nextControl(@RequestBody NextControlService.Request request) {
        Long field = request.well_group_id();
        if (field == null || field <= 0) throw new IllegalArgumentException("请选择工程井组");
        authorizePath("/trajectory-plan/next-control", "POST", Map.of("well_group_id", field), null);
        return nextControl.calculate(request);
    }

    @GetMapping("/trajectory-plan/next-control/settings")
    public Map<String,Object> nextControlSettings(@RequestParam Long wellGroupId) {
        authorizePath("/trajectory-plan/next-control", "GET", Map.of(), wellGroupId.toString());
        requireWellGroupAccessFromParameter(wellGroupId.toString());
        return nextControl.settings();
    }

    @PostMapping("/trajectory-plan/next-control/sample")
    public Map<String,Object> nextControlSample(@RequestBody NextControlService.Sample request) {
        Long field = request.well_group_id();
        if (field == null || field <= 0) throw new IllegalArgumentException("请选择工程井组");
        authorizePath("/trajectory-plan/next-control/sample", "POST", Map.of("well_group_id", field), null);
        return nextControl.sample(request);
    }

    @PostMapping("/trajectory-plan/{planId}/collision-review")
    public Map<String,Object> reviewSavedPlan(@PathVariable Long planId, @RequestParam Long wellGroupId) {
        authorizePath("/trajectory-plan/collision-review", "POST", Map.of("well_group_id",wellGroupId), null);
        var plan=jdbc.queryForMap("SELECT * FROM trajectory_plan WHERE plan_id=? AND well_group_id=?",planId,wellGroupId);
        var existing=savedPlanCollision(jdbc,wellGroupId,planId);
        if(!existing.isEmpty())return existing;
        var saved=SourceRegistryController.obj(plan.get("result_json"));
        if (!(saved.get("trajectory") instanceof List<?> trajectory) || trajectory.size()<2)
            throw new IllegalArgumentException("该历史方案没有可复核的规划轨迹");
        var constraints=SourceRegistryController.obj(plan.get("constraint_json"));
        var identities=constraints.get("input_versions") instanceof List<?> list?list:List.of();
        var defaults=loadFieldDefaults(wellGroupId);
        nativeEngine.requireConfiguration(wellGroupId);
        Long referenceId=requiredLongFromValue(plan.get("current_survey_version_id"));
        var version=trajectoryInputs.version(wellGroupId,referenceId);
        var frame=SourceRegistryController.obj(version.get("reference"));
        var reference=trajectoryInputs.prepare(version,frame,defaults);
        double start=number(map(trajectory.get(0)).get("md"),Double.NaN);
        if (!Double.isFinite(start))throw new IllegalArgumentException("规划轨迹缺少起点井深");
        var points=new ArrayList<Map<String,Object>>();
        for(Object value:(List<?>)reference.get("stations")) {
            var row=stringMap(map(value));if(number(row.get("md"),Double.POSITIVE_INFINITY)<start-1e-7)points.add(row);
        }
        for(Object value:trajectory) {
            var row=map(value);var point=new LinkedHashMap<String,Object>();
            for(String key:List.of("md","inclination","azimuth","north","east","tvd"))point.put(key,row.get(key));
            points.add(point);
        }
        reference.put("stations",points);
        var neighbors=new ArrayList<Map<String,Object>>();
        for(Object value:identities) {
            var identity=map(value);if(!"NEIGHBOR".equals(identity.get("role")))continue;
            var neighborVersion=trajectoryInputs.version(wellGroupId,requiredLongFromValue(identity.get("survey_version_id")));
            var neighbor=trajectoryInputs.prepare(neighborVersion,frame,defaults);
            neighbor.put("well_id",neighborVersion.get("well_id"));neighbor.put("survey_version_id",neighborVersion.get("survey_version_id"));neighbors.add(neighbor);
        }
        if(neighbors.isEmpty())throw new IllegalArgumentException("该历史方案未保存邻井版本，无法补算防碰设计；请按当前邻井重新生成方案");
        var payload=new LinkedHashMap<String,Object>();
        payload.put("well_group_id",wellGroupId);payload.put("reference_well_id",plan.get("well_id"));payload.put("reference_survey_version_id",referenceId);
        payload.put("reference",reference);payload.put("neighbors",neighbors);payload.put("step",value(defaults,"scanStep",1.0));
        payload.put("error_model",TaskCalculationSettings.errorModel(errorModel(defaults),constraints));payload.put("thresholds",collisionThresholds(defaults));payload.put("start_md",start);
        payload.put("screening",NeighborSelectionPolicy.screeningSettings(defaults));
        var collision=nativeEngine.json("/trajectory-plan/collision-review",payload);
        collision.put("audit_source","已存规划轨迹及已存邻井版本，按当前确认的工程防碰口径补算");
        transactions.executeWithoutResult(status->{
            saved.put("collision_evaluation",collision);
            persistPlanCollisionDesign(wellGroupId,requiredLongFromValue(plan.get("well_id")),referenceId,planId,saved);
            jdbc.update("UPDATE trajectory_plan SET result_json=? WHERE plan_id=? AND well_group_id=?",JSON.toJSONString(saved),planId,wellGroupId);
        });
        return collision;
    }

    @PostMapping("/**")
    public ResponseEntity<byte[]> post(HttpServletRequest request, @RequestBody(required = false) byte[] body,
                                       @RequestHeader(value = "Authorization", required = false) String authorization)
            throws IOException, InterruptedException
    {
        long requestStarted = System.nanoTime();
        long requestReceivedEpochMs=System.currentTimeMillis();
        String requestedPath = request.getRequestURI().substring("/api/algorithm".length());
        if (EngineeringAlgorithmRoute.formula(requestedPath)) {
            authorizePath(requestedPath, "POST", parseJsonBody(body), null);
            return forward(request, "POST", body, authorization, request.getContentType(), false, false);
        }
        var methodRoute = EngineeringAlgorithmRoute.of(requestedPath);
        String path = methodRoute.path();
        if ("/anti-collision/scan".equals(path) || "/anti-collision/network-scan".equals(path)
                || "/trajectory-plan/solve".equals(path) || "/trajectory-plan/assess".equals(path))
        {
            long gatewayValidationStarted = System.nanoTime();
            Map<String, Object> payload = parseJsonBody(body);
            methodRoute.bind(payload);
            if ("/anti-collision/scan".equals(path)) validateCollisionBinding(payload);
            else if ("/anti-collision/network-scan".equals(path)) validateCollisionNetworkBinding(payload);
            else {
                validatePlanningBinding(payload);
                applyPlanningTargetRegion(payload);
            }
            long gatewayValidationFinished = System.nanoTime();

            // Persist exactly the wellGroupId-controlled settings sent to the
            // algorithm service, alongside its returned result.
            long gatewayConfigurationStarted = System.nanoTime();
            // Reuse the already parsed request map. Large multi-neighbor
            // payloads must not be parsed again for configuration and auth.
            Map<String, Object> gatewayConfigurationTiming = new LinkedHashMap<>();
            byte[] effectiveBody = applyFieldAlgorithmConfiguration(path, "POST", payload, gatewayConfigurationTiming);
            methodRoute.bind(payload);
            Map<String, Object> effectivePayload = payload;
            long gatewayConfigurationFinished = System.nanoTime();
            long gatewayAuthorizationStarted = System.nanoTime();
            authorizePath(path, "POST", effectivePayload, null);
            long gatewayAuthorizationFinished = System.nanoTime();
            String centerType = path.startsWith("/anti-collision") ? "COLLISION" : "REPLANNING";
            long gatewaySnapshotStarted = System.nanoTime();
            // A caller may request the read-only assessment explicitly. The
            // solve request must not perform a second assessment: the Python
            // execution path performs recognition once inside the same
            // end-to-end deadline and returns NOT_REQUIRED without creating a
            // durable execution result.
            if(path.endsWith("/assess")){
                var assessment=nativeEngine.json("/trajectory-plan/assess",effectivePayload);
                return ResponseEntity.ok().contentType(org.springframework.http.MediaType.APPLICATION_JSON).body(JSON.toJSONString(assessment).getBytes(StandardCharsets.UTF_8));
            }
            if ("/trajectory-plan/solve".equals(path))
            {
                Map<?,?> options = effectivePayload.get("native_options") instanceof Map<?,?> value ? value : Map.of();
                double maximumWait = number(options.get("realtime_max_wait_seconds"), 30.0);
                long elapsed = System.nanoTime() - requestStarted;
                int remaining = (int)Math.floor(maximumWait - elapsed / 1_000_000_000.0);
                if (remaining < 1)
                {
                    Map<String,Object> timeout = new LinkedHashMap<>();
                    timeout.put("status", "TIMEOUT");
                    timeout.put("solver", effectivePayload.getOrDefault("solver", "ALL"));
                    timeout.put("solver_converged", false);
                    timeout.put("feasible_solution", false);
                    timeout.put("stop_reason", "MAX_WAIT_SECONDS");
                    timeout.put("time_limit_reached", true);
                    timeout.put("max_wait_seconds", maximumWait);
                    timeout.put("trajectory", List.of());
                    timeout.put("segments", List.of());
                    timeout.put("constraint_violations", List.of("场景识别和网关准备已耗尽最长等待时间，未启动算法。"));
                    timeout.put("timing", Map.of("max_wait_seconds", maximumWait,
                            "elapsed_seconds", elapsed / 1_000_000_000.0,
                            "time_limit_reached", true, "stop_reason", "MAX_WAIT_SECONDS"));
                    return ResponseEntity.ok().contentType(org.springframework.http.MediaType.APPLICATION_JSON)
                            .body(JSON.toJSONBytes(timeout));
                }
                effectivePayload.put("execution_timeout_seconds", remaining);
                // The planning client encodes canonical neighbor coordinates once.
            }
            long executionId = "/trajectory-plan/solve".equals(path)?centerSnapshots.startPlanning(effectivePayload):centerSnapshots.start(centerType, effectivePayload);
            long gatewaySnapshotFinished = System.nanoTime();
            effectivePayload.put("_center_execution_id", executionId);
            long algorithmStarted = System.nanoTime();
            ResponseEntity<byte[]> response;
            try {
                // Manual and automatic scans share immutable geometry caching
                // and block transport. Detailed curves remain available on demand.
                response = "/anti-collision/network-scan".equals(path)
                    ? ResponseEntity.ok().contentType(org.springframework.http.MediaType.APPLICATION_JSON)
                        .body(JSON.toJSONBytes(nativeEngine.json(path,effectivePayload)))
                    : "/trajectory-plan/solve".equals(path)
                      ? ResponseEntity.ok().contentType(org.springframework.http.MediaType.APPLICATION_JSON)
                          .body(JSON.toJSONBytes(nativeEngine.json(requestedPath,effectivePayload,Duration.ofSeconds((long)number(effectivePayload.get("execution_timeout_seconds"),30)+5))))
                      : forward(request, "POST", effectiveBody, authorization, request.getContentType(), false, false);
            }
            catch (IOException | InterruptedException | RuntimeException ex) { centerSnapshots.fail(executionId, "算法调用失败: " + ex.getClass().getSimpleName()); throw ex; }
            if (!response.getStatusCode().is2xxSuccessful()) centerSnapshots.fail(executionId, "算法服务返回 HTTP " + response.getStatusCode().value());
            if (response.getStatusCode().is2xxSuccessful())
            {
                Map<String, Object> result = parseJsonBody(response.getBody());
                long algorithmReturned = System.nanoTime();
                if("/trajectory-plan/solve".equals(path)&&"NOT_REQUIRED".equals(result.get("status"))){
                    centerSnapshots.notRequired(executionId);
                    return response;
                }

                // A partial scan must be merged with the latest successful
                // profile before persistence. This keeps the newly scanned
                // MD window incremental while retaining unchanged stations
                // and the previous task as an immutable history record.
                if ("/anti-collision/network-scan".equals(path)
                        && (effectivePayload.get("incremental_from_md") != null
                        || effectivePayload.get("incremental_to_md") != null))
                    mergeIncrementalNetworkResult(effectivePayload, result);
                Map<String, Object> timingForResponse = null;
                if ("/anti-collision/network-scan".equals(path))
                {
                    // The Python result reports algorithm time. Add the
                    // gateway and persistence portions so the live monitor
                    // can verify the end-to-end five-second SLA.
                    timingForResponse = result.get("timing") instanceof Map<?,?> existing
                            ? new LinkedHashMap<>(stringMap(existing)) : new LinkedHashMap<>();
                    timingForResponse.put("algorithm_seconds", (algorithmReturned-algorithmStarted)/1_000_000_000.0);
                    timingForResponse.put("gateway_validation_seconds", (gatewayValidationFinished-gatewayValidationStarted)/1_000_000_000.0);
                    timingForResponse.put("gateway_configuration_seconds", (gatewayConfigurationFinished-gatewayConfigurationStarted)/1_000_000_000.0);
                    timingForResponse.put("gateway_configuration_breakdown", gatewayConfigurationTiming);
                    timingForResponse.put("gateway_authorization_seconds", (gatewayAuthorizationFinished-gatewayAuthorizationStarted)/1_000_000_000.0);
                    timingForResponse.put("gateway_snapshot_seconds", (gatewaySnapshotFinished-gatewaySnapshotStarted)/1_000_000_000.0);
                    result.put("timing", timingForResponse);
                }
                final CollisionTiming.Measurement collisionMeasurement="/anti-collision/network-scan".equals(path)
                    ?CollisionTiming.manual(result,requestStarted,requestReceivedEpochMs,algorithmStarted,algorithmReturned):null;
                // Network/CPU waits must not hold a database transaction or
                // connection. Only the short result commit is transactional.
                try {
                    transactions.executeWithoutResult(status -> {
                        if ("/anti-collision/scan".equals(path)) persistCollision(effectivePayload, result);
                        else if ("/anti-collision/network-scan".equals(path)) persistCollisionNetwork(effectivePayload, result);
                        else {
                            if(!DrillingTargetPolicy.currentPlanning(jdbc,effectivePayload.get("well_group_id"),effectivePayload.get("wellbore_id"),effectivePayload.get("current_survey_version_id")))
                                throw new IllegalArgumentException("井眼状态已变化，本次规划结果不再发布");
                            persistPlan(effectivePayload, result);
                        }
                        if(collisionMeasurement!=null)resultStore.completeTimingAfterCommit(effectivePayload,result,collisionMeasurement,null);
                    });
                } catch (RuntimeException ex) {
                    centerSnapshots.fail(executionId, "结果保存失败，输入快照已保留");
                    throw ex;
                }
                if ("/trajectory-plan/solve".equals(path))
                {
                    @SuppressWarnings("unchecked")
                    Map<String,Object> timing = result.get("timing") instanceof Map<?,?> existing
                            ? (Map<String,Object>) existing : new LinkedHashMap<>();
                    timing.put("gateway_preparation_seconds", (algorithmStarted-requestStarted)/1_000_000_000.0);
                    timing.put("gateway_validation_seconds", (gatewayValidationFinished-gatewayValidationStarted)/1_000_000_000.0);
                    timing.put("gateway_configuration_seconds", (gatewayConfigurationFinished-gatewayConfigurationStarted)/1_000_000_000.0);
                    timing.put("gateway_configuration_breakdown", gatewayConfigurationTiming);
                    timing.put("gateway_authorization_seconds", (gatewayAuthorizationFinished-gatewayAuthorizationStarted)/1_000_000_000.0);
                    timing.put("gateway_snapshot_seconds", (gatewaySnapshotFinished-gatewaySnapshotStarted)/1_000_000_000.0);
                    timing.put("algorithm_http_seconds", (algorithmReturned-algorithmStarted)/1_000_000_000.0);
                    double persistenceSeconds = (System.nanoTime()-algorithmReturned)/1_000_000_000.0;
                    double gatewayTotalSeconds = (System.nanoTime()-requestStarted)/1_000_000_000.0;
                    timing.put("result_persistence_seconds", persistenceSeconds);
                    timing.put("gateway_total_seconds", gatewayTotalSeconds);
                    double maxWaitSeconds = effectivePayload.get("native_options") instanceof Map<?,?> options
                            ? number(options.get("realtime_max_wait_seconds"), 30.0) : 30.0;
                    timing.put("max_wait_seconds", maxWaitSeconds);
                    timing.put("time_limit_reached", Boolean.TRUE.equals(result.get("time_limit_reached")));
                    timing.put("solver_converged", result.get("solver_converged"));
                    timing.put("feasible_solution", result.get("feasible_solution"));
                    timing.put("stop_reason", result.get("stop_reason"));
                    timing.put("gateway_non_algorithm_seconds",
                            Math.max(0.0, gatewayTotalSeconds - (algorithmReturned-algorithmStarted)/1_000_000_000.0));
                    result.put("timing", timing);
                    timingForResponse = timing;
                }
                if ("/anti-collision/network-scan".equals(path) || "/trajectory-plan/solve".equals(path))
                {
                    long responseSerializationStarted = System.nanoTime();
                    byte[] resultBody = JSON.toJSONBytes(result);
                    if (timingForResponse != null)
                    {
                        // Include JSON serialization in the reported end-to-end
                        // gateway time. A second short serialization is needed
                        // because the timing fields are part of the response.
                        double responseSerializationSeconds =
                                (System.nanoTime() - responseSerializationStarted) / 1_000_000_000.0;
                        double gatewayTotalSeconds = (System.nanoTime() - requestStarted) / 1_000_000_000.0;
                        double maxWaitSeconds = effectivePayload.get("native_options") instanceof Map<?,?> options
                                ? number(options.get("realtime_max_wait_seconds"), 30.0) : 30.0;
                        timingForResponse.put("response_serialization_seconds", responseSerializationSeconds);
                        timingForResponse.put("gateway_total_seconds", gatewayTotalSeconds);
                        timingForResponse.put("max_wait_seconds", maxWaitSeconds);
                        timingForResponse.put("time_limit_reached", Boolean.TRUE.equals(result.get("time_limit_reached")));
                        timingForResponse.put("solver_converged", result.get("solver_converged"));
                        timingForResponse.put("feasible_solution", result.get("feasible_solution"));
                        timingForResponse.put("stop_reason", result.get("stop_reason"));
                        timingForResponse.put("gateway_non_algorithm_seconds",
                                Math.max(0.0, gatewayTotalSeconds - (algorithmReturned-algorithmStarted)/1_000_000_000.0));
                        result.put("timing", timingForResponse);
                        resultBody = JSON.toJSONBytes(result);
                    }
                    HttpHeaders resultHeaders = new HttpHeaders();
                    resultHeaders.putAll(response.getHeaders());
                    // Persistence and incremental merging may change the JSON bytes.
                    // The original upstream length would leave clients waiting for missing bytes.
                    resultHeaders.setContentLength(resultBody.length);
                    return new ResponseEntity<>(resultBody, resultHeaders, response.getStatusCode());
                }
            }
            return response;
        }
        return forward(request, "POST", body, authorization);
    }

    @ExceptionHandler(IllegalArgumentException.class)
    public ResponseEntity<Map<String, Object>> badRequest(IllegalArgumentException ex)
    {
        return ResponseEntity.badRequest().body(Map.of("code", HttpStatus.BAD_REQUEST.value(),
                "message", ex.getMessage() == null ? "invalid request" : ex.getMessage()));
    }

    /**
     * Multipart requests are parsed by Spring's MultipartResolver before a
     * generic @RequestBody byte[] handler can read them.  Rebuild the small
     * multipart envelope explicitly so Excel/CSV/WITSML uploads reach
     * FastAPI byte-for-byte and retain the form configuration fields.
     */
    @PostMapping(value = "/survey/import", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<byte[]> importSurvey(HttpServletRequest request,
                                               @RequestPart("file") MultipartFile file,
                                               @RequestHeader(value = "Authorization", required = false) String authorization)
            throws IOException, InterruptedException
    {
        String wellGroupId = request.getParameter("well_group_id");
        authorizePath("/survey/import", "POST", (byte[]) null, wellGroupId);
        String boundary = "----RuoYiAlgorithm" + java.util.UUID.randomUUID().toString().replace("-", "");
        ByteArrayOutputStream output = new ByteArrayOutputStream();
        Map<String, Object> engineeringConfig = currentImportConfig(wellGroupId);
        Set<String> managedFields = Set.of("coordinate_system", "length_unit", "angle_unit",
                "north_reference", "tvd_positive", "magnetic_declination", "meridian_convergence",
                "origin_north", "origin_east", "origin_tvd");
        for (Map.Entry<String, String[]> entry : request.getParameterMap().entrySet())
        {
            if (managedFields.contains(entry.getKey())) continue;
            for (String value : entry.getValue())
            {
                writeMultipartField(output, boundary, entry.getKey(), value);
            }
        }
        for (String field : managedFields)
        {
            Object value = engineeringConfig.get(field);
            if (value != null) writeMultipartField(output, boundary, field, String.valueOf(value));
        }
        writeMultipartFile(output, boundary, "file", file.getOriginalFilename(),
                file.getContentType(), file.getBytes());
        output.write(("--" + boundary + "--\r\n").getBytes(StandardCharsets.UTF_8));
        return forward(request, "POST", output.toByteArray(), authorization,
                MediaType.MULTIPART_FORM_DATA_VALUE + "; boundary=" + boundary);
    }

    @PutMapping("/**")
    public ResponseEntity<byte[]> put(HttpServletRequest request, @RequestBody(required = false) byte[] body,
                                      @RequestHeader(value = "Authorization", required = false) String authorization)
            throws IOException, InterruptedException
    {
        return forward(request, "PUT", body, authorization);
    }

    @DeleteMapping("/**")
    public ResponseEntity<byte[]> delete(HttpServletRequest request,
                                         @RequestHeader(value = "Authorization", required = false) String authorization)
            throws IOException, InterruptedException
    {
        return forward(request, "DELETE", null, authorization);
    }

    private ResponseEntity<byte[]> forward(HttpServletRequest request, String method, byte[] body, String authorization)
            throws IOException, InterruptedException
    {
        return forward(request, method, body, authorization, request.getContentType());
    }

    private ResponseEntity<byte[]> forward(HttpServletRequest request, String method, byte[] body, String authorization,
                                           String contentTypeOverride)
            throws IOException, InterruptedException
    {
        String path = request.getRequestURI().substring("/api/algorithm".length());
        authorizePath(path, method, body, request.getParameter("well_group_id"));
        byte[] effectiveBody = applyFieldAlgorithmConfiguration(path, method, body);
        return forward(request, method, effectiveBody, authorization, contentTypeOverride, false);
    }

    /**
     * Forward a request after the caller has already applied the wellGroupId
     * snapshot. This keeps the effective payload used for persistence exactly
     * equal to the payload sent to FastAPI.
     */
    private ResponseEntity<byte[]> forward(HttpServletRequest request, String method, byte[] body, String authorization,
                                           String contentTypeOverride, boolean applyConfiguration)
            throws IOException, InterruptedException
    {
        return forward(request, method, body, authorization, contentTypeOverride, applyConfiguration, true);
    }

    private ResponseEntity<byte[]> forward(HttpServletRequest request, String method, byte[] body, String authorization,
                                           String contentTypeOverride, boolean applyConfiguration, boolean authorize)
            throws IOException, InterruptedException
    {
        String path = request.getRequestURI().substring("/api/algorithm".length());
        if (authorize) authorizePath(path, method, body, request.getParameter("well_group_id"));
        byte[] effectiveBody = applyConfiguration ? applyFieldAlgorithmConfiguration(path, method, body) : body;
        String query = request.getQueryString();
        // FastAPI exposes its public routes below /api/algorithm.  Keep the
        // configuration value as an origin (http://host:8000) so it is also
        // usable by the dedicated training controller, and add the prefix in
        // one place.  A value that already contains the prefix remains valid.
        String target = nativeEngine.endpoint(path) + (query == null ? "" : "?" + query);
        // 使用原始字节转发 multipart、Excel、Word、PDF 等内容，不能先解码为字符串。
        HttpRequest.BodyPublisher publisher = effectiveBody == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofByteArray(effectiveBody);
        // Replanning may run until convergence, configured iteration/function
        // limits, or the configured patience limit. The transport deadline is
        // a small guard above that value for response serialization.
        long planningTimeout = path.equals("/trajectory-plan/solve")
                ? planningTransportTimeoutSeconds(effectiveBody) : 0L;
        HttpRequest.Builder builder = com.ruoyi.web.controller.drilling.AlgorithmServiceAuth.request(URI.create(target)).timeout(
                path.equals("/trajectory-plan/solve") ? Duration.ofSeconds(planningTimeout) : Duration.ofMinutes(10))
                .header("Accept", MediaType.APPLICATION_JSON_VALUE).method(method, publisher);
        String contentType = contentTypeOverride;
        if (contentType != null && !(effectiveBody != null && isJsonPath(path)))
        {
            builder.header("Content-Type", contentType);
        }
        if (effectiveBody != null && isJsonPath(path))
        {
            builder.header("Content-Type", MediaType.APPLICATION_JSON_VALUE);
        }
        if (authorization != null)
        {
            builder.header("Authorization", authorization);
        }
        HttpResponse<byte[]> response = httpClient.send(builder.build(), HttpResponse.BodyHandlers.ofByteArray());
        HttpHeaders headers = new HttpHeaders();
        String responseType = response.headers().firstValue("content-type").orElse(MediaType.APPLICATION_JSON_VALUE);
        try
        {
            headers.setContentType(MediaType.parseMediaType(responseType));
        }
        catch (IllegalArgumentException ignored)
        {
            headers.setContentType(MediaType.APPLICATION_JSON);
        }
        response.headers().firstValue("content-disposition").ifPresent(value -> headers.add("Content-Disposition", value));
        response.headers().firstValue("content-length").ifPresent(value -> headers.add("Content-Length", value));
        return new ResponseEntity<>(response.body(), headers, response.statusCode());
    }

    private void validateCollisionBinding(Map<String, Object> payload)
    {
        Long wellGroupId = wellGroupId(payload);
        Long referenceWellId = requiredLong(payload, "reference_well_id");
        Long referenceSurveyId = requiredLong(payload, "reference_survey_version_id");
        Long neighborWellId = requiredLong(payload, "neighbor_well_id");
        Long neighborSurveyId = requiredLong(payload, "neighbor_survey_version_id");
        if (referenceSurveyId.equals(neighborSurveyId))
            throw new IllegalArgumentException("reference and neighbor wells must be different");
        if (!"BOTH".equalsIgnoreCase(textOr(payload.get("mode"), "BOTH")))
            throw new IllegalArgumentException("anti-collision scans must calculate SPACING and SEPARATION_FACTOR together");
        requireWellSurvey(wellGroupId, referenceWellId, referenceSurveyId);
        requireWellSurvey(wellGroupId, neighborWellId, neighborSurveyId);
    }

    private void validateCollisionNetworkBinding(Map<String, Object> payload)
    {
        Long wellGroupId = wellGroupId(payload);
        Long referenceWellId = requiredLong(payload, "reference_well_id");
        Long referenceSurveyId = requiredLong(payload, "reference_survey_version_id");
        if (!(payload.get("neighbors") instanceof List<?> neighbors) || neighbors.isEmpty())
            throw new IllegalArgumentException("neighbors must contain at least one wellGroupId well");
        if (!"BOTH".equalsIgnoreCase(textOr(payload.get("mode"), "BOTH")))
            throw new IllegalArgumentException("anti-collision scans must calculate SPACING and SEPARATION_FACTOR together");
        var required=new LinkedHashMap<Long,Long>();required.put(referenceSurveyId,referenceWellId);
        Set<Long> unique = new HashSet<>();
        for (Object value : neighbors){
            if (!(value instanceof Map<?, ?> neighbor))throw new IllegalArgumentException("each neighbor must be an object");
            Long wellId=requiredLongFromValue(neighbor.get("well_id")),surveyId=requiredLongFromValue(neighbor.get("survey_version_id"));
            if(referenceSurveyId.equals(surveyId)||!unique.add(surveyId))throw new IllegalArgumentException("邻井版本重复或包含参考井自身");
            required.put(surveyId,wellId);
        }
        var parameters=new ArrayList<Object>();parameters.add(wellGroupId);parameters.addAll(required.keySet());
        var bound=jdbc.queryForList("SELECT tv.survey_version_id,s.well_id FROM drilling_trajectory_version tv JOIN drilling_trajectory_version s ON s.survey_version_id=tv.survey_version_id JOIN drilling_well w ON w.well_id=s.well_id JOIN drilling_well_group_wellbore x ON x.wellbore_id=tv.wellbore_id WHERE x.well_group_id=? AND tv.survey_version_id IN ("+String.join(",",Collections.nCopies(required.size(),"?"))+") AND NOT EXISTS(SELECT 1 FROM "+FileSql.DIRECTORIES+" en WHERE en.well_group_id=w.well_group_id AND en.well_id=w.well_id AND en.node_type='WELL' AND en.entity_kind='PLANNED_RELIEF' AND en.status='ACTIVE')",parameters.toArray());
        if(bound.size()!=required.size()||bound.stream().anyMatch(row->!Objects.equals(required.get(requiredLongFromValue(row.get("survey_version_id"))),requiredLongFromValue(row.get("well_id")))))throw new IllegalArgumentException("井眼和轨迹版本必须属于当前井场，且不能为待钻救援井");
        if(!TrajectoryProvenance.confirmedVersions(jdbc,required.keySet()).containsAll(required.keySet()))throw new IllegalArgumentException("轨迹来源尚未确认，不可评价");
        // A network scan may intentionally use a selected subset of wellGroupId
        // neighbors.  The anticollision workbench defaults to all active
        // neighbors, while the operator can narrow the set for a focused
        // review; membership and duplicate checks above remain mandatory.
    }

    private void validatePlanningBinding(Map<String, Object> payload)
    {
        Long wellGroupId = wellGroupId(payload);
        Long wellId = requiredLong(payload, "well_id");
        Long surveyId = requiredLong(payload, "current_survey_version_id");
        requireWellSurvey(wellGroupId, wellId, surveyId);
        payload.put("wellbore_id",jdbc.queryForObject("SELECT wellbore_id FROM drilling_trajectory_version WHERE survey_version_id=?",Long.class,surveyId));
        String collisionConstraint = textOr(payload.get("collision_constraint"),
                "SEPARATION_FACTOR_AND_CENTER_DISTANCE");
        if (!"SEPARATION_FACTOR_AND_CENTER_DISTANCE".equalsIgnoreCase(collisionConstraint))
            throw new IllegalArgumentException("trajectory planning requires separation-factor and center-distance combined constraints");
        double centerlineMinimum = number(payload.get("centerline_min_distance_m"), 5.0);
        if (!Double.isFinite(centerlineMinimum) || centerlineMinimum <= 0.0)
            throw new IllegalArgumentException("centerline_min_distance_m must be a finite positive number");
        Long targetId = optionalLong(payload.get("target_id"));
        if (targetId != null)
        {
            Integer count = jdbc.queryForObject("SELECT COUNT(*) FROM drilling_target WHERE target_id=? AND well_group_id=?",
                    Integer.class, targetId, wellGroupId);
            if (count == null || count == 0) throw new IllegalArgumentException("target_id is not part of this wellGroupId");
        }
        else if (!(payload.get("target") instanceof Map<?, ?>))
            throw new IllegalArgumentException("target geometry is required");
    }

    /** Enrich the solver target with the stored shape and orientation. */
    private void applyPlanningTargetRegion(Map<String, Object> payload)
    {
        if (!(payload.get("target") instanceof Map<?, ?> raw)) return;
        Map<String,Object> target=new LinkedHashMap<>();raw.forEach((k,v)->target.put(String.valueOf(k),v));
        Long targetId=optionalLong(payload.get("target_id"));
        Map<String,Object> zone=Map.of();
        if(targetId!=null){
            var rows=jdbc.queryForList("SELECT target_type,geometry_json,tolerance_json FROM drilling_target WHERE target_id=? AND well_group_id=? AND status='ACTIVE'",targetId,wellGroupId(payload));
            if(rows.size()==1){
                var row=rows.get(0);var geometry=SourceRegistryController.obj(row.get("geometry_json"));
                zone=new LinkedHashMap<>(TargetRegions.zone(row.get("target_type"),geometry,SourceRegistryController.obj(row.get("tolerance_json"))));
            }
        }
        if(zone.isEmpty())zone=new LinkedHashMap<>(ReplanningScenarios.targetZone(jdbc,payload));
        if(!zone.isEmpty()){zone.forEach((k,v)->target.put(k,v));payload.put("target",target);}
    }

    private void requireWellSurvey(Long wellGroupId, Long wellId, Long surveyId)
    {
        Integer count = jdbc.queryForObject("""
                SELECT COUNT(*) FROM drilling_well w
                  JOIN drilling_trajectory_version s ON s.well_id=w.well_id
                  JOIN drilling_trajectory_version tv ON tv.survey_version_id=s.survey_version_id
                 WHERE EXISTS(SELECT 1 FROM drilling_well_group_wellbore x WHERE x.well_group_id=? AND x.wellbore_id=tv.wellbore_id)
                   AND w.well_id=? AND s.survey_version_id=?
                   AND NOT EXISTS(SELECT 1 FROM @@FILE_SQL_DIRECTORIES@@ en WHERE en.well_group_id=w.well_group_id
                     AND en.well_id=w.well_id AND en.node_type='WELL' AND en.entity_kind='PLANNED_RELIEF'
                     AND en.status='ACTIVE')
                """ .replace("@@FILE_SQL_DIRECTORIES@@",FileSql.DIRECTORIES), Integer.class, wellGroupId, wellId, surveyId);
        if (count == null || count == 0)
            throw new IllegalArgumentException("井眼和轨迹版本必须属于当前井场，且不能为待钻救援井");
        // Live snapshots have no uploaded source_file_id. Validate their
        // confirmed root and committed receipts using the same audit as ingest.
        TrajectoryProvenance.confirmedRoot(jdbc, surveyId);
    }

    private void persistCollision(Map<String, Object> payload, Map<String, Object> result)
    {
        Long wellGroupId = wellGroupId(payload);
        Long referenceWellId = requiredLong(payload, "reference_well_id");
        Long referenceSurveyId = requiredLong(payload, "reference_survey_version_id");
        Long neighborWellId = requiredLong(payload, "neighbor_well_id");
        Long neighborSurveyId = requiredLong(payload, "neighbor_survey_version_id");
        Map<?, ?> errorModel = map(payload.get("error_model"));
        Map<?, ?> thresholds = map(payload.get("thresholds"));
        String mode = "BOTH";
        String thresholdJson = JSON.toJSONString(thresholds);
        var storedPair=CollisionProfileBlocks.storeOrdered(jdbc,result);
        jdbc.update("""
                INSERT INTO anti_collision_task
                    (well_group_id, reference_well_id, reference_survey_version_id, evaluation_mode,
                     scan_step, sf_k, threshold_json, error_model, status, result_summary_json,
                     create_by, finish_time)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'SUCCESS', ?, ?, CURRENT_TIMESTAMP)
                """, wellGroupId, referenceWellId, referenceSurveyId, mode,
                number(payload.get("step"), 1.0), number(errorModel.get("k"), 1.0), thresholdJson,
                textOr(errorModel.get("mode"), "ISCWSA"), JSON.toJSONString(CollisionResultStorage.summary(result)),
                ShiroUtils.getLoginName());
        Long taskId = jdbc.queryForObject("SELECT LAST_INSERT_ID()", Long.class);
        result.put("task_id", taskId);
        result.put("history_record_key", "COLLISION:" + taskId);
        if (payload.get("_center_execution_id") instanceof Number execution) centerSnapshots.complete(execution.longValue(), "COLLISION", taskId);
        jdbc.update("INSERT INTO anti_collision_task_well(task_id, well_id, survey_version_id, role) VALUES (?, ?, ?, 'REFERENCE')",
                taskId, referenceWellId, referenceSurveyId);
        jdbc.update("INSERT INTO anti_collision_task_well(task_id, well_id, survey_version_id, role) VALUES (?, ?, ?, 'NEIGHBOR')",
                taskId, neighborWellId, neighborSurveyId);

        // The selected display mode may be SPACING (which intentionally has
        // no method-specific SF) or the legacy ERROR_MODEL diagnostic. Persist
        // and alarm on the common operational SF rule so those views cannot
        // hide an orange/red separation risk.
        String risk = textOr(result.get("operating_risk_level"),
                textOr(result.get("risk_level"), "BLUE")).toUpperCase();
        jdbc.update("""
                INSERT INTO anti_collision_result
                    (task_id, neighbor_well_id, min_distance, horizontal_distance, normal_distance,
                     reference_md, neighbor_md, sf, risk_level, result_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, taskId, neighborWellId, number(result.get("min_distance"), 0.0),
                nullableNumber(result.get("horizontal_distance")), nullableNumber(result.get("normal_distance")),
                nullableNumber(result.get("reference_md")), nullableNumber(result.get("neighbor_md")),
                nullableNumber(result.get("sf") == null ? result.get("operating_sf") : result.get("sf")),
                risk, JSON.toJSONString(storedPair));
        Long resultId = jdbc.queryForObject("SELECT LAST_INSERT_ID()", Long.class);
        persistCollisionAlarm(wellGroupId, taskId, resultId, referenceWellId, neighborWellId,
                risk, number(result.get("min_distance"), 0.0), thresholdJson);
    }

    private void persistCollisionNetwork(Map<String, Object> payload, Map<String, Object> result)
    {
        resultStore.save("COLLISION",payload,result,ShiroUtils.getLoginName());
    }

    private void mergeIncrementalNetworkResult(Map<String, Object> payload, Map<String, Object> result)
    {
        if ("wellpath-engine-1.0.0".equals(result.get("engine"))) return; // Native cache already returns the complete dependency-checked result.
        Long wellGroupId = wellGroupId(payload);
        Long referenceWellId = requiredLong(payload, "reference_well_id");
        double fromMd = number(payload.get("incremental_from_md"), 0.0);
        double toMd = number(payload.get("incremental_to_md"), Double.MAX_VALUE);
        Map<Long, Long> selectedNeighborVersions = new HashMap<>();
        if (payload.get("neighbors") instanceof List<?> selected)
            for (Object item : selected)
                if (item instanceof Map<?, ?> neighbor)
                    selectedNeighborVersions.put(requiredLongFromValue(neighbor.get("well_id")),
                            requiredLongFromValue(neighbor.get("survey_version_id")));
        Map<Long, Map<String, Object>> latest = new HashMap<>();
        List<Map<String, Object>> rows = jdbc.queryForList("""
                SELECT r.neighbor_well_id, r.result_json, tw.survey_version_id
                  FROM anti_collision_result r
                  JOIN anti_collision_task t ON t.task_id=r.task_id
                  JOIN anti_collision_task_well tw ON tw.task_id=t.task_id
                    AND tw.well_id=r.neighbor_well_id AND tw.role='NEIGHBOR'
                 WHERE t.well_group_id=? AND t.reference_well_id=? AND t.status='SUCCESS'
                 ORDER BY t.task_id DESC, r.result_id DESC
                """, wellGroupId, referenceWellId);
        for (Map<String, Object> row : rows)
        {
            Long wellId = ((Number) row.get("neighbor_well_id")).longValue();
            Long selectedVersion = selectedNeighborVersions.get(wellId);
            if (selectedVersion == null || !selectedVersion.equals(((Number) row.get("survey_version_id")).longValue())) continue;
            latest.putIfAbsent(wellId, JSON.parseObject(String.valueOf(row.get("result_json")), Map.class));
        }
        Map<Long, Map<String, Object>> current = new HashMap<>();
        if (result.get("results") instanceof List<?> items)
            for (Object item : items)
            {
                if (!(item instanceof Map<?, ?> raw)) continue;
                Long wellId = requiredLongFromValue(raw.get("neighbor_well_id"));
                Map<String, Object> next = new LinkedHashMap<>();
                raw.forEach((key, value) -> next.put(String.valueOf(key), value));
                Map<String, Object> previous = latest.get(wellId);
                if (previous != null) current.put(wellId, mergeCollisionProfile(previous, next, fromMd, toMd));
                else current.put(wellId, next);
            }
        for (Map.Entry<Long, Map<String, Object>> entry : latest.entrySet()) current.putIfAbsent(entry.getKey(), entry.getValue());
        List<Map<String, Object>> merged = new ArrayList<>(current.values());
        merged.sort(Comparator.comparingDouble(item -> number(item.get("min_distance"), Double.MAX_VALUE)));
        Map<String, Object> summary = new LinkedHashMap<>(result);
        summary.put("results", merged);
        summary.put("candidate_count", merged.size());
        summary.put("prefiltered_count", Math.max(0, (int) number(result.get("neighbor_count"), merged.size()) - merged.size()));
        summary.put("minimum_distance", merged.stream().mapToDouble(item -> number(item.get("min_distance"), Double.MAX_VALUE)).min().orElse(Double.NaN));
        double minimumProfileSf = merged.stream().flatMap(item -> listOf(item.get("profile")).stream())
                .filter(Map.class::isInstance).map(Map.class::cast)
                .mapToDouble(item -> number(item.get("operating_sf"), Double.MAX_VALUE))
                .min().orElse(Double.NaN);
        summary.put("minimum_sf", minimumProfileSf);
        summary.put("operational_risk_level", merged.stream().map(item -> textOr(item.get("operating_risk_level"), "BLUE")).max(Comparator.comparingInt(AlgorithmGatewayController::riskRank)).orElse("BLUE"));
        summary.put("nearest_pair", merged.stream().min(Comparator.comparingDouble(item -> number(item.get("min_distance"), Double.MAX_VALUE))).orElse(null));
        result.clear(); result.putAll(summary);
    }

    private static Map<String, Object> mergeCollisionProfile(Map<String, Object> previous, Map<String, Object> next,
                                                              double fromMd, double toMd)
    {
        Map<String, Object> merged = new LinkedHashMap<>(previous);
        double oldDistance = number(previous.get("min_distance"), Double.MAX_VALUE);
        double newDistance = number(next.get("min_distance"), Double.MAX_VALUE);
        double oldMd = number(previous.get("reference_md"), Double.NaN);
        boolean oldMinimumRescanned = Double.isFinite(oldMd) && oldMd >= fromMd && oldMd <= toMd;
        if (oldMinimumRescanned || newDistance < oldDistance)
        {
            for (String key : List.of("min_distance", "horizontal_distance", "normal_distance", "reference_md", "neighbor_md", "reference_point", "neighbor_point", "sf", "operating_sf", "operating_risk_level", "risk_level", "error_envelope_radius", "net_distance", "error_model"))
                if (next.containsKey(key)) merged.put(key, next.get(key));
        }
        List<Map<String, Object>> profile = new ArrayList<>();
        for (Object row : listOf(previous.get("profile")))
        {
            if (!(row instanceof Map<?, ?> raw)) continue;
            Map<String, Object> sample = stringMap(raw);
            double md = number(sample.get("md"), Double.NaN);
            if (!Double.isFinite(md) || md < fromMd || md > toMd) profile.add(sample);
        }
        for (Object row : listOf(next.get("profile"))) if (row instanceof Map<?, ?> raw) profile.add(stringMap(raw));
        Map<Double, Map<String, Object>> byMd = new TreeMap<>();
        for (Map<String, Object> row : profile) byMd.put(number(row.get("md"), 0), row);
        List<Map<String, Object>> mergedProfile = new ArrayList<>(byMd.values());
        merged.put("profile", mergedProfile);
        merged.put("operating_risk_level", mergedProfile.stream()
                .map(row -> textOr(row.get("operating_risk_level"), textOr(row.get("risk_level"), "BLUE")))
                .max(Comparator.comparingInt(AlgorithmGatewayController::riskRank)).orElse("BLUE"));
        merged.put("risk_segments", mergeRiskSegments(mergedProfile));
        merged.put("incremental", true);
        return merged;
    }

    private static List<Map<String, Object>> mergeRiskSegments(List<Map<String, Object>> profile)
    {
        List<Map<String, Object>> segments = new ArrayList<>();
        if (profile.isEmpty()) return segments;
        int start = 0;
        String level = textOr(profile.get(0).get("risk_level"), "BLUE");
        for (int index = 1; index <= profile.size(); index++)
        {
            String nextLevel = index < profile.size() ? textOr(profile.get(index).get("risk_level"), "BLUE") : null;
            if (java.util.Objects.equals(level, nextLevel)) continue;
            List<Map<String, Object>> rows = profile.subList(start, index);
            Map<String, Object> segment = new LinkedHashMap<>();
            segment.put("start_md", number(rows.get(0).get("md"), 0.0));
            segment.put("end_md", number(rows.get(rows.size() - 1).get("md"), 0.0));
            segment.put("risk_level", level);
            segment.put("min_center_distance", rows.stream().mapToDouble(row -> number(row.get("center_distance"), Double.MAX_VALUE)).min().orElse(Double.NaN));
            segment.put("min_sf", rows.stream().map(row -> row.get("operating_sf")).filter(Number.class::isInstance).map(Number.class::cast).mapToDouble(Number::doubleValue).min().orElse(Double.NaN));
            segment.put("point_count", rows.size());
            segments.add(segment);
            start = index;
            level = nextLevel;
        }
        return segments;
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

    /** One open alarm per well pair and alarm type; escalation preserves the previous level. */
    private void persistCollisionAlarm(Long wellGroupId, Long taskId, Long resultId,
            Long referenceWellId, Long neighborWellId, String risk, double distance, String thresholdJson)
    {
        persistCollisionAlarm(wellGroupId,taskId,resultId,referenceWellId,neighborWellId,risk,distance,thresholdJson,"ANTI_COLLISION_RISK");
    }
    private void persistCollisionAlarm(Long wellGroupId, Long taskId, Long resultId,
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
                  LEFT JOIN anti_collision_task_well r ON r.task_id=a.task_id AND r.role='REFERENCE'
                  LEFT JOIN anti_collision_result n ON n.result_id=a.result_id
                 WHERE a.well_group_id=? AND ((?='ANTI_COLLISION_RISK' AND a.alarm_code IN ('ANTI_COLLISION_RISK','ANTI_COLLISION_RED')) OR a.alarm_code=?)
                   AND ((COALESCE(r.well_id,a.well_id)=? AND COALESCE(n.neighbor_well_id,%1$s)=?)
                     OR (COALESCE(r.well_id,a.well_id)=? AND COALESCE(n.neighbor_well_id,%1$s)=?))
                 ORDER BY a.alarm_id DESC LIMIT 1 FOR UPDATE
                """.formatted(CollisionAlarmEvidenceSql.NEIGHBOR_WELL_ID),
                wellGroupId, alarmCode, alarmCode, referenceWellId, neighborWellId, neighborWellId, referenceWellId);
        List<Map<String, Object>> activeRows = jdbc.queryForList("""
                SELECT a.alarm_id, a.current_level, a.status
                  FROM drilling_alarm a
                  LEFT JOIN anti_collision_task_well r ON r.task_id=a.task_id AND r.role='REFERENCE'
                  LEFT JOIN anti_collision_result n ON n.result_id=a.result_id
                 WHERE a.well_group_id=? AND ((?='ANTI_COLLISION_RISK' AND a.alarm_code IN ('ANTI_COLLISION_RISK','ANTI_COLLISION_RED')) OR a.alarm_code=?)
                   AND a.status IN ('OPEN', 'ACKNOWLEDGED')
                   AND ((COALESCE(r.well_id,a.well_id)=? AND COALESCE(n.neighbor_well_id,%1$s)=?)
                     OR (COALESCE(r.well_id,a.well_id)=? AND COALESCE(n.neighbor_well_id,%1$s)=?))
                 ORDER BY a.alarm_id DESC LIMIT 1 FOR UPDATE
                """.formatted(CollisionAlarmEvidenceSql.NEIGHBOR_WELL_ID),
                wellGroupId, alarmCode, alarmCode, referenceWellId, neighborWellId, neighborWellId, referenceWellId);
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
                    (well_group_id, task_id, result_id, well_id, alarm_code, previous_level,
                     current_level, status, message, rule_snapshot_json, create_by)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'OPEN', ?, ?, ?)
                """, wellGroupId, taskId, resultId, referenceWellId, alarmCode, previous, risk,
                message, thresholdJson, ShiroUtils.getLoginName());
    }

    private void persistPlan(Map<String, Object> payload, Map<String, Object> result)
    {
        resultStore.save("REPLANNING",payload,result,ShiroUtils.getLoginName());
    }

    private void persistPlanCollisionDesign(Long wellGroupId, Long wellId, Long surveyId,
                                            Long planId, Map<String, Object> result)
    {
        storePlanCollision(jdbc,wellGroupId,wellId,surveyId,planId,result,ShiroUtils.getLoginName());
    }

    static Map<String,Object> savedPlanCollision(JdbcTemplate db,Long wellGroupId,Long planId) {
        var rows=db.queryForList("SELECT JSON_EXTRACT(result_json,'$.collision_evaluation') AS result_json FROM trajectory_plan WHERE plan_id=? AND well_group_id=?",planId,wellGroupId);
        return rows.isEmpty()?Map.of():SourceRegistryController.obj(rows.get(0).get("result_json"));
    }

    static void storePlanCollision(JdbcTemplate db,Long wellGroupId,Long wellId,Long surveyId,
                                   Long planId,Map<String,Object> result,String actor) {
        Object collision=result.get("collision_evaluation");
        if(!(collision instanceof Map<?,?>))collision=Map.of();
        int updated=db.update("UPDATE trajectory_plan SET result_json=JSON_SET(COALESCE(result_json,JSON_OBJECT()),'$.collision_evaluation',CAST(? AS JSON)) WHERE plan_id=? AND well_group_id=? AND well_id=? AND current_survey_version_id=?",
          JSON.toJSONString(collision),planId,wellGroupId,wellId,surveyId);
        if(updated!=1)throw new IllegalArgumentException("规划方案不存在或版本不匹配");
    }

    /**
     * Store the immutable version/configuration references used by a plan.
     * The bound request also contains full history and nine neighbor station
     * arrays for the numerical service; persisting those arrays again in a
     * JSON column makes the synchronous gateway commit unnecessarily slow and
     * duplicates data already held by the trajectory-version tables.
     */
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

    private void requireCurrentSurvey(Long wellGroupId, Long wellId)
    {
        Integer count = jdbc.queryForObject("""
                SELECT COUNT(*) FROM drilling_well w
                  JOIN drilling_trajectory_version v ON v.well_id=w.well_id AND v.is_current='1'
                 WHERE w.well_group_id=? AND w.well_id=? AND w.status <> 'ARCHIVED'
                   AND NOT EXISTS(SELECT 1 FROM @@FILE_SQL_DIRECTORIES@@ en WHERE en.well_group_id=w.well_group_id
                     AND en.well_id=w.well_id AND en.node_type='WELL' AND en.entity_kind='PLANNED_RELIEF'
                     AND en.status='ACTIVE')
                """ .replace("@@FILE_SQL_DIRECTORIES@@",FileSql.DIRECTORIES), Integer.class, wellGroupId, wellId);
        if (count == null || count == 0)
            throw new IllegalArgumentException("realtime ingest requires an active survey version for this well");
    }

    /** Save raw events before calling FastAPI; PENDING rows are replayed on the next request. */
    private RealtimeInputCounts persistRealtimeInputs(Map<String, Object> payload, Long wellGroupId, Long wellId, String source)
    {
        Object rawEvents = payload.get("events");
        if (rawEvents != null && !(rawEvents instanceof List<?>))
            throw new IllegalArgumentException("events must be an array");
        int invalidCount = 0;
        int duplicates = 0;
        int lateCount = 0;
        if (!(rawEvents instanceof List<?> events)) return new RealtimeInputCounts(0, 0, 0, 0, 0);
        var alignment=new RealtimeTimestampAlignment();
        var timedDepths=new ArrayList<Double>();
        for(Object raw:events)if(raw instanceof Map<?,?> row&&row.get("timestamp")!=null){
            try{double md=eventNumber(stringMap(row),"md","measured_depth","measuredDepth");if(Double.isFinite(md))timedDepths.add(md);}catch(IllegalArgumentException ignored){}
        }
        if(!timedDepths.isEmpty()){
            // Serialize admission so a concurrent source sees the durable pending batch.
            lockWell(wellId);
            double from=Collections.min(timedDepths)-1e-6,to=Collections.max(timedDepths)+1e-6;
            for(var row:jdbc.queryForList("SELECT source_name,md,observed_at FROM drilling_mwd_measurement WHERE well_group_id=? AND wellbore_id=? AND md BETWEEN ? AND ? AND observed_at IS NOT NULL AND source_name<>?",wellGroupId,payload.get("wellbore_id"),from,to,source))
                alignment.seed(String.valueOf(row.get("source_name")),number(row.get("md"),0),row.get("observed_at"));
            // A second source with identical geometry is deduplicated at publication,
            // but its validated timestamp still constrains subsequent sources.
            for(var row:jdbc.queryForList("SELECT source_name,raw_event_json FROM drilling_realtime_ingest_event WHERE well_group_id=? AND well_id=? AND source_name<>? AND source_name LIKE ? AND status IN ('PENDING','READY','COMMITTED','DUPLICATE') AND (COALESCE(JSON_EXTRACT(raw_event_json,'$.md'),JSON_EXTRACT(raw_event_json,'$.measured_depth'),JSON_EXTRACT(raw_event_json,'$.measuredDepth'))+0) BETWEEN ? AND ?",wellGroupId,wellId,source,"%:wellbore:"+payload.get("wellbore_id"),from,to)){
                var event=SourceRegistryController.obj(row.get("raw_event_json"));
                try{alignment.seed(String.valueOf(row.get("source_name")),eventNumber(event,"md","measured_depth","measuredDepth"),event.get("timestamp"));}catch(IllegalArgumentException ignored){}
            }
        }
        // The live trajectory is append-only. Disorder is quarantined before normalization,
        // including disorder inside one delivery; sorting must not silently publish it.
        Double newestMd=jdbc.queryForObject("SELECT MAX(v.max_md) FROM drilling_trajectory_head h JOIN drilling_trajectory_version v ON v.survey_version_id=h.survey_version_id WHERE h.wellbore_id=? AND h.trajectory_kind='ACTUAL'",Double.class,payload.get("wellbore_id"));
        for (Object raw : events)
        {
            if (!(raw instanceof Map<?, ?> sourceEvent))
            {
                invalidCount++;
                realtimeIssue(wellGroupId, wellId, optionalLong(payload.get("wellbore_id")), "INVALID",
                        "INVALID:" + source + ":NON_OBJECT:" + String.valueOf(raw),
                        Map.of("value", raw == null ? "null" : String.valueOf(raw)), "实时事件必须是对象", "已自动隔离并标注非对象报文，未提交正式测点");
                continue;
            }
            Map<String, Object> event = new LinkedHashMap<>();
            sourceEvent.forEach((key, value) -> event.put(String.valueOf(key), value));
            // The enclosing authenticated connector defines stream identity.
            // A device-provided source must not bypass wellbore isolation or
            // leave durable inbox rows permanently in PENDING state.
            if(event.containsKey("source"))event.put("device_source",event.get("source"));
            event.put("source",source);
            try {
                Object eventWellId = first(event, "well_id", "well", "wellName");
                if (eventWellId != null && !wellId.equals(requiredLongFromValue(eventWellId)))
                    throw new IllegalArgumentException("event well_id must match the numeric well_id in the request");
                event.put("well_id", String.valueOf(wellId));
                double md = eventNumber(event, "md", "measured_depth", "measuredDepth");
                double inclination = eventNumber(event, "inclination", "inc");
                double azimuth = eventNumber(event, "azimuth", "azi");
                for(String field:List.of("north","east","northing","easting","offset_north","offset_east","offset_n","offset_e","tvd","dogleg","dls","curvature","dogleg_angle","build_rate","turn_rate","horizontal_length","total_displacement","closure_distance","closure_azimuth","toolface","toolface_deg","rpm","wob","rop","flow_rate","flow","standpipe_pressure","pressure","temperature","gamma","resistivity","gravity_x","gravity_y","gravity_z","magnetic_x","magnetic_y","magnetic_z","total_gravity","total_magnetic","shock","vibration","torque","mud_density","viscosity","plastic_viscosity","apparent_viscosity"))
                    if(event.get(field)!=null)eventNumber(event,field);
                if (md < 0 || inclination < 0 || inclination > 180 || azimuth < 0 || azimuth >= 360)
                    throw new IllegalArgumentException("非法测点：测深="+md+" m（应≥0），井斜角="+inclination+"°（应为0～180），方位角="+azimuth+"°（应为0～360且不含360）");
                alignment.check(source,md,event.get("timestamp"));
            } catch (IllegalArgumentException ex) {
                String type=missingRealtimeFields(event).isEmpty()?"INVALID":"MISSING";
                realtimeIssue(wellGroupId,wellId,optionalLong(payload.get("wellbore_id")),type,type+":"+source+":"+JSON.toJSONString(event),event,type.equals("MISSING")?"缺少必填字段："+String.join("、",missingRealtimeFields(event)):ex.getMessage(),"已自动隔离该记录，保留原始报文及异常标注；未提交正式测点，未自动补值");
                invalidCount++;
                continue;
            }
            String key = realtimeEventKey(source, wellId, event);
            if(jdbc.update("INSERT IGNORE INTO drilling_realtime_event_identity(well_group_id,well_id,source_name,event_key) VALUES(?,?,?,?)",wellGroupId,wellId,source,key)==0){
                duplicates++;
                realtimeIssue(wellGroupId,wellId,optionalLong(payload.get("wellbore_id")),"DUPLICATE","DUPLICATE:"+source+":"+key,event,"来源、井眼与事件键重复："+key,"已自动隔离重复输入并标注，保留首条记录，未重复写入正式测点");
                continue;
            }
            int inserted = jdbc.update("""
                    INSERT IGNORE INTO drilling_realtime_ingest_event
                        (well_group_id, well_id, source_name, event_key, raw_event_json, status)
                    VALUES (?, ?, ?, ?, ?, 'PENDING')
                    """, wellGroupId, wellId, source, key, JSON.toJSONString(event));
            if(inserted>0){
                double md=eventNumber(event,"md","measured_depth","measuredDepth");
                if(newestMd!=null && md<newestMd){
                    updateRealtimeEvent(wellGroupId,wellId,source,key,"LATE","接收井深 "+md+" m 小于已接收或已提交最大井深 "+newestMd+" m",null);
                    lateCount++;
                }else newestMd=md;
            }
            if (inserted == 0) {
                duplicates++;
                realtimeIssue(wellGroupId,wellId,optionalLong(payload.get("wellbore_id")),"DUPLICATE","DUPLICATE:"+source+":"+key,event,"事件键重复："+key,"已自动隔离重复输入并标注，保留首条记录，未重复写入正式测点");
            }
        }
        return new RealtimeInputCounts(invalidCount, duplicates, lateCount,alignment.samples(),alignment.maxSkewMs());
    }

    private void markRealtimeRejectedEvents(Map<String, Object> result, Long wellGroupId, Long wellId,
                                            String source, List<Map<String, Object>> submitted)
    {
        Object rawInvalid = result.get("invalid");
        if (rawInvalid instanceof List<?> invalidRows)
        {
            for (Object item : invalidRows)
            {
                if (!(item instanceof Map<?, ?> invalid)) continue;
                int index = (int) number(invalid.get("index"), -1);
                if (index < 0 || index >= submitted.size()) continue;
                String key = realtimeEventKey(source, wellId, submitted.get(index));
                updateRealtimeEvent(wellGroupId, wellId, source, key, "INVALID",
                        textOr(invalid.get("reason"), "invalid event"), null);
            }
        }
        Object rawLate = result.get("out_of_order_events");
        if (rawLate instanceof List<?> lateRows)
        {
            for (Object item : lateRows)
            {
                if (!(item instanceof Map<?, ?> raw)) continue;
                Map<String, Object> event = stringMap(raw);
                updateRealtimeEvent(wellGroupId, wellId, source, realtimeEventKey(source, wellId, event),
                        "LATE", "测点井深早于已提交水位，已移入隔离记录", null);
            }
        }
    }

    private Long persistRealtimeSurvey(Long wellGroupId, Long wellId, Long boreId, String source,
                                       List<Map<String, Object>> accepted, String actor)
    {
        lockWell(wellId);
        Map<String, Object> current = boreId==null ? jdbc.queryForMap("""
                SELECT survey_version_id, version_no, config_version, config_snapshot_json, source_format, import_mode, quality_summary_json
                  FROM drilling_trajectory_version
                 WHERE well_id=? AND is_current='1' FOR UPDATE
                """, wellId) : realtimeParent(wellId,boreId);
        Long currentVersionId = ((Number) current.get("survey_version_id")).longValue();
        boolean initial="DESIGN".equals(current.get("trajectory_kind"));
        if(initial)TrajectoryProvenance.confirmedRoot(jdbc,currentVersionId);
        List<Map<String, Object>> previous = initial ? List.of() : jdbc.queryForList("""
                SELECT station_id, md, inclination, azimuth, north, east, tvd, dogleg, curvature,
                       source_timestamp, raw_json
                  FROM drilling_trajectory_station WHERE survey_version_id=? ORDER BY md
                """, currentVersionId);
        if (!initial && previous.isEmpty())
            throw new IllegalArgumentException("active survey version has no stations; import a baseline survey first");

        Map<BigDecimal, Map<String, Object>> byMd = new java.util.TreeMap<>();
        double maxMd = -1;
        for (Map<String, Object> station : previous)
        {
            byMd.put(decimalKey(station.get("md")), station);
            maxMd = Math.max(maxMd, number(station.get("md"), 0));
        }
        List<Map<String, Object>> ordered = new ArrayList<>(accepted);
        ordered.sort((left, right) -> Double.compare(eventNumber(left, "md"), eventNumber(right, "md")));
        List<Map<String, Object>> additions = new ArrayList<>();
        Map<BigDecimal, Map<String, Object>> additionByMd = new java.util.TreeMap<>();
        for (Map<String, Object> event : ordered)
        {
            String eventSource = textOr(event.get("source"), source);
            String eventKey = realtimeEventKey(eventSource, wellId, event);
            BigDecimal mdKey = decimalKey(eventNumber(event, "md"));
            Map<String, Object> existing = byMd.get(mdKey);
            if (existing != null)
            {
                boolean same = close(number(existing.get("inclination"), 0), eventNumber(event, "inclination"))
                        && close(number(existing.get("azimuth"), 0), eventNumber(event, "azimuth"));
                updateRealtimeEvent(wellGroupId, wellId, eventSource, eventKey,
                        same ? "DUPLICATE" : "CONFLICT",
                        same ? "station already exists with the same angles" : "MD already exists with different angles",
                        same ? currentVersionId : null);
                continue;
            }
            Map<String, Object> sameMdAddition = additionByMd.get(mdKey);
            if (sameMdAddition != null)
            {
                boolean same = close(eventNumber(sameMdAddition, "inclination"), eventNumber(event, "inclination"))
                        && close(eventNumber(sameMdAddition, "azimuth"), eventNumber(event, "azimuth"));
                updateRealtimeEvent(wellGroupId, wellId, eventSource, eventKey,
                        same ? "DUPLICATE" : "CONFLICT",
                        same ? "duplicate station in realtime batch" : "conflicting stations share the same MD",
                        same ? currentVersionId : null);
                continue;
            }
            if (eventNumber(event, "md") <= maxMd)
            {
                updateRealtimeEvent(wellGroupId, wellId, eventSource, eventKey,
                        "LATE", "测点井深未超过当前实钻轨迹末端井深："+maxMd, null);
                continue;
            }
            additionByMd.put(mdKey, event);
            additions.add(event);
            maxMd = eventNumber(event, "md");
        }
        if (additions.isEmpty()) return null;

        // Keep the immutable prefix exactly as stored (including database rounding).
        // Only calculate new MC segments from the final corrected parent station.
        Map<String, Object> firstStation = initial ? null : previous.get(previous.size()-1);
        List<Map<String, Object>> inputStations = new ArrayList<>();
        if(initial && Math.abs(eventNumber(additions.get(0),"md"))>1e-7)
            throw new IllegalArgumentException("首次实时接入须包含 MD=0 的井口测点；已接收数据保留待重试");
        if(!initial)inputStations.add(Map.of("md",firstStation.get("md"),"inclination",firstStation.get("inclination"),"azimuth",firstStation.get("azimuth")));
        for (Map<String, Object> event : additions)
            inputStations.add(Map.of("md", eventNumber(event, "md"),
                    "inclination", eventNumber(event, "inclination"), "azimuth", eventNumber(event, "azimuth")));
        Map<String, Object> calculation = new LinkedHashMap<>();
        calculation.put("stations", inputStations);
        var frame=initial ? SourceRegistryController.obj(current.get("reference_json")) : Map.<String,Object>of();
        if(initial)for(String key:List.of("origin_north","origin_east","origin_tvd"))
            if(!(frame.get(key) instanceof Number n)||!Double.isFinite(n.doubleValue()))
                throw new IllegalArgumentException("已确认设计缺少井口坐标基准："+key);
        calculation.put("origin_north", initial ? frame.get("origin_north") : firstStation.get("north"));
        calculation.put("origin_east", initial ? frame.get("origin_east") : firstStation.get("east"));
        calculation.put("origin_tvd", initial ? frame.get("origin_tvd") : firstStation.get("tvd"));
        Map<String, Object> calculated = calculateRealtimeStations(calculation);
        if (!(calculated.get("stations") instanceof List<?> calculatedRows)
                || calculatedRows.size() != inputStations.size())
            throw new IllegalStateException("algorithm service returned an incomplete calculated survey");

        Integer nextVersion = trajectoryVersions.nextSnapshotNumber(wellId);
        jdbc.update("UPDATE drilling_trajectory_version SET is_current='0' WHERE well_id=? AND is_current='1'", wellId);
        double finalMd = eventNumber(additions.get(additions.size() - 1), "md");
        jdbc.update("""
                INSERT INTO drilling_trajectory_version
                    (well_id, version_no, parent_version_id, config_version, import_mode,
                     source_format, max_md, is_current, quality_summary_json, config_snapshot_json, create_by)
                VALUES (?, ?, ?, ?, 'INCREMENTAL', 'REALTIME', ?, '1', ?, ?, ?)
                """, wellId, nextVersion, currentVersionId, current.get("config_version"), finalMd,
                JSON.toJSONString(RealtimeDataVersions.metadata(current, source, additions.size())), current.get("config_snapshot_json"),
                actor);
        Long versionId = jdbc.queryForObject("""
                SELECT survey_version_id FROM drilling_trajectory_version WHERE well_id=? AND version_no=?
                """, Long.class, wellId, nextVersion);

        // The historical prefix is immutable. Copy it inside MySQL in one
        // statement, retaining raw source values and timestamps exactly; a
        // per-station JDBC INSERT made one incoming frame cost thousands of
        // database round trips before the scan could even be scheduled.
        int copied=initial ? 0 : jdbc.update("""
                INSERT INTO drilling_trajectory_station
                    (survey_version_id,md,inclination,azimuth,north,east,tvd,dogleg,curvature,source_timestamp,raw_json)
                SELECT ?,md,inclination,azimuth,north,east,tvd,dogleg,curvature,source_timestamp,raw_json
                FROM drilling_trajectory_station WHERE survey_version_id=?
                """,versionId,currentVersionId);
        if(copied!=previous.size())throw new IllegalStateException("历史测点复制数量不一致，已回滚版本");
        List<Object[]> newRows=new ArrayList<>();
        for(int i=initial?0:1;i<calculatedRows.size();i++) {
            if(!(calculatedRows.get(i) instanceof Map<?,?> raw))throw new IllegalStateException("calculated station must be an object");
            var station=stringMap(raw);var event=additions.get(initial?i:i-1);
            var audit=new LinkedHashMap<>(station);audit.put("realtime",event);audit.put("source",source);
            newRows.add(new Object[]{versionId,eventNumber(station,"md"),eventNumber(station,"inclination"),
                eventNumber(station,"azimuth"),eventNumber(station,"north"),eventNumber(station,"east"),eventNumber(station,"tvd"),
                nullableNumber(station.get("dogleg")),nullableNumber(station.get("curvature")),
                parseSourceTimestamp(event.get("timestamp")),JSON.toJSONString(audit)});
        }
        jdbc.batchUpdate("""
                INSERT INTO drilling_trajectory_station
                    (survey_version_id,md,inclination,azimuth,north,east,tvd,dogleg,curvature,source_timestamp,raw_json)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)
                """,newRows);
        if(initial)trajectoryVersions.registerInitialRealtimeSnapshot(versionId,currentVersionId,boreId);
        else trajectoryVersions.registerActualSnapshot(versionId,currentVersionId,"INCREMENTAL",eventNumber(firstStation,"md"));
        Long publishedBore=jdbc.queryForObject("SELECT wellbore_id FROM drilling_trajectory_version WHERE survey_version_id=?",Long.class,versionId);
        engineeringLibrary.registerImportedTrajectory(wellGroupId,wellId,publishedBore,versionId,null,"ACTUAL","实时测斜","","TRAJECTORY_DATA");
        // Retain cleaned drilling channels as formal MWD records with their real stream source.
        var measurementRows=new ArrayList<Object[]>();
        for(var event:additions){
            var values=EngineeringFieldNames.additionalMeasurements(event);
            if(values.isEmpty())continue;
            values.put("md",event.get("md"));if(event.get("timestamp")!=null)values.put("timestamp",event.get("timestamp"));
            measurementRows.add(new Object[]{wellGroupId,publishedBore,versionId,source,source,0,NativeEngineSupport.hash(SurveyVersionMetadata.canonical(event)),event.get("md"),event.get("timestamp"),JSON.toJSONString(values),JSON.toJSONString(event.getOrDefault("_units",Map.of()))});
        }
        DrillingRowInsert.insert(jdbc,"INSERT INTO drilling_mwd_measurement(well_group_id,wellbore_id,survey_version_id,source_name,locator,source_row,record_sha256,md,observed_at,values_json,units_json) VALUES",measurementRows," ON DUPLICATE KEY UPDATE measurement_id=measurement_id");
        for (Map<String, Object> event : additions)
            updateRealtimeEvent(wellGroupId, wellId, textOr(event.get("source"), source),
                    realtimeEventKey(textOr(event.get("source"), source), wellId, event),
                    "COMMITTED", "survey version created", versionId);
        TrajectoryProvenance.realtime(jdbc,versionId,currentVersionId,source,additions.size(),actor,initial);
        businessEvents.versionChange(wellGroupId,actor,"INCREMENTAL","SURVEY","SURVEY:"+versionId,Map.of("parent_version_id",currentVersionId,"source",source,"appended_stations",additions.size()));
        return versionId;
    }

    private Map<String,Object> realtimeParent(Long wellId,Long boreId) {
        // Sort only head identifiers; a design reference can contain thousands of nodes.
        Long parent=jdbc.queryForObject("SELECT survey_version_id FROM drilling_trajectory_head WHERE wellbore_id=? AND trajectory_kind IN ('ACTUAL','DESIGN') ORDER BY trajectory_kind='ACTUAL' DESC LIMIT 1",Long.class,boreId);
        return jdbc.queryForMap("SELECT v.survey_version_id,v.version_no,v.config_version,v.config_snapshot_json,v.source_format,v.import_mode,v.quality_summary_json,t.trajectory_kind,t.reference_json FROM drilling_trajectory_version v JOIN drilling_trajectory_version t ON t.survey_version_id=v.survey_version_id WHERE v.survey_version_id=? AND v.well_id=? AND t.wellbore_id=? FOR UPDATE",parent,wellId,boreId);
    }

    /** Serialize concurrent incremental versions for one well. */
    private void lockWell(Long wellId)
    {
        Long locked = jdbc.queryForObject(
                "SELECT well_id FROM drilling_well WHERE well_id=? FOR UPDATE", Long.class, wellId);
        if (locked == null)
            throw new IllegalArgumentException("well does not exist");
    }

    private Map<String, Object> calculateRealtimeStations(Map<String, Object> body)
    {
        try
        {
            HttpRequest request = com.ruoyi.web.controller.drilling.AlgorithmServiceAuth.request(URI.create(nativeEngine==null?algorithmBaseUrl()+"/survey/calculate":nativeEngine.endpoint("/survey/calculate")))
                    .timeout(Duration.ofMinutes(2)).header("Accept", MediaType.APPLICATION_JSON_VALUE)
                    .header("Content-Type", MediaType.APPLICATION_JSON_VALUE)
                    .POST(HttpRequest.BodyPublishers.ofString(JSON.toJSONString(body))).build();
            HttpResponse<byte[]> response = httpClient.send(request, HttpResponse.BodyHandlers.ofByteArray());
            if (response.statusCode() < 200 || response.statusCode() >= 300)
                throw new IllegalStateException("survey calculation failed: " + new String(response.body(), StandardCharsets.UTF_8));
            return parseJsonBody(response.body());
        }
        catch (IOException ex) { throw new IllegalStateException("survey calculation service is unavailable", ex); }
        catch (InterruptedException ex)
        {
            Thread.currentThread().interrupt();
            throw new IllegalStateException("survey calculation was interrupted", ex);
        }
    }

    private void updateRealtimeEvent(Long wellGroupId, Long wellId, String source, String eventKey,
                                     String status, String message, Long surveyVersionId)
    {
        int changed=jdbc.update("""
                UPDATE drilling_realtime_ingest_event
                   SET status=?, status_message=?, survey_version_id=?, resolved_time=CURRENT_TIMESTAMP
                 WHERE well_group_id=? AND well_id=? AND source_name=? AND event_key=? AND status IN ('PENDING','READY')
                """, status, message, surveyVersionId, wellGroupId, wellId, source, eventKey);
        if(changed>0&&Set.of("INVALID","LATE","CONFLICT","DUPLICATE").contains(status)){
            var raw=jdbc.queryForMap("SELECT event_id,raw_event_json FROM drilling_realtime_ingest_event WHERE well_group_id=? AND well_id=? AND source_name=? AND event_key=?",wellGroupId,wellId,source,eventKey);
            Long bore=null;int index=source.lastIndexOf(":wellbore:");if(index>=0)bore=optionalLong(source.substring(index+10));
            String type=status.equals("LATE")?"OUT_OF_ORDER":status.equals("DUPLICATE")?"DUPLICATE":"INVALID";
            realtimeIssue(wellGroupId,wellId,bore,type,"EVENT:"+raw.get("event_id"),SourceRegistryController.obj(raw.get("raw_event_json")),message,"已自动隔离并标注该记录，未覆盖当前轨迹，未写入本次新增正式测点");
        }
    }

    private static List<String> missingRealtimeFields(Map<String,Object> event){
        var fields=new ArrayList<String>();
        for(String[] names:new String[][]{{"md","measured_depth","measuredDepth"},{"inclination","inc"},{"azimuth","azi"}}){Object value=first(event,names);if(value==null||value.toString().isBlank())fields.add(names[0]);}
        return fields;
    }
    private void realtimeIssue(Long group,Long well,Long bore,String type,String origin,Map<String,Object> event,String reason,String action){
        var raw=new LinkedHashMap<String,Object>();raw.put("event",event);raw.put("wellbore_id",bore);raw.put("processing_action",action);
        businessEvents.quality(group,well,null,type,origin,raw,reason);
    }

    private void markRealtimeEventsReady(Long wellGroupId, Long wellId, String source,
                                        List<Map<String, Object>> accepted)
    {
        for (Map<String, Object> event : accepted)
        {
            String eventSource = textOr(event.get("source"), source);
            String eventKey = realtimeEventKey(eventSource, wellId, event);
            Map<String, Object> stored = new LinkedHashMap<>(event);
            stored.put("source", eventSource);
            stored.put("well_id", String.valueOf(wellId));
            jdbc.update("""
                    UPDATE drilling_realtime_ingest_event
                       SET status='READY', raw_event_json=?, status_message='normalized by algorithm service'
                     WHERE well_group_id=? AND well_id=? AND source_name=? AND event_key=? AND status='PENDING'
                    """, JSON.toJSONString(stored), wellGroupId, wellId, eventSource, eventKey);
        }
    }

    private List<Map<String, Object>> loadRealtimeReadyEvents(Long wellGroupId, Long wellId, String source)
    {
        List<Map<String, Object>> rows = jdbc.queryForList("""
                SELECT raw_event_json FROM drilling_realtime_ingest_event
                 WHERE well_group_id=? AND well_id=? AND source_name=? AND status='READY' ORDER BY event_id
                """, wellGroupId, wellId, source);
        List<Map<String, Object>> events = new ArrayList<>();
        for (Map<String, Object> row : rows)
        {
            Map<String, Object> event = JSON.parseObject(jsonText(row.get("raw_event_json")), Map.class);
            event.put("source", source);
            event.put("well_id", String.valueOf(wellId));
            events.add(event);
        }
        return events;
    }

    private List<Map<String, Object>> uniqueRealtimeEvents(List<Map<String, Object>> input,
                                                           String source, Long wellId)
    {
        Map<String, Map<String, Object>> unique = new LinkedHashMap<>();
        for (Map<String, Object> event : input)
        {
            String eventSource = textOr(event.get("source"), source);
            unique.putIfAbsent(realtimeEventKey(eventSource, wellId, event), event);
        }
        return new ArrayList<>(unique.values());
    }

    private List<Map<String, Object>> realtimeEvents(Map<String, Object> result)
    {
        Map<String, Map<String, Object>> unique = new LinkedHashMap<>();
        for (String field : List.of("accepted", "flushed"))
        {
            Object value = result.get(field);
            if (!(value instanceof List<?> rows)) continue;
            for (Object row : rows)
            {
                if (!(row instanceof Map<?, ?> raw)) continue;
                Map<String, Object> event = stringMap(raw);
                String source = textOr(event.get("source"), textOr(result.get("source"), ""));
                unique.putIfAbsent(realtimeEventKey(source, requiredLongFromValue(event.get("well_id")), event), event);
            }
        }
        return new ArrayList<>(unique.values());
    }

    private String realtimeEventKey(String source, Long wellId, Map<String, Object> event)
    {
        double md = eventNumber(event, "md", "measured_depth", "measuredDepth");
        String sequence = textOr(first(event, "sequence", "seq"), "");
        String canonicalMd = BigDecimal.valueOf(md).setScale(6, RoundingMode.HALF_EVEN).toPlainString();
        try
        {
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(
                    (source + "\n" + wellId + "\n" + sequence + "\n" + canonicalMd).getBytes(StandardCharsets.UTF_8));
            return java.util.HexFormat.of().formatHex(digest);
        }
        catch (java.security.NoSuchAlgorithmException ex) { throw new IllegalStateException("SHA-256 is unavailable", ex); }
    }

    private static Long requiredLongFromValue(Object value)
    {
        Long parsed = optionalLong(value);
        if (parsed == null || parsed <= 0) throw new IllegalArgumentException("event well_id must be a positive numeric well id");
        return parsed;
    }

    private static double eventNumber(Map<?, ?> event, String... names)
    {
        Object value = first(event, names);
        if (value == null) throw new IllegalArgumentException(names[0] + " is required for each realtime event");
        double number;
        try { number=number(value, Double.NaN); }
        catch (IllegalArgumentException invalid) { throw new IllegalArgumentException("字段 "+names[0]+" 必须为有效数值，实际值："+value); }
        if (!Double.isFinite(number)) throw new IllegalArgumentException("字段 "+names[0]+" 必须为有限数值，实际值："+value);
        return number;
    }

    private static Object first(Map<?, ?> event, String... names)
    {
        for (String name : names)
        {
            Object value = event.get(name);
            if (value != null && !String.valueOf(value).isBlank()) return value;
        }
        return null;
    }

    private static BigDecimal decimalKey(Object value)
    {
        return BigDecimal.valueOf(number(value, 0)).setScale(6, RoundingMode.HALF_EVEN);
    }

    private static boolean close(double left, double right)
    {
        return Math.abs(left - right) <= 1e-6;
    }

    private static Timestamp parseSourceTimestamp(Object value)
    {
        if (value == null || String.valueOf(value).isBlank()) return null;
        String text = String.valueOf(value).trim();
        try { return Timestamp.from(Instant.parse(text)); }
        catch (DateTimeParseException ignored) { }
        try { return Timestamp.from(OffsetDateTime.parse(text).toInstant()); }
        catch (DateTimeParseException ignored) { }
        try { return Timestamp.valueOf(LocalDateTime.parse(text)); }
        catch (DateTimeParseException | IllegalArgumentException ignored) { }
        try { return Timestamp.valueOf(text); }
        catch (IllegalArgumentException ignored) { return null; }
    }

    private static String jsonText(Object value)
    {
        if (value == null) throw new IllegalArgumentException("stored realtime event is empty");
        if (value instanceof byte[] bytes) return new String(bytes, StandardCharsets.UTF_8);
        return String.valueOf(value);
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> parseJsonBody(byte[] body)
    {
        if (body == null || body.length == 0) throw new IllegalArgumentException("JSON request body is required");
        try { return JSON.parseObject(body, Map.class); }
        catch (RuntimeException ex) { throw new IllegalArgumentException("invalid JSON request body", ex); }
    }

    private static Long requiredLong(Map<String, Object> payload, String key)
    {
        Long value = optionalLong(payload.get(key));
        if (value == null || value <= 0) throw new IllegalArgumentException(key + " is required and must be positive");
        return value;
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

    private static Double nullableNumber(Object value)
    {
        return value == null ? null : number(value, 0.0);
    }

    private static double number(Object value, double fallback)
    {
        if (value == null) return fallback;
        try { return value instanceof Number n ? n.doubleValue() : Double.parseDouble(String.valueOf(value)); }
        catch (NumberFormatException ex) { throw new IllegalArgumentException("numeric algorithm value is invalid"); }
    }

    private static long planningTransportTimeoutSeconds(byte[] body)
    {
        double wait = 30.0;
        try
        {
            @SuppressWarnings("unchecked") Map<String, Object> payload =
                    body == null ? Map.of() : JSON.parseObject(body, Map.class);
            wait = number(payload.get("execution_timeout_seconds"), wait);
            if (!Double.isFinite(wait) || wait < 1.0) wait = 30.0;
        }
        catch (RuntimeException ignored)
        {
            wait = 30.0;
        }
        // The HTTP deadline is only a small serialization/transport grace
        // period above the configured algorithm wait.  Do not impose an
        // application-level 10 s (or 300 s) ceiling here.
        double rounded = Math.ceil(wait);
        if (rounded >= Long.MAX_VALUE - 5.0) return Long.MAX_VALUE;
        return (long)rounded + 5L;
    }

    private static String textOr(Object value, String fallback)
    {
        return value == null || String.valueOf(value).isBlank() ? fallback : String.valueOf(value);
    }

    /**
     * Expand algorithm requests from the active wellGroupId snapshot.  Geometry,
     * target and survey data still come from the request; operational controls
     * cannot be changed by a client that bypasses the wellGroupId configuration UI.
     */
    private byte[] applyFieldAlgorithmConfiguration(String path, String method, byte[] body)
    {
        if (!"POST".equalsIgnoreCase(method) || body == null || body.length == 0 || !isJsonPath(path)) return body;
        if (!(path.startsWith("/anti-collision/") || path.startsWith("/trajectory-plan/"))) return body;
        @SuppressWarnings("unchecked") Map<String, Object> payload = JSON.parseObject(body, Map.class);
        return applyFieldAlgorithmConfiguration(path, method, payload);
    }

    private byte[] applyFieldAlgorithmConfiguration(String path, String method, Map<String, Object> payload)
    {
        return applyFieldAlgorithmConfiguration(path, method, payload, null);
    }

    private byte[] applyFieldAlgorithmConfiguration(String path, String method, Map<String, Object> payload,
            Map<String, Object> stageTiming)
    {
        if (!"POST".equalsIgnoreCase(method) || payload == null || !isJsonPath(path))
            return payload == null ? new byte[0] : JSON.toJSONBytes(payload);
        if (!(path.startsWith("/anti-collision/") || path.startsWith("/trajectory-plan/")))
            return JSON.toJSONBytes(payload);
        Long wellGroupId = wellGroupId(payload);
        long stage = System.nanoTime();
        Map<String, Object> defaults = loadFieldDefaults(wellGroupId, stageTiming);
        putStageTiming(stageTiming, "field_defaults_total_seconds", stage);
        stage = System.nanoTime();
        nativeEngine.requireConfiguration(wellGroupId, stageTiming);
        putStageTiming(stageTiming, "require_confirmation_total_seconds", stage);
        stage = System.nanoTime();
        if(path.endsWith("/network-scan")||path.startsWith("/trajectory-plan/"))payload.put("screening",NeighborSelectionPolicy.screeningSettings(defaults));
        if (path.startsWith("/anti-collision/")) {
            payload.put("mode","BOTH");
            payload.putIfAbsent("step",value(defaults,"scanStep",1.0));
            payload.putIfAbsent("thresholds",collisionThresholds(defaults));
        } else {
            Map<?,?> configuredPlanning=map(defaults.get("planning"));
            Map<?,?> requestedNative=map(payload.get("native_options"));
            String requestedScene=String.valueOf(requestedNative.getOrDefault("planning_scene",null));
            Map<?,?> p=ReplanningScenarios.SCENES.contains(requestedScene)?ReplanningScenarios.select(configuredPlanning,requestedScene):configuredPlanning;
            boolean perSegment="PER_SEGMENT".equalsIgnoreCase(textOr(payload.get("constraint_mode"),"GLOBAL"));
            Set<String> globalBounds=Set.of("max_dogleg_deg_per_30m","min_dogleg_deg_per_30m","min_segment_length","max_segment_length");
            for(String[] keys:new String[][]{{"sliding_curvature_deg_per_30m","slidingCurvatureDegPer30m"},{"composite_curvature_deg_per_30m","compositeCurvatureDegPer30m"},{"solver","solver"},{"max_dogleg_deg_per_30m","maxDoglegDegPer30m"},{"min_dogleg_deg_per_30m","minDoglegDegPer30m"},{"min_segment_length","minSegmentLength"},{"max_segment_length","maxSegmentLength"},{"max_toolface_change_deg","maxToolfaceChangeDeg"},{"minimum_sf","minimumSf"},{"target_tolerance_m","targetToleranceM"},{"max_iterations","maxIterations"}})
                if(!(perSegment&&globalBounds.contains(keys[0]))&&p.get(keys[1])!=null)payload.putIfAbsent(keys[0],p.get(keys[1]));
            if(payload.containsKey("minimum_sf"))TaskCalculationSettings.positive(payload.get("minimum_sf"),"SF下限");
            Map<String,Object> nativeOptions = new LinkedHashMap<>();
            Object configuredOptions=p.get("nativeOptions");
            if(configuredOptions instanceof Map<?,?> configured) configured.forEach((k,v)->nativeOptions.put(String.valueOf(k),v));
            nativeOptions.remove("scenario_inclination_change_deg");
            nativeOptions.remove("scenario_azimuth_change_deg");
            nativeOptions.remove("known_collision_risk");
            nativeOptions.put("scenario_profiles",configuredPlanning.get("scenarios"));
            Object requestedOptions=payload.get("native_options");
            if(requestedOptions instanceof Map<?,?> requested) {
                // Only native geometry selectors may be changed per task; all
                // other engine budgets remain wellGroupId configuration values.
                if(requested.get("trajectory_mode")!=null) nativeOptions.put("trajectory_mode",requested.get("trajectory_mode"));
                if(requested.get("n_segments")!=null) nativeOptions.put("n_segments",requested.get("n_segments"));
                if(requested.get("arc_segment_model")!=null) nativeOptions.put("arc_segment_model",requested.get("arc_segment_model"));
                for(String key:List.of("planning_scene","scene_selection","target_inclination_tolerance_deg","target_azimuth_tolerance_deg","start_from","target_position_method","target_plane_inclination_deg","target_plane_azimuth_deg","target_deviation_limits_m","collision_scene_method","obstacle_cylinders"))
                    if(requested.get(key)!=null)nativeOptions.put(key,requested.get(key));
                if(requested.get("target_selection") instanceof Map<?,?> targetSelection&&"MANUAL_ORIGINAL_DESIGN_POINT".equals(targetSelection.get("policy"))){
                    var metadata=new LinkedHashMap<String,Object>();
                    for(var key:List.of("policy","survey_version_id","target_design_md"))metadata.put(key,targetSelection.get(key));
                    nativeOptions.put("target_selection",metadata);
                }
            }
            // Online planning waits for convergence, configured iteration or
            // function-evaluation limits, or the configured patience value.
            // Legacy budget keys
            // are intentionally not forwarded because they used to truncate
            // the native solver at 3.5/8/10 seconds.
            nativeOptions.put("realtime_mode", true);
            double configuredWait = number(p.get("realtimeBudgetSeconds"),
                    number(p.get("taskTimeoutSeconds"), 30.0));
            if (!Double.isFinite(configuredWait) || configuredWait < 1.0 || configuredWait != Math.rint(configuredWait))
                throw new IllegalArgumentException("再规划最大等待时间必须为大于等于1秒的整数");
            nativeOptions.put("realtime_max_wait_seconds", configuredWait);
            nativeOptions.remove("realtime_budget_seconds");
            nativeOptions.remove("realtime_solver_budget_seconds");
            payload.put("native_options",nativeOptions);
            // Geometry and segment layout are owned by the supplied engine
            // profile; legacy task presets cannot override this snapshot.
            payload.remove("scenario");
            for(String bound:List.of("min","max"))for(String angle:List.of("Inclination","Azimuth")){
                String key=bound+"_"+angle.toLowerCase(Locale.ROOT)+"_rate_deg_per_30m";
                if(!payload.containsKey(key))payload.put(key,p.get(bound+angle+"RateDegPer30m"));
            }
            payload.remove("segment_count");
            payload.put("collision_constraint","SEPARATION_FACTOR_AND_CENTER_DISTANCE");
            if (nativeOptions.get("centerline_min_distance_m") != null)
                payload.putIfAbsent("centerline_min_distance_m", nativeOptions.get("centerline_min_distance_m"));
            if(payload.containsKey("centerline_min_distance_m")){
                TaskCalculationSettings.positive(payload.get("centerline_min_distance_m"),"最小中心距");
                nativeOptions.put("centerline_min_distance_m",payload.get("centerline_min_distance_m"));
            }
            // Keep the outer worker deadline aligned with the configured
            // patience window. Convergence and iteration/function limits are
            // handled by the native engine before this deadline.
            payload.put("execution_timeout_seconds",(int)Math.ceil(configuredWait));
            payload.putIfAbsent("scan_step",value(defaults,"scanStep",1.0));
        }
        putStageTiming(stageTiming, "request_policy_merge_seconds", stage);
        stage = System.nanoTime();
        // Confirmed wellGroupId error budgets cannot be silently overridden by a task request.
        payload.put("error_model",TaskCalculationSettings.errorModel(errorModel(defaults),payload));
        trajectoryInputs.bind(path,payload,defaults);
        if("/trajectory-plan/solve".equals(path)&&!Boolean.TRUE.equals(map(payload.get("native_options")).get("design_adjustment"))&&!"SURFACE".equals(map(payload.get("native_options")).get("start_from"))){
            var state=replanningProcessing.state(requiredLong(payload,"well_group_id"),requiredLong(payload,"wellbore_id"),SourceRegistryController.id(payload.get("alarm_id")));
            if(!Boolean.TRUE.equals(state.get("can_generate")))throw new IllegalArgumentException("该井眼已有再规划作业已提交且尚未结束，请等待完成");
            var audit=map(state.get("scene_audit"));
            if(!audit.isEmpty()&&(payload.get("alarm_id")!=null||ReplanningProcessing.sameTriggerVersion(state,payload))){
                if(state.get("trigger_survey_version_id")!=null&&!state.get("trigger_survey_version_id").toString().equals(payload.get("current_survey_version_id").toString()))throw new IllegalArgumentException("告警触发轨迹版本已变化，请按最新触发记录处理");
                var options=new LinkedHashMap<>(stringMap(map(payload.get("native_options"))));options.put("trigger_scene_audit",audit);payload.put("native_options",options);
            }
        }
        if(path.endsWith("/network-scan"))CollisionProfileBlocks.bindKnown(jdbc,payload);
        if(path.startsWith("/trajectory-plan/")&&!path.endsWith("/collision-review")){
            var opts=SourceRegistryController.obj(payload.get("native_options"));
            if(!opts.containsKey("trigger_scene_audit")&&!Boolean.TRUE.equals(opts.get("design_adjustment"))&&(path.endsWith("/assess")||"AUTO".equals(opts.getOrDefault("scene_selection","AUTO"))))predictionAssessment.attach(payload,defaults,null);
        }
        putStageTiming(stageTiming, "trajectory_input_binding_seconds", stage);
        // Network scans use NativeEngineSupport's compact, trusted map below.
        // Serializing its full audit snapshot here produces an unused body.
        if(path.endsWith("/network-scan")||path.equals("/trajectory-plan/solve"))return new byte[0];
        // Repeated source/settings maps are values, not JSON references.
        // Python and archived snapshots require each version's full budget.
        return JSON.toJSONString(payload,com.alibaba.fastjson.serializer.SerializerFeature.DisableCircularReferenceDetect).getBytes(StandardCharsets.UTF_8);
    }

    @org.springframework.beans.factory.annotation.Autowired private EngineeringConfigService engineeringConfigs;

    private Map<String, Object> loadFieldDefaults(Long wellGroupId)
    {
        return loadFieldDefaults(wellGroupId, null);
    }

    private Map<String, Object> loadFieldDefaults(Long wellGroupId, Map<String, Object> stageTiming)
    {
        long stage = System.nanoTime();
        com.ruoyi.framework.security.DrillingDataScope.current().requireAccess(wellGroupId);
        putStageTiming(stageTiming, "field_access_seconds", stage);
        stage = System.nanoTime();
        Map<String, Object> defaults = engineeringConfigs.defaults();
        putStageTiming(stageTiming, "engineering_defaults_cache_seconds", stage);
        return defaults;
    }

    private static void putStageTiming(Map<String, Object> timings, String key, long started)
    {
        if (timings != null) timings.put(key, (System.nanoTime() - started) / 1_000_000_000.0);
    }

    private static Long wellGroupId(Map<String, Object> payload)
    {
        Object raw = payload.get("well_group_id");
        if (raw == null) raw = payload.get("wellGroupId");
        if (raw == null) throw new IllegalArgumentException("well_group_id is required");
        try { return raw instanceof Number n ? n.longValue() : Long.valueOf(String.valueOf(raw)); }
        catch (NumberFormatException ex) { throw new IllegalArgumentException("well_group_id must be an integer"); }
    }

    private static Map<String, Object> collisionThresholds(Map<String, Object> defaults)
    {
        Map<?, ?> source = map(defaults.get("thresholds"));
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("red_sf", value(source, "redSf", 1.0));
        result.put("orange_sf", value(source, "orangeSf", 1.5));
        result.put("yellow_sf", value(source, "yellowSf", 2.5));
        result.put("red_distance", value(source, "redDistance", 5.0));
        result.put("error_net_ratio_orange", value(source, "errorNetRatioOrange", 0.5));
        result.put("error_net_ratio_yellow", value(source, "errorNetRatioYellow", 1.0));
        return result;
    }

    private static Map<String, Object> errorModel(Map<String, Object> defaults)
    {
        return NativeEngineSupport.modelPayload(defaults);
    }

    private static Map<String, Object> snakeCaseMap(Map<?, ?> source)
    {
        Map<String, Object> result = new LinkedHashMap<>();
        for (Map.Entry<?, ?> entry : source.entrySet())
        {
            String key = String.valueOf(entry.getKey());
            StringBuilder snake = new StringBuilder();
            for (int i = 0; i < key.length(); i++)
            {
                char ch = key.charAt(i);
                if (Character.isUpperCase(ch)) snake.append('_').append(Character.toLowerCase(ch));
                else snake.append(ch);
            }
            result.put(snake.toString(), entry.getValue());
        }
        return result;
    }

    private static Map<String, Object> snakeCaseMapWithFallback(Object source, Object fallback)
    {
        Map<String, Object> result = snakeCaseMap(map(fallback));
        result.putAll(snakeCaseMap(map(source)));
        return result;
    }

    private static boolean isJsonPath(String path)
    {
        return path.startsWith("/anti-collision/") || path.startsWith("/trajectory-plan/");
    }

    private static Map<?, ?> map(Object value)
    {
        return value instanceof Map<?, ?> result ? result : Map.of();
    }

    private static Object value(Map<?, ?> map, String key, Object fallback)
    {
        return map.get(key) == null ? fallback : map.get(key);
    }

    private static void writeMultipartField(ByteArrayOutputStream output, String boundary, String name, String value)
            throws IOException
    {
        output.write(("--" + boundary + "\r\n").getBytes(StandardCharsets.UTF_8));
        output.write(("Content-Disposition: form-data; name=\"" + escapeHeader(name) + "\"\r\n\r\n")
                .getBytes(StandardCharsets.UTF_8));
        output.write((value == null ? "" : value).getBytes(StandardCharsets.UTF_8));
        output.write("\r\n".getBytes(StandardCharsets.UTF_8));
    }

    private static void writeMultipartFile(ByteArrayOutputStream output, String boundary, String name, String filename,
                                           String contentType, byte[] content) throws IOException
    {
        output.write(("--" + boundary + "\r\n").getBytes(StandardCharsets.UTF_8));
        output.write(("Content-Disposition: form-data; name=\"" + escapeHeader(name) + "\"; filename=\""
                + escapeHeader(filename == null ? "upload.bin" : filename) + "\"\r\n")
                .getBytes(StandardCharsets.UTF_8));
        output.write(("Content-Type: " + (contentType == null ? MediaType.APPLICATION_OCTET_STREAM_VALUE : contentType)
                + "\r\n\r\n").getBytes(StandardCharsets.UTF_8));
        output.write(content == null ? new byte[0] : content);
        output.write("\r\n".getBytes(StandardCharsets.UTF_8));
    }

    private static String escapeHeader(String value)
    {
        return String.valueOf(value).replace("\\", "_").replace("\"", "_").replace("\r", "_").replace("\n", "_");
    }

    private String algorithmBaseUrl()
    {
        String base = algorithmUrl == null ? "" : algorithmUrl.replaceAll("/$", "");
        return base.endsWith("/api/algorithm") ? base : base + "/api/algorithm";
    }

    /**
     * The gateway is the only production entry point to FastAPI.  Keep a small
     * path-to-permission map here so a logged-in user cannot call a different
     * algorithm simply by changing the URL.  Well-group ownership checks
     * remain in the domain controllers because generic algorithm payloads may
     * contain different wellGroupId reference shapes.
     */
    private void authorizePath(String path, String method, byte[] body, String wellGroupIdParameter)
    {
        @SuppressWarnings("unchecked") Map<String, Object> payload = body == null || body.length == 0
                ? Map.of() : JSON.parseObject(body, Map.class);
        authorizePath(path, method, payload, wellGroupIdParameter);
    }

    private void authorizePath(String path, String method, Map<String, Object> payload, String wellGroupIdParameter)
    {
        // Task, file, and inference APIs in FastAPI are worker-facing global
        // interfaces.  User-facing access must go through the Java domain
        // controllers, which bind every task/file/model to an authorized
        // wellGroupId before making the internal service call.
        if (path.startsWith("/internal/") || path.startsWith("/connectors/"))
            throw new ResponseStatusException(HttpStatus.FORBIDDEN, "internal worker endpoint");
        if ("/prediction".equals(path) || path.startsWith("/prediction/"))
            throw new ResponseStatusException(HttpStatus.FORBIDDEN,
                    "use the wellGroupId-scoped prediction task API");
        if (path.startsWith("/train/") || path.startsWith("/files/") || "/files".equals(path)
                || "/infer".equals(path) || "/models".equals(path) || path.startsWith("/models/"))
            throw new ResponseStatusException(HttpStatus.FORBIDDEN,
                    "use the wellGroupId-scoped training, file, model, or inference API");

        if (path.startsWith("/anti-collision"))
        {
            ShiroUtils.getSubject().checkPermission(path.startsWith("/anti-collision/tasks")
                    ? "drilling:wellGroup:view" : "drilling:collision:run");
            if ("POST".equalsIgnoreCase(method)) requireWellGroupRoleFromPayload(payload, "OWNER", "ENGINEER");
        }
        else if (path.startsWith("/trajectory-plan"))
        {
            ShiroUtils.getSubject().checkPermission(path.startsWith("/trajectory-plan/tasks")
                    ? "drilling:wellGroup:view" : "drilling:plan:run");
            if ("POST".equalsIgnoreCase(method)) requireWellGroupRoleFromPayload(payload, "OWNER", "ENGINEER");
        }
        else if (path.startsWith("/prediction"))
        {
            ShiroUtils.getSubject().checkPermission("drilling:prediction:list");
            if ("POST".equalsIgnoreCase(method) && path.startsWith("/prediction/start"))
                requireWellGroupRoleFromPayload(payload, "OWNER", "ENGINEER");
        }
        else if (path.startsWith("/train") || path.startsWith("/resources") || path.startsWith("/models"))
        {
            ShiroUtils.getSubject().checkPermission("drilling:training:list");
            if (path.startsWith("/models")) requireWellGroupAccessFromParameter(wellGroupIdParameter);
            if ("POST".equalsIgnoreCase(method) && (path.startsWith("/train/start") || path.startsWith("/train/stop")))
                ShiroUtils.getSubject().checkPermission("drilling:training:run");
        }
        else if (path.startsWith("/survey"))
        {
            if ("POST".equalsIgnoreCase(method) && path.startsWith("/survey/import"))
            {
                ShiroUtils.getSubject().checkPermission("drilling:well:survey:import");
                requireWellGroupRoleFromParameter(wellGroupIdParameter, "OWNER", "ENGINEER");
            }
            else
                ShiroUtils.getSubject().checkPermission("drilling:well:list");
        }
        else if (path.startsWith("/realtime"))
        {
            ShiroUtils.getSubject().checkPermission("drilling:well:survey:import");
            if ("POST".equalsIgnoreCase(method)) requireWellGroupRoleFromPayload(payload, "OWNER", "ENGINEER");
        }
        else if (path.startsWith("/benchmark"))
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "benchmark comparison is not a system feature");
        else if (path.startsWith("/report"))
        {
            // Reports contain wellGroupId-derived trajectory or plan
            // data. Standalone FastAPI reports remain useful for algorithm
            // tests, but gateway exports must be bound to an accessible
            // wellGroupId.
            ShiroUtils.getSubject().checkPermission("drilling:wellGroup:view");
            if ("POST".equalsIgnoreCase(method)) requireWellGroupAccessFromPayload(payload);
        }
        else
        {
            ShiroUtils.getSubject().checkPermission("drilling:wellGroup:view");
        }
    }

    private void requireWellGroupAccessFromParameter(String rawWellGroupId)
    {
        if (rawWellGroupId == null || rawWellGroupId.isBlank())
            throw new IllegalArgumentException("well_group_id is required for model access");
        final Long wellGroupId;
        try { wellGroupId = Long.valueOf(rawWellGroupId); }
        catch (NumberFormatException ex) { throw new IllegalArgumentException("well_group_id must be an integer"); }
        requireWellGroupAccess(wellGroupId);
    }

    private void requireWellGroupAccess(Long wellGroupId)
    {
        com.ruoyi.framework.security.DrillingDataScope.current().requireAccess(wellGroupId);
    }

    private void requireWellGroupRole(Long wellGroupId, String... allowedRoles)
    {
        com.ruoyi.framework.security.DrillingDataScope.current().requireRole(wellGroupId, allowedRoles);
    }

    private void requireWellGroupRoleFromParameter(String rawWellGroupId, String... allowedRoles)
    {
        if (rawWellGroupId == null || rawWellGroupId.isBlank())
            throw new IllegalArgumentException("well_group_id is required for survey import");
        final Long wellGroupId;
        try { wellGroupId = Long.valueOf(rawWellGroupId); }
        catch (NumberFormatException ex) { throw new IllegalArgumentException("well_group_id must be an integer"); }
        requireWellGroupRole(wellGroupId, allowedRoles);
    }

    private Map<String, Object> currentImportConfig(String rawWellGroupId)
    {
        if (rawWellGroupId == null || rawWellGroupId.isBlank())
            throw new IllegalArgumentException("well_group_id is required for survey import");
        final Long wellGroupId;
        try { wellGroupId = Long.valueOf(rawWellGroupId); }
        catch (NumberFormatException ex) { throw new IllegalArgumentException("well_group_id must be an integer"); }
        com.ruoyi.framework.security.DrillingDataScope.current().requireAccess(wellGroupId);
        return Map.of("coordinate_system","LOCAL_ENU","length_unit","m","angle_unit","deg","north_reference","GRID_NORTH","tvd_positive","D","origin_north",0,"origin_east",0,"origin_tvd",0,"magnetic_declination",0,"meridian_convergence",0);
    }

    private void requireWellGroupRoleFromBody(byte[] body, String... allowedRoles)
    {
        if (body == null || body.length == 0) throw new IllegalArgumentException("well_group_id is required");
        @SuppressWarnings("unchecked") java.util.Map<String, Object> payload = JSON.parseObject(body, java.util.Map.class);
        requireWellGroupRoleFromPayload(payload, allowedRoles);
    }

    private void requireWellGroupRoleFromPayload(Map<String, Object> payload, String... allowedRoles)
    {
        if (payload == null || payload.isEmpty()) throw new IllegalArgumentException("well_group_id is required");
        Object raw = payload.get("well_group_id");
        if (raw == null) raw = payload.get("wellGroupId");
        if (raw == null) throw new IllegalArgumentException("well_group_id is required");
        Long wellGroupId = optionalLong(raw);
        if (wellGroupId == null || wellGroupId <= 0)
            throw new IllegalArgumentException("well_group_id must be a positive integer");
        requireWellGroupRole(wellGroupId, allowedRoles);
    }

    private void requireWellGroupAccessFromBody(byte[] body)
    {
        if (body == null || body.length == 0) throw new IllegalArgumentException("well_group_id is required");
        @SuppressWarnings("unchecked") java.util.Map<String, Object> payload = JSON.parseObject(body, java.util.Map.class);
        requireWellGroupAccessFromPayload(payload);
    }

    private void requireWellGroupAccessFromPayload(Map<String, Object> payload)
    {
        if (payload == null || payload.isEmpty()) throw new IllegalArgumentException("well_group_id is required");
        Object raw = payload.get("well_group_id");
        if (raw == null) raw = payload.get("wellGroupId");
        Long wellGroupId = optionalLong(raw);
        if (wellGroupId == null || wellGroupId <= 0)
            throw new IllegalArgumentException("well_group_id must be a positive integer");
        requireWellGroupAccess(wellGroupId);
    }
}
