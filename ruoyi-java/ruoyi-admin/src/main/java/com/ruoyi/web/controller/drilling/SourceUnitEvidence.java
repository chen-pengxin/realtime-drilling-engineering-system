package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;

/** Explicit unit declarations from this well only; no defaults or copied values. */
final class SourceUnitEvidence {
  static List<Map<String,Object>> forWell(JdbcTemplate db,Object well,Object excludedFile){
    if(well==null)return List.of();
    var result=new TreeMap<String,Map<String,Object>>();
    for(var file:db.queryForList("SELECT f.file_id,f.original_name,JSON_EXTRACT(c.parse_result_json,'$.metadata.source_unit_declarations') declarations FROM data_file f JOIN drilling_file_parse_cache c ON c.file_id=f.file_id WHERE f.file_status<>'DELETED' AND (f.well_id=? OR f.wellbore_id IN (SELECT wellbore_id FROM drilling_wellbore WHERE well_id=?) OR (f.well_id IS NULL AND f.wellbore_id IS NULL AND f.well_group_id=(SELECT well_group_id FROM drilling_well WHERE well_id=?) AND JSON_UNQUOTE(JSON_EXTRACT(c.parse_result_json,'$.metadata.engineering.well'))=(SELECT well_code FROM drilling_well WHERE well_id=?))) AND f.file_id<>? AND c.expires_at>NOW()",well,well,well,well,excludedFile==null?-1:excludedFile)){
      Object raw=file.get("declarations");
      if(raw==null||"null".equals(raw.toString()))continue;
      for(Object value:JSON.parseArray(raw.toString())){
        var evidence=SourceRegistryController.obj(value);
        // A copied declaration keeps its original file; don't relabel a chain.
        evidence.putIfAbsent("file_id",file.get("file_id"));
        if(Objects.toString(evidence.get("file_id")).equals(Objects.toString(excludedFile)))continue;
        evidence.putIfAbsent("original_name",file.get("original_name"));
        add(result,evidence);
      }
    }
    for(String group:List.of("drilling_time","drilling_logs","mud_performance")){
      String table=EngineeringBusinessStore.TABLES.get(group);
      for(var row:db.queryForList("SELECT DISTINCT f.file_id,f.original_name,JSON_EXTRACT(t.record_json,'$._unit_evidence') evidence FROM "+table+" t JOIN drilling_wellbore b ON b.wellbore_id=t.wellbore_id JOIN drilling_file_data_source s ON s.data_table=? AND s.data_record_id=t.record_id JOIN data_file f ON f.file_id=s.file_id WHERE b.well_id=? AND f.file_id<>?",table,well,excludedFile==null?-1:excludedFile)){
        if(row.get("evidence")==null||"null".equals(row.get("evidence").toString()))continue;
        for(var entry:SourceRegistryController.obj(row.get("evidence")).entrySet()){
          var e=SourceRegistryController.obj(entry.getValue());e.put("field",entry.getKey());e.putIfAbsent("file_id",row.get("file_id"));e.putIfAbsent("original_name",row.get("original_name"));add(result,e);
        }
      }
    }
    return new ArrayList<>(result.values());
  }
  private static void add(Map<String,Map<String,Object>> target,Map<String,Object> evidence){
    if(evidence.get("field")==null||evidence.get("unit")==null)return;
    String key=List.of(evidence.get("field"),evidence.get("unit"),Objects.toString(evidence.get("file_id")),Objects.toString(evidence.get("locator"))).toString();
    target.putIfAbsent(key,evidence);
  }
  private SourceUnitEvidence(){}
}
