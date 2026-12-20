package com.ruoyi.web.controller.drilling;

import java.util.*;

/** Merge small summaries and immutable block references; never load old profiles. */
final class CollisionHistoryMerge {
  private CollisionHistoryMerge() {}
  static Map<String,Object> cumulative(Map<String,Object> request,Map<String,Object> delta) {
    var coverage=AutomationInputs.obj(delta.get("actual_coverage"));
    if(!"DELTA".equals(coverage.get("mode")))return delta;
    var pairs=new LinkedHashMap<String,Map<String,Object>>();
    for(var old:AutomationInputs.rows(request.get("_actual_parent_pairs"))) {
      var inherited=new LinkedHashMap<>(old);inherited.remove("evaluation_profile");inherited.put("profile",List.of());
      inherited.put("profile_history_parent_result_id",old.get("_history_result_id"));inherited.put("profile_blocks",List.of());
      pairs.put(String.valueOf(old.get("neighbor_survey_version_id")),inherited);
    }
    double step=num(request.get("step"),1.);
    for(var pair:AutomationInputs.rows(delta.get("results"))) {
      String key=String.valueOf(pair.get("neighbor_survey_version_id"));var old=pairs.get(key);
      pairs.put(key,old==null?pair:pair(old,pair,step));
    }
    var out=new LinkedHashMap<>(delta);var rows=new ArrayList<>(pairs.values());
    for(var row:rows)row.remove("_history_result_id");
    var nearest=rows.stream().min(Comparator.comparingDouble(p->num(p.get("min_distance"),Double.POSITIVE_INFINITY))).orElse(null);
    out.put("results",rows);out.remove("pairs");out.put("nearest_pair",nearest);
    out.put("min_distance",nearest==null?null:nearest.get("min_distance"));
    var minimum=rows.stream().min(CollisionHistoryMerge::compareSf).orElse(null);
    out.put("minimum_sf",minimum==null?null:minimum.get("sf"));
    out.put("sf_status",minimum==null?null:minimum.get("sf_status"));
    String level=rows.stream().map(p->String.valueOf(p.get("risk_level"))).min(Comparator.comparingInt(CollisionHistoryMerge::rank)).orElse(String.valueOf(delta.get("risk_level")));
    if(!"COMPLETED".equals(delta.get("status"))&&"BLUE".equals(level))level="UNKNOWN";
    for(String key:List.of("risk_level","operating_risk_level","operational_risk_level"))out.put(key,level);
    var risks=new ArrayList<Map<String,Object>>();for(var p:rows)for(var segment:AutomationInputs.rows(p.get("risk_segments"))) {var r=new LinkedHashMap<>(segment);r.put("neighbor_well_id",p.get("neighbor_well_id"));r.put("neighbor_survey_version_id",p.get("neighbor_survey_version_id"));risks.add(r);}
    out.put("risk_segments",risks);out.put("cumulative_pair_count",rows.size());
    var latest=new LinkedHashMap<String,Object>();
    for(String key:List.of("risk_level","min_distance","minimum_sf","sf_status","scanned_pair_count","screened_pair_count","evaluation_from_md"))latest.put(key,delta.get(key));
    out.put("latest_evaluation",latest);return out;
  }

  static Map<String,Object> pair(Map<String,Object> old,Map<String,Object> delta,double step) {
    var center=num(old.get("min_distance"),Double.POSITIVE_INFINITY)<=num(delta.get("min_distance"),Double.POSITIVE_INFINITY)?old:delta;
    var sf=compareSf(old,delta)<=0?old:delta;
    var out=new LinkedHashMap<>(center);
    var fields=Set.of("sf","operating_sf","error_envelope_radius","distance_d","reference_radius","neighbor_radius","reference_radius_method","neighbor_radius_method","physical_clearance","net_distance");
    out.keySet().removeIf(k->k.startsWith("sf_")||fields.contains(k));
    sf.forEach((k,v)->{if(k.startsWith("sf_")||fields.contains(k))out.put(k,v);});
    for(String key:List.of("risk_level","operating_risk_level","spacing_risk_level","separation_factor_risk_level"))out.put(key,worst(old.get(key),delta.get(key)));
    var evaluations=new LinkedHashMap<String,Object>();evaluations.put("spacing",AutomationInputs.obj(center.get("evaluations")).get("spacing"));evaluations.put("separation_factor",AutomationInputs.obj(sf.get("evaluations")).get("separation_factor"));
    out.put("evaluations",evaluations);out.put("spacing",evaluations.get("spacing"));out.put("separation_factor",evaluations.get("separation_factor"));
    // Store only this interval's manifest. A server-owned result identity
    // links the prefix, avoiding quadratic copies of ever-growing manifests.
    out.put("profile_blocks",delta.get("profile_blocks"));linkHistory(out,old);
    var oldBoundaries=AutomationInputs.rows(old.get("profile_boundary_keys"));var newBoundaries=AutomationInputs.rows(delta.get("profile_boundary_keys"));
    var overlap=new HashSet<String>();for(var b:oldBoundaries)overlap.add(boundaryKey(b));
    int duplicates=0;for(var b:newBoundaries)if(overlap.contains(boundaryKey(b)))duplicates++;
    out.put("profile_count",(long)num(old.get("profile_count"),0)+(long)num(delta.get("profile_count"),0)-duplicates);
    var boundaries=new ArrayList<Map<String,Object>>();boundaries.addAll(oldBoundaries);boundaries.addAll(newBoundaries);
    double first=boundaries.stream().mapToDouble(b->num(b.get("md"),0)).min().orElse(0),last=boundaries.stream().mapToDouble(b->num(b.get("md"),0)).max().orElse(0);
    out.put("profile_boundary_keys",boundaries.stream().filter(b->num(b.get("md"),0)==first||num(b.get("md"),0)==last).distinct().toList());
    out.put("profile",delta.getOrDefault("profile",List.of()));out.remove("evaluation_profile");
    out.put("incremental",delta.get("incremental"));
    var segments=new ArrayList<Map<String,Object>>();segments.addAll(AutomationInputs.rows(old.get("risk_segments")));segments.addAll(AutomationInputs.rows(delta.get("risk_segments")));
    out.put("risk_segments",riskSegments(segments,step));
    var methods=new LinkedHashMap<String,Map<String,Object>>();
    for(var source:List.of(old,delta))for(var method:AutomationInputs.rows(source.get("scan_methods"))) {
      String key=String.valueOf(method.get("method"));var prior=methods.get(key);
      if(prior==null||!"COMPLETED".equals(prior.get("status"))){methods.put(key,method);continue;}
      if(!"COMPLETED".equals(method.get("status")))continue;
      var c=num(prior.get("min_distance"),Double.POSITIVE_INFINITY)<=num(method.get("min_distance"),Double.POSITIVE_INFINITY)?prior:method;
      var s=compareSf(prior,method)<=0?prior:method;
      var merged=new LinkedHashMap<>(c);merged.keySet().removeIf(k->k.startsWith("sf"));s.forEach((k,v)->{if(k.startsWith("sf"))merged.put(k,v);});methods.put(key,merged);
    }
    if(!methods.isEmpty())out.put("scan_methods",new ArrayList<>(methods.values()));
    return out;
  }
  private static void linkHistory(Map<String,Object> target,Map<String,Object> old) {
    if(!(old.get("_history_result_id") instanceof Number))throw new IllegalArgumentException("实钻历史结果引用缺失");
    target.put("profile_history_parent_result_id",old.get("_history_result_id"));target.remove("_history_result_id");
  }
  private static String boundaryKey(Map<String,Object> b){return Double.toHexString(num(b.get("md"),0))+"|"+b.get("distance_method");}
  static List<Map<String,Object>> riskSegments(List<Map<String,Object>> segments,double step) {
    var sorted=new ArrayList<>(segments);sorted.sort(Comparator.comparingDouble(s->num(s.get("start_md"),0)));
    var merged=new ArrayList<Map<String,Object>>();
    for(var segment:sorted) {
      var last=merged.isEmpty()?null:merged.get(merged.size()-1);
      if(last!=null&&Objects.equals(last.get("risk_level"),segment.get("risk_level"))&&num(segment.get("start_md"),0)-num(last.get("end_md"),0)<=step*2+1e-8) {
        last.put("end_md",Math.max(num(last.get("end_md"),0),num(segment.get("end_md"),0)));
        for(String key:List.of("min_sf","min_center_distance")){Object a=last.get(key),b=segment.get(key);last.put(key,a==null?b:b==null?a:Math.min(num(a,0),num(b,0)));}
        if(overlap(last)||overlap(segment)){last.put("sf_status","ELLIPSOIDS_OVERLAP");last.put("min_sf",null);}
      }else merged.add(new LinkedHashMap<>(segment));
    }
    return merged;
  }
  private static boolean overlap(Map<String,Object> row){return "ELLIPSOIDS_OVERLAP".equals(row.get("sf_status"));}
  private static int compareSf(Map<String,Object> a,Map<String,Object> b){
    int state=Boolean.compare(overlap(b),overlap(a));
    if(state!=0)return state;
    String key=overlap(a)?"sf_contact_scale":"sf";
    return Double.compare(num(a.get(key),Double.POSITIVE_INFINITY),num(b.get(key),Double.POSITIVE_INFINITY));
  }
  private static Object worst(Object a,Object b){return rank(String.valueOf(a))<=rank(String.valueOf(b))?a:b;}
  private static int rank(String level){return switch(level){case "RED"->0;case "ORANGE"->1;case "YELLOW"->2;case "BLUE"->3;default->4;};}
  private static double num(Object value,double fallback){return value instanceof Number n?n.doubleValue():fallback;}
}
