package com.ruoyi.web.controller.drilling;

import java.util.*;
import com.alibaba.fastjson.JSON;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.http.HttpStatus;
import org.springframework.web.server.ResponseStatusException;

/** One retained original and edition can serve several business purposes. */
final class FilePurposes {
  static List<String> normalize(Object value,String primary){
    if(value!=null&&!(value instanceof Collection<?>))throw new IllegalArgumentException("文件用途必须是选项数组");
    var roles=new LinkedHashSet<String>();
    if(primary!=null&&!primary.isBlank())roles.add(primary);
    if(value instanceof Collection<?> list)for(Object item:list)roles.add(Objects.toString(item,"").trim());
    for(String role:roles)if(!EngineeringFileIdentity.ROLES.containsKey(role))throw new IllegalArgumentException("文件用途仅支持工程设计、测斜数据、钻井报表、固井数据、完井数据");
    if(roles.isEmpty())throw new IllegalArgumentException("请至少选择一种文件用途");
    return List.copyOf(roles);
  }
  static void check(JdbcTemplate db,Long node,int edition,Long except,List<String> roles){
    EngineeringFileIdentity.lock(db,node);
    for(String role:roles){
      var conflicts=db.queryForList("SELECT i.document_file_id FROM drilling_engineering_file_identity i JOIN drilling_engineering_document_file df ON df.document_file_id=i.document_file_id WHERE i.node_id=? AND i.edition_no=? AND (? IS NULL OR i.document_file_id<>?) AND df.usage_state<>'DELETED' AND JSON_CONTAINS(COALESCE(JSON_EXTRACT(df.properties_json,'$.document_roles'),JSON_ARRAY(i.document_role)),JSON_QUOTE(?))",node,edition,except,except,role);
      if(!conflicts.isEmpty())throw new ResponseStatusException(HttpStatus.CONFLICT,"同一工程层级的文件用途与版次已存在："+EngineeringFileIdentity.ROLES.get(role));
    }
  }
}
