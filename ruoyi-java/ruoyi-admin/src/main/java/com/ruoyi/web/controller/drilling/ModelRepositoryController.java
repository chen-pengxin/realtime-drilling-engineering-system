package com.ruoyi.web.controller.drilling;

import java.io.IOException;
import java.io.InputStream;
import java.io.FilterInputStream;
import java.net.HttpURLConnection;
import java.net.URI;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Locale;
import java.util.Objects;
import java.util.Map;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;

import com.alibaba.fastjson.JSON;

import org.apache.shiro.authz.annotation.RequiresAuthentication;
import org.apache.shiro.authz.annotation.RequiresPermissions;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.ContentDisposition;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.core.io.InputStreamResource;

import com.ruoyi.common.utils.ShiroUtils;

/** Well-group-scoped model metadata and authorized artifact downloads. */
@RestController
@RequestMapping("/api/drilling/well-groups/{wellGroupId}/models")
@RequiresAuthentication
public class ModelRepositoryController
{
    private final JdbcTemplate jdbc;
    @org.springframework.beans.factory.annotation.Autowired private BuiltinAttitudeService builtin;
    @org.springframework.beans.factory.annotation.Autowired private EngineeringConfigService engineeringConfigs;
    @org.springframework.beans.factory.annotation.Autowired private com.ruoyi.web.controller.drilling.centers.BusinessEventService versionEvents;
    private final HttpClient client = HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1).connectTimeout(Duration.ofSeconds(5)).build();

    @Value("${drilling.training.url:${drilling.algorithm.url:http://localhost:8000}}")
    private String algorithmUrl;

    @org.springframework.beans.factory.annotation.Autowired(required=false) private AlgorithmServiceRoutes services;
    private final IncrementalLearningService learning;
    public ModelRepositoryController(JdbcTemplate jdbc, IncrementalLearningService learning) { this.jdbc = jdbc; this.learning = learning; }

    @GetMapping("/incremental-learning")
    @RequiresPermissions("drilling:model:list")
    public Map<String,Object> learning(@PathVariable Long wellGroupId) {
        requireWellGroupAccess(wellGroupId); return learning.get(wellGroupId);
    }

    @org.springframework.web.bind.annotation.PutMapping("/incremental-learning")
    @RequiresPermissions("drilling:training:run")
    public Map<String,Object> updateLearning(@PathVariable Long wellGroupId,@RequestBody Map<String,Object> body) {
        requireEngineer(wellGroupId); return learning.save(wellGroupId,body);
    }

    @PostMapping("/register")
    @RequiresPermissions("drilling:training:run")
    @org.springframework.transaction.annotation.Transactional
    public Map<String,Object> register(@PathVariable Long wellGroupId,@RequestBody Map<String,Object> body) throws Exception {
        requireEngineer(wellGroupId);
        String name=String.valueOf(body.getOrDefault("modelName","")).trim();
        if(name.isEmpty() || name.length()>100)throw new IllegalArgumentException("模型名称需要为 1–100 个字符");
        Map<String,Object> source=jdbc.queryForMap("SELECT * FROM "+FileSql.FILES+" data_file WHERE file_id=? AND well_group_id=? AND file_category='MODEL' AND status='ACTIVE'",body.get("fileId"),wellGroupId);
        Map<String,Object> model=learning.call("POST","/models/import",Map.of("well_group_id",wellGroupId,"source_path",source.get("object_key")));
        jdbc.queryForList("SELECT well_group_id FROM drilling_well_group WHERE well_group_id=? FOR UPDATE",wellGroupId);
        Integer version=jdbc.queryForObject("SELECT COALESCE(MAX(version_no),0)+1 FROM model_version WHERE well_group_id=? AND model_name=?",Integer.class,wellGroupId,name);
        jdbc.update("""
            INSERT INTO data_file(well_group_id,file_category,business_type,original_name,object_key,content_type,file_size,sha256,system_name,file_format,edition_no,create_by)
            VALUES (?,'MODEL','IMPORTED_PREDICTION_MODEL',?,?,?,?,?,?,?,?,?,?)
            """,wellGroupId,source.get("original_name"),model.get("uri"),source.get("content_type"),model.get("size_bytes"),model.get("sha256"),name+"_"+version,source.get("file_format"),version,ShiroUtils.getLoginName());
        Long fileId=jdbc.queryForObject("SELECT file_id FROM "+FileSql.FILES+" data_file WHERE object_key=?",Long.class,model.get("uri"));
        jdbc.update("INSERT INTO model_version(well_group_id,model_name,version_no,file_id,status,create_by) VALUES (?,?,?,?,'READY',?)",wellGroupId,name,version,fileId,ShiroUtils.getLoginName());
        Long modelId=jdbc.queryForObject("SELECT model_version_id FROM model_version WHERE well_group_id=? AND model_name=? AND version_no=?",Long.class,wellGroupId,name,version);
        versionEvents.versionChange(wellGroupId,ShiroUtils.getLoginName(),"REGISTER","MODEL","MODEL:"+modelId,Map.of("model_name",name,"version_no",version,"file_id",fileId));
        return jdbc.queryForMap("SELECT * FROM model_version WHERE well_group_id=? AND model_name=? AND version_no=?",wellGroupId,name,version);
    }

    @org.springframework.web.bind.annotation.DeleteMapping("/{modelVersionId}")
    @RequiresPermissions("drilling:training:run")
    @org.springframework.transaction.annotation.Transactional
    public Map<String,Object> archive(@PathVariable Long wellGroupId,@PathVariable Long modelVersionId) {
        requireEngineer(wellGroupId);
        jdbc.queryForList("SELECT well_group_id FROM drilling_well_group WHERE well_group_id=? FOR UPDATE",wellGroupId);
        Map<String,Object> current=jdbc.queryForMap("SELECT algorithm_defaults_json FROM drilling_engineering_config ORDER BY config_version DESC LIMIT 1");
        Map<String,Object> prediction=IncrementalLearningService.object(engineeringConfigs.defaults().get("prediction"));
        if(String.valueOf(modelVersionId).equals(String.valueOf(prediction.get("modelVersionId"))))throw new IllegalArgumentException("请先切换正在使用的预测模型");
        if(jdbc.update("UPDATE model_version SET status='ARCHIVED' WHERE well_group_id=? AND model_version_id=?",wellGroupId,modelVersionId)==0)throw new IllegalArgumentException("model not found");
        versionEvents.versionChange(wellGroupId,ShiroUtils.getLoginName(),"ARCHIVE","MODEL","MODEL:"+modelVersionId,Map.of("status","ARCHIVED"));
        return Map.of("archived",true);
    }

    private void requireEngineer(Long wellGroupId) {
        com.ruoyi.framework.security.DrillingDataScope.current().requireRole(wellGroupId,"OWNER","ENGINEER");
    }

    @GetMapping
    @RequiresPermissions("drilling:model:list")
    public Map<String, Object> list(@PathVariable Long wellGroupId,
                                    @RequestParam(required = false) String status)
    {
        requireWellGroupAccess(wellGroupId);
        String normalized = status == null || status.isBlank() ? "READY" : status.toUpperCase(Locale.ROOT);
        List<Map<String, Object>> rows = jdbc.queryForList("""
            SELECT mv.model_version_id, mv.well_group_id, mv.model_name, mv.version_no,
                   mv.file_id, mv.metrics_json, mv.status, mv.create_by, mv.create_time,
                   f.original_name, f.object_key, f.content_type, f.file_size, f.sha256
              FROM model_version mv
              JOIN @@FILE_SQL_FILES@@ f ON f.file_id=mv.file_id
             WHERE mv.well_group_id=? AND mv.status=? AND f.status='ACTIVE'
             ORDER BY mv.model_name, mv.version_no DESC, mv.model_version_id DESC
            """ .replace("@@FILE_SQL_FILES@@",FileSql.FILES), wellGroupId, normalized);
        for (Map<String, Object> row : rows)
        {
            String objectKey = row.get("object_key") == null ? "" : String.valueOf(row.get("object_key"));
            row.put("path", artifactName(objectKey));
            row.put("name", row.get("original_name"));
            // Keep the API shape consumed by the Vue table independent from
            // the database column naming used by data_file.
            row.put("size_bytes", row.get("file_size"));
            row.put("download_url", "/api/drilling/well-groups/" + wellGroupId + "/models/"
                    + row.get("model_version_id") + "/download");
        }
        String unavailable="";
        try{var inventory=builtin.versions();for(var version:AutomationInputs.rows(inventory.get("versions"))){
          var row=new java.util.LinkedHashMap<String,Object>();String key=Objects.toString(version.get("version"),"");
          row.putAll(version);row.put("model_version_id",key);row.put("runtime_version",key);row.put("model_source","ATTITUDE_V1");row.put("model_name","钻头姿态预测模型");row.put("version_no",key);row.put("is_active",key.equals(inventory.get("active_version")));row.put("status",version.get("status"));row.put("create_time",version.get("created_at"));row.put("create_by",key.startsWith("attitude-")?"incremental-learning":"trained-model");row.put("metrics_json",version.get("metrics"));row.put("original_name","model.pkl");rows.add(row);
        }}catch(RuntimeException error){unavailable="姿态模型仓库暂时不可用";}
        return Map.of("models",rows,"unavailable",unavailable);
    }

    @GetMapping("/{modelVersionId}/download")
    @RequiresPermissions("drilling:model:list")
    public ResponseEntity<InputStreamResource> download(@PathVariable Long wellGroupId,
                                                          @PathVariable Long modelVersionId) throws IOException
    {
        requireWellGroupAccess(wellGroupId);
        Map<String, Object> row = jdbc.queryForMap("""
            SELECT f.original_name, f.object_key, f.content_type
              FROM model_version mv JOIN @@FILE_SQL_FILES@@ f ON f.file_id=mv.file_id
             WHERE mv.model_version_id=? AND mv.well_group_id=? AND mv.status='READY' AND f.status='ACTIVE'
            """ .replace("@@FILE_SQL_FILES@@",FileSql.FILES), modelVersionId, wellGroupId);
        String artifact = artifactName(String.valueOf(row.get("object_key")));
        if (artifact.isBlank()) throw new IllegalArgumentException("model artifact is missing");
        String target = algorithmBaseUrl() + "/models/"
                + URLEncoder.encode(artifact, StandardCharsets.UTF_8).replace("+", "%20")
                + "?well_group_id=" + wellGroupId;
        HttpURLConnection connection = (HttpURLConnection) URI.create(target).toURL().openConnection();
        connection.setRequestMethod("GET");
        connection.setConnectTimeout(5000);
        connection.setReadTimeout(10 * 60 * 1000);
        connection.setRequestProperty("Accept", "application/zip");
        int status = connection.getResponseCode();
        if (status < 200 || status >= 300)
        {
            connection.disconnect();
            return ResponseEntity.status(status).build();
        }
        String originalName = row.get("original_name") == null ? artifact : String.valueOf(row.get("original_name"));
        String contentType = row.get("content_type") == null ? MediaType.APPLICATION_OCTET_STREAM_VALUE
                : String.valueOf(row.get("content_type"));
        HttpHeaders headers = new HttpHeaders();
        headers.set(HttpHeaders.CONTENT_DISPOSITION,
                ContentDisposition.attachment().filename(originalName).build().toString());
        try { headers.setContentType(MediaType.parseMediaType(contentType)); }
        catch (IllegalArgumentException ignored) { headers.setContentType(MediaType.APPLICATION_OCTET_STREAM); }
        long length = connection.getContentLengthLong();
        if (length >= 0) headers.setContentLength(length);
        InputStream stream=connection.getInputStream();
        // Use a regular resource response so the Shiro filter does not need
        // to restore a security context during Spring's async dispatch.
        InputStreamResource resource=new InputStreamResource(new FilterInputStream(stream) {
            @Override public void close() throws IOException {
                try { super.close(); } finally { connection.disconnect(); }
            }
        });
        return ResponseEntity.status(status).headers(headers).body(resource);
    }

    /**
     * Well-group-scoped inference smoke test.  Java authorizes the model and
     * forwards the model-specific script request to FastAPI; it never imports
     * a ML runtime or executes a user script itself.
     */
    @PostMapping("/{modelVersionId}/infer-test")
    @RequiresPermissions("drilling:model:list")
    public ResponseEntity<String> inferTest(@PathVariable Long wellGroupId,
                                            @PathVariable Long modelVersionId,
                                            @RequestBody Map<String, Object> body) throws IOException, InterruptedException
    {
        requireWellGroupAccess(wellGroupId);
        return infer(modelVersionId,wellGroupId,body);
    }

    private ResponseEntity<String> infer(Long modelVersionId,Long wellGroupId,Map<String,Object> body) throws IOException,InterruptedException {
        Map<String, Object> model = jdbc.queryForMap("""
            SELECT f.object_key, f.status AS file_status, mv.status AS model_status
              FROM model_version mv JOIN @@FILE_SQL_FILES@@ f ON f.file_id=mv.file_id
             WHERE mv.model_version_id=? AND (? IS NULL OR mv.well_group_id=?)
            """ .replace("@@FILE_SQL_FILES@@",FileSql.FILES), modelVersionId, wellGroupId, wellGroupId);
        if (!"READY".equalsIgnoreCase(String.valueOf(model.get("model_status")))
                || !"ACTIVE".equalsIgnoreCase(String.valueOf(model.get("file_status"))))
            throw new IllegalArgumentException("model version is not ready");
        String script = text(body.get("script"));
        if (script == null || script.isBlank() || script.contains("..") || script.startsWith("/")
                || script.startsWith("\\") || !script.toLowerCase(Locale.ROOT).endsWith(".py"))
            throw new IllegalArgumentException("script must be a safe relative .py path");
        Integer registeredTemplate = jdbc.queryForObject("""
            SELECT COUNT(*) FROM training_template t
              JOIN @@FILE_SQL_FILES@@ f ON f.file_id=t.file_id
             WHERE (? IS NULL OR t.well_group_id=?) AND t.runtime_path=? AND t.status='ACTIVE'
               AND f.well_group_id=t.well_group_id AND f.file_category='TEMPLATE'
               AND f.is_template='1' AND f.status='ACTIVE'
            """ .replace("@@FILE_SQL_FILES@@",FileSql.FILES), Integer.class, wellGroupId, wellGroupId, script);
        if (registeredTemplate == null || registeredTemplate == 0)
            throw new IllegalArgumentException("inference script must be an active template registered in this field");
        Map<String, Object> forwarded = new java.util.HashMap<>();
        forwarded.put("model_path", artifactName(String.valueOf(model.get("object_key"))));
        forwarded.put("script", script);
        forwarded.put("input", body.get("input") instanceof Map<?, ?> ? body.get("input") : Map.of());
        forwarded.put("device", text(body.get("device")) == null ? "cpu" : text(body.get("device")));
        Object timeout = body.get("timeout_seconds");
        forwarded.put("timeout_seconds", timeout == null ? 1 : timeout);
        HttpRequest request = com.ruoyi.web.controller.drilling.AlgorithmServiceAuth.request(URI.create(services==null?algorithmBaseUrl()+"/infer":services.endpoint("/infer")))
                .timeout(Duration.ofMinutes(6)).header("Accept", MediaType.APPLICATION_JSON_VALUE)
                .header("Content-Type", MediaType.APPLICATION_JSON_VALUE)
                .POST(HttpRequest.BodyPublishers.ofString(JSON.toJSONString(forwarded))).build();
        HttpResponse<String> response = client.send(request, HttpResponse.BodyHandlers.ofString());
        return ResponseEntity.status(response.statusCode()).contentType(MediaType.APPLICATION_JSON).body(response.body());
    }

    // Called only by an authorized prediction task, after its source version is bound.
    // A shared engineering model is usable from every authorized wellbore.
    ResponseEntity<String> inferConfigured(Long modelId, Map<String,Object> body) throws IOException, InterruptedException {
        return infer(modelId,null,body);
    }

    private String algorithmBaseUrl()
    {
        String base = algorithmUrl == null ? "" : algorithmUrl.replaceAll("/$", "");
        return base.endsWith("/api/algorithm") ? base : base + "/api/algorithm";
    }

    private void requireWellGroupAccess(Long wellGroupId)
    {
        com.ruoyi.framework.security.DrillingDataScope.current().requireAccess(wellGroupId);
    }

    private static String artifactName(String value)
    {
        String normalized = value == null ? "" : value.replace('\\', '/');
        int slash = normalized.lastIndexOf('/');
        return slash >= 0 ? normalized.substring(slash + 1) : normalized;
    }

    private static String text(Object value)
    {
        if (value == null) return null;
        String result = String.valueOf(value).trim();
        return result.isBlank() ? null : result;
    }
}
