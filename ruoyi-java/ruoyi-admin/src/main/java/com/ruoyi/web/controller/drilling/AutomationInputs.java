package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

/** Trusted worker input binding. No client coordinates or session impersonation. */
@Service
public class AutomationInputs {
  private final JdbcTemplate db;
  private final TrajectoryInputSupport inputs;
  private final NativeEngineSupport engine;
  private final NeighborScreeningSupport neighborScreening;
  // Official trajectory references are immutable: edits publish a new version.
  // The same versions participate in many engineering scopes; hash their
  // original document metadata once rather than on every scheduler/browser poll.
  private final Map<Long,String> referenceDigests=Collections.synchronizedMap(new LinkedHashMap<>(256,.75f,true){
    protected boolean removeEldestEntry(Map.Entry<Long,String> e){return size()>4096;}
  });
  public AutomationInputs(JdbcTemplate db,TrajectoryInputSupport inputs,NativeEngineSupport engine){this.db=db;this.inputs=inputs;this.engine=engine;this.neighborScreening=new NeighborScreeningSupport(inputs,engine);}
  static Long id(Object value){return Long.valueOf(value.toString());}
  static Map<String,Object> obj(Object value){return SourceRegistryController.obj(value);}
  @SuppressWarnings("unchecked") static List<Map<String,Object>> rows(Object value){return value instanceof List<?> v?(List<Map<String,Object>>)v:List.of();}

  Map<String,Object> seal(Long field,Long bore,Map<String,Object> configuration){
    return seal(field,bore,configuration,false);
  }
  private Map<String,Object> seal(Long field,Long bore,Map<String,Object> configuration,boolean requireDrilling){
    String scopeHash=scopeHash(field),relations=relationsHash(field),selection=selectionHash(field,bore);long sealedAt=System.currentTimeMillis();
    var ref=db.queryForMap("SELECT h.survey_version_id,h.trajectory_kind,b.well_id,b.wellbore_id FROM drilling_trajectory_head h "
      +"JOIN drilling_wellbore b ON b.wellbore_id=h.wellbore_id JOIN drilling_well_group_wellbore x ON x.wellbore_id=b.wellbore_id "
      +"JOIN drilling_well w ON w.well_id=b.well_id WHERE x.well_group_id=? AND b.wellbore_id=? AND (h.trajectory_kind='ACTUAL' OR (h.trajectory_kind='DESIGN' AND NOT EXISTS(SELECT 1 FROM drilling_trajectory_head a WHERE a.wellbore_id=b.wellbore_id AND a.trajectory_kind='ACTUAL'))) "
      +(requireDrilling?"AND b.engineering_status IN ('DRILLING','SUSPENDED') ":"")+"AND w.status<>'ARCHIVED'",field,bore);
    var defaults=DrillingAlgorithmDefaults.merged(configuration.get("algorithm_defaults_json"));
    var version=version(field,id(ref.get("survey_version_id")));
    var target=obj(version.get("reference"));
    var referenceVersions=new ArrayList<Map<String,Object>>();
    if(rows(version.get("stations")).size()>=2)referenceVersions.add(version);
    Object targetDesign=null;
    for(var d:db.queryForList("SELECT survey_version_id FROM drilling_trajectory_head WHERE wellbore_id=? AND trajectory_kind='DESIGN'",bore)){
      targetDesign=d.get("survey_version_id");
      var design=inputs.versionForAutomation(field,id(d.get("survey_version_id")));
      if(TrajectoryReferenceFrames.incompatibility(obj(design.get("reference")),target)==null){
        referenceVersions.add(design);
      }
    }
    var selected=new ArrayList<Map<String,Object>>();
    var pendingVersions=new ArrayList<Map<String,Object>>();var pendingManual=new HashMap<Long,Boolean>();var pendingLinks=new HashMap<Long,Map<String,Object>>();
    var candidates=db.queryForList("""
      SELECT b.wellbore_id,b.well_id,n.included,n.version_policy,n.pinned_version_id,
             a.survey_version_id AS actual_id,d.survey_version_id AS design_id
      FROM drilling_well_group_wellbore x JOIN drilling_wellbore b ON b.wellbore_id=x.wellbore_id
      JOIN drilling_well w ON w.well_id=b.well_id
      LEFT JOIN drilling_neighbor_selection n ON n.well_group_id=x.well_group_id AND n.reference_wellbore_id=? AND n.neighbor_wellbore_id=b.wellbore_id
      LEFT JOIN drilling_trajectory_head a ON a.wellbore_id=b.wellbore_id AND a.trajectory_kind='ACTUAL'
      LEFT JOIN drilling_trajectory_head d ON d.wellbore_id=b.wellbore_id AND d.trajectory_kind='DESIGN'
      WHERE x.well_group_id=? AND b.wellbore_id<>? AND w.status<>'ARCHIVED' AND NOT EXISTS(SELECT 1 FROM @@FILE_SQL_DIRECTORIES@@ hidden WHERE hidden.wellbore_id=b.wellbore_id AND hidden.well_group_id=x.well_group_id AND hidden.node_type='WELLBORE' AND hidden.status='ARCHIVED')
      AND LEFT(w.well_code,17)<>'__ARCHIVED_ALIAS_'
      AND NOT EXISTS(SELECT 1 FROM @@FILE_SQL_DIRECTORIES@@ en WHERE en.well_id=w.well_id AND en.node_type='WELL' AND en.entity_kind='PLANNED_RELIEF' AND en.status='ACTIVE')
      """ .replace("@@FILE_SQL_DIRECTORIES@@",FileSql.DIRECTORIES),bore,field,bore);
    var choices=new LinkedHashMap<Long,Object>();
    for(var candidate:candidates){
      Object chosen="PINNED".equals(candidate.get("version_policy"))&&candidate.get("pinned_version_id")!=null?candidate.get("pinned_version_id"):candidate.get("actual_id");
      if(chosen==null)chosen=candidate.get("design_id");
      if(chosen!=null&&!Boolean.FALSE.equals(candidate.get("included")))choices.put(id(candidate.get("wellbore_id")),chosen);
    }
    var requested=new LinkedHashSet<Long>(choices.values().stream().map(AutomationInputs::id).toList());
    for(var candidate:candidates)if(candidate.get("actual_id")!=null)requested.add(id(candidate.get("actual_id")));
    var loaded=inputs.versionsForAutomation(field,new ArrayList<>(requested));
    var confirmed=TrajectoryProvenance.confirmedVersions(db,loaded.keySet());
    for(var candidate:candidates){
      Boolean manual=candidate.get("included")==null?null:truth(candidate.get("included"));
      if(Boolean.FALSE.equals(manual))continue;
      Object chosen=choices.get(id(candidate.get("wellbore_id")));if(chosen==null)continue;
      var v=loaded.get(id(chosen));
      if(candidate.get("actual_id")!=null&&!"ACTUAL".equals(v.get("trajectory_kind"))){
        chosen=candidate.get("actual_id");v=loaded.get(id(chosen));
      }
      if(!"READY".equals(v.get("quality_status"))||!confirmed.contains(id(chosen))) {
        if(Boolean.TRUE.equals(manual))throw new IllegalArgumentException("已选择邻井尚不可用于计算："+v.get("wellbore_name"));
        continue;
      }
      String issue=TrajectoryReferenceFrames.incompatibility(obj(v.get("reference")),target);
      if(issue!=null){if(Boolean.TRUE.equals(manual))throw new IllegalArgumentException("已选择邻井坐标基准不兼容："+issue);continue;}
      Long vid=id(v.get("survey_version_id"));pendingVersions.add(v);if(manual!=null)pendingManual.put(vid,manual);
      pendingLinks.put(vid,new LinkedHashMap<>(Map.of("wellbore_id",v.get("wellbore_id"),"well_id",v.get("well_id"),"survey_version_id",v.get("survey_version_id"),"trajectory_kind",v.get("trajectory_kind"),"role","NEIGHBOR","pinned","PINNED".equals(candidate.get("version_policy")))));
    }
    var screened=referenceVersions.isEmpty()?Map.<Long,Map<String,Object>>of():neighborScreening.evaluate(referenceVersions,pendingVersions,target,defaults);
    if(referenceVersions.isEmpty())pendingVersions.clear();
    for(var v:pendingVersions){Long vid=id(v.get("survey_version_id"));if(NeighborScreeningSupport.decision(screened.get(vid),defaults,pendingManual.get(vid),true).included())selected.add(pendingLinks.get(vid));}
    var out=new LinkedHashMap<String,Object>();out.putAll(ref);out.put("well_group_id",field);
    out.put("neighbors",selected);out.put("defaults",defaults);out.put("engineering_config_version",configuration.get("config_version"));
    out.put("target_design_version_id",targetDesign);out.put("scope_hash",NativeEngineSupport.hash(scopeHash+":"+CollisionEvaluationContext.POLICY));out.put("relations_hash",relations);out.put("sealed_at_ms",sealedAt);
    out.put("maximum_md",rows(version.get("stations")).get(rows(version.get("stations")).size()-1).get("md"));out.put("station_count",rows(version.get("stations")).size());
    out.put("neighbor_selection_hash",selection);
    if(!relations.equals(relationsHash(field))||!selection.equals(selectionHash(field,bore)))throw new IllegalStateException("工程关系正在更新，稍后重试封存输入");
    return out;
  }
  private final Map<String,Map<String,Object>> collisionContexts=Collections.synchronizedMap(new LinkedHashMap<>(64,.75f,true){
    protected boolean removeEldestEntry(Map.Entry<String,Map<String,Object>> e){return size()>128;}
  });
  Map<String,Object> collisionContext(Long field,Long bore,Map<String,Object> configuration){
    var defaults=DrillingAlgorithmDefaults.merged(configuration.get("algorithm_defaults_json"));
    String key=field+":"+bore+":"+CollisionEvaluationContext.scope(db,field)+":"+NativeEngineSupport.hash(EngineeringComputationConfig.signature(defaults,"COLLISION"));
    var cached=collisionContexts.get(key);if(cached!=null)return cached;
    var sealed=seal(field,bore,configuration,false);
    var context=CollisionEvaluationContext.capture(db,field,sealed.get("survey_version_id"),rows(sealed.get("neighbors")),defaults);
    collisionContexts.put(key,context);return context;
  }
  /** Discover references newly reached by a changed trajectory, before acquiring outbox locks. */
  Collection<Long> newlyAffectedReferences(Long field,Long changed,Set<Long> known) {
    var affected=new LinkedHashSet<Long>();
    var heads=db.queryForList("SELECT survey_version_id FROM drilling_trajectory_head WHERE wellbore_id=? AND trajectory_kind='ACTUAL'",changed);
    if(heads.isEmpty())return affected;
    Map<String,Object> changedVersion;
    try { changedVersion=version(field,id(heads.get(0).get("survey_version_id"))); }
    catch(IllegalArgumentException unavailable) { return affected; }
    if(rows(changedVersion.get("stations")).size()<2)return affected;
    var defaults=DrillingAlgorithmDefaults.merged(db.queryForObject("SELECT algorithm_defaults_json FROM drilling_engineering_config ORDER BY config_version DESC LIMIT 1",String.class));
    for(var row:db.queryForList("SELECT b.wellbore_id,b.engineering_status,w.status AS well_status,h.survey_version_id,n.included,n.version_policy FROM drilling_well_group_wellbore x JOIN drilling_wellbore b ON b.wellbore_id=x.wellbore_id JOIN drilling_well w ON w.well_id=b.well_id JOIN drilling_trajectory_head h ON h.wellbore_id=b.wellbore_id AND h.trajectory_kind='ACTUAL' LEFT JOIN drilling_neighbor_selection n ON n.well_group_id=x.well_group_id AND n.reference_wellbore_id=b.wellbore_id AND n.neighbor_wellbore_id=? WHERE x.well_group_id=? AND NOT EXISTS(SELECT 1 FROM "+FileSql.DIRECTORIES+" hidden WHERE hidden.wellbore_id=b.wellbore_id AND hidden.well_group_id=x.well_group_id AND hidden.node_type='WELLBORE' AND hidden.status='ARCHIVED') AND "+DrillingTargetPolicy.AUTOMATIC_SQL,changed,field)) {
      if(!DrillingTargetPolicy.eligible(row))continue;
      Long bore=id(row.get("wellbore_id"));
      if(bore.equals(changed)||known.contains(bore)||"PINNED".equals(row.get("version_policy")))continue;
      Boolean manual=row.get("included")==null?null:truth(row.get("included"));
      if(Boolean.FALSE.equals(manual))continue;
      Map<String,Object> reference;
      try { reference=version(field,id(row.get("survey_version_id"))); }
      catch(IllegalArgumentException unavailable) { continue; }
      var frame=obj(reference.get("reference"));
      if(TrajectoryReferenceFrames.incompatibility(obj(changedVersion.get("reference")),frame)!=null)continue;
      var referenceVersions=new ArrayList<Map<String,Object>>();referenceVersions.add(reference);
      for(var d:db.queryForList("SELECT survey_version_id FROM drilling_trajectory_head WHERE wellbore_id=? AND trajectory_kind='DESIGN'",bore)) {
        var design=inputs.versionForAutomation(field,id(d.get("survey_version_id")));
        if(TrajectoryReferenceFrames.incompatibility(obj(design.get("reference")),frame)!=null)continue;
        referenceVersions.add(design);
      }
      var screened=neighborScreening.evaluate(referenceVersions,List.of(changedVersion),frame,defaults);
      if(NeighborScreeningSupport.decision(screened.get(id(changedVersion.get("survey_version_id"))),defaults,manual,true).included())affected.add(bore);
    }
    return affected;
  }

  /** BHA runs live in their own table; an edit changes the sensor offset and must invalidate sealed inputs. */
  private List<Map<String,Object>> bhaSignatures(Long field){
    return db.queryForList("SELECT r.wellbore_id,r.row_order,SHA2(CAST(r.record_json AS CHAR),256) AS run_sha256 FROM drilling_bha_run r JOIN drilling_well_group_wellbore x ON x.wellbore_id=r.wellbore_id WHERE x.well_group_id=? ORDER BY r.wellbore_id,r.row_order",field);
  }
  String scopeHash(Long field){
    var heads=db.queryForList("SELECT x.wellbore_id,b.engineering_status,SHA2(COALESCE(CAST(JSON_EXTRACT(b.reference_json,'$.trajectory_uncertainty') AS CHAR),'{}'),256) AS uncertainty_signature,JSON_UNQUOTE(JSON_EXTRACT(b.reference_json,'$.borehole_diameter_signature')) AS diameter_signature,w.status,h.trajectory_kind,h.survey_version_id,t.quality_status,f.status AS file_status "
      +"FROM drilling_well_group_wellbore x JOIN drilling_wellbore b ON b.wellbore_id=x.wellbore_id JOIN drilling_well w ON w.well_id=b.well_id "
      +"LEFT JOIN drilling_trajectory_head h ON h.wellbore_id=b.wellbore_id LEFT JOIN drilling_trajectory_version t ON t.survey_version_id=h.survey_version_id "
      +"LEFT JOIN drilling_trajectory_version s ON s.survey_version_id=h.survey_version_id LEFT JOIN "+FileSql.FILES+" f ON f.file_id=s.source_file_id "
      +"WHERE x.well_group_id=? ORDER BY x.wellbore_id,h.trajectory_kind",field);
    var selections=db.queryForList("SELECT reference_wellbore_id,neighbor_wellbore_id,included,version_policy,pinned_version_id FROM drilling_neighbor_selection WHERE well_group_id=? ORDER BY reference_wellbore_id,neighbor_wellbore_id",field);
    return NativeEngineSupport.hash(SurveyVersionMetadata.canonical(Map.of("heads",heads,"neighbors",selections,"bha_runs",bhaSignatures(field))));
  }
  String relationsHash(Long field){
    // Reference documents include every design station. Sort only their fixed
    // size digest, retaining change detection without MySQL filesort copying
    // megabytes of document JSON per wellbore into its sort buffer.
    var relationships=db.queryForList("SELECT x.wellbore_id,b.engineering_status,SHA2(COALESCE(CAST(JSON_EXTRACT(b.reference_json,'$.trajectory_uncertainty') AS CHAR),'{}'),256) AS uncertainty_signature,JSON_UNQUOTE(JSON_EXTRACT(b.reference_json,'$.borehole_diameter_signature')) AS diameter_signature,w.status,h.trajectory_kind,CASE WHEN h.trajectory_kind='DESIGN' THEN h.survey_version_id ELSE NULL END AS design_version,t.quality_status,h.survey_version_id AS reference_version FROM drilling_well_group_wellbore x JOIN drilling_wellbore b ON b.wellbore_id=x.wellbore_id JOIN drilling_well w ON w.well_id=b.well_id LEFT JOIN drilling_trajectory_head h ON h.wellbore_id=b.wellbore_id LEFT JOIN drilling_trajectory_version t ON t.survey_version_id=h.survey_version_id WHERE x.well_group_id=? ORDER BY x.wellbore_id,h.trajectory_kind",field);
    for(var row:relationships){
      Object version=row.remove("reference_version");
      row.put("reference_sha256",version==null?null:referenceDigests.computeIfAbsent(id(version),key->db.queryForObject("SELECT SHA2(reference_json,256) FROM drilling_trajectory_version WHERE survey_version_id=?",String.class,key)));
    }
    // Neighbor choices publish their own reference-specific outbox event.
    // They must not produce a second event for every well in the field.
    return NativeEngineSupport.hash(SurveyVersionMetadata.canonical(Map.of("relationships",relationships,"bha_runs",bhaSignatures(field))));
  }
  String selectionHash(Long field,Long bore){
    return NativeEngineSupport.hash(SurveyVersionMetadata.canonical(db.queryForList("SELECT neighbor_wellbore_id,included,version_policy,pinned_version_id FROM drilling_neighbor_selection WHERE well_group_id=? AND reference_wellbore_id=? ORDER BY neighbor_wellbore_id",field,bore)));
  }
  boolean matchesHeads(Map<String,Object> sealed,boolean allowAppend){
    return matchesHeads(sealed,allowAppend,relationsHash(id(sealed.get("well_group_id"))));
  }
  boolean matchesHeads(Map<String,Object> sealed,boolean allowAppend,String currentRelations){
    if(!Objects.equals(sealed.get("relations_hash"),currentRelations))return false;
    if(!Objects.equals(sealed.get("neighbor_selection_hash"),selectionHash(id(sealed.get("well_group_id")),id(sealed.get("wellbore_id")))))return false;
    var links=versionReferences(sealed).stream().filter(link->!"TARGET_DESIGN".equals(link.get("role"))).toList();
    var required=links.stream().map(link->id(link.get("survey_version_id"))).toList();
    if(!TrajectoryProvenance.confirmedVersions(db,required).containsAll(required))return false;
    var heads=new HashMap<String,Object>();
    for(var row:db.queryForList("SELECT h.wellbore_id,h.trajectory_kind,h.survey_version_id FROM drilling_trajectory_head h JOIN drilling_well_group_wellbore x ON x.wellbore_id=h.wellbore_id WHERE x.well_group_id=?",sealed.get("well_group_id")))heads.put(row.get("wellbore_id")+":"+row.get("trajectory_kind"),row.get("survey_version_id"));
    for(var link:links){
      if(Boolean.TRUE.equals(link.get("pinned")))continue;
      Object latest=heads.get(link.get("wellbore_id")+":"+link.get("trajectory_kind")),old=link.get("survey_version_id");
      if(latest==null)return false;
      if(Objects.equals(String.valueOf(latest),String.valueOf(old)))continue;
      if(!allowAppend||!"ACTUAL".equals(link.get("trajectory_kind")))return false;
      Integer ancestor=db.queryForObject("WITH RECURSIVE chain AS (SELECT survey_version_id,parent_version_id,import_mode,0 depth FROM drilling_trajectory_version WHERE survey_version_id=? UNION ALL SELECT p.survey_version_id,p.parent_version_id,p.import_mode,c.depth+1 FROM drilling_trajectory_version p JOIN chain c ON p.survey_version_id=c.parent_version_id WHERE c.import_mode='INCREMENTAL' AND c.depth<255) SELECT COUNT(*) FROM chain WHERE survey_version_id=?",Integer.class,latest,old);
      if(ancestor==null||ancestor==0)return false;
    }return true;
  }
  /** Called only in the short publication transaction, never during an RPC. */
  void lockPublication(Long field){
    var wells=db.queryForList("SELECT DISTINCT b.well_id FROM drilling_wellbore b JOIN drilling_well_group_wellbore x ON x.wellbore_id=b.wellbore_id WHERE x.well_group_id=? ORDER BY b.well_id",Long.class,field);
    // Single-table primary-key ranges retain the complete publication guard,
    // in ascending key order, without one database round trip for every row.
    lockRows("drilling_well","well_id","well_id",wells);
    var bores=db.queryForList("SELECT wellbore_id FROM drilling_well_group_wellbore WHERE well_group_id=? ORDER BY wellbore_id FOR SHARE",Long.class,field);
    lockRows("drilling_wellbore","wellbore_id","wellbore_id",bores);
    lockRows("drilling_trajectory_head","wellbore_id","wellbore_id,trajectory_kind",bores);
    db.queryForList("SELECT config_version FROM drilling_engineering_config ORDER BY config_version DESC LIMIT 1 FOR SHARE");
  }
  private void lockRows(String table,String key,String order,List<Long> ids){
    for(int from=0;from<ids.size();from+=512){
      var batch=ids.subList(from,Math.min(ids.size(),from+512));
      db.queryForList("SELECT "+order+" FROM "+table+" FORCE INDEX(PRIMARY) WHERE "+key+" IN ("+String.join(",",Collections.nCopies(batch.size(),"?"))+") ORDER BY "+order+" FOR SHARE",batch.toArray());
    }
  }
  List<Map<String,Object>> versionReferences(Map<String,Object> sealed){
    var refs=new ArrayList<Map<String,Object>>(rows(sealed.get("neighbors")));
    refs.add(new LinkedHashMap<>(Map.of("role","REFERENCE","wellbore_id",sealed.get("wellbore_id"),"survey_version_id",sealed.get("survey_version_id"),"trajectory_kind",sealed.getOrDefault("trajectory_kind","ACTUAL"))));
    if(sealed.get("target_design_version_id")!=null)refs.add(new LinkedHashMap<>(Map.of("role","TARGET_DESIGN","wellbore_id",sealed.get("wellbore_id"),"survey_version_id",sealed.get("target_design_version_id"),"trajectory_kind","DESIGN")));
    return refs;
  }
  private static boolean truth(Object v){return Boolean.TRUE.equals(v)||"1".equals(String.valueOf(v));}
  Map<String,Object> version(Long field,Long id){
    var v=inputs.versionForAutomation(field,id);
    if(!"READY".equals(v.get("quality_status")))throw new IllegalArgumentException("正式轨迹尚不可用于计算");
    TrajectoryProvenance.confirmedRoot(db,id);
    return v;
  }
  Map<String,Object> network(Map<String,Object> sealed){
    Long field=id(sealed.get("well_group_id"));var defaults=obj(sealed.get("defaults"));
    var v=version(field,id(sealed.get("survey_version_id")));var frame=obj(v.get("reference"));
    var request=new LinkedHashMap<String,Object>();request.put("well_group_id",field);request.put("reference_well_id",v.get("well_id"));request.put("reference_survey_version_id",v.get("survey_version_id"));
    request.put("reference",inputs.prepare(v,frame,defaults));
    var revisions=db.queryForList("SELECT changed_from_md,changed_to_md FROM drilling_trajectory_revision WHERE survey_version_id=?",v.get("survey_version_id"));
    if(!revisions.isEmpty()){
      request.put("incremental_from_md",revisions.get(0).get("changed_from_md"));
      request.put("incremental_to_md",revisions.get(0).get("changed_to_md"));
    }
    var neighbors=new ArrayList<Map<String,Object>>();
    var neighborVersions=inputs.versionsForAutomation(field,rows(sealed.get("neighbors")).stream().map(link->id(link.get("survey_version_id"))).toList());
    var confirmed=TrajectoryProvenance.confirmedVersions(db,neighborVersions.keySet());
    for(var link:rows(sealed.get("neighbors"))){
      Long version=id(link.get("survey_version_id"));var other=neighborVersions.get(version);
      if(!"READY".equals(other.get("quality_status"))||!confirmed.contains(version))throw new IllegalArgumentException("邻井轨迹来源或质量状态已变化");
      var prepared=inputs.prepareNeighbor(other,frame,defaults);prepared.putAll(link);prepared.remove("wellbore_id");neighbors.add(prepared);
    }
    request.put("screening",NeighborSelectionPolicy.screeningSettings(defaults));
    request.put("neighbors",neighbors);request.put("step",defaults.getOrDefault("scanStep",1.));request.put("mode","BOTH");request.put("error_model",NativeEngineSupport.modelPayload(defaults));
    var thresholds=obj(defaults.get("thresholds"));var rules=new LinkedHashMap<String,Object>();
    for(var pair:new String[][]{{"redSf","red_sf"},{"orangeSf","orange_sf"},{"yellowSf","yellow_sf"},{"redDistance","red_distance"},{"errorNetRatioOrange","error_net_ratio_orange"},{"errorNetRatioYellow","error_net_ratio_yellow"}})if(thresholds.get(pair[0])!=null)rules.put(pair[1],thresholds.get(pair[0]));
    request.put("thresholds",rules);request.put("input_versions",versionReferences(sealed));
    request.put("evaluation_context",CollisionEvaluationContext.capture(db,field,v.get("survey_version_id"),neighbors,defaults));
    CollisionProfileBlocks.bindKnown(db,request);return request;
  }
  boolean approvedProfiles(Map<String,Object> sealed,Object approved){
    Set<String> known=new HashSet<>();for(var p:JSON.parseArray(String.valueOf(approved),Map.class))known.add(profileKey(p));
    var versions=new ArrayList<Map<String,Object>>(rows(sealed.get("neighbors")));versions.add(Map.of("survey_version_id",sealed.get("survey_version_id")));
    for(var link:versions){var v=version(id(sealed.get("well_group_id")),id(link.get("survey_version_id")));
      var profile=SurveyVersionMetadata.uncertainty(obj(v.get("reference")),obj(sealed.get("defaults")));
      if(!known.contains(profileKey(profile)))return false;
    }return true;
  }
  private static String profileKey(Map<String,Object> profile){return SurveyVersionMetadata.canonical(Map.of("model_version",profile.get("model_version"),"settings",profile.get("settings"),"tool",profile.get("tool")));}
  Map<String,Object> planning(Map<String,Object> sealed){
    var request=network(sealed);var defaults=obj(sealed.get("defaults"));var p=obj(defaults.get("planning"));
    var history=obj(request.remove("reference"));var stations=rows(history.get("stations"));var last=stations.get(stations.size()-1);
    var payload=new LinkedHashMap<String,Object>();payload.put("screening",NeighborSelectionPolicy.screeningSettings(defaults));payload.put("well_group_id",sealed.get("well_group_id"));payload.put("well_id",sealed.get("well_id"));payload.put("current_survey_version_id",sealed.get("survey_version_id"));
    for(var key:List.of("md","north","east","tvd","inclination","azimuth"))payload.put("start_"+key,last.get(key));
    var configured=obj(p.get("target"));
    var target=new LinkedHashMap<String,Object>();target.put("kind","CIRCLE");
    Map<String,Object> selectedTarget=Map.of();
    if(sealed.get("target_design_version_id")!=null){
      var design=version(id(sealed.get("well_group_id")),id(sealed.get("target_design_version_id")));
      var prepared=inputs.prepare(design,obj(version(id(sealed.get("well_group_id")),id(sealed.get("survey_version_id"))).get("reference")),defaults);
      var points=rows(prepared.get("stations"));
      var targets=db.queryForList("SELECT target_id,target_name,target_type,geometry_json FROM drilling_target WHERE well_group_id=? AND well_id=? AND status='ACTIVE' ORDER BY target_id",sealed.get("well_group_id"),sealed.get("well_id"));
      for(var row:targets)row.put("geometry",obj(row.remove("geometry_json")));
      selectedTarget=ReplanningTarget.select(last,points,targets);
      if(selectedTarget.isEmpty())throw new IllegalArgumentException("当前实钻进度前方没有可用的受约束设计靶点");
      var end=selectedTarget;
      if(end.get("target_id")!=null)payload.put("target_id",end.get("target_id"));
      for(var key:List.of("north","east","tvd"))target.put(key,end.get(key));
      payload.put("target_inclination",end.get("inclination"));payload.put("target_azimuth",end.get("azimuth"));
    }
    for(var axis:List.of("north","east","tvd"))if(selectedTarget.isEmpty()&&configured.get(axis)!=null)target.put(axis,configured.get(axis));
    if(!target.keySet().containsAll(List.of("north","east","tvd")))throw new IllegalArgumentException("自动再规划缺少受约束设计靶点或明确目标，请先确认设计方案");
    double tolerance=Double.parseDouble(String.valueOf(p.getOrDefault("targetToleranceM",.5)));for(var axis:List.of("north","east","tvd"))target.put("tolerance_"+axis,tolerance);target.putIfAbsent("radius_m",tolerance);
    if(selectedTarget.isEmpty()&&!configured.isEmpty()){
      if(configured.get("inclination")!=null)payload.put("target_inclination",configured.get("inclination"));
      if(configured.get("azimuth")!=null)payload.put("target_azimuth",configured.get("azimuth"));
    }
    payload.put("target",target);payload.put("history",history);payload.put("obstacles",request.get("neighbors"));payload.put("error_model",request.get("error_model"));
    payload.put("solver",p.getOrDefault("solver","ALL"));payload.put("scan_step",defaults.getOrDefault("scanStep",1.));
    for(var pair:new String[][]{{"slidingCurvatureDegPer30m","sliding_curvature_deg_per_30m"},{"compositeCurvatureDegPer30m","composite_curvature_deg_per_30m"},{"minDoglegDegPer30m","min_dogleg_deg_per_30m"},{"maxDoglegDegPer30m","max_dogleg_deg_per_30m"},{"minSegmentLength","min_segment_length"},{"maxSegmentLength","max_segment_length"},{"maxToolfaceChangeDeg","max_toolface_change_deg"},{"minimumSf","minimum_sf"},{"targetToleranceM","target_tolerance_m"},{"maxIterations","max_iterations"}})if(p.get(pair[0])!=null)payload.put(pair[1],p.get(pair[0]));
    var nativeOptions=new LinkedHashMap<>(obj(p.get("nativeOptions")));nativeOptions.put("scenario_profiles",p.get("scenarios"));nativeOptions.remove("target_zone");var targetZone=ReplanningScenarios.targetZone(db,payload);if(!targetZone.isEmpty())nativeOptions.put("target_zone",targetZone);if(!selectedTarget.isEmpty()){
      var selection=new LinkedHashMap<String,Object>();selection.put("policy","NEAREST_UPCOMING_CONSTRAINED");
      for(var key:List.of("target_id","target_name","target_design_md","progress_md","distance_m"))if(selectedTarget.get(key)!=null)selection.put(key,selectedTarget.get(key));
      nativeOptions.put("target_selection",selection);
    }
    payload.put("native_options",nativeOptions);payload.put("centerline_min_distance_m",nativeOptions.getOrDefault("centerline_min_distance_m",5.));
    payload.put("max_wait_seconds",p.getOrDefault("realtimeBudgetSeconds",30));
    payload.put("constraint_mode",p.getOrDefault("constraintMode","GLOBAL"));
    payload.put("segment_bounds",planningBounds(p));
    payload.put("input_versions",versionReferences(sealed));return payload;
  }
  static List<Map<String,Object>> planningBounds(Map<String,Object> planning){
    if(!"PER_SEGMENT".equals(planning.get("constraintMode")))return List.of();
    var options=obj(planning.get("nativeOptions"));int count=((Number)options.getOrDefault("n_segments",3)).intValue();
    var rows=rows(planning.get("segmentBounds"));if(rows.size()!=count)throw new IllegalArgumentException("请为每一个设计轨迹段配置约束");
    String mode=String.valueOf(options.getOrDefault("trajectory_mode","arc-straight"));
    var out=new ArrayList<Map<String,Object>>();
    for(int i=0;i<count;i++){
      var row=rows.get(i);var bound=new LinkedHashMap<String,Object>();
      boolean straight=!"arc".equals(mode)&&((i%2==0)=="straight-arc".equals(mode));
      bound.put("length_m",row.containsKey("length_m")?row.get("length_m"):List.of(row.get("minLength"),row.get("maxLength")));
      bound.put("dls_deg_per_30m",straight?List.of(0,0):row.containsKey("dls_deg_per_30m")?row.get("dls_deg_per_30m"):List.of(row.get("minDls"),row.get("maxDls")));
      if(row.get("start_toolface_deg")!=null)bound.put("start_toolface_deg",row.get("start_toolface_deg"));out.add(bound);
    }return out;
  }

}
