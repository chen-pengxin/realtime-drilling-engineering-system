package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import com.ruoyi.common.config.RuoYiConfig;
import jakarta.annotation.PostConstruct;
import java.net.URI;
import java.net.http.*;
import java.nio.file.*;
import java.security.MessageDigest;
import java.time.Duration;
import java.util.*;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.init.ScriptUtils;
import org.springframework.scheduling.annotation.EnableScheduling;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

/** Server-owned learning loop. Only committed, new measured stations train a model. */
@Service
@EnableScheduling
public class IncrementalLearningService {
    private static final Logger log = LoggerFactory.getLogger(IncrementalLearningService.class);
    private final JdbcTemplate jdbc;
    @org.springframework.beans.factory.annotation.Autowired private EngineeringConfigService engineeringConfigs;
    private final TransactionTemplate transactions;
    private final String workerOwner=UUID.randomUUID().toString();
    private final TrainingTaskCallbackController models;
    @org.springframework.beans.factory.annotation.Autowired private com.ruoyi.web.controller.drilling.centers.TaskRunStore centerSnapshots;
    private final HttpClient client = HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1).connectTimeout(Duration.ofSeconds(5)).build();
    @Value("${drilling.training.url:${drilling.algorithm.url:http://localhost:8000}}") private String algorithmUrl;

    public IncrementalLearningService(JdbcTemplate jdbc, PlatformTransactionManager manager, TrainingTaskCallbackController models) {
        this.jdbc = jdbc; this.transactions = new TransactionTemplate(manager); this.models = models;
    }

    @PostConstruct
    public void initialize() {
        jdbc.execute((org.springframework.jdbc.core.ConnectionCallback<Void>) connection -> {
            ScriptUtils.executeSqlScript(connection, new ClassPathResource("drilling/incremental-learning.sql"));
            return null;
        });
    }

    public static Map<String, Object> defaults() {
        Map<String, Object> p = new LinkedHashMap<>();
        p.put("enabled", false); p.put("wellId", null); p.put("wellboreId", null); p.put("templateId", null);
        p.put("minimumNewSamples", "10000"); p.put("intervalSeconds", 300); p.put("windowSize", 256);
        p.put("epochs", 3); p.put("learningRate", 0.0001); p.put("batchSize", 16);
        p.put("validationRatio", 0.2); p.put("replayRatio", 0.25); p.put("device", "auto");
        p.put("autoActivate", true);p.put("trainOnRevision",true);
        p.put("maximumValidationLoss",1.0);p.put("maximumRegressionRatio",1.05);
        return p;
    }

    public Map<String, Object> get(Long wellGroupId) {
        ensure(wellGroupId);
        Map<String, Object> row = jdbc.queryForMap("SELECT * FROM drilling_incremental_learning WHERE well_group_id=?", wellGroupId);
        Map<String, Object> policy = defaults(); policy.putAll(object(row.get("policy_json")));
        Map<String, Object> state = object(row.get("state_json"));
        Object taskId = state.get("activeTaskId");
        List<Map<String, Object>> tasks = jdbc.queryForList("""
            SELECT training_task_id, external_task_id, status, hyperparams_json, metrics_json,
                   model_version_id, error_message, create_time, finish_time
              FROM training_task WHERE well_group_id=? AND create_by='incremental-learning'
             ORDER BY training_task_id DESC LIMIT 20
            """, wellGroupId);
        Map<String, Object> result = new LinkedHashMap<>();
        var config=engineeringConfigs.defaults();
        var effective=globalTrainingPolicy(policy,config);
        effective.put("enabled",Boolean.TRUE.equals(policy.get("enabled"))&&automaticTrainingEnabled(config));
        result.put("policy",effective); result.put("sourcePolicy",policy);
        result.put("state", state); result.put("history", tasks);
        result.put("activeTaskId", taskId); return result;
    }

    public Map<String, Object> save(Long wellGroupId, Map<String, Object> body) {
        Map<String, Object> policy = defaults(); policy.putAll(body);
        policy.put("sampleThresholdPolicyVersion",2);
        validate(policy);
        ensure(wellGroupId);
        transactions.executeWithoutResult(tx -> {
            Map<String, Object> row = jdbc.queryForMap("SELECT * FROM drilling_incremental_learning WHERE well_group_id=? FOR UPDATE", wellGroupId);
            Map<String, Object> old = object(row.get("policy_json"));
            Map<String, Object> state = object(row.get("state_json"));
            if(number(state,"workerLeaseUntil",0)>System.currentTimeMillis())throw new IllegalArgumentException("后台正在提交本轮训练状态，请稍后保存策略");
            if (Boolean.TRUE.equals(policy.get("enabled"))) {
                Map<String,Object> source = source(wellGroupId, policy);
                policy.put("wellId", source.get("well_id")); policy.put("wellboreId", source.get("wellbore_id"));
            }
            boolean newWell = !Objects.equals(String.valueOf(old.get("wellId")), String.valueOf(policy.get("wellId")))
                || !Objects.equals(String.valueOf(old.get("wellboreId")), String.valueOf(policy.get("wellboreId")));
            if (state.get("activeTaskId") != null && newWell) throw new IllegalArgumentException("请等待当前模型更新完成后再切换增量训练井");
            if (Boolean.TRUE.equals(policy.get("enabled"))) {
                model(wellGroupId);
                template(wellGroupId, policy.get("templateId"));
            }
            if (newWell || !state.containsKey("trainedThroughMd")) {
                state.put("trainedThroughMd", Boolean.TRUE.equals(policy.get("enabled")) ? maximumMd(wellGroupId, policy) : 0);
                state.put("trainedSurveyVersionId",Boolean.TRUE.equals(policy.get("enabled"))?source(wellGroupId,policy).get("survey_version_id"):null);
                state.put("newSamples", 0);
                state.put("revisedSamples", 0);
            }
            state.remove("error");state.remove("retryBaseKey");state.put("retryGeneration",0); state.put("nextCheckAt", 0);
            jdbc.update("UPDATE drilling_incremental_learning SET policy_json=?, state_json=? WHERE well_group_id=?",
                JSON.toJSONString(policy), JSON.toJSONString(state), wellGroupId);
        });
        return get(wellGroupId);
    }

    private void ensure(Long id) {
        jdbc.update("INSERT IGNORE INTO drilling_incremental_learning(well_group_id, policy_json, state_json) VALUES (?, ?, '{}')", id, JSON.toJSONString(defaults()));
    }

    /** Wake-up only. Existing sample count, cooldown and active task gates stay authoritative. */
    public void dataCommitted(Long wellGroupId,Long bore){
        ensure(wellGroupId);
        jdbc.update("UPDATE drilling_incremental_learning SET state_json=JSON_SET(state_json,'$.dataAvailable',true) WHERE well_group_id=?",wellGroupId);
    }

    @Scheduled(fixedDelayString="#{@runtimeParameters.integer('training.learningPollMs')}", initialDelay = 15000)
    public void poll() {
        var config=engineeringConfigs.defaults();
        for (Map<String, Object> row : jdbc.queryForList("""
            SELECT l.well_group_id FROM drilling_incremental_learning l
              JOIN drilling_well_group p ON p.well_group_id=l.well_group_id WHERE p.status='0'
            """)) {
            Long id = ((Number) row.get("well_group_id")).longValue();
            try { if(acquire(id))tick(id,config); }
            catch (Exception ex) { log.warn("Incremental model update for wellGroupId {} failed: {}", id, ex.getMessage()); }
        }
    }

    private boolean acquire(Long wellGroupId){
        return Boolean.TRUE.equals(transactions.execute(tx->{
            var row=jdbc.queryForMap("SELECT policy_json,state_json FROM drilling_incremental_learning WHERE well_group_id=? FOR UPDATE",wellGroupId);
            var state=object(row.get("state_json"));
            if(number(state,"workerLeaseUntil",0)>System.currentTimeMillis())return false;
            state.put("workerOwner",workerOwner);state.put("workerLeaseUntil",System.currentTimeMillis()+120000);
            jdbc.update("UPDATE drilling_incremental_learning SET state_json=? WHERE well_group_id=?",JSON.toJSONString(state),wellGroupId);return true;
        }));
    }
    private void tick(Long wellGroupId,Map<String,Object> config) {
        // Network calls and dataset construction run outside a row-lock transaction.
        Map<String, Object> row = jdbc.queryForMap("SELECT * FROM drilling_incremental_learning WHERE well_group_id=?", wellGroupId);
        var p=globalTrainingPolicy(object(row.get("policy_json")),config);
        Map<String, Object> s = object(row.get("state_json"));
        try {
            if (s.get("activeTaskId") != null) {
                sync(wellGroupId, p, s);
            } else if (Boolean.TRUE.equals(p.get("enabled")) && automaticTrainingEnabled(config) && System.currentTimeMillis() >= number(s, "nextCheckAt", 0)) {
                s.put("nextCheckAt", System.currentTimeMillis() + (long) number(p, "intervalSeconds", 300) * 1000);
                startIfReady(wellGroupId, p, s);
            }
        } catch (Exception ex) {
            if (ex instanceof InterruptedException) Thread.currentThread().interrupt();
            s.put("error", ex.getMessage());
            s.put("nextCheckAt", System.currentTimeMillis() + (long) number(p, "intervalSeconds", 300) * 1000);
        }
        s.remove("workerOwner");s.remove("workerLeaseUntil");
        jdbc.update("UPDATE drilling_incremental_learning SET state_json=? WHERE well_group_id=? AND JSON_UNQUOTE(JSON_EXTRACT(state_json,'$.workerOwner'))=?", JSON.toJSONString(s), wellGroupId,workerOwner);
    }

    private void startIfReady(Long wellGroupId, Map<String, Object> p, Map<String, Object> s) throws Exception {
        Map<String,Object> source = source(wellGroupId, p);
        Object versionId = source.get("survey_version_id");
        if (versionId == null) { s.put("status", "WAITING_FOR_DATA"); return; }
        double cursor = number(s, "trainedThroughMd", 0);
        Long count = jdbc.queryForObject("SELECT COUNT(*) FROM drilling_trajectory_station WHERE survey_version_id=? AND md>?", Long.class, versionId, cursor);
        Object trained=s.get("trainedSurveyVersionId");
        long revised=0;
        if(trained!=null&&!String.valueOf(trained).equals(String.valueOf(versionId))){
            revised=jdbc.queryForObject("SELECT COUNT(*) FROM drilling_trajectory_station n LEFT JOIN drilling_trajectory_station o ON o.survey_version_id=? AND o.md=n.md WHERE n.survey_version_id=? AND n.md<=? AND (o.md IS NULL OR NOT(n.inclination<=>o.inclination) OR NOT(n.azimuth<=>o.azimuth) OR NOT(n.north<=>o.north) OR NOT(n.east<=>o.east) OR NOT(n.tvd<=>o.tvd))",Long.class,trained,versionId,cursor);
            revised+=jdbc.queryForObject("SELECT COUNT(*) FROM drilling_trajectory_station o WHERE o.survey_version_id=? AND o.md<=? AND NOT EXISTS(SELECT 1 FROM drilling_trajectory_station n WHERE n.survey_version_id=? AND n.md=o.md)",Long.class,trained,cursor,versionId);
        }
        s.put("newSamples", count);s.put("revisedSamples",revised);s.put("status", "WAITING_FOR_DATA");
        if(revised>0&&!Boolean.TRUE.equals(p.get("trainOnRevision"))){s.put("status","WAITING_FOR_REVIEW");s.put("error","已关闭历史修订自动训练，请人工核查模型与修订数据");return;}
        if(revised==0 && java.math.BigInteger.valueOf(count == null ? 0L : count)
                .compareTo(integerThreshold(p,"minimumNewSamples",java.math.BigInteger.valueOf(10000))) < 0)return;
        Map<String, Object> base = model(wellGroupId);
        Map<String, Object> script = template(wellGroupId, p.get("templateId"));
        // Window contains the latest real observations and a chronological replay tail.
        List<Map<String,Object>> stations=revised>0
            ?jdbc.queryForList("SELECT md,inclination,azimuth,north,east,tvd FROM drilling_trajectory_station WHERE survey_version_id=? ORDER BY md DESC",versionId)
            :jdbc.queryForList("SELECT md, inclination, azimuth, north, east, tvd FROM drilling_trajectory_station WHERE survey_version_id=? ORDER BY md DESC LIMIT ?", versionId, ((Number) p.get("windowSize")).intValue());
        if(stations.size()<2){s.put("status","WAITING_FOR_DATA");return;}
        Collections.reverse(stations);
        double through = ((Number) stations.get(stations.size()-1).get("md")).doubleValue();
        StringBuilder csv = new StringBuilder("md,inclination,azimuth,north,east,tvd,is_new\n");
        for (Map<String, Object> station : stations) {
            for (String key : List.of("md", "inclination", "azimuth", "north", "east", "tvd")) csv.append(station.get(key)).append(',');
            csv.append(revised>0 || ((Number)station.get("md")).doubleValue() > cursor ? 1 : 0).append('\n');
        }
        String baseKey=NativeEngineSupport.hash(wellGroupId+":"+source.get("wellbore_id")+":"+versionId+":"+cursor+":"+base.get("model_version_id")+":"+SurveyVersionMetadata.canonical(p));
        if(!baseKey.equals(s.get("retryBaseKey"))){s.put("retryBaseKey",baseKey);s.put("retryGeneration",0);}
        int generation=(int)number(s,"retryGeneration",0);
        if(generation>=3){s.put("status","BLOCKED_TRAINING");s.put("error","同一批数据连续训练失败三次，保留原模型；请核查适配器、数据或模型后重新保存策略");return;}
        String requestKey=baseKey+"-"+generation;
        String relative = "drilling-files/" + wellGroupId + "/incremental-" + requestKey + ".csv";
        Path destination = Path.of(RuoYiConfig.getProfile(), relative);
        Files.createDirectories(destination.getParent());
        byte[] bytes = csv.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8);
        Files.write(destination, bytes);
        String hash = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
        jdbc.update("""
            INSERT INTO data_file(well_group_id,file_category,business_type,original_name,object_key,content_type,file_size,sha256,system_name,file_format,create_by)
            VALUES (?,'DATASET','INCREMENTAL_MEASURED_SURVEY','增量实测数据.csv',?,'text/csv',?,?,?,'csv','incremental-learning') ON DUPLICATE KEY UPDATE object_key=VALUES(object_key)
            """, wellGroupId, relative, bytes.length, hash,"增量实测数据_"+requestKey);
        Long fileId = jdbc.queryForObject("SELECT file_id FROM "+FileSql.FILES+" data_file WHERE object_key=?", Long.class, relative);
        jdbc.update("INSERT INTO training_dataset(well_group_id,file_id,runtime_path,dataset_name,schema_json,create_by) SELECT ?,?,?,'自动增量实测窗口','{}','incremental-learning' WHERE NOT EXISTS(SELECT 1 FROM training_dataset WHERE well_group_id=? AND file_id=?)", wellGroupId,fileId,relative,wellGroupId,fileId);
        Long datasetId = jdbc.queryForObject("SELECT dataset_id FROM training_dataset WHERE file_id=?", Long.class,fileId);
        Map<String,Object> params = new LinkedHashMap<>(p);
        params.put("training_mode", revised>0?"REVISION_REPLAY":"INCREMENTAL"); params.put("parent_model_version_id",base.get("model_version_id"));
        params.put("survey_version_id", versionId); params.put("wellbore_id", source.get("wellbore_id")); params.put("from_md",cursor); params.put("to_md",through);
        params.put("learning_rate",p.get("learningRate")); params.put("batch_size",p.get("batchSize"));
        params.put("validation_ratio",p.get("validationRatio")); params.put("replay_ratio",p.get("replayRatio"));
        Map<String,Object> input = new LinkedHashMap<>(); input.put("well_group_id",wellGroupId);
        input.put("template",script.get("runtime_path")); input.put("dataset",relative);input.put("idempotency_key",requestKey);
        input.put("base_model_path", artifact(base.get("object_key"))); input.put("device",p.get("device")); input.put("hyperparameters",params);
        Map<String,Object> task = call("POST","/train/start",input);
        jdbc.update("""
            INSERT INTO training_task(well_group_id,dataset_id,template_id,device,hyperparams_json,status,external_task_id,log_stream_key,create_by,update_time)
            VALUES (?,?,?,?,?,?,?,?,'incremental-learning',CURRENT_TIMESTAMP) ON DUPLICATE KEY UPDATE external_task_id=VALUES(external_task_id)
            """,wellGroupId,datasetId,p.get("templateId"),p.get("device"),JSON.toJSONString(params),task.get("status"),task.get("task_id"),"drilling:task:"+task.get("task_id"));
        Long centerId=jdbc.queryForObject("SELECT training_task_id FROM training_task WHERE external_task_id=?",Long.class,task.get("task_id"));
        centerSnapshots.capture("TRAINING",centerId,wellGroupId,input,"incremental-learning");
        s.put("activeTaskId", task.get("task_id")); s.put("pendingThroughMd",through);s.put("pendingSurveyVersionId",versionId);
        s.put("parentModelVersionId",base.get("model_version_id")); s.put("status",task.get("status"));
        s.remove("error");
    }

    private void sync(Long wellGroupId, Map<String,Object> p, Map<String,Object> s) throws Exception {
        String taskId = String.valueOf(s.get("activeTaskId"));
        Map<String,Object> task;
        try{task=call("GET","/train/status/"+taskId,null);}
        catch(MissingTask e){task=Map.of("status","LOST","error","算法任务状态已丢失，保留原模型并进入有界重试");}
        String status = String.valueOf(task.get("status"));
        s.put("status",status);
        jdbc.update("UPDATE training_task SET status=?,metrics_json=?,error_message=?,update_time=CURRENT_TIMESTAMP WHERE external_task_id=? AND well_group_id=?",status,JSON.toJSONString(task.get("metrics")),task.get("error"),taskId,wellGroupId);
        if ("SUCCEEDED".equals(status)) {
            if (task.get("model_artifact_uri") == null) {
                if (number(s,"artifactWaitSince",0)==0) s.put("artifactWaitSince",System.currentTimeMillis());
                if (System.currentTimeMillis()-number(s,"artifactWaitSince",0)>60000) status="FAILED";
                else return;
            } else {
                Long localId=jdbc.queryForObject("SELECT training_task_id FROM training_task WHERE external_task_id=? AND well_group_id=?",Long.class,taskId,wellGroupId);
                Map<String,Object> artifact = new LinkedHashMap<>();
                artifact.put("uri",task.get("model_artifact_uri")); artifact.put("sha256",task.get("model_artifact_sha256")); artifact.put("size_bytes",task.get("model_artifact_size_bytes"));
                String modelName = jdbc.queryForObject("SELECT model_name FROM model_version WHERE model_version_id=? AND well_group_id=?",String.class,s.get("parentModelVersionId"),wellGroupId);
                artifact.put("name",modelName+".zip");
                models.registerModelVersion(localId, wellGroupId, "incremental-learning",artifact,JSON.toJSONString(task.get("metrics")));
                Long modelId=jdbc.queryForObject("SELECT model_version_id FROM training_task WHERE training_task_id=?",Long.class,localId);
                s.put("trainedThroughMd",s.get("pendingThroughMd"));s.put("trainedSurveyVersionId",s.get("pendingSurveyVersionId"));s.put("retryGeneration",0); s.put("latestModelVersionId",modelId); s.put("newSamples",0);
                var parentRows=jdbc.queryForList("SELECT metrics_json FROM model_version WHERE model_version_id=?",s.get("parentModelVersionId"));
                Object baseline=parentRows.isEmpty()?null:parentRows.get(0).get("metrics_json");
                String rejection=ModelValidationGate.rejection(task.get("metrics"),baseline,p);
                s.put("validationPassed",rejection==null);
                if(rejection!=null)s.put("activationBlockedReason",rejection);else s.remove("activationBlockedReason");
                if (Boolean.TRUE.equals(p.get("enabled"))&&automaticTrainingEnabled(engineeringConfigs.defaults())&&Boolean.TRUE.equals(p.get("autoActivate"))&&rejection==null) activateIfUnchanged(wellGroupId,s.get("parentModelVersionId"),modelId);
            }
        }
        if (List.of("SUCCEEDED","FAILED","STOPPED","LOST").contains(status)) {
            s.remove("activeTaskId"); s.remove("artifactWaitSince");
            if (!"SUCCEEDED".equals(status)){s.put("retryGeneration",(int)number(s,"retryGeneration",0)+1);s.put("error",Objects.toString(task.get("error"),"模型更新未完成，保留原模型与数据进度"));}
            s.put("status",status); s.put("nextCheckAt",System.currentTimeMillis()+(long)number(p,"intervalSeconds",300)*1000);
            jdbc.update("UPDATE training_task SET status=?,finish_time=CURRENT_TIMESTAMP WHERE external_task_id=?",status,taskId);
        }
    }

    static Map<String,Object> globalTrainingPolicy(Map<String,Object> source,Map<String,Object> config){
        var prediction=object(config.get("prediction"));
        var result=defaults();result.putAll(source);
        result.put("minimumNewSamples",prediction.getOrDefault("minimumNewSamples","10000"));
        result.put("intervalSeconds",prediction.getOrDefault("trainingIntervalSeconds",300));
        result.put("autoActivate",!Boolean.FALSE.equals(prediction.get("autoActivate")));
        result.put("trainOnRevision",!Boolean.FALSE.equals(prediction.get("trainOnRevision")));
        return result;
    }

    static boolean automaticTrainingEnabled(Map<String,Object> config){
        var policy=AutomationPolicy.from(config);
        var prediction=object(config.get("prediction"));
        return !BuiltinAttitudeService.selected(prediction)&&Boolean.TRUE.equals(prediction.get("autoIncrementalTraining"))
            &&AutomationPolicy.enabled(policy,"enabled")&&AutomationPolicy.enabled(policy,"trainingEnabled");
    }

    private void activateIfUnchanged(Long wellGroupId,Object previous,Long modelId) {
        engineeringConfigs.activateTrainedModel(previous,modelId);
    }

    private Map<String,Object> model(Long wellGroupId) {
        Map<String,Object> prediction=object(engineeringConfigs.defaults().get("prediction"));
        List<Map<String,Object>> rows=jdbc.queryForList("SELECT mv.model_version_id,mv.model_name,f.object_key FROM model_version mv JOIN "+FileSql.FILES+" f ON f.file_id=mv.file_id WHERE mv.model_version_id=? AND mv.status='READY' AND f.status='ACTIVE'",prediction.get("modelVersionId"));
        if(rows.isEmpty())throw new IllegalArgumentException("请先在模型仓库启用一个现有模型");
        return rows.get(0);
    }
    private Map<String,Object> template(Long wellGroupId,Object id) {
        List<Map<String,Object>> rows=jdbc.queryForList("SELECT t.runtime_path,t.hyperparam_schema_json FROM training_template t JOIN "+FileSql.FILES+" f ON f.file_id=t.file_id WHERE t.template_id=? AND t.well_group_id=? AND t.status='ACTIVE' AND f.status='ACTIVE' AND f.file_category='TEMPLATE' AND f.is_template='1' AND f.object_key=t.runtime_path",id,wellGroupId);
        if(rows.isEmpty())throw new IllegalArgumentException("请选择当前井场有效的增量更新适配器");
        if("INFERENCE".equals(object(rows.get(0).get("hyperparam_schema_json")).get("capability")))throw new IllegalArgumentException("推理适配器不能用于增量训练");
        return rows.get(0);
    }
    private Map<String,Object> source(Long wellGroupId,Map<String,Object> policy) {
        List<Map<String,Object>> rows=jdbc.queryForList("""
            SELECT b.well_id,b.wellbore_id,h.survey_version_id,t.quality_status
              FROM drilling_well_group_wellbore pb JOIN drilling_wellbore b ON b.wellbore_id=pb.wellbore_id
              JOIN drilling_well w ON w.well_id=b.well_id
              LEFT JOIN drilling_trajectory_head h ON h.wellbore_id=b.wellbore_id AND h.trajectory_kind='ACTUAL'
              LEFT JOIN drilling_trajectory_version t ON t.survey_version_id=h.survey_version_id
             WHERE pb.well_group_id=? AND w.status<>'ARCHIVED'
               AND NOT EXISTS(SELECT 1 FROM @@FILE_SQL_DIRECTORIES@@ en WHERE en.well_group_id=w.well_group_id
                 AND en.well_id=w.well_id AND en.node_type='WELL' AND en.entity_kind='PLANNED_RELIEF'
                 AND en.status='ACTIVE') AND
                   ((? IS NOT NULL AND b.wellbore_id=?) OR (? IS NULL AND b.well_id=?))
            """ .replace("@@FILE_SQL_DIRECTORIES@@",FileSql.DIRECTORIES),wellGroupId,policy.get("wellboreId"),policy.get("wellboreId"),policy.get("wellboreId"),policy.get("wellId"));
        if(rows.size()!=1)throw new IllegalArgumentException("请选择当前井场唯一的实测来源井眼；多井眼不能仅按物理井自动选取");
        return rows.get(0);
    }
    private double maximumMd(Long wellGroupId,Map<String,Object> policy) {
        Object version=source(wellGroupId,policy).get("survey_version_id");
        if(version==null)return 0;
        Double value=jdbc.queryForObject("SELECT MAX(md) FROM drilling_trajectory_station WHERE survey_version_id=?",Double.class,version);
        return value==null?0:value;
    }
    static void validate(Map<String,Object> p) {
        for(String key:List.of("enabled","autoActivate","trainOnRevision"))if(!(p.get(key) instanceof Boolean))throw new IllegalArgumentException(key+" must be boolean");
        java.math.BigInteger countThreshold=integerThreshold(p,"minimumNewSamples",java.math.BigInteger.valueOf(10000));p.put("minimumNewSamples",countThreshold.toString()); range(p,"intervalSeconds",10,86400,true); range(p,"windowSize",2,10000,true);
        range(p,"epochs",1,1000,true); range(p,"batchSize",1,4096,true); range(p,"learningRate",0.00000001,1,false);
        range(p,"validationRatio",0,0.5,false); range(p,"replayRatio",0,0.9,false);
        range(p,"maximumValidationLoss",0,1e12,false);range(p,"maximumRegressionRatio",1,10,false);
        if(!List.of("auto","cpu","cuda:0").contains(String.valueOf(p.get("device"))))throw new IllegalArgumentException("invalid device");
    }
    private static void range(Map<String,Object> p,String key,double min,double max,boolean integer) {
        double value=number(p,key,Double.NaN);
        if(!Double.isFinite(value)||value<min||value>max||(integer&&value!=Math.rint(value)))throw new IllegalArgumentException("invalid "+key);
        if(integer)p.put(key,(long)value); else p.put(key,value);
    }
    private static java.math.BigInteger integerThreshold(Map<String,Object> p,String key,java.math.BigInteger fallback){
        try{java.math.BigDecimal value=new java.math.BigDecimal(String.valueOf(p.getOrDefault(key,fallback)));java.math.BigInteger parsed=value.toBigIntegerExact();if(parsed.compareTo(java.math.BigInteger.ONE)<=0)throw new ArithmeticException();return parsed;}
        catch(RuntimeException error){throw new IllegalArgumentException(key+"必须是大于1的整数");}
    }
    static Map<String,Object> object(Object raw) { if(raw==null)return new LinkedHashMap<>(); return new LinkedHashMap<>(JSON.parseObject(raw instanceof String text?text:JSON.toJSONString(raw))); }
    private static double number(Map<String,Object> p,String key,double fallback) { try{return p.get(key)==null?fallback:Double.parseDouble(String.valueOf(p.get(key)));}catch(NumberFormatException ex){return Double.NaN;} }
    static String artifact(Object raw) { String uri=String.valueOf(raw); return uri.substring(uri.lastIndexOf('/')+1); }
    private static final class MissingTask extends RuntimeException {}
    public Map<String,Object> call(String method,String path,Map<String,Object> data) throws Exception {
        String base=algorithmUrl.replaceAll("/$",""); if(!base.endsWith("/api/algorithm"))base+="/api/algorithm";
        HttpRequest.Builder request=com.ruoyi.web.controller.drilling.AlgorithmServiceAuth.request(URI.create(base+path)).timeout(Duration.ofSeconds(30)).header("Content-Type","application/json");
        request.method(method,data==null?HttpRequest.BodyPublishers.noBody():HttpRequest.BodyPublishers.ofString(JSON.toJSONString(data)));
        HttpResponse<String> response=client.send(request.build(),HttpResponse.BodyHandlers.ofString());
        if(response.statusCode()==404)throw new MissingTask();
        if(response.statusCode()>=500)throw new IllegalStateException("模型服务暂时不可用");
        if(response.statusCode()>=400)throw new IllegalArgumentException("模型服务: "+response.body());
        return object(response.body());
    }
}
