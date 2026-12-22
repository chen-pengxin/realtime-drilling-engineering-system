package com.ruoyi.web.controller.drilling;

import java.util.*;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CompletionException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import com.ruoyi.framework.security.DrillingDataScope;

/** Binds every production calculation to immutable, authorized survey versions. */
@Service
@org.springframework.context.annotation.DependsOn("runtimeParameters")
public class TrajectoryInputSupport {
  private final JdbcTemplate db;
  private final NativeEngineSupport engine;
  /**
   * Survey reduction is deterministic for an immutable survey version and its
   * calculation reference.  Replanning repeatedly uses the same nine
   * neighbors, so keeping the reduced stations avoids another HTTP round trip
   * for every task. Both caches have station and entry limits; version IDs are
   * immutable and a new import receives a new ID.
   */
  private final TrajectoryStationCache reducedCache = new TrajectoryStationCache(RuntimeParameters.integer("stations.cacheEntries"),RuntimeParameters.integer("stations.cachePoints"));
  private final TrajectoryStationCache storedCache = new TrajectoryStationCache(RuntimeParameters.integer("stations.cacheEntries"),RuntimeParameters.integer("stations.cachePoints"));
  private final Object stationLoadLock=new Object();
  public TrajectoryInputSupport(JdbcTemplate db, NativeEngineSupport engine) { this.db=db; this.engine=engine; }

  public Map<String,Object> version(Long wellGroupId, Long version) {
    DrillingDataScope.current().requireAccess(wellGroupId);
    return versionForAutomation(wellGroupId,version);
  }

  // Package-scoped worker path. Membership remains in SQL; no HTTP endpoint
  // can opt out of the authorization performed by version().
  Map<String,Object> versionForAutomation(Long wellGroupId,Long version) {
    var rows=db.queryForList("""
      SELECT t.*,s.well_id,s.import_mode,s.source_format,s.quality_summary_json AS realtime_quality_summary,b.wellbore_name,b.engineering_status,b.reference_json AS wellbore_reference_json,w.status AS well_status,t.trajectory_version_no AS version_no FROM drilling_trajectory_version t
      JOIN drilling_trajectory_version s ON s.survey_version_id=t.survey_version_id
      JOIN drilling_wellbore b ON b.wellbore_id=t.wellbore_id
      JOIN drilling_well w ON w.well_id=b.well_id
      JOIN drilling_well_group_wellbore x ON x.wellbore_id=t.wellbore_id
      WHERE x.well_group_id=? AND t.survey_version_id=?
      """,wellGroupId,version);
    if(rows.size()!=1)throw new IllegalArgumentException("所选轨迹版本不属于当前井场");
    var v=RealtimeDataVersions.decorate(rows.get(0));
    // quality_status records import/calculation usability. It is not a
    // separate quality-management module, but the neighbor selector and
    // task pages expose only READY and source-confirmed versions.
    v.put("reference",SurveyVersionMetadata.effectiveReference(SourceRegistryController.obj(v.get("reference_json")),SourceRegistryController.obj(v.get("wellbore_reference_json"))));
    // Membership and version status are checked above on every use. Only
    // immutable station geometry is cached, never authorization or heads.
    v.put("stations",stationsForVersions(List.of(version)).get(version));
    return v;
  }

  /** One authorization and membership read for a network, not one per neighbor. */
  Map<Long,Map<String,Object>> versions(Long field,Collection<Long> ids){
    DrillingDataScope.current().requireAccess(field);
    return versionsForAutomation(field,ids);
  }
  Map<Long,Map<String,Object>> versionsForAutomation(Long field,Collection<Long> ids){
    if(ids.isEmpty())return Map.of();
    var unique=new LinkedHashSet<>(ids);var parameters=new ArrayList<Object>();parameters.add(field);parameters.addAll(unique);
    var rows=db.queryForList("SELECT t.*,s.well_id,s.import_mode,s.source_format,s.quality_summary_json AS realtime_quality_summary,b.wellbore_name,b.engineering_status,b.reference_json AS wellbore_reference_json,w.status AS well_status,t.trajectory_version_no AS version_no FROM drilling_trajectory_version t JOIN drilling_trajectory_version s ON s.survey_version_id=t.survey_version_id JOIN drilling_wellbore b ON b.wellbore_id=t.wellbore_id JOIN drilling_well w ON w.well_id=b.well_id JOIN drilling_well_group_wellbore x ON x.wellbore_id=b.wellbore_id WHERE x.well_group_id=? AND t.survey_version_id IN ("+String.join(",",Collections.nCopies(unique.size(),"?"))+")",parameters.toArray());
    if(rows.size()!=unique.size())throw new IllegalArgumentException("所选轨迹版本不属于当前井场");
    var stations=stationsForVersions(unique);
    var result=new LinkedHashMap<Long,Map<String,Object>>();
    for(var row:rows){RealtimeDataVersions.decorate(row);Long id=SourceRegistryController.id(row.get("survey_version_id"));row.put("reference",SurveyVersionMetadata.effectiveReference(SourceRegistryController.obj(row.get("reference_json")),SourceRegistryController.obj(row.get("wellbore_reference_json"))));row.put("stations",stations.getOrDefault(id,List.of()));result.put(id,row);}
    return result;
  }

  private Map<Long,List<Map<String,Object>>> stationsForVersions(Collection<Long> ids){
    var stations=new HashMap<Long,List<Map<String,Object>>>();
    for(Long id:ids){var cached=storedCache.readOnly(String.valueOf(id));if(cached!=null)stations.put(id,cached);}
    if(stations.size()==ids.size())return stations;
    // Only cache misses serialize. Recheck after another loader finishes so
    // concurrent calculations share immutable geometry instead of each
    // materializing the same network as millions of JDBC maps and decimals.
    synchronized(stationLoadLock){
      for(Long id:ids)if(!stations.containsKey(id)){var cached=storedCache.readOnly(String.valueOf(id));if(cached!=null)stations.put(id,cached);}
      var missing=ids.stream().filter(id->!stations.containsKey(id)).toList();
      if(missing.isEmpty())return stations;
      String sql="SELECT survey_version_id,md,inclination,azimuth,north,east,tvd FROM drilling_trajectory_station WHERE survey_version_id IN ("+String.join(",",Collections.nCopies(missing.size(),"?"))+") ORDER BY survey_version_id,md";
      db.query(connection->{
        var statement=connection.prepareStatement(sql,java.sql.ResultSet.TYPE_FORWARD_ONLY,java.sql.ResultSet.CONCUR_READ_ONLY);
        try{
          // Connector/J streams rows instead of buffering the complete result.
          statement.setFetchSize(Integer.MIN_VALUE);
          for(int i=0;i<missing.size();i++)statement.setLong(i+1,missing.get(i));
          return statement;
        }catch(java.sql.SQLException|RuntimeException failure){statement.close();throw failure;}
      },(org.springframework.jdbc.core.ResultSetExtractor<Void>)result->{
        Long current=null;TrajectoryStationCache.Builder builder=null;
        while(result.next()){
          long id=result.getLong(1);
          if(!Objects.equals(current,id)){
            if(builder!=null)stations.put(current,storedCache.put(String.valueOf(current),builder.build()));
            current=id;builder=new TrajectoryStationCache.Builder();
          }
          builder.addRow();
          for(int column=0;column<6;column++){double value=result.getDouble(column+2);if(!result.wasNull())builder.value(column,value);}
        }
        if(builder!=null)stations.put(current,storedCache.put(String.valueOf(current),builder.build()));
        return null;
      });
      for(Long id:missing)if(!stations.containsKey(id))stations.put(id,storedCache.put(String.valueOf(id),List.of()));
    }
    return stations;
  }

  @SuppressWarnings("unchecked")
  public Map<String,Object> prepare(Map<String,Object> v, Map<String,Object> target) {
    return prepare(v,target,null);
  }

  @SuppressWarnings("unchecked")
  public Map<String,Object> prepare(Map<String,Object> v, Map<String,Object> target, Map<String,Object> defaults) {
    return prepare(v,target,defaults,false);
  }
  Map<String,Object> prepareNeighbor(Map<String,Object> v,Map<String,Object> target,Map<String,Object> defaults) {
    return prepare(v,target,defaults,true);
  }
  @SuppressWarnings("unchecked")
  private Map<String,Object> prepare(Map<String,Object> v,Map<String,Object> target,Map<String,Object> defaults,boolean readOnly) {
    var rows=(List<Map<String,Object>>)v.get("stations");
    if(rows.size()<2)throw new IllegalArgumentException("轨迹至少需要两个测点");
    var ref=SourceRegistryController.obj(v.get("reference"));
    ref.put("north_reference","GRID_NORTH");ref.put("length_unit","m");ref.put("angle_unit","deg");
    for(var axis:List.of("north","east","tvd"))ref.put("origin_"+axis,rows.get(0).get(axis));
    var stations = reducedStations(v, rows, ref, target,readOnly);
    var out=new LinkedHashMap<String,Object>();
    out.put("stations",stations);out.put("canonical_coordinates",true);
    var topology=branchTopology(v);if(!topology.isEmpty())out.put("branch_topology",topology);
    if(defaults!=null) {
      var uncertainty=SurveyVersionMetadata.uncertainty(SourceRegistryController.obj(v.get("reference")),defaults);
      var frame=new LinkedHashMap<String,Object>();
      var calculation=target==null||target.isEmpty()?ref:target;
      frame.put("north_reference","GRID_NORTH");
      for(String key:List.of("meridian_convergence","crs"))if(calculation.get(key)!=null)frame.put(key,calculation.get(key));
      // All wells were reduced into the selected reference version's frame.
      // Its convergence, rather than each neighbor's original projection,
      // governs the uncertainty-to-scene rotation.
      for(String axis:List.of("north","east"))frame.put("origin_"+axis,calculation.getOrDefault("wellhead_"+axis,calculation.getOrDefault("origin_"+axis,stations.get(0).get(axis))));
      uncertainty.put("calculation_frame",frame);
      var boreReference=SourceRegistryController.obj(v.get("wellbore_reference_json"));
      if(!"DESIGN".equals(v.get("trajectory_kind"))&&boreReference.get("borehole_diameter_signature")!=null){
        var diameters=EngineeringBusinessStore.diameterProfile(db,v.get("wellbore_id"));
        if(!diameters.isEmpty())uncertainty.put("diameter_profile",diameters);
      }
      out.put("uncertainty",uncertainty);
    }
    for(var axis:List.of("north","east","tvd"))out.put("origin_"+axis,stations.get(0).get(axis));
    return out;
  }

  static Map<String,Object> branchTopology(Map<String,Object> version){
    if(version.get("well_id")==null||version.get("wellbore_id")==null||version.get("wellbore_name")==null)return Map.of();
    var metadata=SourceRegistryController.obj(SourceRegistryController.obj(version.get("reference")).get("metadata"));
    var out=new LinkedHashMap<String,Object>();out.put("well_id",version.get("well_id"));out.put("bore_id",version.get("wellbore_id"));
    out.put("bore_name",version.get("wellbore_name"));out.put("source_version_id",version.get("survey_version_id"));
    for(var pair:new String[][]{{"WELL NAME","document_well_name"},{"WELLBORE NAME","document_bore_name"}})
      if(metadata.get(pair[0])!=null)out.put(pair[1],metadata.get(pair[0]).toString().trim());
    out.put("trajectory_kind",version.get("trajectory_kind"));
    // Only immutable, source-confirmed document metadata can grant an
    // exemption. Client supplied names, cutoffs and geometric guesses cannot.
    Object parent=metadata.get("Drilled From"),kickoff=metadata.get("Kick Off Depth");
    if(parent!=null&&!parent.toString().isBlank())out.put("parent_name",parent.toString().trim());
    if(kickoff!=null){
      var match=java.util.regex.Pattern.compile("^\\s*([0-9]+(?:\\.[0-9]+)?)\\s*(?:m|metres?|meters?)?\\s*$",java.util.regex.Pattern.CASE_INSENSITIVE).matcher(kickoff.toString());
      if(match.matches()){double md=Double.parseDouble(match.group(1));if(Double.isFinite(md))out.put("kickoff_md",md);}
    }
    return out;
  }

  @SuppressWarnings("unchecked")
  private List<Map<String,Object>> reducedStations(Map<String,Object> version,
      List<Map<String,Object>> rows, Map<String,Object> reference, Map<String,Object> target,boolean readOnly) {
    Object id = version.get("survey_version_id");
    String key = String.valueOf(id) + ":" + NativeEngineSupport.hash(SurveyVersionMetadata.canonical(calculationFrame(target)));
    var cached = readOnly?reducedCache.readOnly(key):reducedCache.get(key);
    if (id != null && cached != null) return cached;

    // Imported trajectory versions are reduced once during ingestion and the
    // canonical N/E/TVD coordinates are stored with every station. Re-running
    // the FastAPI reduction endpoint for every replanning request adds a
    // network round trip per version (nine neighbors can cost several
    // seconds). A READY reference plus complete stored coordinates is already
    // the same minimum-curvature result, so bind it directly and cache it.
    Object referenceStatus = reference.get("reference_status");
    boolean canonical = "READY".equalsIgnoreCase(String.valueOf(referenceStatus))
        || "CONFIRMED".equalsIgnoreCase(String.valueOf(referenceStatus));
    if (canonical && TrajectoryReferenceFrames.sameFrame(reference,target) && rows.stream().allMatch(row -> row.get("north") != null
        && row.get("east") != null && row.get("tvd") != null)) {
      if(id!=null)reducedCache.put(key,rows);
      if(readOnly && id!=null) {var retained=reducedCache.readOnly(key);if(retained!=null)return retained;}
      return copyStations(rows);
    }
    var reduced=engine.json("/survey/reduce",Map.of("rows",rows,"reference",reference,"target_reference",target,"preserve_stored",true,"include_table",false));
    var stations=(List<Map<String,Object>>)reduced.get("stations");
    var immutable = copyStations(stations);
    if(id!=null)reducedCache.put(key, immutable);
    if(readOnly && id!=null) {var retained=reducedCache.readOnly(key);if(retained!=null)return retained;}
    return immutable;
  }

  static Map<String,Object> calculationFrame(Map<String,Object> reference) {
    var frame=new LinkedHashMap<String,Object>();
    if(reference!=null)for(String key:List.of("crs","depth_datum_elevation_m","depth_datum","meridian_convergence",
        "local_frame_id","coordinate_system","coordinate_system_text"))if(reference.get(key)!=null)frame.put(key,reference.get(key));
    if(reference!=null&&reference.get("meridian_convergence")==null&&!Objects.toString(reference.get("crs"),"").isBlank())
      for(String key:List.of("origin_north","origin_east","wellhead_north","wellhead_east"))if(reference.get(key)!=null)frame.put(key,reference.get(key));
    return frame;
  }

  private static List<Map<String,Object>> copyStations(List<Map<String,Object>> rows) {
    var copy = new ArrayList<Map<String,Object>>(rows.size());
    for (var row : rows) copy.add(new LinkedHashMap<>(row));
    return copy;
  }

  private List<Map<String,Object>> prepareNeighbors(List<Map<String,Object>> versions,
      Map<String,Object> target, Map<String,Object> defaults) {
    if (versions.isEmpty()) return List.of();
    var futures = new ArrayList<CompletableFuture<Map<String,Object>>>(versions.size());
    for (var version : versions)
      futures.add(CompletableFuture.supplyAsync(() -> prepareNeighbor(version, target, defaults)));
    var result = new ArrayList<Map<String,Object>>(versions.size());
    for (var future : futures) {
      try { result.add(future.join()); }
      catch (CompletionException ex) {
        Throwable cause = ex.getCause();
        if (cause instanceof RuntimeException runtime) throw runtime;
        throw ex;
      }
    }
    return result;
  }

  @SuppressWarnings("unchecked")
  private void appendPredictedExtension(Map<String,Object> prepared, Object requested, Map<String,Object> target) {
    if (!(requested instanceof Map<?,?> raw) || !(raw.get("stations") instanceof List<?> list) || list.isEmpty()) return;
    var actual=(List<Map<String,Object>>)prepared.get("stations");
    int measuredCount=actual.size();
    double last=((Number)actual.get(actual.size()-1).get("md")).doubleValue();
    double previous=last;
    for(Object item:list) {
      if (!(item instanceof Map<?,?> r) || r.get("md")==null) continue;
      double md=Double.parseDouble(String.valueOf(r.get("md")));
      // The client may supply only a future extension generated by a selected
      // model.  Stored measured history is always the authority.
      if (md<=last+1e-7) continue;
      if (md<=previous) throw new IllegalArgumentException("预测扩展测深必须严格递增");
      String source = r.get("source") == null ? "" : String.valueOf(r.get("source")).toUpperCase(Locale.ROOT);
      boolean trainedModelPoint = "TRAINED_MODEL".equals(source) || "PREDICTED_TRAINED_MODEL".equals(source);
      if (!(r.get("predicted") instanceof Boolean b && b) || !trainedModelPoint)
        throw new IllegalArgumentException("新增扫描点必须来自已配置模型的预测结果");
      for(String k:List.of("inclination","azimuth","north","east","tvd")) if(r.get(k)==null) throw new IllegalArgumentException("预测点缺少 "+k);
      var row=new LinkedHashMap<String,Object>();
      for(String k:List.of("md","inclination","azimuth","north","east","tvd")) row.put(k,r.get(k));
      row.put("source", "PREDICTED_TRAINED_MODEL"); row.put("predicted", true);
      actual.add(row); previous=md;
    }
    // Re-run the supplied minimum-curvature reducer on the complete sequence;
    // client coordinates are retained only as an audit input, never as the
    // authoritative future geometry.
    // Preserve the immutable measured prefix exactly. Only the future suffix
    // is reduced, anchored at the authoritative last measured coordinate.
    var anchor=actual.get(measuredCount-1);
    var extensionReference=new LinkedHashMap<String,Object>(target);
    extensionReference.put("north_reference","GRID_NORTH");
    extensionReference.put("length_unit","m");extensionReference.put("angle_unit","deg");
    for(String axis:List.of("north","east","tvd"))extensionReference.put("origin_"+axis,anchor.get(axis));
    var reduced=engine.json("/survey/reduce",Map.of("rows",new ArrayList<>(actual.subList(measuredCount-1,actual.size())),"reference",extensionReference,"preserve_stored",false));
    var nativeRows=(List<Map<String,Object>>)reduced.get("stations");
    var combined=new ArrayList<Map<String,Object>>(actual.subList(0,measuredCount));
    for(int i=1;i<nativeRows.size();i++) {
      var original=actual.get(measuredCount-1+i);
      nativeRows.get(i).put("source",original.get("source"));nativeRows.get(i).put("predicted",true);
      combined.add(nativeRows.get(i));
    }
    prepared.put("stations",combined);
  }

  @SuppressWarnings("unchecked")
  public void bind(String path, Map<String,Object> payload, Map<String,Object> defaults) {
    Long wellGroupId=SourceRegistryController.id(payload.get("well_group_id"));
    boolean planning=path.startsWith("/trajectory-plan/");
    Long referenceId=SourceRegistryController.id(payload.get(planning?"current_survey_version_id":"reference_survey_version_id"));
    var requested=new ArrayList<Long>();requested.add(referenceId);
    if(!planning&&path.endsWith("/network-scan")&&payload.get("neighbors") instanceof List<?> items&&!items.isEmpty())for(var n:(List<Map<String,Object>>)payload.get("neighbors"))requested.add(SourceRegistryController.id(n.get("survey_version_id")));
    var boundVersions=requested.size()>1?versions(wellGroupId,requested):Map.of(referenceId,version(wellGroupId,referenceId));
    var reference=boundVersions.get(referenceId);
    if(planning) {
      DrillingTargetPolicy.requirePlanning(reference);
      if(payload.get("well_id")!=null&&!Objects.equals(SourceRegistryController.id(payload.get("well_id")),SourceRegistryController.id(reference.get("well_id"))))
        throw new IllegalArgumentException("再规划井与实钻版本不一致");
      payload.put("well_id",reference.get("well_id"));
      payload.put("wellbore_id",reference.get("wellbore_id"));
    }
    var target=SourceRegistryController.obj(reference.get("reference"));
    var referenceStations=(List<Map<String,Object>>)reference.get("stations");
    if(!referenceStations.isEmpty())for(String axis:List.of("north","east"))
      target.putIfAbsent("origin_"+axis,referenceStations.get(0).get(axis));
    // The selected version defines the common calculation frame. Never stamp
    // field defaults over a source CRS, convergence angle or datum elevation.
    var prepared=prepare(reference,target,defaults);
    // Realtime pages may append model-produced future points.  They are
    // accepted only after the immutable measured prefix is bound above.
    if (!planning) appendPredictedExtension(prepared, payload.get("reference"), target);
    List<Map<String,Object>> versions=new ArrayList<>();
    versions.add(snapshot("REFERENCE",reference,target,defaults));
    if(planning) {
      boolean designAdjustment="DESIGN".equals(reference.get("trajectory_kind"));
      payload.put("history",prepared);
      var nativeOptions=new LinkedHashMap<>(SourceRegistryController.obj(payload.get("native_options")));
      var selection=SourceRegistryController.obj(nativeOptions.get("target_selection"));
      boolean manualDesignTarget="MANUAL_ORIGINAL_DESIGN_POINT".equals(selection.get("policy"));
      if(manualDesignTarget){
        bindManualTarget(wellGroupId,reference,prepared,target,payload,selection);
        nativeOptions.put("target_selection",selection);
      }
      nativeOptions.remove("target_zone");
      if(!manualDesignTarget){
        var zone=ReplanningScenarios.targetZone(db,payload);
        if(!zone.isEmpty()){
          nativeOptions.put("target_zone",zone);
          var requestedTarget=SourceRegistryController.obj(payload.get("target"));
          requestedTarget.putAll(zone);
          requestedTarget.remove("target_id");requestedTarget.remove("target_name");
          payload.put("target",requestedTarget);
          if(zone.get("target_id")!=null)payload.put("target_id",zone.get("target_id"));
          selection=new LinkedHashMap<>();selection.put("policy","ENGINEERING_TARGET");
          for(String key:List.of("target_id","target_name"))if(zone.get(key)!=null)selection.put(key,zone.get(key));
          nativeOptions.put("target_selection",selection);
        }
      }
      var stations=(List<Map<String,Object>>)prepared.get("stations");
      boolean surface=designAdjustment||"SURFACE".equals(nativeOptions.get("start_from"));
      nativeOptions.put("start_from",surface?"SURFACE":"LAST_SURVEY");
      nativeOptions.remove("design_adjustment");if(surface)nativeOptions.put("design_adjustment",true);
      var last=new LinkedHashMap<>(stations.get(surface?0:stations.size()-1));
      nativeOptions.remove("surface_start");nativeOptions.remove("initial_vertical_minimum_m");nativeOptions.remove("initial_vertical_enabled");
      if(surface){
        if(Math.abs(Double.parseDouble(String.valueOf(last.get("md"))))>1e-7)throw new IllegalArgumentException("所选版本缺少MD=0井口，无法从井口规划");
        last.put("inclination",0.0);last.put("md",0.0);
        var prefix=new LinkedHashMap<>(prepared);prefix.put("stations",List.of(last));payload.put("history",prefix);
        nativeOptions.put("surface_start",true);
        var surfaceDefaults=SourceRegistryController.obj(SourceRegistryController.obj(defaults.get("planning")).get("surfaceDefaults"));
        nativeOptions.put("initial_vertical_enabled",!Boolean.FALSE.equals(surfaceDefaults.get("enabled"))&&!Boolean.FALSE.equals(surfaceDefaults.get("initialVerticalEnabled")));
        nativeOptions.put("initial_vertical_minimum_m",surfaceDefaults.getOrDefault("initialVerticalMinimumM",300.));
      }
      payload.put("native_options",nativeOptions);
      for(var k:List.of("md","north","east","tvd","inclination","azimuth"))payload.put("start_"+k,last.get(k));
      var selected=(List<Map<String,Object>>)payload.getOrDefault("obstacle_versions",List.of());
      if(!selected.isEmpty()) {
        var obstacleVersions=new ArrayList<Map<String,Object>>();
        var selectedVersions=versions(wellGroupId,selected.stream().map(item->SourceRegistryController.id(item.get("survey_version_id"))).toList());
        for(var item:selected){var v=selectedVersions.get(SourceRegistryController.id(item.get("survey_version_id")));if(v.get("wellbore_id").equals(reference.get("wellbore_id")))throw new IllegalArgumentException("当前井眼不能作为自身邻井"); obstacleVersions.add(v); versions.add(snapshot("NEIGHBOR",v,target,defaults));}
        var preparedNeighbors = prepareNeighbors(obstacleVersions, target, defaults);
        var obstacles=new ArrayList<Map<String,Object>>(preparedNeighbors.size());
        for (int i=0; i<preparedNeighbors.size(); i++) { var obstacle=preparedNeighbors.get(i); var v=obstacleVersions.get(i); obstacle.put("well_id",v.get("well_id")); obstacle.put("survey_version_id",v.get("survey_version_id")); obstacles.add(obstacle); }
        payload.put("obstacles",obstacles);
      } else if(payload.get("obstacles") instanceof List<?> list && !list.isEmpty())throw new IllegalArgumentException("邻井约束必须提供明确的 obstacle_versions，不接受客户端自报轨迹");
    } else {
      payload.put("reference",prepared);
      if(path.endsWith("/network-scan")) {
        var neighbors=(List<Map<String,Object>>)payload.get("neighbors");var neighborVersions=new ArrayList<Map<String,Object>>();
        for(var item:neighbors){var v=boundVersions.get(SourceRegistryController.id(item.get("survey_version_id")));if(v.get("wellbore_id").equals(reference.get("wellbore_id")))throw new IllegalArgumentException("不可扫描同一井眼的两个版本"); neighborVersions.add(v); versions.add(snapshot("NEIGHBOR",v,target,defaults));}
        var bound=new ArrayList<Map<String,Object>>();
        var preparedNeighbors = prepareNeighbors(neighborVersions, target, defaults);
        for (int i=0; i<preparedNeighbors.size(); i++) { var n=preparedNeighbors.get(i); var v=neighborVersions.get(i); n.put("well_id",v.get("well_id")); n.put("survey_version_id",v.get("survey_version_id")); bound.add(n); }
        payload.put("neighbors",bound);
        payload.put("screening",NeighborSelectionPolicy.screeningSettings(defaults));
        payload.put("evaluation_context",CollisionEvaluationContext.capture(db,wellGroupId,reference.get("survey_version_id"),bound,defaults));
      } else {var v=version(wellGroupId,SourceRegistryController.id(payload.get("neighbor_survey_version_id")));payload.put("neighbor",prepare(v,target,defaults));versions.add(snapshot("NEIGHBOR",v,target,defaults));}
    }
    // Keep immutable identities in the task input snapshot.  The numerical
    // geometry is still taken exclusively from the versions above.
    payload.put("input_versions", versions);
    payload.remove("obstacle_versions");
  }

  @SuppressWarnings("unchecked")
  private void bindManualTarget(Long field,Map<String,Object> reference,Map<String,Object> prepared,
      Map<String,Object> frame,Map<String,Object> payload,Map<String,Object> selection){
    var heads=new HashMap<String,Long>();
    for(var row:db.queryForList("SELECT trajectory_kind,survey_version_id FROM drilling_trajectory_head WHERE wellbore_id=?",reference.get("wellbore_id")))
      heads.put(row.get("trajectory_kind").toString(),SourceRegistryController.id(row.get("survey_version_id")));
    Long designId=heads.get("DESIGN"),actualId=heads.get("ACTUAL");
    if(designId==null||!designId.equals(SourceRegistryController.id(selection.get("survey_version_id"))))
      throw new IllegalArgumentException("原始设计版本已更新，请重新选点");
    Long referenceId=SourceRegistryController.id(reference.get("survey_version_id"));
    var design=designId.equals(referenceId)?prepared:prepare(version(field,designId),frame);
    var stations=(List<Map<String,Object>>)design.get("stations");
    if(actualId==null&&"ACTUAL".equals(reference.get("trajectory_kind")))actualId=referenceId;
    Map<String,Object> actualEnd=null;
    if(actualId!=null){
      var actual=actualId.equals(referenceId)?prepared:prepare(version(field,actualId),frame);
      var measured=(List<Map<String,Object>>)actual.get("stations");
      actualEnd=measured.get(measured.size()-1);
    }
    var point=ReplanningTarget.manualStation(selection.get("target_design_md"),actualEnd,stations);
    var target=SourceRegistryController.obj(payload.get("target"));
    target.put("kind","CIRCLE");
    target.putIfAbsent("radius_m",target.getOrDefault("tolerance_north",.5));
    for(var axis:List.of("north","east","tvd"))target.put(axis,point.get(axis));
    payload.put("target",target);
    payload.remove("target_id");
    selection.put("target_design_md",point.get("md"));
  }

  private Map<String,Object> snapshot(String role,Map<String,Object> version,Map<String,Object> target,Map<String,Object> defaults) {
    var out=new LinkedHashMap<String,Object>();
    out.put("role",role);out.put("wellbore_id",version.get("wellbore_id"));out.put("survey_version_id",version.get("survey_version_id"));
    out.put("trajectory_kind",version.get("trajectory_kind"));out.put("source_reference",version.get("reference"));
    out.put("calculation_reference",target);out.put("uncertainty",SurveyVersionMetadata.uncertainty(SourceRegistryController.obj(version.get("reference")),defaults));
    return out;
  }
}
