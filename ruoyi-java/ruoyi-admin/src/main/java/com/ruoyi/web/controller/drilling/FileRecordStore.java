package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;

/** File scalars are permanent; parser proposals and review form values live only in the expiring cache. */
final class FileRecordStore {
  private FileRecordStore(){}
  static void cache(JdbcTemplate db,Object file){
    db.queryForList("SELECT file_id FROM data_file WHERE file_id=? FOR UPDATE",file);
    db.update("INSERT IGNORE INTO drilling_file_parse_cache(file_id,parse_result_json,expires_at) VALUES(?,JSON_OBJECT(),DATE_ADD(NOW(),INTERVAL 30 MINUTE))",file);
  }
  static void metadata(JdbcTemplate db,Object file,Object metadata){cache(db,file);db.update("UPDATE drilling_file_parse_cache SET parse_result_json=JSON_SET(parse_result_json,'$.metadata',CAST(? AS JSON)),expires_at=DATE_ADD(NOW(),INTERVAL 30 MINUTE) WHERE file_id=?",metadata instanceof String?metadata:JSON.toJSONString(metadata),file);}
  static void metadataField(JdbcTemplate db,Object file,String field,Object value){
    cache(db,file);var rows=db.queryForList("SELECT JSON_EXTRACT(parse_result_json,'$.metadata') metadata FROM drilling_file_parse_cache WHERE file_id=?",file);
    var data=SourceRegistryController.obj(rows.get(0).get("metadata"));data.put(field,value);metadata(db,file,data);
  }
  static void source(JdbcTemplate db,Object file,Object group,Object path,Object key,Object format,Object status,Object metadata,Object diagnostics){
    cache(db,file);db.update("UPDATE data_file SET file_format=?,parse_status=? WHERE file_id=?",format,status,file);
    db.update("UPDATE drilling_file_parse_cache SET parse_result_json=JSON_SET(parse_result_json,'$.source_key',?,'$.source_path',?,'$.metadata',CAST(? AS JSON),'$.diagnostics',CAST(? AS JSON)) WHERE file_id=?",key,path,metadata,diagnostics,file);
  }
  static void confirmation(JdbcTemplate db,Object file,Object confirmation){cache(db,file);db.update("UPDATE drilling_file_parse_cache SET parse_result_json=JSON_SET(parse_result_json,'$.confirmation',CAST(? AS JSON)) WHERE file_id=?",confirmation instanceof String?confirmation:JSON.toJSONString(confirmation),file);}
  static void confirm(JdbcTemplate db,Object file,String status,Map<String,Object> confirmation,String user,String note){
    confirmation(db,file,confirmation);db.update("UPDATE data_file SET confirmed_at=IF(?='CONFIRMED',NOW(),NULL),confirmed_by=?,updated_at=NOW() WHERE file_id=?",status,user,file);
  }
  static void parsed(JdbcTemplate db,Object file,Object metadata,Object diagnostics,Object status){
    cache(db,file);metadata(db,file,metadata);db.update("UPDATE data_file SET parse_status=? WHERE file_id=?",status,file);
    db.update("UPDATE drilling_file_parse_cache SET parse_result_json=JSON_SET(parse_result_json,'$.diagnostics',CAST(? AS JSON)) WHERE file_id=?",diagnostics,file);
  }
}
