package com.ruoyi.web.controller.drilling;

import java.time.Duration;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Objects;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;

/** Read-only steering suggestions bound to the current survey and published design. */
@Service
class NextControlService {
    static final String WORKER_PATH = "/internal/trajectory-plan/next-control";

    record Request(Long well_group_id, Long wellbore_id, Long actual_survey_version_id,
                   Long design_survey_version_id, Double single_length_m, Integer singles_per_stand,
                   Double forecast_length_m, Double max_dogleg_deg_per_30m,
                   Double rotary_dogleg_deg_per_30m, Double rotary_toolface_deg,
                   Double max_continuous_slide_m) {}
    private final JdbcTemplate db;
    private final TrajectoryInputSupport inputs;
    private final NativeEngineSupport engine;

    NextControlService(JdbcTemplate db, TrajectoryInputSupport inputs, NativeEngineSupport engine) {
        this.db = db;
        this.inputs = inputs;
        this.engine = engine;
    }
    Map<String,Object> calculate(Request request) {
        currentHeads(request);
        Long actualId = request.actual_survey_version_id(), designId = request.design_survey_version_id();
        var actual = inputs.version(request.well_group_id(), actualId);
        var design = inputs.version(request.well_group_id(), designId);
        requireVersion(actual, request.wellbore_id(), "ACTUAL");
        requireVersion(design, request.wellbore_id(), "DESIGN");
        TrajectoryProvenance.confirmedRoot(db, actualId);
        TrajectoryProvenance.confirmedRoot(db, designId);
        var frame = SourceRegistryController.obj(actual.get("reference"));
        var measured = AutomationInputs.rows(inputs.prepare(actual, frame).get("stations"));
        var payload = new LinkedHashMap<String,Object>();
        payload.put("current_station", measured.get(measured.size() - 1));
        var prepared = inputs.prepare(design, frame);
        payload.put("design_trajectory", Map.of("canonical_coordinates", true, "stations", prepared.get("stations")));
        add(payload, "single_length_m", request.single_length_m());
        add(payload, "singles_per_stand", request.singles_per_stand());
        add(payload, "forecast_length_m", request.forecast_length_m());
        add(payload, "max_dogleg_deg_per_30m", request.max_dogleg_deg_per_30m());
        add(payload, "rotary_dogleg_deg_per_30m", request.rotary_dogleg_deg_per_30m());
        add(payload, "rotary_toolface_deg", request.rotary_toolface_deg());
        add(payload, "max_continuous_slide_m", request.max_continuous_slide_m());
        var result = new LinkedHashMap<>(engine.json(WORKER_PATH, payload, Duration.ofSeconds(30)));
        currentHeads(request); // Do not return a suggestion based on superseded heads.
        result.put("sources", Map.of("wellbore_id", request.wellbore_id(),
            "actual_survey_version_id", actualId, "design_survey_version_id", designId,
            "actual_version_no", actual.get("version_no"), "design_version_no", design.get("version_no")));
        return result;
    }

    private void currentHeads(Request request) {
        if (request.wellbore_id() == null || request.wellbore_id() <= 0)
            throw new IllegalArgumentException("请选择正钻井眼");
        var rows = db.queryForList("""
            SELECT b.engineering_status, w.status AS well_status,
                   a.survey_version_id AS actual_id, d.survey_version_id AS design_id
            FROM drilling_well_group_wellbore x
            JOIN drilling_wellbore b ON b.wellbore_id=x.wellbore_id
            JOIN drilling_well w ON w.well_id=b.well_id
            LEFT JOIN drilling_trajectory_head a ON a.wellbore_id=b.wellbore_id AND a.trajectory_kind='ACTUAL'
            LEFT JOIN drilling_trajectory_head d ON d.wellbore_id=b.wellbore_id AND d.trajectory_kind='DESIGN'
            WHERE x.well_group_id=? AND b.wellbore_id=?
            """, request.well_group_id(), request.wellbore_id());
        if (rows.size() != 1) throw new ResponseStatusException(HttpStatus.NOT_FOUND, "井眼不属于当前井组");
        var heads = rows.get(0);
        if (!DrillingTargetPolicy.eligible(heads)) throw new IllegalArgumentException("仅正钻井眼可生成下步规划");
        var actual = SourceRegistryController.id(heads.get("actual_id"));
        var design = SourceRegistryController.id(heads.get("design_id"));
        if (actual == null || design == null) throw new IllegalArgumentException("下步规划需要实钻测斜和已发布的设计轨迹");
        if (!actual.equals(request.actual_survey_version_id()) || !design.equals(request.design_survey_version_id()))
            throw new ResponseStatusException(HttpStatus.CONFLICT, "轨迹版本已更新，请刷新后重新生成");
    }

    private static void requireVersion(Map<String,Object> version, Long boreId, String kind) {
        if (!Objects.equals(boreId, SourceRegistryController.id(version.get("wellbore_id")))
            || !kind.equals(version.get("trajectory_kind")) || !"READY".equals(version.get("quality_status")))
            throw new IllegalArgumentException("下步规划须使用同一井眼的有效实钻与设计版本");
    }

    private static void add(Map<String,Object> payload, String key, Number value) {
        if (value != null) payload.put(key, value);
    }
}
