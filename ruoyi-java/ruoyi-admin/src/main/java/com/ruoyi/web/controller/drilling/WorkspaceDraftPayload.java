package com.ruoyi.web.controller.drilling;

import java.util.*;

/** A title-only save must never erase the saved inputs. */
final class WorkspaceDraftPayload {
  static Map<String,Object> merge(Object previous,Object incoming){
    var old=SourceRegistryController.obj(previous);var patch=SourceRegistryController.obj(incoming);
    Object a=old.get("wellboreId"),b=patch.get("wellboreId");
    if(a!=null&&b!=null&&!a.toString().equals(b.toString()))return new LinkedHashMap<>(patch);
    var merged=new LinkedHashMap<String,Object>(old);merged.putAll(patch);
    if(patch.get("params") instanceof Map<?,?>){
      var params=new LinkedHashMap<String,Object>(SourceRegistryController.obj(old.get("params")));
      params.putAll(SourceRegistryController.obj(patch.get("params")));merged.put("params",params);
    }
    return merged;
  }
}
