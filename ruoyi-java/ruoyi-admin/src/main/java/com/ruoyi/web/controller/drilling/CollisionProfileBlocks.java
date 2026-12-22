package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import com.alibaba.fastjson.JSONArray;
import com.alibaba.fastjson.JSONObject;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;

/** Immutable per-MD evaluation blocks, committed atomically with each task. */
final class CollisionProfileBlocks {
  private CollisionProfileBlocks() {}
  static void initialize(JdbcTemplate db) {
    db.execute("CREATE TABLE IF NOT EXISTS drilling_collision_profile_block (block_key CHAR(64) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,payload LONGBLOB NOT NULL,created_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)) ENGINE=InnoDB");
    String type=db.queryForObject("SELECT DATA_TYPE FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='drilling_collision_profile_block' AND column_name='payload'",String.class);
    if(!"longblob".equalsIgnoreCase(type))db.execute("ALTER TABLE drilling_collision_profile_block MODIFY payload LONGBLOB NOT NULL");
  }
  static void bindKnown(JdbcTemplate db,Map<String,Object> request) {
    request.put("profile_mode","blocks");
    // Fixed-size task summaries already contain the immutable block manifest.
    // A block is advertised as reusable only while present in this database.
    var tasks=db.queryForList("SELECT task_id FROM anti_collision_task WHERE well_group_id=? AND reference_well_id=? AND status IN ('SUCCESS','INCOMPLETE') ORDER BY task_id DESC LIMIT 4",request.get("well_group_id"),request.get("reference_well_id"));
    if(tasks.isEmpty()) {request.put("known_profile_blocks",List.of());return;}
    var keys=new LinkedHashSet<String>();
    // A forecast/subset task may be newer than the complete actual scan.
    // Include several bounded manifests so it does not force full retransfers.
    for(var task:tasks)for(var row:db.queryForList("SELECT result_json FROM anti_collision_result WHERE task_id=?",task.get("task_id"))) {
      var pair=AutomationInputs.obj(row.get("result_json"));
      for(var block:AutomationInputs.rows(pair.get("profile_blocks")))if(keys.size()<20000)keys.add(String.valueOf(block.get("key")));
    }
    var existing=new ArrayList<String>();var list=new ArrayList<>(keys);
    for(int start=0;start<list.size();start+=500) {
      var batch=list.subList(start,Math.min(start+500,list.size()));
      existing.addAll(db.queryForList("SELECT block_key FROM drilling_collision_profile_block WHERE block_key IN ("+String.join(",",Collections.nCopies(batch.size(),"?"))+")",String.class,batch.toArray()));
    }
    request.put("known_profile_blocks",existing);
  }
  static void store(JdbcTemplate db,Map<String,Object> result) {
    var blocks=AutomationInputs.rows(result.remove("profile_block_data"));
    // Lossless compression reduces redo-log/fsync bursts for the thousands of
    // repeated column names in per-metre profiles. Historical values retain
    // their exact JSON representation after UNCOMPRESS.
    for(int start=0;start<blocks.size();start+=25) {
      var batch=blocks.subList(start,Math.min(start+25,blocks.size()));var parameters=new ArrayList<Object>();
      var values=new ArrayList<String>();
      for(var row:batch){
        parameters.add(String.valueOf(row.get("key")));
        if(row.get("compressed_payload") instanceof String encoded){
          byte[] bytes=Base64.getDecoder().decode(encoded);
          if(bytes.length<6)throw new IllegalArgumentException("防碰明细压缩块无效");
          parameters.add(bytes);values.add("(?,?)");
        }else{parameters.add(row.get("raw_profile_json") instanceof String raw ? raw : JSON.toJSONString(row.get("payload")));values.add("(?,COMPRESS(?))");}
      }
      db.update("INSERT IGNORE INTO drilling_collision_profile_block(block_key,payload) VALUES "+String.join(",",values),parameters.toArray());
    }
    // Never allow a task to reference a missing historical block after a
    // partial import, database restore, or algorithm-cache eviction.
    var expected=new LinkedHashSet<String>();
    for(var pair:AutomationInputs.rows(result.get("results")))for(var block:AutomationInputs.rows(pair.get("profile_blocks")))expected.add(String.valueOf(block.get("key")));
    var keys=new ArrayList<>(expected);int found=0;
    for(int start=0;start<keys.size();start+=500){var batch=keys.subList(start,Math.min(start+500,keys.size()));found+=db.queryForList("SELECT block_key FROM drilling_collision_profile_block WHERE block_key IN ("+String.join(",",Collections.nCopies(batch.size(),"?"))+") FOR SHARE",String.class,batch.toArray()).size();}
    if(found!=expected.size())throw new IllegalArgumentException("防碰明细块不完整，结果未发布");
    var parents=new LinkedHashSet<Long>();
    for(var pair:AutomationInputs.rows(result.get("results")))if(pair.get("profile_history_parent_result_id")!=null)parents.add(AutomationInputs.id(pair.get("profile_history_parent_result_id")));
    if(!parents.isEmpty()&&db.queryForList("SELECT result_id FROM anti_collision_result WHERE result_id IN ("+String.join(",",Collections.nCopies(parents.size(),"?"))+") FOR SHARE",Long.class,parents.toArray()).size()!=parents.size())throw new IllegalArgumentException("防碰历史结果引用缺失，结果未发布");
  }
  static Map<String,Object> persistedPair(Map<?,?> pair) {
    var copy=new LinkedHashMap<String,Object>();pair.forEach((k,v)->copy.put(k.toString(),v));
    if(!AutomationInputs.rows(pair.get("profile_blocks")).isEmpty() || pair.get("profile_history_parent_result_id")!=null) {
      copy.remove("profile");
      copy.remove("evaluation_profile");
    }
    return copy;
  }
  static Map<String,Object> storeOrdered(JdbcTemplate db,Map<String,Object> pair) {
    if(!(pair.get("profile") instanceof List<?> profile)||profile.isEmpty())return pair;
    var refs=new ArrayList<Map<String,Object>>();
    var payloads=new LinkedHashMap<String,Map<String,Object>>();
    for(int start=0;start<profile.size();start+=256){
      var chunk=profile.subList(start,Math.min(start+256,profile.size()));
      String raw=encodeRows(chunk);
      String key=orderedKey(raw);
      refs.add(Map.of("key",key,"count",chunk.size()));
      payloads.putIfAbsent(key,Map.of("key",key,"raw_profile_json",raw));
    }
    var stored=new LinkedHashMap<>(pair);
    stored.put("profile_blocks",refs);stored.put("profile_blocks_ordered",true);stored.put("profile_count",profile.size());
    store(db,new LinkedHashMap<>(Map.of("profile_block_data",new ArrayList<>(payloads.values()),"results",List.of(stored))));
    return persistedPair(stored);
  }
  private static String encodeRows(List<?> rows) {
    return JSON.toJSONString(rows,com.alibaba.fastjson.serializer.SerializerFeature.WriteMapNullValue,
      com.alibaba.fastjson.serializer.SerializerFeature.DisableCircularReferenceDetect);
  }
  private static String orderedKey(String raw) {
    try {
      var digest=java.security.MessageDigest.getInstance("SHA-256");
      return HexFormat.of().formatHex(digest.digest(("collision-ordered-java-1:"+raw).getBytes(java.nio.charset.StandardCharsets.UTF_8)));
    } catch(java.security.NoSuchAlgorithmException impossible){throw new IllegalStateException(impossible);}
  }
  static Map<String,Object> expand(JdbcTemplate db,Map<String,Object> pair) {
    boolean ordered=Boolean.TRUE.equals(pair.get("profile_blocks_ordered"));
    var refs=ordered?AutomationInputs.rows(pair.get("profile_blocks")):historyRefs(db,pair);if(refs.isEmpty())return pair;
    var keys=refs.stream().map(row->String.valueOf(row.get("key"))).distinct().toList();
    var payloads=new HashMap<String,Object>();
    for(int start=0;start<keys.size();start+=500){var batch=keys.subList(start,Math.min(start+500,keys.size()));
      for(var row:db.queryForList("SELECT block_key,CONVERT(COALESCE(UNCOMPRESS(payload),payload) USING utf8mb4) AS payload FROM drilling_collision_profile_block WHERE block_key IN ("+String.join(",",Collections.nCopies(batch.size(),"?"))+")",batch.toArray()))payloads.put(String.valueOf(row.get("block_key")),row.get("payload"));}
    if(payloads.size()!=keys.size())throw new IllegalArgumentException("防碰历史明细缺失，请检查数据库备份");
    var profile=new LinkedHashMap<String,Map<String,Object>>();
    var rows=new ArrayList<Map<String,Object>>();
    for(var ref:refs) {
      var block=decode(String.valueOf(payloads.get(String.valueOf(ref.get("key")))));
      if(ref.get("count") instanceof Number count && count.intValue()!=block.size())throw invalid();
      if(ordered)rows.addAll(block);
      else for(var row:block)profile.put(Double.toHexString(((Number)row.get("md")).doubleValue())+"|"+row.getOrDefault("distance_method","closest"),row);
    }
    if(!ordered){
      rows.addAll(profile.values());
      rows.sort(Comparator.<Map<String,Object>>comparingDouble(row->((Number)row.get("md")).doubleValue()).thenComparing(row->String.valueOf(row.getOrDefault("distance_method","closest"))));
    }
    var expanded=new LinkedHashMap<>(pair);expanded.put("profile",rows);return expanded;
  }
  static List<Map<String,Object>> decode(String json) {
    Object data=JSON.parse(json);
    if(data instanceof JSONArray array) {
      var rows=new ArrayList<Map<String,Object>>(array.size());
      for(Object value:array){if(!(value instanceof JSONObject row))throw invalid();rows.add(row.getInnerMap());}
      return rows;
    }
    if(!(data instanceof JSONObject block) || !"collision-columns-1".equals(block.get("format"))
        || !(block.get("count") instanceof Integer count) || count<0 || count>1_000_000
        || !(block.get("columns") instanceof JSONObject columns))throw invalid();
    var rows=new ArrayList<Map<String,Object>>(count);
    for(int i=0;i<count;i++)rows.add(new LinkedHashMap<>());
    columns.forEach((name,column)->{
      if(column instanceof JSONArray values && values.size()==count){
        for(int i=0;i<count;i++)rows.get(i).put(name,values.get(i));
      }else if(column instanceof JSONObject sparse && sparse.get("i") instanceof JSONArray indices
          && sparse.get("v") instanceof JSONArray values && indices.size()==values.size()){
        int previous=-1;
        for(int j=0;j<indices.size();j++){
          if(!(indices.get(j) instanceof Integer i) || i<=previous || i>=count)throw invalid();
          rows.get(i).put(name,values.get(j));previous=i;
        }
      }else throw invalid();
    });
    return rows;
  }
  private static IllegalArgumentException invalid(){return new IllegalArgumentException("防碰历史明细块格式无效");}
  private static List<Map<String,Object>> historyRefs(JdbcTemplate db,Map<String,Object> pair) {
    var manifests=new ArrayList<List<Map<String,Object>>>();manifests.add(AutomationInputs.rows(pair.get("profile_blocks")));
    Object parent=pair.get("profile_history_parent_result_id");var seen=new HashSet<Long>();
    // Resolve a bounded batch per round trip. Long-running wells may have
    // more than MySQL's default 1000 recursive levels; each CTE stays at 128.
    while(parent!=null) {
      var rows=db.queryForList("WITH RECURSIVE history AS (SELECT result_id,result_json,0 depth FROM anti_collision_result WHERE result_id=? UNION ALL SELECT p.result_id,p.result_json,c.depth+1 FROM anti_collision_result p JOIN history c ON p.result_id=CAST(JSON_UNQUOTE(JSON_EXTRACT(c.result_json,'$.profile_history_parent_result_id')) AS UNSIGNED) WHERE c.depth<127) SELECT result_id,result_json,depth FROM history ORDER BY depth",AutomationInputs.id(parent));
      if(rows.isEmpty())throw new IllegalArgumentException("防碰历史结果引用缺失，请检查数据库备份");
      for(var row:rows) {
        if(!seen.add(AutomationInputs.id(row.get("result_id"))))throw new IllegalArgumentException("防碰历史结果引用存在循环");
        var old=AutomationInputs.obj(row.get("result_json"));
        if(!Objects.equals(String.valueOf(pair.get("neighbor_survey_version_id")),String.valueOf(old.get("neighbor_survey_version_id"))))throw new IllegalArgumentException("防碰历史邻井版本引用不一致");
        manifests.add(AutomationInputs.rows(old.get("profile_blocks")));parent=old.get("profile_history_parent_result_id");
      }
    }
    Collections.reverse(manifests);var refs=new LinkedHashMap<String,Map<String,Object>>();
    for(var manifest:manifests)for(var ref:manifest)refs.put(String.valueOf(ref.get("key")),ref);
    return new ArrayList<>(refs.values());
  }
}
