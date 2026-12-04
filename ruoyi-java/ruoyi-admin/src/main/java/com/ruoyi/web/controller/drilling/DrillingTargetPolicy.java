package com.ruoyi.web.controller.drilling;

import java.util.Map;
import java.util.Set;
import org.springframework.jdbc.core.JdbcTemplate;

/** New forecasts and replanning belong to an explicitly active drilling bore. */
final class DrillingTargetPolicy {
  static final String MESSAGE="仅正钻井眼可执行预测和再规划；已完钻井眼可查看历史结果并作为防碰邻井";
  private DrillingTargetPolicy() {}

  static boolean eligible(Map<String,Object> bore) {
    return "DRILLING".equals(bore.get("engineering_status"))
        && !Set.of("COMPLETED","ABANDONED","ARCHIVED").contains(String.valueOf(bore.get("well_status")));
  }

  static void require(Map<String,Object> bore) {
    if(!eligible(bore))throw new IllegalArgumentException(MESSAGE);
  }

  static boolean current(JdbcTemplate db,Object field,Object bore) {
    var rows=db.queryForList("SELECT b.engineering_status,w.status AS well_status FROM drilling_wellbore b "
        +"JOIN drilling_well w ON w.well_id=b.well_id JOIN drilling_field_wellbore x ON x.wellbore_id=b.wellbore_id "
        +"WHERE x.field_id=? AND b.wellbore_id=? FOR SHARE",field,bore);
    return rows.size()==1 && eligible(rows.get(0));
  }
}
