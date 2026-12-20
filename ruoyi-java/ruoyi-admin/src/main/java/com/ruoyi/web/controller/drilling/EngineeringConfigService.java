package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** One engineering policy; survey reference frames and instrument budgets remain versioned. */
@Service
public class EngineeringConfigService {
  private final JdbcTemplate db;
  @org.springframework.beans.factory.annotation.Autowired(required=false) private AutomationOutbox automation;
  private volatile Map<String,Object> currentCache;
  private final Map<Long,Map<String,Object>> revisions=Collections.synchronizedMap(new LinkedHashMap<>(64,.75f,true){
    protected boolean removeEldestEntry(Map.Entry<Long,Map<String,Object>> e){return size()>256;}
  });
  public EngineeringConfigService(JdbcTemplate db) { this.db=db; }

  @jakarta.annotation.PostConstruct
  public void initialize() {
    db.execute((org.springframework.jdbc.core.ConnectionCallback<Void>) c -> {
      org.springframework.jdbc.datasource.init.ScriptUtils.executeSqlScript(c,
          new org.springframework.core.io.ClassPathResource("drilling/engineering-config.sql"));
      return null;
    });
    if (db.queryForObject("SELECT COUNT(*) FROM drilling_engineering_config",Integer.class)==0)
      db.update("INSERT INTO drilling_engineering_config(algorithm_defaults_json,create_by) VALUES(?,'system')",DrillingAlgorithmDefaults.snapshot(null));
    currentCache=null;
  }

  public Map<String,Object> current() {
    Map<String,Object> cached=currentCache;
    Long latest=db.queryForObject("SELECT MAX(config_version) FROM drilling_engineering_config",Long.class);
    if (cached!=null && Objects.equals(String.valueOf(cached.get("config_version")),String.valueOf(latest))) return new LinkedHashMap<>(cached);
    Map<String,Object> loaded=db.queryForMap("SELECT * FROM drilling_engineering_config ORDER BY config_version DESC LIMIT 1");
    currentCache=new LinkedHashMap<>(loaded);
    return new LinkedHashMap<>(loaded);
  }
  public Map<String,Object> defaults() { return DrillingAlgorithmDefaults.merged(current().get("algorithm_defaults_json")); }

  boolean computationMatches(Object previous,Object current,String stage){
    if(previous==null||current==null)return false;
    if(String.valueOf(previous).equals(String.valueOf(current)))return true;
    var a=revision(previous);var b=revision(current);
    if(a!=null&&b!=null)return EngineeringComputationConfig.matches(a,b,stage);
    var oldDigest=a==null?storedDigest(previous,stage):digest(a,stage);
    var newDigest=b==null?storedDigest(current,stage):digest(b,stage);
    return oldDigest!=null&&oldDigest.equals(newDigest);
  }
  private String storedDigest(Object version,String stage){
    var values=db.queryForList("SELECT digest FROM drilling_engineering_config_digest WHERE config_version=? AND stage=?",String.class,Long.valueOf(version.toString()),stage);
    return values.isEmpty()?null:values.get(0);
  }
  private static String digest(Map<String,Object> defaults,String stage){
    try {
      var hash=java.security.MessageDigest.getInstance("SHA-256");
      return HexFormat.of().formatHex(hash.digest(EngineeringComputationConfig.signature(defaults,stage).getBytes(java.nio.charset.StandardCharsets.UTF_8)));
    } catch(java.security.NoSuchAlgorithmException impossible){throw new IllegalStateException(impossible);}
  }

  @Transactional
  public int pruneHistory(Long version) {
    long latest=db.queryForObject("SELECT config_version FROM drilling_engineering_config ORDER BY config_version DESC LIMIT 1 FOR UPDATE",Long.class);
    if(version!=null&&version>=latest)throw new IllegalArgumentException("不能删除当前工程参数");
    var filter=version==null?"config_version<?":"config_version=?";
    long boundary=version==null?latest:version;
    // Keep only comparison signatures for automatic stages, including
    // queued jobs. Survey and task snapshots own their original parameters.
    var signatures=new ArrayList<Object[]>();
    for(var row:db.queryForList("SELECT config_version,algorithm_defaults_json FROM drilling_engineering_config WHERE "+filter,boundary)) {
      var defaults=DrillingAlgorithmDefaults.merged(row.get("algorithm_defaults_json"));
      for(var stage:List.of("COLLISION","PREDICTION","REPLANNING_ASSESSMENT","REPLANNING_TRIGGER"))
        signatures.add(new Object[]{row.get("config_version"),stage,digest(defaults,stage)});
    }
    if(!signatures.isEmpty())db.batchUpdate("INSERT IGNORE INTO drilling_engineering_config_digest(config_version,stage,digest) VALUES(?,?,?)",signatures);
    int removed=db.update("DELETE FROM drilling_engineering_config WHERE "+filter,boundary);
    revisions.clear();
    return removed;
  }
  private Map<String,Object> revision(Object version){
    Long id=Long.valueOf(version.toString());var cached=revisions.get(id);if(cached!=null)return cached;
    var rows=db.queryForList("SELECT algorithm_defaults_json FROM drilling_engineering_config WHERE config_version=?",id);
    if(rows.isEmpty())return null;
    var defaults=DrillingAlgorithmDefaults.merged(rows.get(0).get("algorithm_defaults_json"));revisions.put(id,defaults);return defaults;
  }

  /** All engineering policy comes from the same system configuration revision. */
  public Map<String,Object> effective() {
    var result=new LinkedHashMap<String,Object>();
    var common=current();
    result.put("config_version",common.get("config_version"));
    result.put("engineering_config_version",common.get("config_version"));
    result.put("algorithm_defaults_json",DrillingAlgorithmDefaults.snapshot(common.get("algorithm_defaults_json")));
    return result;
  }

  @Transactional
  public Map<String,Object> savePatch(String section,Map<String,Object> patch,Long expected,String by){
    var active=db.queryForMap("SELECT * FROM drilling_engineering_config ORDER BY config_version DESC LIMIT 1 FOR UPDATE");
    if(expected==null||((Number)active.get("config_version")).longValue()!=expected)
      throw new org.springframework.web.server.ResponseStatusException(org.springframework.http.HttpStatus.CONFLICT,"工程参数已更新，请刷新后重试");
    var next=EngineeringConfigPatch.apply(active.get("algorithm_defaults_json"),section,patch);
    var previous=JSON.parseObject(String.valueOf(active.get("algorithm_defaults_json")),Map.class);
    if(SurveyVersionMetadata.canonical(previous).equals(SurveyVersionMetadata.canonical(next)))return current();
    db.update("INSERT INTO drilling_engineering_config(algorithm_defaults_json,create_by) VALUES(?,?)",EngineeringConfigPatch.json(next),by);
    currentCache=null;
    return current();
  }

  @Transactional
  public Map<String,Object> save(Object defaults, Long expected, String by) {
    AutomationPolicy.validate(SourceRegistryController.obj(SourceRegistryController.obj(defaults).get("automation")));
    var active=db.queryForMap("SELECT * FROM drilling_engineering_config ORDER BY config_version DESC LIMIT 1 FOR UPDATE");
    if (expected==null || ((Number)active.get("config_version")).longValue()!=expected)
      throw new org.springframework.web.server.ResponseStatusException(org.springframework.http.HttpStatus.CONFLICT,"工程参数已更新，请刷新后重试");
    var next=DrillingAlgorithmDefaults.merged(defaults);
    AlarmEvaluationRange.validatePredictionScope(SourceRegistryController.obj(next.get("automation")),SourceRegistryController.obj(next.get("prediction")));
    if(SurveyVersionMetadata.canonical(DrillingAlgorithmDefaults.merged(active.get("algorithm_defaults_json"))).equals(SurveyVersionMetadata.canonical(next)))return current();
    db.update("INSERT INTO drilling_engineering_config(algorithm_defaults_json,create_by) VALUES(?,?)",DrillingAlgorithmDefaults.snapshot(next),by);
    currentCache=null;
    // Defaults apply to subsequent inputs and explicitly submitted tasks.
    // Saving a preference never republishes historical wells for calculation.
    return current();
  }

  @Transactional
  public void activateTrainedModel(Object previous,Long modelId) {
    var active=db.queryForMap("SELECT * FROM drilling_engineering_config ORDER BY config_version DESC LIMIT 1 FOR UPDATE");
    var defaults=JSON.parseObject(String.valueOf(active.get("algorithm_defaults_json")),Map.class);
    var prediction=SourceRegistryController.obj(defaults.get("prediction"));
    if (!Objects.equals(String.valueOf(prediction.get("modelVersionId")),String.valueOf(previous))) return;
    prediction.put("modelVersionId",modelId);
    defaults.put("prediction",prediction);
    db.update("INSERT INTO drilling_engineering_config(algorithm_defaults_json,create_by) VALUES(?,'incremental-learning')",EngineeringConfigPatch.json(defaults));
    currentCache=null;
  }
  @Transactional
  public void activateAttitudeModel(String next){
    var active=db.queryForMap("SELECT * FROM drilling_engineering_config ORDER BY config_version DESC LIMIT 1 FOR UPDATE");
    var defaults=JSON.parseObject(String.valueOf(active.get("algorithm_defaults_json")),Map.class);
    var prediction=SourceRegistryController.obj(defaults.get("prediction"));
    if(!BuiltinAttitudeService.selected(prediction)||Objects.equals(prediction.getOrDefault("activeRuntimeVersion","att_t2_des_v1"),next))return;
    prediction.put("activeRuntimeVersion",next);defaults.put("prediction",prediction);
    db.update("INSERT INTO drilling_engineering_config(algorithm_defaults_json,create_by) VALUES(?,'model-repository')",EngineeringConfigPatch.json(defaults));currentCache=null;
  }

}
