package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import java.util.*;
import org.springframework.core.env.Environment;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

/** Runtime limits are independent from engineering calculation versions. */
@Component("runtimeParameters")
public class RuntimeParameters {
  public static final String PREFIX="drilling.runtime.";
  public static final String REVISION=PREFIX+"revision";
  private static final List<Map<String,Object>> SCHEMA=readSchema();
  private static final Map<String,Map<String,Object>> SPECS=new LinkedHashMap<>();
  private static volatile Map<String,Object> effective;
  static {
    var defaults=new LinkedHashMap<String,Object>();
    for(var spec:SCHEMA){String key=spec.get("key").toString();SPECS.put(key,spec);defaults.put(key,spec.get("default"));}
    effective=Collections.unmodifiableMap(defaults);
  }
  private final JdbcTemplate db;
  private final TransactionTemplate tx;
  private volatile Map<String,Object> desired;
  private volatile long revision;
  public RuntimeParameters(JdbcTemplate db,PlatformTransactionManager manager,Environment environment){
    this.db=db;tx=new TransactionTemplate(manager);
    tx.executeWithoutResult(status->{
      Integer locked=db.queryForObject("SELECT GET_LOCK('drilling-runtime-config',10)",Integer.class);
      if(locked==null||locked!=1)throw new IllegalStateException("运行配置初始化锁不可用");
      org.springframework.transaction.support.TransactionSynchronizationManager.registerSynchronization(
        new org.springframework.transaction.support.TransactionSynchronization(){
          @Override public void afterCompletion(int status){db.queryForObject("SELECT RELEASE_LOCK('drilling-runtime-config')",Integer.class);}
        });
      {
        var seeds=new LinkedHashMap<String,Object>();
        for(var spec:SCHEMA){
          String key=spec.get("key").toString();Object value=spec.get("default");
          String raw=spec.get("property")==null?null:environment.getProperty(spec.get("property").toString());
          if(raw==null&&spec.get("env")!=null)raw=environment.getProperty(spec.get("env").toString());
          if(raw!=null)value="boolean".equals(spec.get("type"))?!Set.of("0","false","no").contains(raw.toLowerCase()):JSON.parse(raw);
          seeds.put(key,value);
        }
        validate(seeds);
        insert(REVISION,"运行配置修订号",1);
        for(var spec:SCHEMA)insert(PREFIX+spec.get("key"),spec.get("label").toString(),seeds.get(spec.get("key")));
        load();
        effective=Collections.unmodifiableMap(new LinkedHashMap<>(desired));
      }
    });
  }
  private void insert(String key,String label,Object value){
    if(db.queryForObject("SELECT COUNT(*) FROM sys_config WHERE config_key=?",Integer.class,key)==0)
      db.update("INSERT INTO sys_config(config_name,config_key,config_value,config_type,create_by,create_time,remark) VALUES(?,?,?,'Y','system',NOW(),'由系统运行配置页面管理')",label,key,JSON.toJSONString(value));
  }
  public synchronized void load(){
    var loaded=new LinkedHashMap<String,Object>();
    var raw=new HashMap<String,String>();
    for(var row:db.queryForList("SELECT config_key,config_value FROM sys_config WHERE config_key LIKE 'drilling.runtime.%'"))
      if(raw.put(row.get("config_key").toString(),row.get("config_value").toString())!=null)throw new IllegalStateException("运行配置键名重复");
    for(String key:SPECS.keySet())loaded.put(key,JSON.parse(raw.get(PREFIX+key)));
    desired=Collections.unmodifiableMap(validate(loaded));revision=Long.parseLong(raw.get(REVISION));
    var applied=new LinkedHashMap<>(effective);
    for(var spec:SCHEMA)if("backend".equals(spec.get("target"))&&!"restart".equals(spec.get("effect")))applied.put(spec.get("key").toString(),desired.get(spec.get("key")));
    effective=Collections.unmodifiableMap(applied);
  }
  public synchronized void save(long expected,Map<String,Object> values,String operator){
    var valid=validate(values);
    tx.executeWithoutResult(status->{
      long current=Long.parseLong(db.queryForObject("SELECT config_value FROM sys_config WHERE config_key=? FOR UPDATE",String.class,REVISION));
      if(current!=expected)throw new IllegalArgumentException("运行配置已被其他操作更新，请刷新后重试");
      for(String key:SPECS.keySet())db.update("UPDATE sys_config SET config_value=?,update_by=?,update_time=NOW() WHERE config_key=?",JSON.toJSONString(valid.get(key)),operator,PREFIX+key);
      db.update("UPDATE sys_config SET config_value=?,update_by=?,update_time=NOW() WHERE config_key=?",Long.toString(current+1),operator,REVISION);
    });
    load();
  }
  public long revision(){return revision;}
  public Map<String,Object> desired(){return desired;}
  public static int integer(String key){return ((Number)effective.get(key)).intValue();}
  public static List<Map<String,Object>> schema(){return SCHEMA;}
  public static Map<String,Object> backendValues(){
    var result=new LinkedHashMap<String,Object>();
    for(var spec:SCHEMA)if("backend".equals(spec.get("target")))result.put(spec.get("key").toString(),effective.get(spec.get("key")));
    return result;
  }
  public static void resize(java.util.concurrent.ThreadPoolExecutor pool,int count){
    if(count>pool.getMaximumPoolSize())pool.setMaximumPoolSize(count);
    pool.setCorePoolSize(count);pool.setMaximumPoolSize(count);
  }
  public static Map<String,Object> validate(Map<String,Object> values){
    if(values==null||!values.keySet().equals(SPECS.keySet()))throw new IllegalArgumentException("运行配置必须完整提供全部已登记参数");
    var result=new LinkedHashMap<String,Object>();
    for(var spec:SCHEMA){String key=spec.get("key").toString();Object value=values.get(key);String label=spec.get("label").toString();
      if("boolean".equals(spec.get("type"))){if(!(value instanceof Boolean))throw new IllegalArgumentException(label+"必须是开关值");}
      else {
        if(!(value instanceof Number n)||!Double.isFinite(n.doubleValue()))throw new IllegalArgumentException(label+"必须是有限数值");
        double number=((Number)value).doubleValue();
        if(number<((Number)spec.get("min")).doubleValue()||number>((Number)spec.get("max")).doubleValue()
            ||("integer".equals(spec.get("type"))&&number!=Math.rint(number)))throw new IllegalArgumentException(label+"数值超出范围或不是整数");
      }
      result.put(key,value);
    }
    if(num(result,"parsing.outstanding")<num(result,"parsing.workers"))throw new IllegalArgumentException("解析在途任务上限不能小于解析进程数");
    if(num(result,"training.callbackMaxDelaySeconds")<num(result,"training.callbackDelaySeconds"))throw new IllegalArgumentException("训练回调最大重试间隔不能小于初始重试间隔");
    if(num(result,"connector.filesPerPoll")>num(result,"connector.maxSources"))throw new IllegalArgumentException("每轮读取文件数不能大于最大源文件数");
    for(String group:List.of("automation","connector"))if(num(result,group+".leaseSeconds")*1000<num(result,group+".heartbeatMs")*3)
      throw new IllegalArgumentException("任务租约有效期不能小于续期间隔的三倍");
    if(num(result,"connector.etpChunkKiB")>num(result,"connector.maxMessageMiB")*1024)throw new IllegalArgumentException("ETP发送分块不能大于单消息大小上限");
    return result;
  }
  private static double num(Map<String,Object> values,String key){return ((Number)values.get(key)).doubleValue();}
  @SuppressWarnings("unchecked") private static List<Map<String,Object>> readSchema(){
    try(var input=RuntimeParameters.class.getResourceAsStream("/drilling/runtime_parameters.json")){
      if(input==null)throw new IllegalStateException("运行参数定义缺失");
      return (List<Map<String,Object>>)(List<?>)JSON.parseArray(new String(input.readAllBytes(),java.nio.charset.StandardCharsets.UTF_8),Map.class);
    }catch(java.io.IOException error){throw new IllegalStateException("运行参数定义读取失败",error);}
  }
}
