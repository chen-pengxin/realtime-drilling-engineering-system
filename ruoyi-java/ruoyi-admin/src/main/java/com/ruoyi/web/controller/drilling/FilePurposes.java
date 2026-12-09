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
    for(String role:roles)if(!FileMetadata.ROLES.containsKey(role))throw new IllegalArgumentException("文件用途仅支持工程设计、测斜数据、钻井报表、固井数据、完井数据");
    if(roles.isEmpty())throw new IllegalArgumentException("请至少选择一种文件用途");
    return List.copyOf(roles);
  }
  static void check(JdbcTemplate db,Long node,int edition,Long except,List<String> roles){
    FileMetadata.lock(db,node);
    for(String role:roles){
      Integer count=db.queryForObject("SELECT COUNT(*) FROM "+FileSql.FILES+" f JOIN drilling_file_purpose p ON p.file_id=f.file_id WHERE f.node_id=? AND f.edition_no=? AND p.purpose_code=? AND (? IS NULL OR f.file_id<>?) AND f.status='ACTIVE'",Integer.class,node,edition,role,except,except);
      if(count>0)throw new org.springframework.web.server.ResponseStatusException(org.springframework.http.HttpStatus.CONFLICT,"同一工程层级的文件用途与版次已存在");
    }
  }
}
