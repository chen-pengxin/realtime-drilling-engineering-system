package com.ruoyi.web.controller.drilling;

import com.ruoyi.framework.security.DrillingDataScope;
import com.alibaba.fastjson.JSON;
import com.ruoyi.common.utils.ShiroUtils;
import org.springframework.transaction.annotation.Transactional;
import java.util.*;
import org.apache.shiro.authz.annotation.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;

/** A paged view of business-cleaned data, separate from the source-file preview. */
@RestController @RequiresAuthentication
@RequestMapping("/api/drilling/fields/{fieldId}/registry/sources/{sourceId}/cleaned-data")
public class SourceParsedDataController {
  private final JdbcTemplate db;
  public SourceParsedDataController(SourceRegistrySupport schema){db=schema.jdbc;}
  @ExceptionHandler(org.springframework.dao.DataAccessException.class)
  public org.springframework.http.ResponseEntity<Map<String,Object>> storageError(org.springframework.dao.DataAccessException error){
    org.slf4j.LoggerFactory.getLogger(getClass()).error("解析资料读取失败",error);
    return org.springframework.http.ResponseEntity.status(503).body(Map.of("code",503,"msg","解析资料读取失败，请稍后重试"));
  }
  private static final Map<String,String> LABELS=new LinkedHashMap<>();
  static {
    String[][] names={{"block","区块"},{"field","井场"},{"site","井场"},{"well","井"},{"wellbore","井眼"},{"project_name","项目名称"},{"project_group","项目组"},{"operator_name","施工单位"},{"engineer","工程师"},{"well_type","井型"},{"well_category","井别"},{"well_group","井组"},{"risk_level","风险级别"},{"change_reason","变更原因"},{"design_basis","设计依据"},{"completion_status","完井状态"},{"drilling_purpose","钻探目的"},{"location","地理位置"},{"structural_position","构造位置"},{"design_depth_m","设计井深（m）"},{"design_tvd_m","设计垂深（m）"},{"actual_depth_m","完井井深（m）"},{"well_bottom_north","井底纵坐标（m）"},{"well_bottom_east","井底横坐标（m）"},{"name","名称"},{"target_no","靶点编号"},{"md","井深（m）"},{"inclination","井斜（°）"},{"azimuth","方位（°）"},{"true_azimuth","真方位（°）"},{"total_azimuth","总方位（°）"},{"tvd","垂深（m）"},{"north","北坐标（m）"},{"east","东坐标（m）"},{"northing","北坐标（m）"},{"easting","东坐标（m）"},{"elevation","海拔高度（m）"},{"kelly_bushing_elevation_m","补心海拔（m）"},{"kelly_height","补心距（m）"},{"radius","靶区半径（m）"},{"radius_operator","半径限制"},{"coordinate_type","坐标类型"},{"coordinate_system","大地坐标系"},{"north_reference","指北方向"},{"depth_datum","深度基准"},{"depth_datum_elevation_m","基准高程（m）"},{"magnetic_declination","磁偏角（°）"},{"meridian_convergence","子午线收敛角（°）"},{"closure_distance","闭合距（m）"},{"closure_azimuth","闭合方位（°）"},{"horizontal_length","投影位移（m）"},{"total_displacement","总位移（m）"},{"vertical_section","垂直剖面位移（m）"},{"apparent_horizontal_length","视平长（m）"},{"dogleg","井眼曲率（°/30m）"},{"dls","井眼曲率（°/30m）"},{"build_rate","造斜率（°/30m）"},{"turn_rate","转向率（°/30m）"},{"offset_north","南北位移（m）"},{"offset_east","东西位移（m）"},{"target_azimuth","靶向（°）"},{"vertical_offset","垂向偏差（m）"},{"tolerance","容差"},{"status","状态"},{"remark","说明"},{"observed_at","观测时间"},{"elapsed_time_s","相对时间（s）"},{"toolface","工具面（°）"},{"toolface_deg","工具面（°）"},{"rpm","转速（r/min）"},{"wob","钻压"},{"rop","机械钻速"},{"flow_rate","流量"},{"standpipe_pressure","立管压力（MPa）"},{"pressure","压力（MPa）"},{"temperature","温度（℃）"},{"gamma","伽马"},{"resistivity","电阻率"},{"magnetic_x","磁场X"},{"magnetic_y","磁场Y"},{"magnetic_z","磁场Z"},{"gravity_x","重力X"},{"gravity_y","重力Y"},{"gravity_z","重力Z"},{"shock","冲击"},{"vibration","振动"}};
    for(var item:names)LABELS.put(item[0],item[1]);
    String[][] extra={{"actual_tvd_m","实际井底垂深（m）"},{"formation","目的层位"},{"dip_angle","倾角（°）"},{"dip_direction","靶面方位（°）"},{"geographic_coordinates","经纬度原文"},{"survey","测量记录"},{"tool_name","工具名称"},{"description","说明"},{"from_md","起始井深（m）"},{"to_md","终止井深（m）"},{"model","地磁模型"},{"sample_date","参考日期"},{"declination","磁偏角（°）"},{"field_strength","磁场强度（nT）"},{"principal","源主方案"},{"version","源报告版本"},{"effective_date","生效日期"},{"sigma_level","误差倍数"},{"highside_error","高边误差（m）"},{"highside_bias","高边偏差（m）"},{"lateral_error","侧向误差（m）"},{"lateral_bias","侧向偏差（m）"},{"vertical_error","垂向误差（m）"},{"vertical_bias","垂向偏差（m）"},{"bias_magnitude","偏差幅值（m）"},{"semi_major_error","长半轴误差（m）"},{"semi_minor_error","短半轴误差（m）"},{"ellipse_azimuth","误差椭圆方位（°）"},{"lateral_direction","横向偏差原文"},{"longitudinal_direction","纵向偏差原文"},{"vertical_direction","上下偏差原文"},{"geometry","靶区尺寸"},{"vertices","靶区顶点"}};
    for(var item:extra)LABELS.put(item[0],item[1]);
    String[][] reportNames={{"report_no","报告编号"},{"from_time","开始时间"},{"to_time","结束时间"},{"spud_date","开钻日期"},{"completion_date","完钻日期"},{"source_operator","运营方"},{"rig_name","钻机名称"},{"kickoff_md","造斜点井深（m）"},{"wellhead_elevation_m","井口海拔（m）"},{"water_depth_m","水深（m）"},{"summary_24h","当日作业摘要"},{"forecast_24h","次日作业计划"},{"phase","作业阶段"},{"activity_code","作业类型"},{"activity_state","作业状态"}};
    for(var item:reportNames)LABELS.put(item[0],item[1]);
    LABELS.put("longitudinal_offset","纵向偏差（m）");LABELS.put("lateral_offset","横向偏差（m）");LABELS.put("offset","靶心距（m）");
  }
  @GetMapping @RequiresPermissions("drilling:file:list")
  public Map<String,Object> view(@PathVariable Long fieldId,@PathVariable Long sourceId,
      @RequestParam(defaultValue="") String dataset,@RequestParam(defaultValue="1") int pageNum,@RequestParam(defaultValue="20") int pageSize){
    DrillingDataScope.current().requireAccess(fieldId);
    var sources=db.queryForList("SELECT metadata_json,diagnostics_json,parse_status FROM drilling_source_document WHERE field_id=? AND source_id=?",fieldId,sourceId);
    if(sources.isEmpty())throw new IllegalArgumentException("来源文件不属于所选井场");
    var metadata=SourceRegistryController.obj(sources.get(0).get("metadata_json"));var tables=SourceRegistryController.obj(metadata.get("engineering_tables"));
    Map<String,List<Map<String,Object>>> groups=new LinkedHashMap<>();Map<String,String> titles=new LinkedHashMap<>();
    var basic=new LinkedHashMap<String,Object>(SourceRegistryController.obj(tables.get("basic")));
    var engineering=SourceRegistryController.obj(metadata.get("engineering"));
    for(String key:List.of("block","field","site","well","wellbore","project_name","project_group","operator_name","engineer","well_type","well_category","well_group","risk_level","change_reason","design_basis","completion_status","drilling_purpose","location","structural_position")){
      if("site".equals(key)&&"WELL_GROUP".equals(Objects.toString(engineering.get("site_kind"),"")))continue;
      if(engineering.get(key)!=null&&!Objects.toString(engineering.get(key),"").isBlank())basic.put(key,engineering.get(key));
    }
    add(groups,titles,"basic","基础数据",basic.isEmpty()?List.of():List.of(basic));
    for(String[] entry:new String[][]{{"targets","靶区数据"},{"design_nodes","设计轨道节点数据"},{"design_details","设计轨道详细数据"},{"survey","实际轨迹测斜数据"},{"target_points","实钻轨迹入靶数据"},{"drilling_reports","钻井报表"},{"drilling_activities","作业记录"}}){
      if(tables.get(entry[0]) instanceof List<?> rows)add(groups,titles,entry[0],entry[1],rows.stream().map(SourceRegistryController::obj).toList());
    }
    var extractions=SourceRegistrySupport.orderedRows(db.queryForList("SELECT extraction_id,payload_json FROM drilling_source_extraction WHERE source_id=?",sourceId),"extraction_id");
    var sections=SourceRegistrySupport.orderedRows(db.queryForList("SELECT s.section_order,s.semantic_type,s.title,s.payload_json FROM drilling_document_section s JOIN drilling_document_parse p ON p.parse_id=s.parse_id WHERE p.source_id=? AND p.parse_id=(SELECT MAX(parse_id) FROM drilling_document_parse WHERE source_id=p.source_id) AND s.semantic_type IN ('TOOL_PROGRAM','MAGNETICS','UNCERTAINTY','PLANS','SURVEYS')",sourceId),"section_order");
    int sectionIndex=0;for(var section:sections){var block=SourceRegistryController.obj(section.get("payload_json"));if(block.get("records") instanceof List<?> records){String semantic=Objects.toString(section.get("semantic_type"));String title=Map.of("TOOL_PROGRAM","测斜工具分段","MAGNETICS","地磁参考","UNCERTAINTY","测点位置误差","PLANS","源设计方案目录","SURVEYS","源测斜记录目录").getOrDefault(semantic,"来源数据");Object bore=block.get("wellbore_name");if(bore!=null)title+=" · "+bore;add(groups,titles,"section:"+(++sectionIndex),title,records.stream().map(SourceRegistryController::obj).toList());}}
    if(!extractions.isEmpty()){groups.remove("survey");groups.remove("design_details");}
    for(var extraction:extractions){
      var payload=SourceRegistryController.obj(extraction.get("payload_json"));
      // The engineering node table and its extraction are the same parsed
      // dataset. Keep the dedicated node category without listing it twice.
      if("DESIGN".equals(payload.get("kind"))&&payload.get("locator")!=null&&groups.containsKey("design_nodes")&&Objects.equals(SourceRegistryController.obj(tables.get("locators")).get("design_nodes"),payload.get("locator")))continue;
      if(payload.get("rows") instanceof List<?> rows){
        String key="trajectory:"+extraction.get("extraction_id");
        String title="DESIGN".equals(payload.get("kind"))?"设计轨道详细数据":"实际轨迹测斜数据";
        if(payload.get("locator")!=null&&"DESIGN".equals(payload.get("kind"))&&Objects.equals(SourceRegistryController.obj(tables.get("locators")).get("design_nodes"),payload.get("locator")))title="设计轨道节点数据";
        add(groups,titles,key,title,rows.stream().map(SourceRegistryController::obj).toList());
      }
    }
    var measurements=SourceRegistryController.obj(metadata.get("business_measurements"));
    if(measurements.get("records") instanceof List<?> records){List<Map<String,Object>> measured=new ArrayList<>();for(Object value:records){var row=SourceRegistryController.obj(value);var flat=new LinkedHashMap<String,Object>();for(String key:List.of("md","observed_at"))if(row.get(key)!=null)flat.put(key,row.get(key));flat.putAll(SourceRegistryController.obj(row.get("values")));measured.add(flat);}Set<String> trajectoryColumns=Set.of("md","observed_at","inclination","azimuth","tvd","north","east","northing","easting","offset_north","offset_east","horizontal_length","total_displacement","closure_distance","closure_azimuth","dogleg","dls","build_rate","turn_rate","vertical_section","apparent_horizontal_length");
      // Survey geometry is already displayed in its canonical trajectory group.
      boolean hasParameters=measured.stream().anyMatch(row->row.keySet().stream().anyMatch(key->!trajectoryColumns.contains(key)));
      if(hasParameters){for(var row:measured)row.keySet().removeIf(key->trajectoryColumns.contains(key)&&!Set.of("md","observed_at").contains(key));}
      if(hasParameters||extractions.isEmpty()&&!groups.containsKey("survey"))add(groups,titles,"mwd",hasParameters?"钻井参数数据":"实际轨迹测斜数据",measured);}
    String selected=groups.containsKey(dataset)?dataset:groups.keySet().stream().findFirst().orElse("");List<Map<String,Object>> rows=groups.getOrDefault(selected,List.of());
    pageSize=Math.max(1,Math.min(100,pageSize));pageNum=Math.max(1,pageNum);int from=(int)Math.min(rows.size(),(long)(pageNum-1)*pageSize),to=Math.min(rows.size(),from+pageSize);
    List<Map<String,Object>> catalogue=new ArrayList<>();for(String key:groups.keySet())catalogue.add(Map.of("key",key,"title",titles.get(key),"total",groups.get(key).size()));
    Set<String> columns=new LinkedHashSet<>();for(String key:LABELS.keySet())if(rows.stream().anyMatch(row->row.containsKey(key)))columns.add(key);
    Object rawDiagnostics=sources.get(0).get("diagnostics_json");
    List<?> diagnostics=rawDiagnostics instanceof List<?> list?list:JSON.parseArray(Objects.toString(rawDiagnostics,"[]"));
    if(diagnostics==null)diagnostics=List.of();
    return Map.of("diagnostics",diagnostics,"parseStatus",Objects.toString(sources.get(0).get("parse_status"),"PARSED"),"datasets",catalogue,"selected",selected,"columns",columns.stream().map(key->Map.of("key",key,"label","basic".equals(selected)&&"elevation".equals(key)?"地面海拔（m）":LABELS.get(key))).toList(),"rows",rows.subList(from,to),"total",rows.size(),"pageNum",pageNum,"pageSize",pageSize);
  }
  private static void add(Map<String,List<Map<String,Object>>> groups,Map<String,String> titles,String key,String title,List<Map<String,Object>> values){
    List<Map<String,Object>> rows=new ArrayList<>();int index=0;for(var value:values){var row=new LinkedHashMap<String,Object>();var normalized=new LinkedHashMap<>(value);if(normalized.get("field")==null&&normalized.get("site")!=null)normalized.put("field",normalized.get("site"));normalized.remove("site");if(value.get("offset_n")!=null)normalized.putIfAbsent("offset_north",value.get("offset_n"));if(value.get("offset_e")!=null)normalized.putIfAbsent("offset_east",value.get("offset_e"));if(value.get("flow")!=null)normalized.putIfAbsent("flow_rate",value.get("flow"));if(normalized.get("north")==null&&normalized.get("northing")!=null)normalized.put("north",normalized.get("northing"));if(normalized.get("east")==null&&normalized.get("easting")!=null)normalized.put("east",normalized.get("easting"));normalized.remove("northing");normalized.remove("easting");if(normalized.get("dogleg")==null&&normalized.get("dls")!=null)normalized.put("dogleg",normalized.get("dls"));normalized.remove("dls");for(String column:LABELS.keySet()){Object item=normalized.get(column);if(item instanceof Number number&&!Double.isFinite(number.doubleValue()))continue;if(item!=null)row.put(column,item);}row.put("_source_index",index++);if(row.size()>1)rows.add(row);}
    if(rows.isEmpty())return;
    if(rows.stream().allMatch(row->row.get("md") instanceof Number))rows.sort(Comparator.comparingDouble(row->((Number)row.get("md")).doubleValue()));
    groups.put(key,rows);titles.put(key,title);
  }
  @PutMapping("/targets/{rowIndex}/name") @RequiresPermissions("drilling:well:survey:import") @Transactional
  public Map<String,Object> renameTarget(@PathVariable Long fieldId,@PathVariable Long sourceId,@PathVariable int rowIndex,@RequestBody Map<String,Object> body){
    DrillingDataScope.current().requireRole(fieldId,"OWNER","ENGINEER");
    var rows=db.queryForList("SELECT s.metadata_json,COALESCE(r.status,'PENDING') review_status FROM drilling_source_document s LEFT JOIN drilling_source_review r ON r.source_id=s.source_id WHERE s.source_id=? AND s.field_id=? FOR UPDATE",sourceId,fieldId);
    if(rows.isEmpty())throw new IllegalArgumentException("来源文件不属于所选井场");
    if("CONFIRMED".equals(rows.get(0).get("review_status")))throw new IllegalArgumentException("文件已确认，请在正式靶区数据中修改");
    String name=Objects.toString(body.get("name"),"").trim();if(name.isBlank()||name.length()>128)throw new IllegalArgumentException("靶点名称不能为空，最多128字");
    var metadata=SourceRegistryController.obj(rows.get(0).get("metadata_json"));var tables=SourceRegistryController.obj(metadata.get("engineering_tables"));
    if(!(tables.get("targets") instanceof List<?> values)||rowIndex<0||rowIndex>=values.size())throw new IllegalArgumentException("靶区记录已变化，请刷新后修改");
    metadata.putIfAbsent("original_engineering_tables",JSON.parse(JSON.toJSONString(tables)));
    var targets=new ArrayList<Map<String,Object>>();for(Object value:values)targets.add(new LinkedHashMap<>(SourceRegistryController.obj(value)));
    var target=targets.get(rowIndex);String previous=Objects.toString(target.get("name"),"");target.putIfAbsent("source_target_name",previous);target.put("name",name);tables.put("targets",targets);metadata.put("engineering_tables",tables);
    db.update("UPDATE drilling_source_document SET metadata_json=? WHERE source_id=?",JSON.toJSONString(metadata),sourceId);
    db.update("INSERT INTO drilling_audit_log(field_id,action,resource_type,resource_id,detail_json,user_id) VALUES(?,'REVIEW_TARGET_NAME','SOURCE',?,?,?)",fieldId,sourceId,JSON.toJSONString(Map.of("rowIndex",rowIndex,"previous",previous,"name",name)),ShiroUtils.getUserId());
    return Map.of("name",name,"sourceRowIndex",rowIndex);
  }
}
