package com.ruoyi.web.controller.drilling;

import java.util.*;

/** Same immutable MC/uncertainty descriptors for discovery and live scans. */
final class NeighborScreeningSupport {
  private static final java.util.concurrent.ThreadPoolExecutor DESCRIPTORS=new java.util.concurrent.ThreadPoolExecutor(RuntimeParameters.integer("screening.workers"),RuntimeParameters.integer("screening.workers"),0,java.util.concurrent.TimeUnit.SECONDS,
      new java.util.concurrent.ArrayBlockingQueue<>(RuntimeParameters.integer("screening.queueCapacity")),r->{var t=new Thread(r,"drilling-neighbor-bounds");t.setDaemon(true);return t;},new java.util.concurrent.ThreadPoolExecutor.CallerRunsPolicy());
  static void applyRuntimeConfiguration(){RuntimeParameters.resize(DESCRIPTORS,RuntimeParameters.integer("screening.workers"));}
  private final TrajectoryInputSupport inputs;
  private final NativeEngineSupport engine;
  private final Map<String,Map<String,Object>> cache=Collections.synchronizedMap(
      new LinkedHashMap<>(128,.75f,true){
        protected boolean removeEldestEntry(Map.Entry<String,Map<String,Object>> e){return size()>RuntimeParameters.integer("screening.cacheEntries");}
      });
  private final java.util.concurrent.ConcurrentMap<String,java.util.concurrent.CompletableFuture<Map<String,Object>>> inFlight=new java.util.concurrent.ConcurrentHashMap<>();
  NeighborScreeningSupport(TrajectoryInputSupport inputs,NativeEngineSupport engine){this.inputs=inputs;this.engine=engine;}

  @SuppressWarnings("unchecked")
  Map<Long,Map<String,Object>> evaluate(List<Map<String,Object>> references,List<Map<String,Object>> neighbors,
                                      Map<String,Object> target,Map<String,Object> defaults){
    var result=new LinkedHashMap<Long,Map<String,Object>>();
    if(neighbors.isEmpty())return result;
    var refs=new ArrayList<Map<String,Object>>();
    for(var v:references)refs.add(describe(v,target,defaults));
    var candidates=new ArrayList<Map<String,Object>>();
    var pending=neighbors.stream().map(v->java.util.concurrent.CompletableFuture.supplyAsync(()->Map.<String,Object>of("id",v.get("survey_version_id"),"descriptor",describe(v,target,defaults)),DESCRIPTORS)).toList();
    for(var item:pending)try{candidates.add(item.join());}catch(java.util.concurrent.CompletionException e){if(e.getCause() instanceof RuntimeException cause)throw cause;throw e;}
    var thresholds=SourceRegistryController.obj(defaults.get("thresholds"));
    var rules=new LinkedHashMap<String,Object>();
    for(var pair:new String[][]{{"redSf","red_sf"},{"orangeSf","orange_sf"},{"yellowSf","yellow_sf"},{"redDistance","red_distance"}})
      if(thresholds.get(pair[0])!=null)rules.put(pair[1],thresholds.get(pair[0]));
    var response=engine.json("/anti-collision/screening/candidates",Map.of("references",refs,"neighbors",candidates,
        "screening",NeighborSelectionPolicy.screeningSettings(defaults),"error_model",NativeEngineSupport.modelPayload(defaults),"thresholds",rules));
    for(var row:(List<Map<String,Object>>)response.get("decisions"))result.put(Long.valueOf(row.get("id").toString()),row);
    if(result.size()!=neighbors.stream().map(v->v.get("survey_version_id")).distinct().count())
      throw new IllegalArgumentException("邻井初筛结果不完整，不能将未计算井眼标为安全");
    return result;
  }

  private Map<String,Object> describe(Map<String,Object> version,Map<String,Object> target,Map<String,Object> defaults){
    var config=NeighborSelectionPolicy.screeningSettings(defaults);
    var versionReference=SourceRegistryController.obj(version.get("reference"));
    var boreReference=SourceRegistryController.obj(version.get("wellbore_reference_json"));
    String key=NativeEngineSupport.hash(SurveyVersionMetadata.canonical(Map.of(
        "version",version.get("survey_version_id"),"target",TrajectoryInputSupport.calculationFrame(target),"error_model",NativeEngineSupport.modelPayload(defaults),
        "segment_length_m",config.get("segment_length_m"),
        "uncertainty",SurveyVersionMetadata.uncertainty(versionReference,defaults),
        "diameter_signature",Objects.toString(boreReference.get("borehole_diameter_signature"),""))));
    var hit=cache.get(key);if(hit!=null)return hit;
    var mine=new java.util.concurrent.CompletableFuture<Map<String,Object>>();
    var existing=inFlight.putIfAbsent(key,mine);
    if(existing!=null)try{return existing.join();}catch(java.util.concurrent.CompletionException e){if(e.getCause() instanceof RuntimeException cause)throw cause;throw e;}
    try{
      // A preceding owner can finish between the first lookup and ownership.
      hit=cache.get(key);if(hit!=null){mine.complete(hit);return hit;}
      var descriptor=engine.json("/anti-collision/screening/describe",Map.of("survey",inputs.prepareNeighbor(version,target,defaults),
          "error_model",NativeEngineSupport.modelPayload(defaults),"screening",config));
      cache.put(key,descriptor);mine.complete(descriptor);return descriptor;
    }catch(RuntimeException|Error error){mine.completeExceptionally(error);throw error;}
    finally{inFlight.remove(key,mine);}
  }

  static NeighborSelectionPolicy.Decision decision(Map<String,Object> screened,Map<String,Object> defaults,Boolean manual,boolean usable){
    if(screened==null)throw new IllegalArgumentException("缺少邻井初筛结果");
    return NeighborSelectionPolicy.evaluate(Boolean.TRUE.equals(screened.get("automatic")),
        Double.valueOf(screened.get("horizontal_box_distance_m").toString()),NeighborSelectionPolicy.manualRadius(defaults),manual,usable);
  }
}
