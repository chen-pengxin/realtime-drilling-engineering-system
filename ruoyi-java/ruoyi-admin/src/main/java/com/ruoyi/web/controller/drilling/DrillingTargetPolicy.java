package com.ruoyi.web.controller.drilling;

import java.util.Map;
import java.util.Set;
import org.springframework.jdbc.core.JdbcTemplate;

/** Forecast active drilling bores; allow manual planning of undrilled designs. */
final class DrillingTargetPolicy {
  // Candidate discovery uses the same status classification as the locking
  // publication check. This restricts subjects, never obstacle trajectories.
  static final String AUTOMATIC_SQL="b.engineering_status IN ('DRILLING','SUSPENDED') AND w.status NOT IN ('COMPLETED','ABANDONED','ARCHIVED')";
  static final String MESSAGE="仅正钻井眼可执行预测；已完钻井眼可查看历史结果并作为防碰邻井";
  private DrillingTargetPolicy() {}

  static boolean eligible(Map<String,Object> bore) {
    return "DRILLING".equals(WellboreEngineeringStatus.classification(bore.get("engineering_status")))
        && !Set.of("COMPLETED","ABANDONED","ARCHIVED").contains(String.valueOf(bore.get("well_status")));
  }

  static boolean planningEligible(Map<String,Object> bore){
    return eligible(bore)||("DESIGN".equals(bore.get("trajectory_kind"))
        && "PLANNED".equals(WellboreEngineeringStatus.classification(bore.get("engineering_status")))
        && !Set.of("COMPLETED","ABANDONED","ARCHIVED").contains(String.valueOf(bore.get("well_status"))));
  }
  static void requirePlanning(Map<String,Object> bore){
    if(!planningEligible(bore))throw new IllegalArgumentException("正钻井眼可再规划，待钻设计井眼可调整设计；已完钻井眼仅查看历史");
  }
  static boolean currentPlanning(JdbcTemplate db,Object field,Object bore,Object version){
    var rows=db.queryForList("SELECT b.engineering_status,w.status AS well_status,v.trajectory_kind FROM drilling_wellbore b JOIN drilling_well w ON w.well_id=b.well_id JOIN drilling_well_group_wellbore x ON x.wellbore_id=b.wellbore_id JOIN drilling_trajectory_version v ON v.wellbore_id=b.wellbore_id AND v.survey_version_id=? WHERE x.well_group_id=? AND b.wellbore_id=?",version,field,bore);
    return rows.size()==1&&planningEligible(rows.get(0));
  }
  static void require(Map<String,Object> bore) {
    if(!eligible(bore))throw new IllegalArgumentException(MESSAGE);
  }

  static boolean current(JdbcTemplate db,Object field,Object bore) {
    // Match ingestion's well-before-wellbore lock order. The nested lookup
    // is a nonlocking read; only the outer well row is locked here.
    if(db.queryForList("SELECT well_id FROM drilling_well WHERE well_id=(SELECT well_id FROM drilling_wellbore WHERE wellbore_id=?) FOR SHARE",bore).isEmpty())return false;
    var rows=db.queryForList("SELECT b.engineering_status,w.status AS well_status FROM drilling_wellbore b "
        +"JOIN drilling_well w ON w.well_id=b.well_id JOIN drilling_well_group_wellbore x ON x.wellbore_id=b.wellbore_id "
        +"WHERE x.well_group_id=? AND b.wellbore_id=? FOR SHARE",field,bore);
    return rows.size()==1 && eligible(rows.get(0));
  }
}
