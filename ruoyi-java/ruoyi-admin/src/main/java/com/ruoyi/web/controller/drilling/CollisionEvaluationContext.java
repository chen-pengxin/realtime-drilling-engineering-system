package com.ruoyi.web.controller.drilling;

import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;

/** Server-owned evidence needed before a persisted scan can describe current risk. */
final class CollisionEvaluationContext {
  static final String POLICY="documented-shared-prefix-v2";
  static String scope(JdbcTemplate db,Long field){
    return scope(db,field,null);
  }
  static String scope(JdbcTemplate db,Long field,Object reference){
    var heads=db.queryForList("SELECT x.wellbore_id,b.wellbore_name,b.parent_wellbore_id,b.engineering_status,JSON_UNQUOTE(JSON_EXTRACT(b.reference_json,'$.borehole_diameter_signature')) AS diameter_signature,SHA2(JSON_EXTRACT(b.reference_json,'$.trajectory_uncertainty'),256) AS uncertainty_signature,w.status,h.trajectory_kind,h.survey_version_id,t.quality_status FROM drilling_well_group_wellbore x JOIN drilling_wellbore b ON b.wellbore_id=x.wellbore_id JOIN drilling_well w ON w.well_id=b.well_id LEFT JOIN drilling_trajectory_head h ON h.wellbore_id=b.wellbore_id LEFT JOIN drilling_trajectory_version t ON t.survey_version_id=h.survey_version_id WHERE x.well_group_id=? ORDER BY x.wellbore_id,h.trajectory_kind",field);
    var links=reference==null
        ?db.queryForList("SELECT reference_wellbore_id,neighbor_wellbore_id,included,version_policy,pinned_version_id FROM drilling_neighbor_selection WHERE well_group_id=? ORDER BY reference_wellbore_id,neighbor_wellbore_id",field)
        :db.queryForList("SELECT reference_wellbore_id,neighbor_wellbore_id,included,version_policy,pinned_version_id FROM drilling_neighbor_selection WHERE well_group_id=? AND reference_wellbore_id=(SELECT wellbore_id FROM drilling_trajectory_version WHERE survey_version_id=?) ORDER BY neighbor_wellbore_id",field,reference);
    return NativeEngineSupport.hash(SurveyVersionMetadata.canonical(Map.of("heads",heads,"links",links)));
  }
  static Map<String,Object> capture(JdbcTemplate db,Long field,Object reference,List<Map<String,Object>> neighbors,Map<String,Object> defaults){
    var versions=neighbors.stream().map(n->Long.valueOf(n.get("survey_version_id").toString())).sorted().toList();
    return new LinkedHashMap<>(Map.of("policy_version",POLICY,"scope_hash",scope(db,field,reference),"reference_version",reference,"neighbor_versions",versions,"defaults",defaults));
  }
  static boolean matches(Map<String,Object> saved,Map<String,Object> current){
    if(!POLICY.equals(saved.get("policy_version"))||!(saved.get("defaults") instanceof Map<?,?>)||!(current.get("defaults") instanceof Map<?,?>))return false;
    var a=new TreeMap<String,Object>(saved);var b=new TreeMap<String,Object>(current);
    a.remove("defaults");b.remove("defaults");
    return SurveyVersionMetadata.canonical(a).equals(SurveyVersionMetadata.canonical(b))
        &&AutomationPolicy.collisionConfigurationMatches(AutomationInputs.obj(saved.get("defaults")),AutomationInputs.obj(current.get("defaults")));
  }
}
