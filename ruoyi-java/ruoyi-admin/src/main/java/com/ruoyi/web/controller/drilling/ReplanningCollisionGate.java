package com.ruoyi.web.controller.drilling;

import java.util.*;

/** Numeric replanning evidence; notification colours and actions are not inputs. */
final class ReplanningCollisionGate {
  private ReplanningCollisionGate(){}
  static Map<String,Object> evaluate(String stage,Map<String,Object> input,Map<String,Object> scan,Map<String,Object> policy){
    if("REPLANNING".equals(stage))return new LinkedHashMap<>(AutomationInputs.obj(input.get("replanning_collision_audit")));
    boolean forecast="REPLANNING_ASSESSMENT".equals(stage);
    String position=forecast?"NP":"MEASURED";
    var pending=new LinkedHashMap<String,Object>();pending.put("status","NOT_EVALUATED");pending.put("position",position);pending.put("requires_replanning",false);
    if(!Set.of("COLLISION","REPLANNING_ASSESSMENT").contains(stage)||forecast==position.equals("MEASURED"))return pending;
    if(!"COMPLETED".equals(scan.get("status"))||!AutomationInputs.rows(scan.get("failed_pairs")).isEmpty())return pending;
    double measured=number(input.get("maximum_md")),from=measured,end=measured;
    if(!Double.isFinite(measured))return pending;
    if(forecast){
      var prediction=AutomationInputs.obj(input.get("prediction_result"));
      var window=AutomationInputs.obj(prediction.get("prediction_window"));
      double bit=number(window.getOrDefault("bit_md",prediction.get("bit_md")));
      if(!Double.isFinite(bit))return pending;
      from=position.equals("BIT")?measured:bit;
      end=switch(position){case "BIT"->bit;case "NC"->number(window.get("control_end_md"));case "NP"->number(window.get("trend_end_md"));default->Double.NaN;};
      if(!Double.isFinite(end)||end<from)return pending;
    }
    double sfLimit=forecast?number(policy.getOrDefault("replanningNpSfThreshold",1.9)):
        number(policy.getOrDefault("replanningSfThreshold",1.8));
    double sf=Double.POSITIVE_INFINITY,distance=Double.POSITIVE_INFINITY,firstSfHitMd=Double.POSITIVE_INFINITY,firstSfHit=Double.NaN;
    int pairCount=0,pointCount=0;
    String envelopeStatus=null;double firstContactMd=Double.POSITIVE_INFINITY;
    for(var pair:AutomationInputs.rows(scan.get("results"))){
      boolean endpoint=false,any=false;
      for(var point:AutomationInputs.rows(pair.get("profile"))){
        double md=number(point.get("md"));if(!Double.isFinite(md)||md<from-1e-6||md>end+1e-6)continue;
        double value=number(point.get("sf")),spacing=number(point.get("center_distance"));
        String sfStatus=Objects.toString(point.get("sf_status"),"");
        boolean overlap="ELLIPSOIDS_OVERLAP".equals(sfStatus),touch="ELLIPSOIDS_TOUCH".equals(sfStatus);
        if(!Double.isFinite(spacing)||(!Double.isFinite(value)&&!overlap&&!"UNBOUNDED".equals(sfStatus)))return pending;
        if(overlap||touch){
          if(envelopeStatus==null||overlap)envelopeStatus=sfStatus;
          firstContactMd=Math.min(firstContactMd,md);
        }
        if(Double.isFinite(value))sf=Math.min(sf,value);
        distance=Math.min(distance,spacing);pointCount++;any=true;
        boolean sfHit=Double.isFinite(value)&&(forecast?value<=sfLimit:value<sfLimit);
        if(sfHit&&md<firstSfHitMd){firstSfHitMd=md;firstSfHit=value;}
        endpoint|=Math.abs(md-end)<1e-6;
      }
      if(!any||!endpoint)return pending;
      pairCount++;
    }
    if(pairCount==0)return pending;
    double distanceLimit=number(policy.getOrDefault("replanningCenterDistanceM",5.));
    boolean sfHit=Double.isFinite(firstSfHitMd),distanceHit=distance<=distanceLimit;
    boolean requiresReplanning=envelopeStatus!=null||(forecast?sfHit:(sfHit||distanceHit));
    var audit=new LinkedHashMap<String,Object>();audit.put("status","COMPLETED");audit.put("position",position);
    audit.put("from_md",from);audit.put("through_md",end);audit.put("minimum_sf",Double.isFinite(sf)&&!"ELLIPSOIDS_OVERLAP".equals(envelopeStatus)?sf:null);audit.put("minimum_center_distance_m",distance);
    audit.put("sf_threshold",sfLimit);audit.put("center_distance_threshold_m",distanceLimit);
    audit.put("sf_comparison",forecast?"<=":"<");audit.put("center_distance_comparison","<=");
    audit.put("sf_exceeded",sfHit);audit.put("center_distance_exceeded",distanceHit);audit.put("requires_replanning",requiresReplanning);
    if(sfHit){audit.put("first_sf_hit_md",firstSfHitMd);audit.put("first_sf_hit",firstSfHit);}
    audit.put("evaluated_pairs",pairCount);audit.put("evaluated_points",pointCount);
    if(envelopeStatus!=null){audit.put("sf_status",envelopeStatus);audit.put("first_ellipsoid_contact_md",firstContactMd);}
    audit.put("trigger_reason",envelopeStatus!=null?envelopeStatus:forecast?(sfHit?"SF":"SAFE"):
        sfHit&&distanceHit?"SF_AND_CENTER_DISTANCE":sfHit?"SF":distanceHit?"CENTER_DISTANCE":"SAFE");
    return audit;
  }
  private static double number(Object value){return value instanceof Number n?n.doubleValue():Double.NaN;}
}
