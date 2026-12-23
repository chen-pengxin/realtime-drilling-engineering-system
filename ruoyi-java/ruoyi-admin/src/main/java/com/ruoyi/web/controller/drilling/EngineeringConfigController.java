package com.ruoyi.web.controller.drilling;

import java.util.List;
import java.util.Map;
import org.apache.shiro.authz.annotation.RequiresPermissions;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;
import com.alibaba.fastjson.JSON;
import com.ruoyi.common.utils.ShiroUtils;

/** System-wide engineering configuration, independent of hierarchy selection. */
@RestController
@RequestMapping("/api/drilling/engineering-config")
public class EngineeringConfigController
{
    private final JdbcTemplate jdbc;
    @org.springframework.beans.factory.annotation.Autowired private EngineeringConfigService engineeringConfigs;
    @org.springframework.beans.factory.annotation.Autowired private NativeEngineSupport nativeEngine;
    @org.springframework.beans.factory.annotation.Autowired private com.ruoyi.web.controller.drilling.centers.BusinessEventService versionEvents;

    public EngineeringConfigController(JdbcTemplate jdbc)
    {
        this.jdbc = jdbc;
    }

    @GetMapping
    @RequiresPermissions("drilling:wellGroup:view")
    public List<Map<String, Object>> list()
    {

        return jdbc.queryForList("SELECT config_version,CASE WHEN config_version=(SELECT MAX(config_version) FROM drilling_engineering_config) THEN '0' ELSE '1' END AS status,create_time,create_by FROM drilling_engineering_config ORDER BY config_version DESC");
    }

    @GetMapping("/current")
    @RequiresPermissions("drilling:wellGroup:view")
    public Map<String, Object> current()
    {

        return engineeringConfigs.effective();
    }

    @PostMapping
    @RequiresPermissions("drilling:wellGroup:config")
    @ResponseStatus(HttpStatus.CREATED)
    @Transactional
    public Map<String, Object> createVersion(@RequestBody Map<String, Object> body)
    {

        var defaults=DrillingAlgorithmDefaults.merged(body.get("algorithmDefaults"));
        validateAlgorithmDefaults(defaults);
        validateComputationChange(defaults);
        var expected=body.get("engineeringConfigVersion");
        Long version=expected==null?null:Long.valueOf(expected.toString());
        return engineeringConfigs.save(defaults,version,currentUserName());
    }

    @PatchMapping
    @RequiresPermissions("drilling:wellGroup:config")
    @Transactional
    public Map<String,Object> patch(@RequestBody Map<String,Object> body){
        String section=String.valueOf(body.get("section"));
        if(!(body.get("algorithmDefaultsPatch") instanceof Map<?,?> raw))throw new IllegalArgumentException("配置修改须为对象");
        var patch=SourceRegistryController.obj(raw);
        var candidate=EngineeringConfigPatch.apply(engineeringConfigs.current().get("algorithm_defaults_json"),section,patch);
        var defaults=DrillingAlgorithmDefaults.merged(candidate);
        validateAlgorithmDefaults(defaults);validateComputationChange(defaults);
        var expected=body.get("engineeringConfigVersion");
        return engineeringConfigs.savePatch(section,patch,expected==null?null:Long.valueOf(expected.toString()),currentUserName());
    }

    @PutMapping("/{version}/activate")
    @RequiresPermissions("drilling:wellGroup:config")
    @Transactional
    public Map<String, Object> activate(@PathVariable Integer version,@RequestParam String section)
    {

        var saved=jdbc.queryForMap("SELECT algorithm_defaults_json FROM drilling_engineering_config WHERE config_version=?",version);
        var selected=DrillingAlgorithmDefaults.merged(saved.get("algorithm_defaults_json"));
        var keys=EngineeringConfigPatch.SECTIONS.get(section);
        if(keys==null)throw new IllegalArgumentException("未知配置栏目");
        var patch=new java.util.LinkedHashMap<String,Object>();
        patch.put("$remove",keys.stream().map(java.util.List::of).toList());
        for(String key:keys)if(selected.containsKey(key))patch.put(key,selected.get(key));
        var defaults=DrillingAlgorithmDefaults.merged(EngineeringConfigPatch.apply(engineeringConfigs.current().get("algorithm_defaults_json"),section,patch));
        validateAlgorithmDefaults(defaults);validateComputationChange(defaults);
        return engineeringConfigs.savePatch(section,patch,((Number)engineeringConfigs.current().get("config_version")).longValue(),currentUserName());
    }

    @DeleteMapping("/{version}")
    @RequiresPermissions("drilling:wellGroup:config")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void deleteVersion(@PathVariable Long version)
    {

        engineeringConfigs.pruneHistory(version);
    }

    @DeleteMapping("/history")
    @RequiresPermissions("drilling:wellGroup:config")
    public Map<String,Object> deleteHistory() {
        return Map.of("removed_versions",engineeringConfigs.pruneHistory(null));
    }

    private String currentUserName() { return ShiroUtils.getLoginName(); }

    private void validateComputationChange(Map<String,Object> defaults){
        var before=engineeringConfigs.defaults();
        if(!EngineeringComputationConfig.matches(before,defaults,"COLLISION")
            ||!EngineeringComputationConfig.matches(before,defaults,"SURVEY"))nativeEngine.validate(defaults);
        if(!EngineeringComputationConfig.matches(before,defaults,"PREDICTION"))validatePredictionResources(defaults);
    }

    private void validatePredictionResources(Map<String, Object> defaults)
    {
        Object rawPrediction = defaults.get("prediction");
        if (!(rawPrediction instanceof Map<?, ?> prediction)) return;
        Object modelVersionId = prediction.get("modelVersionId");
        if (modelVersionId != null)
        {
            Long id;
            try { id = modelVersionId instanceof Number number ? number.longValue() : Long.valueOf(String.valueOf(modelVersionId)); }
            catch (NumberFormatException ex) { throw new IllegalArgumentException("prediction.modelVersionId must be a positive integer"); }
            Integer count = jdbc.queryForObject("""
                    SELECT COUNT(*) FROM model_version mv JOIN @@FILE_SQL_FILES@@ f ON f.file_id=mv.file_id
                     WHERE mv.model_version_id=? AND mv.status='READY' AND f.status='ACTIVE'
                    """ .replace("@@FILE_SQL_FILES@@",FileSql.FILES), Integer.class, id);
            if (count == null || count == 0)
                throw new IllegalArgumentException("prediction.modelVersionId must refer to a READY model");
        }
        Object rawTemplate = prediction.get("templateRuntimePath");
        boolean hasTemplate = rawTemplate != null && !String.valueOf(rawTemplate).isBlank();
        if (modelVersionId != null && !hasTemplate)
            throw new IllegalArgumentException("prediction.templateRuntimePath is required when a model version is configured");
        if (hasTemplate)
        {
            String runtimePath = String.valueOf(rawTemplate);
            Integer count = jdbc.queryForObject("""
                    SELECT COUNT(*) FROM training_template t JOIN @@FILE_SQL_FILES@@ f ON f.file_id=t.file_id
                     WHERE t.runtime_path=? AND t.status='ACTIVE'
                       AND f.well_group_id=t.well_group_id AND f.file_category='TEMPLATE'
                       AND f.is_template='1' AND f.status='ACTIVE'
                    """ .replace("@@FILE_SQL_FILES@@",FileSql.FILES), Integer.class, runtimePath);
            if (count == null || count == 0)
                throw new IllegalArgumentException("prediction.templateRuntimePath must refer to an active template");
        }
    }

    /** Validate the stable subset consumed by FastAPI before storing JSON. */
    @SuppressWarnings("unchecked")
    static void validateAlgorithmDefaults(Object raw)
    {
        if (raw == null) return;
        Object value = raw;
        if (value instanceof String text && !text.isBlank())
        {
            try { value = JSON.parseObject(text, Map.class); }
            catch (RuntimeException ex) { throw new IllegalArgumentException("algorithmDefaults must be valid JSON"); }
        }
        if (!(value instanceof Map<?, ?> defaults))
            throw new IllegalArgumentException("algorithmDefaults must be an object");
        TrajectoryVisualizationSettings.validate(defaults.get("visualization"));
        EngineeringUnits.interval(SourceRegistryController.obj(defaults));
        Object mode = defaults.get("evaluationMode");
        if (mode != null && !"BOTH".equalsIgnoreCase(String.valueOf(mode)))
            throw new IllegalArgumentException("evaluationMode must be BOTH; the system always calculates spacing and separation factor together");
        if (defaults.containsKey("scanStep")) positive(defaults, "scanStep", 1.0);
        var neighborSettings = new java.util.LinkedHashMap<String, Object>();
        defaults.forEach((key, item) -> neighborSettings.put(String.valueOf(key), item));
        NeighborSelectionPolicy.automaticMargin(neighborSettings);
        NeighborSelectionPolicy.screeningSettings(neighborSettings);
        NeighborSelectionPolicy.manualRadius(neighborSettings);
        Map<?, ?> thresholds = nestedMap(defaults.get("thresholds"), "thresholds");
        if (thresholds != null)
        {
            double red = nonNegative(thresholds, "redSf", 1.0);
            double orange = nonNegative(thresholds, "orangeSf", 1.5);
            double yellow = nonNegative(thresholds, "yellowSf", 2.5);
            if (!(red <= orange && orange <= yellow)) throw new IllegalArgumentException("SF thresholds must be nondecreasing");
            nonNegative(thresholds, "redDistance", 5.0);
            double errorOrange = nonNegative(thresholds, "errorNetRatioOrange", 0.5);
            double errorYellow = nonNegative(thresholds, "errorNetRatioYellow", 1.0);
            if (errorYellow < errorOrange) throw new IllegalArgumentException("error net thresholds must be nondecreasing");
        }
        Map<?, ?> error = nestedMap(defaults.get("errorModel"), "errorModel");
        if (error != null)
        {
            positive(error,"k",1.0);
            positive(error,"curveToleranceM",0.01);
            nonNegative(error,"radiiMarginM",0.0);
            nonNegative(error,"sigmaPaM",0.0);
            nonNegative(error,"referenceDiameterM",0.0);
            nonNegative(error,"neighborDiameterM",0.0);
            if(!List.of("all","closest","normal_plane","horizontal_plane").contains(String.valueOf(defaultIfNull(error.get("distanceMethod"),"all"))))
                throw new IllegalArgumentException("未知中心距关系");
            if(!List.of("auto","legacy","pedal_curve","ellipsoid_distance","ecou","major_axis").contains(String.valueOf(defaultIfNull(error.get("radiusMethod"),"auto"))))
                throw new IllegalArgumentException("未知不确定性半径方法");
            if(error.get("ellipsoidColor")!=null&&!error.get("ellipsoidColor").toString().matches("#[0-9a-fA-F]{6}"))
                throw new IllegalArgumentException("椭球颜色必须是六位十六进制颜色");
            String formula=String.valueOf(defaultIfNull(error.get("sfFormulaModel"),"auto"));
            if(!List.of("auto","sfs","sfe","sfwpts").contains(formula)) throw new IllegalArgumentException("未知分离系数公式模型");
            String method=String.valueOf(defaultIfNull(error.get("sfMethod"),"major_axis_sum"));
            if(!List.of("major_axis_sum","directional_sum","project_rss").contains(method)) throw new IllegalArgumentException("未知SF计算方法");
            String calculationMethod=String.valueOf(defaultIfNull(error.get("sfCalculationMethod"),"auto"));
            if(!List.of("auto","traditional","center_vector","pedal_curve","oriented","ellipsoid_scaling","ellipsoid_distance").contains(calculationMethod)) throw new IllegalArgumentException("未知分离系数计算方法");
            if(!(error.get("settings") instanceof Map<?,?> settings) || !(settings.get("uncertainty_model") instanceof Map<?,?>)) throw new IllegalArgumentException("必须配置新引擎误差模型参数");
        }

        Map<?, ?> planning = nestedMap(defaults.get("planning"), "planning");
        if (planning != null)
        {
            ReplanningScenarios.validateDrillingResponse(planning);
            double maxDogleg = positive(planning, "maxDoglegDegPer30m", 6.0);
            double minDogleg = nonNegative(planning, "minDoglegDegPer30m", 0.0);
            if (minDogleg > maxDogleg) throw new IllegalArgumentException("planning.minDoglegDegPer30m must be <= maxDoglegDegPer30m");
            double min = positive(planning, "minSegmentLength", 3.0);
            double max = positive(planning, "maxSegmentLength", 30.0);
            if (max < min) throw new IllegalArgumentException("planning.maxSegmentLength must be >= minSegmentLength");
            double toolface = nonNegative(planning, "maxToolfaceChangeDeg", 180.0);
            if (toolface > 360) throw new IllegalArgumentException("planning.maxToolfaceChangeDeg must be <= 360");
            String collisionConstraint = String.valueOf(defaultIfNull(
                    planning.get("collisionConstraint"), "SEPARATION_FACTOR_AND_CENTER_DISTANCE"));
            if (!"SEPARATION_FACTOR_AND_CENTER_DISTANCE".equalsIgnoreCase(collisionConstraint))
                throw new IllegalArgumentException("planning.collisionConstraint must combine separation factor and center distance");
            positive(planning, "minimumSf", 1.5);
            positive(planning, "targetToleranceM", 0.5);
            Map<?, ?> nativeOptions = nestedMap(planning.get("nativeOptions"), "planning.nativeOptions");
            if (nativeOptions != null)
            {
                String trajectoryMode = String.valueOf(defaultIfNull(nativeOptions.get("trajectory_mode"), "arc-straight"));
                if (!List.of("arc", "arc-straight", "straight-arc").contains(trajectoryMode))
                    throw new IllegalArgumentException("planning.nativeOptions.trajectory_mode must be arc, arc-straight or straight-arc");
                String arcSegmentModel = String.valueOf(defaultIfNull(nativeOptions.get("arc_segment_model"), "minimum_curvature"));
                if (!List.of("minimum_curvature", "constant_toolface").contains(arcSegmentModel))
                    throw new IllegalArgumentException("planning.nativeOptions.arc_segment_model must be minimum_curvature or constant_toolface");
                double segmentCount = number(nativeOptions, "n_segments", 3);
                if (!Double.isFinite(segmentCount) || segmentCount < 1 || segmentCount > 5 || segmentCount != Math.rint(segmentCount))
                    throw new IllegalArgumentException("planning.nativeOptions.n_segments must be an integer between 1 and 5");
                double centerlineMinimum = number(nativeOptions, "centerline_min_distance_m", 5.0);
                if (!Double.isFinite(centerlineMinimum) || centerlineMinimum <= 0.0)
                    throw new IllegalArgumentException("planning.nativeOptions.centerline_min_distance_m must be greater than zero");
            }
            String solver = String.valueOf(defaultIfNull(planning.get("solver"), "SLSQP"));
            if (!List.of("SLSQP", "trust-constr", "COBYLA", "COBYQA", "SLSQP_ECI", "SLSQP_D2ECI", "ALL").contains(solver)) throw new IllegalArgumentException("求解器必须来自wellpath-engine支持列表，或选择全部并行");
            double taskTimeout=number(planning,"taskTimeoutSeconds",30);
            if (!Double.isFinite(taskTimeout)||taskTimeout<1||taskTimeout!=Math.rint(taskTimeout)) throw new IllegalArgumentException("再规划最大等待时间必须为大于等于1秒的整数");
            // Thirty seconds is only the initial default.  The value is an
            // engineering setting, not an acceptance limit: it may be
            // increased or decreased and is shared by the gateway and the
            // algorithm worker.  The two legacy fields remain accepted for
            // migration and are validated with the same rule.
            double realtimeBudget=number(planning,"realtimeBudgetSeconds",taskTimeout);
            double realtimeExecution=number(planning,"realtimeExecutionTimeoutSeconds",realtimeBudget);
            if(!Double.isFinite(realtimeBudget)||realtimeBudget<1||realtimeBudget!=Math.rint(realtimeBudget))
                throw new IllegalArgumentException("再规划最大等待时间必须为大于等于1秒的整数");
            if(!Double.isFinite(realtimeExecution)||realtimeExecution<1||realtimeExecution!=Math.rint(realtimeExecution))
                throw new IllegalArgumentException("再规划执行等待时间必须为大于等于1秒的整数");
            double maxIterations = number(planning, "maxIterations", 500);
            if (!Double.isFinite(maxIterations) || maxIterations < 1 || maxIterations > 5000 || maxIterations != Math.rint(maxIterations))
                throw new IllegalArgumentException("planning.maxIterations must be an integer between 1 and 5000");
        }
        if(planning!=null){ReplanningScenarios.validateProfiles(planning);ReplanningDeviationPolicy.planes(SourceRegistryController.obj(planning));}
        Map<?, ?> nextControl = nestedMap(defaults.get("nextControl"), "nextControl");
        if (nextControl != null) {
            double single = number(nextControl, "singleLengthM", 9);
            double singles = number(nextControl, "singlesPerStand", 3);
            double stands = number(nextControl, "defaultStandCount", 1);
            double forecast = number(nextControl, "defaultForecastLengthM", 27);
            if (!Double.isFinite(single) || single < 3 || single > 20) throw new IllegalArgumentException("下步规划单根长度须在3～20 m之间");
            if (!Double.isFinite(singles) || singles < 1 || singles > 4 || singles != Math.rint(singles)) throw new IllegalArgumentException("每立根单根数须为1～4的整数");
            if (!Double.isFinite(stands) || stands < 1 || stands > 6 || stands != Math.rint(stands)) throw new IllegalArgumentException("默认规划立根数须为1～6的整数");
            if (!Double.isFinite(forecast) || forecast < 0.01 || forecast > 180) throw new IllegalArgumentException("默认规划进尺须在0.01～180 m之间");
            for (String key : List.of("slideBuildRateDegPer30m", "maxDoglegDegPer30m")) { double parameterValue = number(nextControl,key,6); if (!Double.isFinite(parameterValue) || parameterValue <= 0 || parameterValue > 30) throw new IllegalArgumentException("下步规划造斜率/狗腿度上限超出范围"); }
            for (String key : List.of("rotaryBuildRateDegPer30m", "minBuildRateDegPer30m", "maxBuildRateDegPer30m")) { double parameterValue = number(nextControl,key,0); if (!Double.isFinite(parameterValue) || parameterValue < -30 || parameterValue > 30) throw new IllegalArgumentException("下步规划造斜率约束超出范围"); }
            if (number(nextControl,"minBuildRateDegPer30m",-6) > number(nextControl,"maxBuildRateDegPer30m",6)) throw new IllegalArgumentException("下步规划造斜率下限不得高于上限");
            double slideCap = number(nextControl,"maxContinuousSlideM",18); if (!Double.isFinite(slideCap) || slideCap < 0 || slideCap > 500) throw new IllegalArgumentException("连续滑动进尺上限须在0～500 m之间");
            positive(nextControl,"minimumSf",1.5); positive(nextControl,"minimumCenterDistanceM",5);
            Map<?, ?> objectiveWeights = nestedMap(nextControl.get("objectiveWeights"), "nextControl.objectiveWeights");
            if (objectiveWeights != null) {
                for (String key : List.of("pathPosition", "terminalPosition", "pathInclination", "pathDirection", "terminalDirection", "sliding", "toolfaceSmoothness")) {
                    double weight = number(objectiveWeights, key, Double.NaN);
                    if (!Double.isFinite(weight) || weight < 0 || weight > 1000)
                        throw new IllegalArgumentException("下步规划目标权重须在0～1000之间");
                }
            }
            if(!List.of("STANDS","METERS").contains(String.valueOf(defaultIfNull(nextControl.get("defaultLengthMode"),"STANDS"))))throw new IllegalArgumentException("下步规划进尺单位无效");
        }
        QuantityUnitPolicy.validate(SourceRegistryController.obj(defaults.get("quantityUnits")));
        Map<?, ?> prediction = nestedMap(defaults.get("prediction"), "prediction");
        if (prediction != null)
        {
            PredictionAssessmentPolicy.validate(SourceRegistryController.obj(prediction));
            positive(prediction, "predictionStep", 9.0);
            double timeout = number(prediction, "timeoutSeconds", 1.0);
            if (!Double.isFinite(timeout) || timeout < 1 || timeout > 300 || timeout != Math.rint(timeout))
                throw new IllegalArgumentException("prediction.timeoutSeconds must be an integer between 1 and 300");
            try {
                java.math.BigInteger trainingThreshold = new java.math.BigDecimal(
                    String.valueOf(prediction.containsKey("minimumNewSamples")
                        ? prediction.get("minimumNewSamples") : 10000))
                    .toBigIntegerExact();
                if (trainingThreshold.compareTo(java.math.BigInteger.ONE) <= 0)
                    throw new ArithmeticException();
            } catch (RuntimeException invalidThreshold) {
                throw new IllegalArgumentException("prediction.minimumNewSamples must be an integer greater than 1");
            }
            double trainingInterval=number(prediction,"trainingIntervalSeconds",300);
            if(!Double.isFinite(trainingInterval)||trainingInterval<10||trainingInterval>86400||trainingInterval!=Math.rint(trainingInterval))
                throw new IllegalArgumentException("prediction.trainingIntervalSeconds must be an integer between 10 and 86400");
            for(String key:List.of("autoIncrementalTraining","autoActivate","trainOnRevision"))
                if(prediction.containsKey(key)&&!(prediction.get(key) instanceof Boolean))
                    throw new IllegalArgumentException("prediction."+key+" must be a boolean");
            Object modelVersionId = prediction.get("modelVersionId");
            if (modelVersionId != null && (!String.valueOf(modelVersionId).matches("[0-9]+") || Long.parseLong(String.valueOf(modelVersionId)) <= 0))
                throw new IllegalArgumentException("prediction.modelVersionId must be a positive integer or null");
            String device = String.valueOf(defaultIfNull(prediction.get("device"), "auto")).toLowerCase();
            if (!List.of("auto", "cpu", "cuda:0").contains(device))
                throw new IllegalArgumentException("prediction.device must be auto, cpu or cuda:0");
            if (Boolean.TRUE.equals(prediction.get("allowFallback")))
                throw new IllegalArgumentException("未配置或推理失败时不得使用几何外推，allowFallback 必须为 false");
            String alert = String.valueOf(defaultIfNull(prediction.get("alertMinimumLevel"), "YELLOW")).toUpperCase();
            if (!List.of("YELLOW", "ORANGE", "RED").contains(alert))
                throw new IllegalArgumentException("prediction.alertMinimumLevel must be YELLOW, ORANGE or RED");
            String alarmTone=String.valueOf(defaultIfNull(prediction.get("alarmTone"),"TRIPLE")).toUpperCase();
            if(!List.of("TRIPLE","DOUBLE","LOW").contains(alarmTone))
                throw new IllegalArgumentException("prediction.alarmTone must be TRIPLE, DOUBLE or LOW");
            Object script = prediction.get("templateRuntimePath");
            if (script != null && (!String.valueOf(script).isBlank() && (!String.valueOf(script).endsWith(".py") || String.valueOf(script).contains("..") || String.valueOf(script).startsWith("/"))))
                throw new IllegalArgumentException("prediction.templateRuntimePath must be a safe relative .py path");
        }
    }

    private static Map<?, ?> nestedMap(Object value, String key)
    {
        if (value == null) return null;
        if (!(value instanceof Map<?, ?> map)) throw new IllegalArgumentException(key + " must be an object");
        return map;
    }

    private static double nonNegative(Map<?, ?> map, String key, double fallback)
    {
        double value = number(map, key, fallback);
        if (!Double.isFinite(value) || value < 0) throw new IllegalArgumentException(key + " must be non-negative");
        return value;
    }

    private static double positive(Map<?, ?> map, String key, double fallback)
    {
        double value = number(map, key, fallback);
        if (!Double.isFinite(value) || value <= 0) throw new IllegalArgumentException(key + " must be positive");
        return value;
    }

    private static double number(Map<?, ?> map, String key, double fallback)
    {
        Object value = map.get(key);
        if (value == null) return fallback;
        try { return value instanceof Number n ? n.doubleValue() : Double.parseDouble(String.valueOf(value)); }
        catch (NumberFormatException ex) { throw new IllegalArgumentException(key + " must be numeric"); }
    }

    private static void validateParameterMap(Object raw, String key)
    {
        if (raw == null) return;
        if (!(raw instanceof Map<?, ?> values)) throw new IllegalArgumentException(key + " must be an object");
        for (Map.Entry<?, ?> entry : values.entrySet())
        {
            double value = number(values, String.valueOf(entry.getKey()), 0.0);
            if (!Double.isFinite(value)) throw new IllegalArgumentException(key + " values must be finite");
        }
    }

    private static Object defaultIfNull(Object value, Object fallback)
    {
        return value == null ? fallback : value;
    }
}
