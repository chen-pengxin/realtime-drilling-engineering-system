package com.ruoyi.web.controller.drilling;

import java.util.*;

/** Source business identity and publication are independent of file editions. */
final class SourceImportPolicy {
  static final String PARSER_VERSION="source-business-2026.12.16.1";
  static boolean independentSurvey(Map<String,Object> reference){
    return Set.of("SURVEY_RECORD","DRILLING_LOG").contains(Objects.toString(reference.get("survey_source"),""));
  }
  static boolean fullSnapshot(Map<String,Object> reference,Map<String,Object> confirmed){
    return independentSurvey(reference)||Boolean.TRUE.equals(confirmed.get("full_snapshot"));
  }
  static String surveyLabel(Map<String,Object> reference,String fallback){
    return independentSurvey(reference)?Objects.toString(reference.get("survey_source_label"),fallback):fallback;
  }
  static String constructionStatus(Object value){
    String status=Objects.toString(value,"").trim().toUpperCase(Locale.ROOT);
    return Map.ofEntries(
        Map.entry("待规划","PLANNED"),Map.entry("设计井","PLANNED"),Map.entry("待钻","PLANNED"),Map.entry("已规划","PLANNED"),
        Map.entry("正钻井","DRILLING"),Map.entry("正钻","DRILLING"),Map.entry("钻进中","DRILLING"),Map.entry("正在钻进","DRILLING"),
        Map.entry("暂停","DRILLING"),Map.entry("暂停钻进","DRILLING"),
        Map.entry("已钻井","COMPLETED"),Map.entry("已完成","COMPLETED"),Map.entry("已完钻","COMPLETED"),Map.entry("完钻","COMPLETED"),
        Map.entry("废弃","COMPLETED"),Map.entry("已废弃","COMPLETED"),
        Map.entry("UNPLANNED","PLANNED"),Map.entry("PLANNED","PLANNED"),Map.entry("DRILLING","DRILLING"),
        Map.entry("SUSPENDED","DRILLING"),Map.entry("COMPLETED","COMPLETED"),Map.entry("ABANDONED","COMPLETED")
    ).get(status);
  }
  static boolean currentParser(Map<String,Object> metadata){return PARSER_VERSION.equals(metadata.get("business_parser_version"));}
  static boolean currentUnits(Map<String,Object> metadata,Object definitions){return SurveyVersionMetadata.canonical(metadata.getOrDefault("parser_custom_units",List.of())).equals(SurveyVersionMetadata.canonical(definitions));}
  static Map<String,Object> identity(Map<String,Object> metadata,Map<String,Object> confirmed){
    var result=new LinkedHashMap<String,Object>(SourceRegistryController.obj(metadata.get("engineering")));
    for(String key:List.of("outcome_name","series_name","business_revision","phase")){
      Object value=confirmed.get(key);if(value!=null)result.put(key,value);
    }
    return result;
  }
  static boolean activate(Map<String,Object> identity,Map<String,Object> confirmed){
    if("PROTOTYPE".equals(identity.get("phase")))return Boolean.TRUE.equals(confirmed.get("activate_trajectory"));
    return !Boolean.FALSE.equals(confirmed.get("activate_trajectory"));
  }
  static String outcome(Map<String,Object> identity,String kind){
    String value=Objects.toString(identity.get("series_name"),"").trim();
    return value.isBlank()?("DESIGN".equals(kind)?"设计轨迹":"实钻测斜"):value;
  }
  static void requireUniqueTargetNames(List<?> rows){
    Set<String> names=new HashSet<>();
    for(Object value:rows){String name=Objects.toString(SourceRegistryController.obj(value).get("name"),"").trim();
      if(!name.isBlank()&&!names.add(name.toLowerCase(Locale.ROOT)))throw new IllegalArgumentException("源靶区名称重复："+name+"，请在解析内容的靶区数据中修改后确认");
    }
  }
}
