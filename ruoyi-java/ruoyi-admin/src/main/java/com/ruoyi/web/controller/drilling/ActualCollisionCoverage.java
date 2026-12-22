package com.ruoyi.web.controller.drilling;

import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;

/** Committed coverage, independent of algorithm caches and trigger throttles. */
final class ActualCollisionCoverage {
  static final String POLICY="actual-md-coverage-v1";
  private ActualCollisionCoverage() {}

  static void bind(JdbcTemplate db,Map<String,Object> sealed,Map<String,Object> request) {
    var stations=AutomationInputs.rows(AutomationInputs.obj(request.get("reference")).get("stations"));
    double first=number(stations.get(0).get("md")),last=number(stations.get(stations.size()-1).get("md"));
    var coverage=new LinkedHashMap<String,Object>();
    coverage.put("policy",POLICY);coverage.put("mode","BASELINE");coverage.put("reason","NO_COMMITTED_BASELINE");
    coverage.put("from_md",first);coverage.put("through_md",last);coverage.put("history_from_md",first);
    coverage.put("reference_version",request.get("reference_survey_version_id"));
    coverage.put("dependency_signature",dependencies(sealed,request));
    coverage.put("prefix_hash",prefixHash(stations,last));
    request.put("_actual_coverage",coverage);
    // Only the latest successful ACTUAL result for this reference can advance
    // coverage. Incomplete attempts and forecasts never move the watermark.
    var candidates=db.queryForList("SELECT t.task_id,t.reference_survey_version_id FROM anti_collision_task t JOIN drilling_trajectory_version v ON v.survey_version_id=t.reference_survey_version_id WHERE t.well_group_id=? AND t.reference_well_id=? AND v.wellbore_id=? AND t.trajectory_scope='ACTUAL' AND t.status='SUCCESS' ORDER BY t.task_id DESC LIMIT 1",sealed.get("well_group_id"),request.get("reference_well_id"),sealed.get("wellbore_id"));
    if(candidates.isEmpty())return;
    var base=candidates.get(0);Object task=base.get("task_id");
    var summary=AutomationInputs.obj(db.queryForObject("SELECT result_summary_json FROM anti_collision_task WHERE task_id=?",String.class,task));
    var saved=AutomationInputs.obj(summary.get("actual_coverage"));
    String reason=incompatibility(coverage,saved,stations);
    if(reason==null&&!Objects.equals(AutomationInputs.id(base.get("reference_survey_version_id")),AutomationInputs.id(request.get("reference_survey_version_id")))) {
      Integer ancestor=db.queryForObject("WITH RECURSIVE chain AS (SELECT survey_version_id,parent_version_id,import_mode,0 depth FROM drilling_trajectory_version WHERE survey_version_id=? AND wellbore_id=? AND trajectory_kind='ACTUAL' UNION ALL SELECT p.survey_version_id,p.parent_version_id,p.import_mode,c.depth+1 FROM drilling_trajectory_version p JOIN chain c ON p.survey_version_id=c.parent_version_id WHERE c.import_mode='INCREMENTAL' AND c.depth<255 AND p.wellbore_id=? AND p.trajectory_kind='ACTUAL') SELECT COUNT(*) FROM chain WHERE survey_version_id=?",Integer.class,request.get("reference_survey_version_id"),sealed.get("wellbore_id"),sealed.get("wellbore_id"),base.get("reference_survey_version_id"));
      if(ancestor==null||ancestor!=1)reason="REFERENCE_HISTORY_REPLACED";
    }
    if(reason!=null){coverage.put("reason",reason);return;}
    var pairs=new ArrayList<Map<String,Object>>();var keys=new LinkedHashSet<String>();
    for(var row:db.queryForList("SELECT result_id,result_json FROM anti_collision_result WHERE task_id=? ORDER BY result_id",task)) {
      var pair=AutomationInputs.obj(row.get("result_json"));pair.put("_history_result_id",row.get("result_id"));pairs.add(pair);
      for(var block:AutomationInputs.rows(pair.get("profile_blocks")))keys.add(String.valueOf(block.get("key")));
    }
    var known=new HashSet<>(AutomationInputs.rows(request.get("neighbors")).stream().map(p->String.valueOf(p.get("survey_version_id"))).toList());
    for(var pair:pairs)if(!known.contains(String.valueOf(pair.get("neighbor_survey_version_id"))))throw new IllegalStateException("防碰覆盖记录的邻井版本不一致");
    var available=new HashSet<>((List<?>)request.getOrDefault("known_profile_blocks",List.of()));
    var missing=new ArrayList<String>();for(String key:keys)if(!available.contains(key))missing.add(key);
    int found=0;for(int i=0;i<missing.size();i+=500){var batch=missing.subList(i,Math.min(i+500,missing.size()));found+=db.queryForList("SELECT block_key FROM drilling_collision_profile_block WHERE block_key IN ("+String.join(",",Collections.nCopies(batch.size(),"?"))+")",String.class,batch.toArray()).size();}
    if(found!=missing.size()){coverage.put("reason","MISSING_HISTORY_BLOCKS");return;}
    double from=number(saved.get("through_md"));
    coverage.put("mode",last>from+1e-7?"DELTA":"UNCHANGED");coverage.put("reason","APPEND_ONLY");
    coverage.put("from_md",from);coverage.put("history_from_md",saved.get("history_from_md"));coverage.put("parent_task_id",task);
    request.put("_actual_parent_pairs",pairs);
    request.put("evaluation_from_md",from);request.put("incremental_from_md",from);request.put("incremental_to_md",last);
  }

  static String incompatibility(Map<String,Object> current,Map<String,Object> saved,List<Map<String,Object>> stations) {
    if(!POLICY.equals(saved.get("policy"))||!Boolean.TRUE.equals(saved.get("complete")))return "UNVERIFIED_BASELINE";
    if(!Objects.equals(current.get("dependency_signature"),saved.get("dependency_signature")))return "DEPENDENCIES_CHANGED";
    if(!(saved.get("through_md") instanceof Number)||number(saved.get("through_md"))>number(current.get("through_md"))+1e-7)return "REFERENCE_HISTORY_REPLACED";
    double through=number(saved.get("through_md"));
    if(stations.stream().noneMatch(s->Math.abs(number(s.get("md"))-through)<1e-7)||!Objects.equals(saved.get("prefix_hash"),prefixHash(stations,through)))return "REFERENCE_PREFIX_CHANGED";
    return null;
  }

  static String dependencies(Map<String,Object> sealed,Map<String,Object> request) {
    var value=new LinkedHashMap<String,Object>();
    for(String key:List.of("step","mode","error_model","thresholds","screening"))value.put(key,request.get(key));
    value.put("reference",metadata(AutomationInputs.obj(request.get("reference"))));
    value.put("neighbors",AutomationInputs.rows(request.get("neighbors")).stream().map(n->{var m=metadata(n);m.put("survey_version_id",n.get("survey_version_id"));return m;}).sorted(Comparator.comparing(n->String.valueOf(n.get("survey_version_id")))).toList());
    for(String key:List.of("relations_hash","neighbor_selection_hash"))value.put(key,sealed.get(key));
    value.put("evaluation_policy",CollisionEvaluationContext.POLICY);
    return NativeEngineSupport.hash(SurveyVersionMetadata.canonical(value));
  }
  private static Map<String,Object> metadata(Map<String,Object> survey) {
    var copy=new LinkedHashMap<>(survey);copy.remove("stations");
    var topology=new LinkedHashMap<>(AutomationInputs.obj(copy.get("branch_topology")));topology.remove("source_version_id");
    if(copy.containsKey("branch_topology"))copy.put("branch_topology",topology);
    return copy;
  }
  static String prefixHash(List<Map<String,Object>> stations,double through) {
    // Normalize JDBC/JSON numeric representations; only authoritative survey
    // columns affect geometry and covariance, not ingestion timestamps.
    var rows=new StringBuilder();
    for(var row:stations)if(number(row.get("md"))<=through+1e-7) {
      for(String key:List.of("md","inclination","azimuth","north","east","tvd"))rows.append(Double.toHexString(number(row.get(key)))).append('|');
      rows.append(';');
    }
    return NativeEngineSupport.hash(rows.toString());
  }
  static void certify(Map<String,Object> request,Map<String,Object> output) {
    var coverage=new LinkedHashMap<>(AutomationInputs.obj(request.get("_actual_coverage")));if(coverage.isEmpty())return;
    boolean complete="COMPLETED".equals(output.get("status"))&&AutomationInputs.rows(output.get("failed_pairs")).isEmpty();
    if(complete) {
      var expected=new HashSet<String>();for(var n:AutomationInputs.rows(request.get("neighbors")))expected.add(String.valueOf(n.get("survey_version_id")));
      var received=new HashSet<String>();
      for(String key:List.of("results","screened_pairs"))for(var p:AutomationInputs.rows(output.get(key)))if(!received.add(String.valueOf(p.get("neighbor_survey_version_id"))))throw new IllegalArgumentException("防碰覆盖井对重复");
      if(!expected.equals(received))throw new IllegalArgumentException("防碰覆盖井对不完整，未推进增量进度");
      if("DELTA".equals(coverage.get("mode"))&&(!(output.get("evaluation_from_md") instanceof Number)||Math.abs(number(output.get("evaluation_from_md"))-number(coverage.get("from_md")))>1e-7))throw new IllegalArgumentException("防碰增量评价起点不一致");
      for(var p:AutomationInputs.rows(output.get("results"))) {
        var blocks=new ArrayList<>(AutomationInputs.rows(p.get("profile_blocks")));
        blocks.sort(Comparator.comparingDouble(b->number(b.get("from_md"))));
        double cursor=number(coverage.get("from_md")),end=number(coverage.get("through_md"));
        var branch=AutomationInputs.obj(p.get("branch_evaluation"));
        if("VERIFIED_SHARED_PREFIX".equals(branch.get("status"))&&branch.get("through_md") instanceof Number)cursor=Math.max(cursor,Math.min(end,number(branch.get("through_md"))));
        for(var b:blocks) {
          double from=number(b.get("from_md")),to=number(b.get("to_md"));
          if(from<number(coverage.get("from_md"))-1e-7||to>end+1e-7||to<from||from>cursor+1e-7)throw new IllegalArgumentException("防碰明细评价区间不连续或超出本次范围");
          cursor=Math.max(cursor,to);
        }
        if(blocks.isEmpty()||cursor<end-1e-7)throw new IllegalArgumentException("防碰明细未覆盖本次末端，未推进增量进度");
      }
    }
    coverage.put("complete",complete);output.put("actual_coverage",coverage);
    output.put("evaluation_range",Map.of("from_md",coverage.get("from_md"),"through_md",coverage.get("through_md")));
  }
  static double number(Object v){return ((Number)v).doubleValue();}
}
