package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import com.ruoyi.common.utils.ShiroUtils;
import com.ruoyi.framework.security.DrillingDataScope;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** Appendix A is a data view of the selected immutable version and source tables. */
@Service
public class EngineeringTableService {
  private final JdbcTemplate db;
  @org.springframework.beans.factory.annotation.Autowired private AutomationOutbox automation;
  public EngineeringTableService(SourceRegistrySupport schema){db=schema.jdbc;}
  private static Map<String,Object> obj(Object x){return SourceRegistryController.obj(x);}
  private static Long id(Object x){return SourceRegistryController.id(x);}
  private Map<String,Object> bore(Long wellGroup,Long bore,boolean write){
    if(write)DrillingDataScope.current().requireRole(wellGroup,"OWNER","ENGINEER");else DrillingDataScope.current().requireAccess(wellGroup);
    var rows=db.queryForList("SELECT b.*,w.well_group_id AS owner_well_group_id,w.well_name,w.wellhead_n,w.wellhead_e,w.wellhead_tvd FROM drilling_wellbore b JOIN drilling_well w ON w.well_id=b.well_id JOIN drilling_well_group_wellbore x ON x.wellbore_id=b.wellbore_id WHERE x.well_group_id=? AND b.wellbore_id=? AND w.status<>'ARCHIVED'",wellGroup,bore);
    if(rows.isEmpty())throw new IllegalArgumentException("井眼不存在或已删除");
    if(write)DrillingDataScope.current().requireRole(id(rows.get(0).get("owner_well_group_id")),"OWNER","ENGINEER");
    return rows.get(0);
  }
  public Map<String,Object> data(Long wellGroup,Long boreId,Long versionId){
    var b=bore(wellGroup,boreId,false);var basic=new LinkedHashMap<String,Object>();
    basic.putAll(EngineeringBusinessStore.basic(db,boreId));
    Long basicVersion=versionId;
    if(basicVersion==null){var heads=db.queryForList("SELECT survey_version_id FROM drilling_trajectory_head WHERE wellbore_id=? ORDER BY (trajectory_kind='ACTUAL') DESC LIMIT 1",boreId);if(!heads.isEmpty())basicVersion=id(heads.get(0).get("survey_version_id"));}
    if(basicVersion!=null){var versionRef=obj(db.queryForObject("SELECT reference_json FROM drilling_trajectory_version WHERE survey_version_id=? AND wellbore_id=?",String.class,basicVersion,boreId));
      basic.putAll(obj(versionRef.get("source_engineering_basic")));
      if(versionRef.get("north_reference")!=null)basic.put("north_reference",versionRef.get("north_reference"));
      Object coordinate=versionRef.getOrDefault("crs",versionRef.get("coordinate_system"));if(coordinate!=null)basic.putIfAbsent("coordinate_system",coordinate);
      Object datum=versionRef.get("depth_datum");if(datum!=null&&!Set.of("未确认","UNKNOWN","未注明").contains(datum.toString()))basic.putIfAbsent("depth_datum",datum);
    }
    var reference=obj(b.get("reference_json"));
    var equipment=EngineeringBusinessStore.equipment(db,boreId);

    var result=new LinkedHashMap<String,Object>();result.put("equipment",equipment);result.put("equipment_revision",NativeEngineSupport.hash(SurveyVersionMetadata.canonical(equipment)));result.put("basic",basic);result.put("well_name",b.get("well_name"));
    result.put("drilled_md",db.queryForObject("SELECT COALESCE(MAX(s.max_md),0) FROM drilling_trajectory_head h JOIN drilling_trajectory_version s ON s.survey_version_id=h.survey_version_id WHERE h.wellbore_id=? AND h.trajectory_kind='ACTUAL'",Double.class,boreId));
    if(versionId!=null){
      var version=db.queryForList("SELECT t.*,s.source_file_id FROM drilling_trajectory_version t JOIN drilling_trajectory_version s ON s.survey_version_id=t.survey_version_id WHERE t.survey_version_id=? AND t.wellbore_id=?",versionId,boreId);
      if(version.isEmpty())throw new IllegalArgumentException("版本不属于当前井眼");
      var v=version.get(0);var savedRef=obj(v.get("reference_json"));
      result.put("design_nodes",EngineeringBusinessStore.designNodes(db,versionId));
      result.put("nodes_are_offsets",savedRef.getOrDefault("design_nodes_are_offsets",true));
      var stations=db.queryForList("SELECT md,inclination,azimuth,north,east,tvd,dogleg,raw_json FROM drilling_trajectory_station WHERE survey_version_id=? ORDER BY md",versionId);
      var detailed=new ArrayList<Map<String,Object>>();for(var station:stations){var row=obj(station.remove("raw_json"));row.putAll(station);detailed.add(row);}
      result.put("design_details","DESIGN".equals(v.get("trajectory_kind"))?detailed:List.of());
      result.put("details_are_offsets",false);result.put("survey","ACTUAL".equals(v.get("trajectory_kind"))?detailed:List.of());
      result.put("locators",savedRef.getOrDefault("engineering_locators",Map.of()));
      result.put("table_role",savedRef.getOrDefault("engineering_table_role","SOURCE"));
      result.put("version_id",versionId);
    }
    return result;
  }
  @Transactional public Map<String,Object> saveEquipment(Long wellGroup,Long boreId,String group,Map<String,Object> body){
    var b=bore(wellGroup,boreId,true);
    db.queryForList("SELECT wellbore_id FROM drilling_wellbore WHERE wellbore_id=? FOR UPDATE",boreId);
    var ref=obj(db.queryForObject("SELECT reference_json FROM drilling_wellbore WHERE wellbore_id=?",String.class,boreId));
    var equipment=EngineeringBusinessStore.equipment(db,boreId);
    String expected=Objects.toString(body.get("expectedRevision"),"");
    String current=NativeEngineSupport.hash(SurveyVersionMetadata.canonical(equipment));
    if(!expected.isBlank()&&!expected.equals(current))throw new org.springframework.web.server.ResponseStatusException(org.springframework.http.HttpStatus.CONFLICT,"工程数据已变更，请刷新后保存");
    var rows=EngineeringEquipmentData.validate(group,body.get("rows"));
    if(SurveyVersionMetadata.canonical(rows).equals(SurveyVersionMetadata.canonical(equipment.get(group))))return data(wellGroup,boreId,null);
    EngineeringBusinessStore.equipment(db,boreId,group,rows);
    db.update("INSERT INTO drilling_operation_log(well_group_id,action,resource_type,resource_id,detail_json,user_id) VALUES(?,'UPDATE_ENGINEERING_DATA','WELLBORE',?,?,?)",wellGroup,boreId,JSON.toJSONString(Map.of("group",group,"rows",rows,"previous",current)),ShiroUtils.getUserId());
    if("borehole_diameters".equals(group))automation.engineeringChangedForLinkedGroups(boreId);
    else if("bha_runs".equals(group))automation.engineeringChanged(wellGroup,boreId);
    return data(wellGroup,boreId,null);
  }
  @Transactional public void saveBasic(Long wellGroup,Long boreId,Map<String,Object> body){
    var b=bore(wellGroup,boreId,true);var ref=obj(b.get("reference_json"));var clean=new LinkedHashMap<String,Object>();
    for(String key:List.of("coordinate_system","north_reference","depth_datum","elevation","kelly_bushing_elevation_m","design_tvd_m","north","east","meridian_convergence","magnetic_declination","kelly_height","pocket_length")){
      Object value=body.get(key);if(value==null||Objects.toString(value).isBlank())continue;
      if(!Set.of("coordinate_system","north_reference","depth_datum").contains(key)){
        double number;try{number=Double.parseDouble(value.toString());}catch(Exception e){throw new IllegalArgumentException("基础数据必须填写有效数值");}
        if(!Double.isFinite(number))throw new IllegalArgumentException("基础数据必须填写有限数值");value=number;
      }
      clean.put(key,value);
    }
    EngineeringBusinessStore.basic(db,boreId,clean);
    db.update("INSERT INTO drilling_operation_log(well_group_id,action,resource_type,resource_id,detail_json,user_id) VALUES(?,'UPDATE_BASIC_DATA','WELLBORE',?,?,?)",wellGroup,boreId,JSON.toJSONString(clean),ShiroUtils.getUserId());
  }
  /** Materialize only explicit source targets; no synthetic actual hitting records. */
  public void importEntityBasic(Map<String,Object> confirmed,Map<String,Object> metadata){
    importEntityBasic(null,confirmed,metadata);
  }
  public void importEntityBasic(Long fileId,Map<String,Object> confirmed,Map<String,Object> metadata){
    // Bootstrap an unresolved bore from an explicitly confirmed source value.
    // Historical designs must not roll back an established operational state.
    String status=SourceImportPolicy.constructionStatus(obj(obj(metadata.get("engineering_tables")).get("basic")).get("construction_status"));
    Object boreId=confirmed.get("resolved_wellbore_id");
    if(boreId!=null&&status!=null)db.update("UPDATE drilling_wellbore SET engineering_status=?,update_time=NOW() WHERE wellbore_id=? AND engineering_status IN ('UNPLANNED','UNKNOWN') AND engineering_status<>?",status,boreId,status);
    var values=obj(obj(metadata.get("entity_basic")).get("values"));
    for(String scope:List.of("BLOCK","WELL_GROUP","WELL")){
      var incoming=obj(values.get(scope));Object target=confirmed.get("resolved_"+scope.toLowerCase(Locale.ROOT)+"_id");if(target==null||incoming.isEmpty())continue;
      String table="drilling_"+scope.toLowerCase(Locale.ROOT),primary=scope.toLowerCase(Locale.ROOT)+"_id";
      for(String column:List.of("operator_name","structural_position","location"))if(incoming.get(column)!=null)db.update("UPDATE "+table+" SET "+column+"=? WHERE "+primary+"=?",incoming.get(column),target);
      if(!"WELL".equals(scope)){
        for(String column:List.of("description","province"))if(incoming.get(column)!=null)db.update("UPDATE "+table+" SET "+column+"=? WHERE "+primary+"=?",incoming.get(column),target);
      }else{
        var extra=new LinkedHashMap<String,Object>();for(String key:List.of("engineer","project_name","design_depth_m","design_tvd_m","actual_depth_m","actual_tvd_m","well_category","formation","risk_level","change_reason","design_basis","completion_status","drilling_purpose","description","coordinate_system","north_reference","depth_datum","elevation","kelly_bushing_elevation_m","kelly_height","well_bottom_north","well_bottom_east","province"))if(incoming.get(key)!=null)extra.put(key,incoming.get(key));
        if(!extra.isEmpty())db.update("UPDATE drilling_well SET metadata_json=JSON_MERGE_PATCH(COALESCE(metadata_json,JSON_OBJECT()),CAST(? AS JSON)) WHERE well_id=?",JSON.toJSONString(extra),target);
        for(String[] coordinate:new String[][]{{"north","wellhead_n"},{"east","wellhead_e"},{"magnetic_declination","magnetic_declination"},{"meridian_convergence","meridian_convergence"}}){
          Object value=incoming.get(coordinate[0]);if(value instanceof Number number&&Double.isFinite(number.doubleValue()))db.update("UPDATE drilling_well SET "+coordinate[1]+"=? WHERE well_id=?",value,target);
        }
        String kind=Objects.toString(incoming.get("well_type"),"");kind=Map.of("直井","VERTICAL","定向井","DIRECTIONAL","水平井","HORIZONTAL").getOrDefault(kind,kind.toUpperCase(Locale.ROOT));if(Set.of("VERTICAL","DIRECTIONAL","HORIZONTAL").contains(kind))db.update("UPDATE drilling_well SET well_type=? WHERE well_id=?",kind,target);
      }
      FileDataSources.link(db,fileId,table,target,"entity_basic.values."+scope);
    }
  }

  public void importMeasurements(Long wellGroup,Long bore,Long source,Long version,Map<String,Object> metadata){
    var imported=obj(metadata.get("engineering_tables"));var incoming=new LinkedHashMap<String,Object>();
    for(String group:EngineeringEquipmentData.GROUPS)if(imported.get(group) instanceof List<?> rows&&!rows.isEmpty())incoming.put(group,rows);
    if(incoming.get("borehole_diameters") instanceof List<?> rows){
      for(Object row:rows)EngineeringEquipmentData.validate("borehole_diameters",List.of(row));
    }
    var basic=EngineeringBusinessStore.basic(db,bore);basic.putAll(obj(imported.get("basic")));if(!basic.isEmpty()){EngineeringBusinessStore.basic(db,bore,basic);if(!obj(imported.get("basic")).isEmpty())FileDataSources.link(db,source,"drilling_wellbore_basic",bore,"basic");}
    if(!incoming.isEmpty()){
      db.queryForList("SELECT wellbore_id FROM drilling_wellbore WHERE wellbore_id=? FOR UPDATE",bore);
      var previous=EngineeringBusinessStore.equipment(db,bore);
      var merged=EngineeringEquipmentMerge.merge(List.of(Map.of("source_id","stored","engineering_tables",previous),Map.of("source_id",source,"engineering_tables",incoming)),Map.of());
      if(incoming.containsKey("borehole_diameters")){
        var group="borehole_diameters";
        var diameters=EngineeringEquipmentMerge.merge(List.of(
            Map.of("source_id","stored","engineering_tables",Map.of(group,previous.get(group))),
            Map.of("source_id",source,"engineering_tables",Map.of(group,incoming.get(group)))),Map.of());
        merged.put(group,diameters.get(group));
      }
      for(String group:incoming.keySet())EngineeringBusinessStore.equipment(db,bore,group,merged.get(group));
      if(!SurveyVersionMetadata.canonical(previous.get("borehole_diameters")).equals(SurveyVersionMetadata.canonical(merged.get("borehole_diameters"))))automation.engineeringChangedForLinkedGroups(bore);
      if(!SurveyVersionMetadata.canonical(previous.get("bha_runs")).equals(SurveyVersionMetadata.canonical(merged.get("bha_runs"))))automation.engineeringChanged(wellGroup,bore);
    }
    var measurements=obj(metadata.get("business_measurements"));
    if(!(measurements.get("records") instanceof List<?> records))return;
    // The same archived bytes may be staged under another local filename.
    // Business measurements belong to the bore/content, not to that filename.
    // Keep their first provenance and do not duplicate or relabel them on a
    // repeated upload; trajectory publication has its own version semantics.
    Integer repeated=db.queryForObject("SELECT COUNT(*) FROM drilling_mwd_measurement m JOIN "+FileSql.SOURCES+" old_source ON old_source.source_id=m.file_id JOIN "+FileSql.FILES+" old_file ON old_file.file_id=old_source.file_id JOIN "+FileSql.SOURCES+" incoming ON incoming.source_id=? JOIN "+FileSql.FILES+" incoming_file ON incoming_file.file_id=incoming.file_id WHERE m.wellbore_id=? AND m.file_id<>? AND old_file.sha256=incoming_file.sha256",Integer.class,source,bore,source);
    if(repeated!=null&&repeated>0)return;
    var batch=new ArrayList<Object[]>();
    for(Object item:records){var row=obj(item);var original=obj(row.get("values"));var values=EngineeringFieldNames.additionalMeasurements(original);if(values.isEmpty())continue;var units=EngineeringFieldNames.additionalMeasurements(obj(row.get("units")));values.put("md",original.get("md"));if(original.get("timestamp")!=null)values.put("timestamp",original.get("timestamp"));
      String hash=NativeEngineSupport.hash(SurveyVersionMetadata.canonical(List.of(row.get("locator"),row.get("source_row"),values,units)));
      batch.add(new Object[]{source,wellGroup,bore,version,row.get("locator"),row.get("source_row"),hash,values.get("md"),values.get("timestamp"),JSON.toJSONString(values),JSON.toJSONString(units)});
    }
    DrillingRowInsert.insert(db,"INSERT INTO drilling_mwd_measurement(file_id,well_group_id,wellbore_id,survey_version_id,locator,source_row,record_sha256,md,observed_at,values_json,units_json) VALUES",batch," ON DUPLICATE KEY UPDATE survey_version_id=COALESCE(VALUES(survey_version_id),survey_version_id)");
  }

  public void importTargets(Long wellGroup,Long boreId,Long source,Map<String,Object> metadata){
    var b=bore(wellGroup,boreId,false);var tables=obj(metadata.get("engineering_tables"));
    if(!(tables.get("targets") instanceof List<?> values))return;
    SourceImportPolicy.requireUniqueTargetNames(values);
    for(Object value:values){var row=obj(value);String name=Objects.toString(row.get("name"),"");if(name.isBlank())continue;
      var existing=db.queryForList("SELECT target_id,geometry_json FROM drilling_target WHERE well_group_id=? AND well_id=? AND target_name=?",wellGroup,b.get("well_id"),name);
      if(!existing.isEmpty()){
        var stored=obj(existing.get(0).get("geometry_json"));var comparable=new LinkedHashMap<>(row);
        for(String field:List.of("source_locator","source_row","source_id")){stored.remove(field);comparable.remove(field);}
        if(SurveyVersionMetadata.canonical(stored).equals(SurveyVersionMetadata.canonical(comparable)))FileDataSources.link(db,source,"drilling_target",existing.get(0).get("target_id"),Objects.toString(row.get("source_locator"),"targets"),row.get("source_row"));
        continue;
      }
      String rawType=Objects.toString(row.getOrDefault("target_type",row.getOrDefault("shape","CIRCLE")),"CIRCLE").toUpperCase(Locale.ROOT);
      String targetType=rawType.contains("BOX")||rawType.contains("盒")||rawType.contains("长方体")?"BOX":rawType.contains("RECT")||rawType.contains("矩形")?"RECTANGLE":rawType.contains("SPHERE")||rawType.contains("球")?"SPHERE":"CIRCLE";
      db.update("INSERT INTO drilling_target(well_group_id,well_id,target_name,target_type,geometry_json,tolerance_json,status,create_by) VALUES(?,?,?,?,?,'{}','ACTIVE',?)",wellGroup,b.get("well_id"),name,targetType,JSON.toJSONString(row),ShiroUtils.getLoginName());
      FileDataSources.link(db,source,"drilling_target",db.queryForObject("SELECT LAST_INSERT_ID()",Long.class),Objects.toString(row.get("source_locator"),"targets"),row.get("source_row"));
    }
  }
  /** Explicit observations from an actual hitting table, never design geometry. */
  public void importActualTargets(Long wellGroup,Long bore,Long version,Map<String,Object> metadata){
    var rows=obj(metadata.get("engineering_tables")).get("target_points");if(!(rows instanceof List<?> points))return;
    for(Object item:points){var p=obj(item);if(p.get("target_no")==null||p.get("md")==null)continue;
      var metrics=new LinkedHashMap<String,Object>();for(String k:List.of("closure_distance","closure_azimuth","target_azimuth","offset","longitudinal_offset","lateral_offset","vertical_offset","longitudinal_direction","lateral_direction","vertical_direction","status"))if(p.get(k)!=null)metrics.put(k,p.get(k));
      String remark=Objects.toString(p.get("remark"),"");if(remark.isBlank())remark=Objects.toString(p.get("status"),"");
      db.update("INSERT IGNORE INTO drilling_trajectory_target_point(well_group_id,wellbore_id,survey_version_id,target_no,md,north,east,tvd,inclination,azimuth,remark,metrics_json,status,create_by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'ACTIVE',?)",wellGroup,bore,version,p.get("target_no"),p.get("md"),p.get("north"),p.get("east"),p.get("tvd"),p.get("inclination"),p.get("azimuth"),remark,JSON.toJSONString(metrics),ShiroUtils.getLoginName());
    }
  }

}
