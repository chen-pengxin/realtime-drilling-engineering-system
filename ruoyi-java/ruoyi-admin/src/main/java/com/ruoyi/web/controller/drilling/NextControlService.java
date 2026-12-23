package com.ruoyi.web.controller.drilling;

import java.time.Duration;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;
import com.ruoyi.web.controller.drilling.centers.TaskRunStore;

/** Read-only steering suggestions bound to current survey and design versions. */
@Service
class NextControlService {
    static final String WORKER_PATH = "/internal/trajectory-plan/next-control";
    private static final Duration TIMEOUT = Duration.ofSeconds(55);

    record Limits(Double max_dls, Double min_build, Double max_build,
                  Double minimum_sf, Double minimum_distance_m) {
        Map<String,Object> payload() {
            return Map.of("max_dls", max_dls, "min_build", min_build, "max_build", max_build,
                "minimum_sf", minimum_sf, "minimum_distance_m", minimum_distance_m);
        }
    }
    record Request(Long well_group_id, Long wellbore_id, Long actual_survey_version_id,
                   Long design_survey_version_id, Integer stand_count, Double forecast_length_m,
                   Double max_dogleg_deg_per_30m, Double rotary_dogleg_deg_per_30m,
                   Double max_continuous_slide_m, Limits engineering_limits, List<Long> neighbor_version_ids,
                   String scan_method, String collision_scene_method, Map<String, Double> objective_weights) {}
    record Sample(Long well_group_id, Boolean with_neighbor, Integer stand_count, Double forecast_length_m,
                  Double max_dogleg_deg_per_30m, Double rotary_dogleg_deg_per_30m,
                  Double max_continuous_slide_m, Limits engineering_limits, Map<String, Double> objective_weights) {}

    private final JdbcTemplate db;
    private final TrajectoryInputSupport inputs;
    private final NativeEngineSupport engine;
    private final EngineeringConfigService engineering;
    private final SourceRegistryController registry;
    @org.springframework.beans.factory.annotation.Autowired private TaskRunStore taskRuns;

    NextControlService(JdbcTemplate db, TrajectoryInputSupport inputs, NativeEngineSupport engine,
                       EngineeringConfigService engineering, SourceRegistryController registry) {
        this.db = db;
        this.inputs = inputs;
        this.engine = engine;
        this.engineering = engineering;
        this.registry = registry;
    }

    Map<String,Object> settings() { return settings(engineering.defaults()); }

    static Map<String,Object> settings(Map<String,Object> defaults) {
        var planning = SourceRegistryController.obj(defaults.get("planning"));
        var prediction = SourceRegistryController.obj(defaults.get("prediction"));
        var assessment = SourceRegistryController.obj(prediction.get("trajectoryAssessment"));
        var steering = SourceRegistryController.obj(defaults.get("nextControl"));
        var nativeOptions = SourceRegistryController.obj(planning.get("nativeOptions"));
        double dls = number(steering, "maxDoglegDegPer30m", number(planning, "maxDoglegDegPer30m", 6));
        var out = new LinkedHashMap<String,Object>();
        out.put("default_length_mode", steering.getOrDefault("defaultLengthMode", "STANDS"));
        out.put("default_stand_count", number(steering, "defaultStandCount", 1));
        out.put("default_forecast_length_m", number(steering, "defaultForecastLengthM", 27));
        out.put("single_length_m", number(steering, "singleLengthM", number(assessment, "rodLengthM", number(prediction, "rodLengthM", 9))));
        out.put("singles_per_stand", number(steering, "singlesPerStand", 3));
        out.put("max_dogleg_deg_per_30m", number(steering, "slideBuildRateDegPer30m", 6));
        out.put("rotary_dogleg_deg_per_30m", steering.get("rotaryBuildRateDegPer30m"));
        out.put("max_continuous_slide_m", number(steering, "maxContinuousSlideM", 18));
        out.put("scan_method", String.valueOf(SourceRegistryController.obj(defaults.get("errorModel"))
            .getOrDefault("distanceMethod", "all")));
        out.put("collision_scene_method", String.valueOf(nativeOptions.getOrDefault("collision_scene_method", "PREDICTED_INTERVAL_RISK")));
        var objectiveDefaults = objectiveWeights(steering);
        out.put("objective_weights", objectiveDefaults);
        out.put("objective_weight_defaults", objectiveDefaults);
        out.put("engineering_limits", new Limits(dls, number(steering, "minBuildRateDegPer30m", -dls),
            number(steering, "maxBuildRateDegPer30m", dls), number(steering, "minimumSf", number(planning, "minimumSf", 1.5)),
            number(steering, "minimumCenterDistanceM", number(nativeOptions, "centerline_min_distance_m", 5))).payload());
        return out;
    }

    Map<String,Object> calculate(Request request) {
        currentHeads(request);
        var defaults = engineering.defaults();
        var settings = settings(defaults);
        double single = bounded(number(settings, "single_length_m", 9), 3, 20, "单根长度");
        double singles = bounded(number(settings, "singles_per_stand", 3), 1, 4, "立根规格");
        if (singles != Math.rint(singles)) throw new IllegalArgumentException("立根规格无效");
        var payload = controls(request.stand_count(), request.forecast_length_m(), single * singles,
            request.max_dogleg_deg_per_30m(), request.rotary_dogleg_deg_per_30m(), request.max_continuous_slide_m(),
            request.engineering_limits(), request.objective_weights());
        if (request.scan_method() != null) payload.put("scan_method", request.scan_method());
        if (request.collision_scene_method() != null) payload.put("collision_scene_method", request.collision_scene_method());
        Long actualId = request.actual_survey_version_id(), designId = request.design_survey_version_id();
        var actual = inputs.version(request.well_group_id(), actualId);
        var design = inputs.version(request.well_group_id(), designId);
        requireVersion(actual, request.wellbore_id(), "ACTUAL");
        requireVersion(design, request.wellbore_id(), "DESIGN");
        TrajectoryProvenance.confirmedRoot(db, actualId);
        TrajectoryProvenance.confirmedRoot(db, designId);
        var frame = SourceRegistryController.obj(actual.get("reference"));
        var history = inputs.prepareNeighbor(actual, frame, defaults);
        var measured = AutomationInputs.rows(history.get("stations"));
        var selected = selectedNeighbors(request);
        var neighbors = new ArrayList<Map<String,Object>>();
        for (var row : selected.values()) {
            Long id = SourceRegistryController.id(row.get("survey_version_id"));
            TrajectoryProvenance.confirmedRoot(db, id);
            var neighbor = inputs.prepareNeighbor(inputs.version(request.well_group_id(), id), frame, defaults);
            neighbor.put("well_id", row.get("well_id"));
            neighbor.put("survey_version_id", id);
            neighbors.add(neighbor);
        }
        payload.put("single_length_m", single);
        payload.put("singles_per_stand", (int) singles);
        payload.put("current_station", measured.get(measured.size() - 1));
        payload.put("history", history);
        var prepared = inputs.prepareNeighbor(design, frame, null);
        payload.put("design_trajectory", Map.of("canonical_coordinates", true, "stations", prepared.get("stations")));
        payload.put("neighbors", neighbors);
        payload.put("scan_step", defaults.getOrDefault("scanStep", 1.));
        payload.put("error_model", NativeEngineSupport.modelPayload(defaults));
        payload.put("screening", NeighborSelectionPolicy.screeningSettings(defaults));
        var result = new LinkedHashMap<>(engine.json(WORKER_PATH, payload, TIMEOUT));
        if (!selected.equals(selectedNeighbors(request)) || !defaults.equals(engineering.defaults()))
            throw new ResponseStatusException(HttpStatus.CONFLICT, "邻井轨迹或工程参数已更新，请刷新后重新生成");
        currentHeads(request);
        result.put("sources", Map.of("wellbore_id", request.wellbore_id(),
            "actual_survey_version_id", actualId, "design_survey_version_id", designId,
            "actual_version_no", actual.get("version_no"), "design_version_no", design.get("version_no"),
            "neighbor_survey_version_ids", List.copyOf(selected.keySet())));
        if (taskRuns != null) taskRuns.recordNextControl(request.well_group_id(), SourceRegistryController.id(actual.get("well_id")),
            Map.of("request", request, "sources", result.get("sources")), defaults, result);
        return result;
    }

    Map<String,Object> sample(Sample request) {
        var payload = controls(request.stand_count(), request.forecast_length_m(), 27,
            request.max_dogleg_deg_per_30m(), request.rotary_dogleg_deg_per_30m(), request.max_continuous_slide_m(),
            request.engineering_limits(), request.objective_weights());
        payload.put("with_neighbor", Boolean.TRUE.equals(request.with_neighbor()));
        var result = engine.json(WORKER_PATH + "/sample", payload, TIMEOUT);
        if (taskRuns != null) {
            var sampleWells = db.queryForList("SELECT g.well_group_id,w.well_id FROM drilling_well_group g "
                + "JOIN drilling_well w ON w.well_group_id=g.well_group_id "
                + "WHERE g.well_group_code='SIM-NEXT-CONTROL-01' AND w.well_code='NC-SAMPLE-01' LIMIT 1");
            Long sampleGroup = sampleWells.isEmpty() ? request.well_group_id() : SourceRegistryController.id(sampleWells.get(0).get("well_group_id"));
            Long sampleWell = sampleWells.isEmpty() ? null : SourceRegistryController.id(sampleWells.get(0).get("well_id"));
            taskRuns.recordNextControl(sampleGroup, sampleWell,
                Map.of("request", request, "source", Boolean.TRUE.equals(request.with_neighbor()) ? "OFFSET_CASE" : "ORIGINAL_CASE"),
                engineering.defaults(), result);
        }
        return result;
    }

    private Map<Long,Map<String,Object>> selectedNeighbors(Request request) {
        var extras = request.neighbor_version_ids() == null ? List.<Long>of() : request.neighbor_version_ids();
        var remaining = new LinkedHashSet<>(extras);
        if (remaining.size() != extras.size() || remaining.contains(null) || remaining.size() > 200)
            throw new IllegalArgumentException("邻井轨迹版本选择无效");
        var selected = new LinkedHashMap<Long,Map<String,Object>>();
        for (var row : registry.neighbors(request.well_group_id(), request.wellbore_id())) {
            Long id = SourceRegistryController.id(row.get("survey_version_id"));
            boolean requested = remaining.remove(id);
            boolean automatic = Boolean.TRUE.equals(row.get("auto_candidate")) && !Boolean.TRUE.equals(row.get("relationship_confirmed"));
            if (requested || automatic || Boolean.TRUE.equals(row.get("included")) || Boolean.TRUE.equals(row.get("requested_included"))) {
                if (id == null || !Boolean.TRUE.equals(row.get("usable")))
                    throw new IllegalArgumentException("已选邻井无可用轨迹，无法完成防碰评价");
                selected.put(id, Map.of("well_id", row.get("well_id"), "survey_version_id", id));
            }
        }
        if (!remaining.isEmpty()) throw new ResponseStatusException(HttpStatus.CONFLICT, "邻井轨迹版本已更新或不可选");
        return selected;
    }

    private static Map<String,Object> controls(Integer stands, Double meters, double standLength, Double slide,
                                                Double rotary, Double maxSlide, Limits limits,
                                                Map<String, Double> objectiveWeights) {
        if ((stands == null) == (meters == null) || (stands != null && stands < 1))
            throw new IllegalArgumentException("请选择立根数或米数并填写规划进尺");
        if (limits == null) throw new IllegalArgumentException("请填写求解约束");
        var out = new LinkedHashMap<String,Object>();
        out.put("forecast_length_m", bounded(meters == null ? stands * standLength : meters, .01, 180, "规划进尺"));
        out.put("max_dogleg_deg_per_30m", bounded(slide, .01, 30, "滑动钻进造斜率"));
        double rotaryBuild = bounded(rotary, -10, 10, "复合钻进造斜率");
        out.put("rotary_dogleg_deg_per_30m", Math.abs(rotaryBuild));
        out.put("rotary_toolface_deg", rotaryBuild < 0 ? 180. : 0.);
        out.put("max_continuous_slide_m", bounded(maxSlide, 0, 500, "连续滑动进尺上限"));
        double minBuild = bounded(limits.min_build(), -30, 30, "造斜率下限");
        double maxBuild = bounded(limits.max_build(), -30, 30, "造斜率上限");
        if (minBuild > maxBuild) throw new IllegalArgumentException("造斜率下限不得高于上限");
        out.put("engineering_limits", new Limits(bounded(limits.max_dls(), .01, 30, "狗腿度上限"), minBuild, maxBuild,
            positive(limits.minimum_sf(), "最小分离系数"), positive(limits.minimum_distance_m(), "最小中心距")).payload());
        if (objectiveWeights != null) out.put("objective_weights", objectiveWeights);
        return out;
    }

    private static Map<String, Double> objectiveWeights(Map<String,Object> steering) {
        var defaults = new LinkedHashMap<String, Double>();
        Object raw = steering.get("objectiveWeights");
        var configured = raw instanceof Map<?, ?> map ? SourceRegistryController.obj(map) : Map.<String,Object>of();
        defaults.put("path_position", number(configured, "pathPosition", 1.0));
        defaults.put("terminal_position", number(configured, "terminalPosition", 2.5));
        defaults.put("path_inclination", number(configured, "pathInclination", 5.0));
        defaults.put("path_direction", number(configured, "pathDirection", 7.5));
        defaults.put("terminal_direction", number(configured, "terminalDirection", 12.5));
        defaults.put("sliding", number(configured, "sliding", 0.2));
        defaults.put("toolface_smoothness", number(configured, "toolfaceSmoothness", 1.0));
        return defaults;
    }

    private static double number(Map<String,Object> settings, String key, double fallback) {
        return settings.get(key) instanceof Number n ? n.doubleValue() : fallback;
    }
    private static double positive(Double value, String field) {
        if (value == null || !Double.isFinite(value) || value <= 0) throw new IllegalArgumentException(field + "须大于0");
        return value;
    }
    private static double bounded(Double value, double min, double max, String field) {
        if (value == null || !Double.isFinite(value) || value < min || value > max)
            throw new IllegalArgumentException(field + "超出允许范围");
        return value;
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

}
