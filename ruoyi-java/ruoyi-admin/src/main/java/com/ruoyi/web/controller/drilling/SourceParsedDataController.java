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
@RequestMapping("/api/drilling/well-groups/{wellGroupId}/registry/sources/{sourceId}/cleaned-data")
public class SourceParsedDataController {
  private final JdbcTemplate db;
  @org.springframework.beans.factory.annotation.Autowired private SourceContentService contents;
  @org.springframework.beans.factory.annotation.Autowired(required=false) private EngineeringConfigService engineeringConfig;
  @org.springframework.beans.factory.annotation.Autowired
  public SourceParsedDataController(SourceRegistrySupport schema){db=schema.jdbc;}
  SourceParsedDataController(SourceRegistrySupport schema,SourceContentService contents){db=schema.jdbc;this.contents=contents;}
  @ExceptionHandler(org.springframework.dao.DataAccessException.class)
  public org.springframework.http.ResponseEntity<Map<String,Object>> storageError(org.springframework.dao.DataAccessException error){
    org.slf4j.LoggerFactory.getLogger(getClass()).error("解析资料读取失败",error);
    return org.springframework.http.ResponseEntity.status(503).body(Map.of("code",503,"msg","解析资料读取失败，请稍后重试"));
  }
  private static final Map<String,String> LABELS=new LinkedHashMap<>();
  static {
    String[][] names={{"block","区块"},{"well_group","井组"},{"well","井"},{"wellbore","井眼"},{"project_name","项目名称"},{"project_group","项目组"},{"operator_name","施工单位"},{"engineer","工程师"},{"well_type","井型"},{"well_category","井别"},{"risk_level","风险级别"},{"change_reason","变更原因"},{"design_basis","设计依据"},{"completion_status","完井状态"},{"drilling_purpose","钻探目的"},{"location","地理位置"},{"structural_position","构造位置"},{"design_depth_m","设计测深（m）"},{"design_tvd_m","设计垂深（m）"},{"actual_depth_m","完井测深（m）"},{"well_bottom_north","井底纵坐标（m）"},{"well_bottom_east","井底横坐标（m）"},{"name","名称"},{"target_no","靶点编号"},{"md","测深（m）"},{"inclination","井斜角（°）"},{"azimuth","方位角（°）"},{"true_azimuth","真方位角（°）"},{"total_azimuth","总方位角（°）"},{"tvd","垂深（m）"},{"north","北坐标（m）"},{"east","东坐标（m）"},{"northing","原文投影北坐标（m）"},{"easting","原文投影东坐标（m）"},{"elevation","海拔高度（m）"},{"kelly_bushing_elevation_m","补心海拔（m）"},{"kelly_height","补心距（m）"},{"radius","靶区半径（m）"},{"radius_operator","半径限制"},{"coordinate_type","坐标值类型"},{"coordinate_system","坐标参考系"},{"north_reference","指北方向"},{"depth_datum","深度基准"},{"depth_datum_elevation_m","基准高程（m）"},{"magnetic_declination","磁偏角（°）"},{"meridian_convergence","子午线收敛角（°）"},{"closure_distance","水平位移（m）"},{"closure_azimuth","平移方位角（°）"},{"horizontal_length","投影位移（m）"},{"total_displacement","总位移（m）"},{"vertical_section","垂直剖面位移（m）"},{"apparent_horizontal_length","视平长（m）"},{"dogleg","狗腿度（°/30m）"},{"dogleg_angle","相邻测点夹角（°）"},{"curvature","轨迹曲率（rad/m）"},{"build_rate","造斜率（°/30m）"},{"turn_rate","转向率（°/30m）"},{"offset_north","南北位移（m）"},{"offset_east","东西位移（m）"},{"target_azimuth","靶向（°）"},{"vertical_offset","垂向偏差（m）"},{"tolerance","容差"},{"status","状态"},{"remark","说明"},{"timestamp","采集时间"},{"elapsed_time_s","相对时间（s）"},{"toolface","工具面角（°）"},{"rpm","转速（r/min）"},{"wob","钻压"},{"rop","机械钻速"},{"flow_rate","排量"},{"standpipe_pressure","立管压力（MPa）"},{"pressure","压力（MPa）"},{"temperature","温度（℃）"},{"gamma","伽马"},{"resistivity","电阻率"},{"magnetic_x","磁场X"},{"magnetic_y","磁场Y"},{"magnetic_z","磁场Z"},{"gravity_x","重力X"},{"gravity_y","重力Y"},{"gravity_z","重力Z"},{"total_gravity","总重力"},{"total_magnetic","总磁场"},{"shock","冲击"},{"vibration","振动"}};
    for(var item:names)LABELS.put(item[0],item[1]);
    LABELS.put("construction_status","施工状态");
    LABELS.put("shape","靶窗形状");
    LABELS.put("lateral_tolerance_m","横向允许偏差（m）");
    LABELS.put("vertical_tolerance_m","上下允许偏差（m）");
    String[][] extra={{"actual_tvd_m","实际井底垂深（m）"},{"formation","目的层位"},{"dip_angle","倾角（°）"},{"dip_direction","靶面方位角（°）"},{"geographic_coordinates","经纬度原文"},{"survey","测量记录"},{"tool_name","工具名称"},{"description","说明"},{"from_md","起始测深（m）"},{"to_md","终止测深（m）"},{"model","地磁模型"},{"sample_date","参考日期"},{"declination","磁偏角（°）"},{"field_strength","磁场强度（nT）"},{"principal","源主方案"},{"version","源报告版本"},{"effective_date","生效日期"},{"sigma_level","误差倍数"},{"highside_error","高边误差（m）"},{"highside_bias","高边偏差（m）"},{"lateral_error","侧向误差（m）"},{"lateral_bias","侧向偏差（m）"},{"vertical_error","垂向误差（m）"},{"vertical_bias","垂向偏差（m）"},{"bias_magnitude","偏差幅值（m）"},{"semi_major_error","长半轴误差（m）"},{"semi_minor_error","短半轴误差（m）"},{"ellipse_azimuth","误差椭圆方位角（°）"},{"lateral_direction","横向偏差原文"},{"longitudinal_direction","纵向偏差原文"},{"vertical_direction","上下偏差原文"},{"geometry","靶区尺寸"},{"vertices","靶区顶点"}};
    for(var item:extra)LABELS.put(item[0],item[1]);
    LABELS.put("survey_date","测斜日期");LABELS.put("serial_number","仪器编号");LABELS.put("tool_code","仪器型号 / 代码");
    String[][] reportNames={{"report_no","报告编号"},{"from_time","开始时间"},{"to_time","结束时间"},{"spud_date","开钻日期"},{"completion_date","完钻日期"},{"source_operator","运营方"},{"rig_name","钻机名称"},{"kickoff_md","造斜点测深（m）"},{"wellhead_elevation_m","井口海拔（m）"},{"water_depth_m","水深（m）"},{"summary_24h","当日作业摘要"},{"forecast_24h","次日作业计划"},{"phase","作业阶段"},{"activity_code","作业类型"},{"activity_state","作业状态"}};
    for(var item:reportNames)LABELS.put(item[0],item[1]);
    for(var item:new String[][]{{"torque","扭矩"},{"mud_density","钻井液密度"},{"viscosity","动力黏度"},{"plastic_viscosity","塑性黏度"},{"apparent_viscosity","表观黏度"}})LABELS.put(item[0],item[1]);
    for(var item:new String[][]{{"sample_date","取样日期"},{"sample_md","取样测深（m）"},{"sample_point","取样地点"},{"formation","层位"},{"temperature_c","出口温度（℃）"},{"funnel_viscosity_s","漏斗黏度（s）"},{"sand_content_pct","含砂量（%）"},{"ph","PH值"},{"shear_10s_pa","切力10秒（Pa）"},{"shear_10m_pa","切力10分钟（Pa）"},{"rheology_3rpm","3转读数"},{"rheology_6rpm","6转读数"},{"rheology_100rpm","100转读数"},{"rheology_200rpm","200转读数"},{"rheology_300rpm","300转读数"},{"rheology_600rpm","600转读数"},{"fluid_loss_ml","失水（mL）"},{"filter_cake_mm","泥饼（mm）"},{"plastic_viscosity_mpa_s","塑性黏度（mPa·s）"},{"friction_coefficient","摩擦系数"},{"date","日期"},{"hole_depth_md","测深（m）"},{"daily_footage_m","日进尺（m）"},{"bit_specification","钻头规范"},{"survey_md","测斜点测深（m）"},{"crew","值班干部"},{"work_summary","本日主要工作"},{"drilling_mode","钻进方式"},{"standpipe_pressure","立管压力（MPa）"}})LABELS.put(item[0],item[1]);
    LABELS.put("longitudinal_offset","纵向偏差（m）");LABELS.put("lateral_offset","横向偏差（m）");LABELS.put("offset","靶心距（m）");
    for(var item:new String[][]{{"toolface_deg","工具面角（°）"},{"drilling_speed","转速（r/min）"},{"formation_description","地层描述"},{"motor_type","螺杆类型"},{"motor_specification","规格（mm）"},{"motor_bend_angle","弯角（°）"},{"motor_model","螺杆型号"},{"motor_length_m","螺杆长度（m）"},{"zero_length_m","零长段距离（m）"},{"cleaning_status","清洗状态"},{"cleaning_note","清洗说明"}})LABELS.put(item[0],item[1]);
  }
  @GetMapping @RequiresPermissions("drilling:file:list")
  public Map<String,Object> view(@PathVariable Long wellGroupId,@PathVariable Long sourceId,
      @RequestParam(defaultValue="") String dataset,@RequestParam(defaultValue="1") int pageNum,@RequestParam(defaultValue="20") int pageSize){
    DrillingDataScope.current().requireAccess(wellGroupId);
    contents.ensure(sourceId);
    var sources=db.queryForList("SELECT metadata_json,diagnostics_json,parse_status FROM "+FileSql.SOURCES+" drilling_file_source WHERE "+FileSql.inGroup("drilling_file_source")+" AND source_id=?",wellGroupId,sourceId);
    if(sources.isEmpty())throw new IllegalArgumentException("来源文件不属于所选井组");
    var metadata=SourceRegistryController.obj(sources.get(0).get("metadata_json"));var tables=SourceRegistryController.obj(metadata.get("engineering_tables"));
    Map<String,List<Map<String,Object>>> groups=new LinkedHashMap<>();Map<String,String> titles=new LinkedHashMap<>();
    var basic=new LinkedHashMap<String,Object>(SourceRegistryController.obj(tables.get("basic")));
    var engineering=SourceRegistryController.obj(metadata.get("engineering"));
    for(String key:List.of("block","well_group","well","wellbore","project_name","project_group","operator_name","engineer","well_type","well_category","risk_level","change_reason","design_basis","completion_status","drilling_purpose","location","structural_position")){
      if(engineering.get(key)!=null&&!Objects.toString(engineering.get(key),"").isBlank())basic.put(key,engineering.get(key));
    }
    if(metadata.get("survey_date")!=null)basic.put("survey_date",metadata.get("survey_date"));
    var sourceTool=SourceRegistryController.obj(metadata.get("survey_tool"));
    for(var entry:Map.of("serial_number","serial_number","name","tool_name","code","tool_code").entrySet())
      if(sourceTool.get(entry.getKey())!=null)basic.put(entry.getValue(),sourceTool.get(entry.getKey()));
    add(groups,titles,"basic","基础数据",basic.isEmpty()?List.of():List.of(basic));
    for(String[] entry:new String[][]{{"targets","靶区数据"},{"design_nodes","设计轨道节点数据"},{"design_details","设计轨道详细数据"},{"survey","实际轨迹测斜数据"},{"target_points","实钻轨迹入靶数据"},{"formations","地层数据"},{"bha_runs","钻具组合"},{"stabilizers","稳定器"},{"motors","螺杆数据"},{"bits","钻头数据"},{"drilling_time","钻时数据"},{"mud_performance","日钻井液性能"},{"drilling_logs","钻井日志"},{"borehole_diameters","井径"},{"drilling_reports","钻井报表"},{"drilling_activities","作业记录"}}){
      if(tables.get(entry[0]) instanceof List<?> rows){
        var values=rows.stream().map(SourceRegistryController::obj).toList();
        if(Set.of("design_nodes","design_details","survey").contains(entry[0])){
          var reference=new LinkedHashMap<String,Object>(metadata);reference.putAll(SourceRegistryController.obj(SourceRegistryController.obj(tables.get("unit_metadata")).get(entry[0])));
          values=values.stream().map(row->EngineeringUnits.sourceRow(row,reference)).toList();
        }
        add(groups,titles,entry[0],entry[1],values);
      }
    }
    var extractions=SourceRegistrySupport.orderedRows(db.queryForList("SELECT extraction_id,payload_json FROM "+FileSql.CANDIDATES+" drilling_import_candidate WHERE source_id=?",sourceId),"extraction_id");
    var sections=SourceRegistrySupport.orderedRows(db.queryForList("SELECT s.section_order,s.semantic_type,s.title,s.payload_json FROM "+FileSql.SECTIONS+" s JOIN "+FileSql.MANIFEST+" p ON p.parse_id=s.parse_id WHERE p.source_id=? AND p.parse_id=(SELECT MAX(parse_id) FROM "+FileSql.MANIFEST+" drilling_import_manifest WHERE source_id=p.source_id) AND s.semantic_type IN ('TOOL_PROGRAM','MAGNETICS','UNCERTAINTY','PLANS','SURVEYS')",sourceId),"section_order");
    for(var section:sections){var block=SourceRegistryController.obj(section.get("payload_json"));if(block.get("records") instanceof List<?> records){String semantic=Objects.toString(section.get("semantic_type"));String title=Map.of("TOOL_PROGRAM","测斜工具分段","MAGNETICS","地磁参考","UNCERTAINTY","测点位置误差","PLANS","源设计方案目录","SURVEYS","源测斜记录目录").getOrDefault(semantic,"来源数据");Object bore=block.get("wellbore_name");if(bore!=null)title+=" · "+bore;add(groups,titles,"section:"+section.get("section_order"),title,records.stream().map(SourceRegistryController::obj).toList());}}
    for(var extraction:extractions){
      var payload=SourceRegistryController.obj(extraction.get("payload_json"));
      // The engineering node table and its extraction are the same parsed
      // dataset. Keep the dedicated node category without listing it twice.
      if("DESIGN".equals(payload.get("kind"))&&payload.get("locator")!=null&&groups.containsKey("design_nodes")&&Objects.equals(SourceRegistryController.obj(tables.get("locators")).get("design_nodes"),payload.get("locator")))continue;
      if(payload.get("rows") instanceof List<?> rows){
        if(!rows.isEmpty()&&"ACTUAL".equals(payload.get("kind"))){groups.remove("survey");titles.remove("survey");}
        if(!rows.isEmpty()&&"DESIGN".equals(payload.get("kind"))){groups.remove("design_details");titles.remove("design_details");}
        String key="trajectory:"+extraction.get("extraction_id");
        String title="DESIGN".equals(payload.get("kind"))?"设计轨道详细数据":"实际轨迹测斜数据";
        if(payload.get("locator")!=null&&"DESIGN".equals(payload.get("kind"))&&Objects.equals(SourceRegistryController.obj(tables.get("locators")).get("design_nodes"),payload.get("locator")))title="设计轨道节点数据";
        var reference=new LinkedHashMap<String,Object>(metadata);reference.putAll(SourceRegistryController.obj(payload.get("reference")));
        title=SourceImportPolicy.surveyLabel(reference,title);
        var displayPayload=new LinkedHashMap<String,Object>(payload);
        displayPayload.put("reference",reference);
        var displayRows="ACTUAL".equals(payload.get("kind"))?WellheadStation.displayRows(displayPayload,metadata):rows.stream().map(SourceRegistryController::obj).toList();
        add(groups,titles,key,title,displayRows.stream().map(row->EngineeringUnits.sourceRow(row,reference)).toList());
      }
    }
    var measurements=SourceRegistryController.obj(metadata.get("business_measurements"));
    if(measurements.get("records") instanceof List<?> records){List<Map<String,Object>> measured=new ArrayList<>();for(Object value:records){var row=SourceRegistryController.obj(value);var flat=new LinkedHashMap<String,Object>();for(String key:List.of("md","timestamp","observed_at"))if(row.get(key)!=null)flat.put(key,row.get(key));flat.putAll(SourceRegistryController.obj(row.get("values")));flat.put("_units",SourceRegistryController.obj(row.get("units")));flat.put("_source_units",SourceRegistryController.obj(row.get("source_units")));measured.add(EngineeringFieldNames.normalizeMeasurements(flat));}Set<String> trajectoryColumns=Set.of("md","timestamp","inclination","azimuth","tvd","north","east","northing","easting","offset_north","offset_east","horizontal_length","total_displacement","closure_distance","closure_azimuth","dogleg","dogleg_angle","curvature","build_rate","turn_rate","vertical_section","apparent_horizontal_length");
      // Survey geometry is already displayed in its canonical trajectory group.
      boolean hasParameters=measured.stream().anyMatch(row->row.keySet().stream().anyMatch(key->LABELS.containsKey(key)&&!trajectoryColumns.contains(key)));
      if(hasParameters){for(var row:measured)row.keySet().removeIf(key->trajectoryColumns.contains(key)&&!Set.of("md","timestamp").contains(key));}
      if(hasParameters||extractions.isEmpty()&&!groups.containsKey("survey"))add(groups,titles,"mwd",hasParameters?"钻井参数数据":"实际轨迹测斜数据",measured);}
    var unitPolicy=SourceRegistryController.obj(engineeringConfig==null?Map.of():engineeringConfig.defaults().get("quantityUnits"));
    double displayInterval=EngineeringUnits.interval(Map.of("quantityUnits",unitPolicy));
    String selected=groups.containsKey(dataset)?dataset:groups.keySet().stream().findFirst().orElse("");List<Map<String,Object>> rows=groups.getOrDefault(selected,List.of());
    pageSize=Math.max(1,Math.min(100,pageSize));pageNum=Math.max(1,pageNum);int from=(int)Math.min(rows.size(),(long)(pageNum-1)*pageSize),to=Math.min(rows.size(),from+pageSize);
    List<Map<String,Object>> catalogue=new ArrayList<>();for(String key:groups.keySet())catalogue.add(Map.of("key",key,"title",titles.get(key),"total",groups.get(key).size()));
    var tableFields=EngineeringTableSchema.fields(selected);
    Set<String> columns=new LinkedHashSet<>(tableFields.keySet());
    if(tableFields.isEmpty())for(String key:LABELS.keySet())if(rows.stream().anyMatch(row->row.containsKey(key)))columns.add(key);

    var columnMetadata=new ArrayList<Map<String,Object>>();
    for(String key:columns){
      if(!tableFields.isEmpty()){
        String label=tableFields.get(key),name=label.replaceAll("[（(].*?[）)]", "");
        var match=java.util.regex.Pattern.compile("[（(](.*?)[）)]").matcher(label);
        String unit=match.find()?match.group(1):"—";
        var sourceUnits=new TreeSet<String>();
        for(var row:rows){Object declared=SourceRegistryController.obj(row.get("_source_units")).get(key);if(declared!=null)sourceUnits.add(declared.toString());}
        columnMetadata.add(Map.of("key",key,"name",name,"label",label,"unit",unit,"sourceUnit",sourceUnits.isEmpty()?"见原件":String.join("、",sourceUnits)));
        continue;
      }
      String unit=QuantityUnitPolicy.dimension(key)==null?EngineeringUnits.unit(key,displayInterval):QuantityUnitPolicy.label(QuantityUnitPolicy.displayUnit(key,unitPolicy));var sourceUnits=new TreeSet<String>();var storedUnits=new TreeSet<String>();
      for(var row:rows){
        var stored=SourceRegistryController.obj(row.get("_units"));var source=SourceRegistryController.obj(row.get("_source_units"));
        if(stored.containsKey(key)&&row.get(key) instanceof Number)storedUnits.add(Objects.toString(stored.get(key),"").isBlank()?"未声明":stored.get(key).toString());
        if(source.get(key)!=null&&!source.get(key).toString().isBlank())sourceUnits.add(source.get(key).toString());
      }
      if(storedUnits.contains("未声明"))unit="未声明";
      else if(storedUnits.size()==1&&!EngineeringUnits.RATES.contains(key)&&"—".equals(unit))unit=storedUnits.first();
      else if(storedUnits.size()>1&&!EngineeringUnits.RATES.contains(key))unit="多种单位（按行查看）";
      if(!unit.equals("未声明")&&!unit.equals("多种单位（按行查看）"))for(var row:rows)if(row.get(key) instanceof Number)row.put(key,QuantityUnitPolicy.display(row.get(key),key,unitPolicy));
      String sourceUnit=sourceUnits.isEmpty()?"未声明":String.join("、",sourceUnits);
      String name="basic".equals(selected)&&"elevation".equals(key)?"地面海拔":EngineeringUnits.baseLabel(LABELS.get(key));
      columnMetadata.add(Map.of("key",key,"name",name,"label",name+("—".equals(unit)?"":"（"+unit+"）"),"unit",unit,"sourceUnit",sourceUnit.isBlank()?"未声明":sourceUnit));
    }
    Object rawDiagnostics=sources.get(0).get("diagnostics_json");
    List<?> diagnostics=rawDiagnostics instanceof List<?> list?list:JSON.parseArray(Objects.toString(rawDiagnostics,"[]"));
    if(diagnostics==null)diagnostics=List.of();
    return Map.of("diagnostics",diagnostics,"parseStatus",Objects.toString(sources.get(0).get("parse_status"),"PARSED"),"datasets",catalogue,"selected",selected,"columns",columnMetadata,"rows",rows.subList(from,to),"total",rows.size(),"pageNum",pageNum,"pageSize",pageSize,"editable",!"CONFIRMED".equalsIgnoreCase(Objects.toString(sources.get(0).get("status"),"")));
  }
  private static void add(Map<String,List<Map<String,Object>>> groups,Map<String,String> titles,String key,String title,List<Map<String,Object>> values){
    List<Map<String,Object>> rows=new ArrayList<>();int index=0;
    for(var value:values){
      var row=new LinkedHashMap<String,Object>();
      boolean equipment=EngineeringEquipmentData.GROUPS.contains(key);
      var normalized=equipment?EngineeringFieldNames.normalizeEngineering(key,value):EngineeringFieldNames.normalizeMeasurements(EngineeringFieldNames.normalize(value));
      var allowed=new LinkedHashSet<>(LABELS.keySet());
      if(equipment){allowed.addAll(EngineeringTableSchema.fields(key).keySet());allowed.addAll(List.of("components","data_role","source_values","source_locator","source_row","observation_date","_unit_issues","_unit_evidence","_unit_corrections","_conflicts","_merge_status"));}
      for(String column:allowed){
        Object item=normalized.get(column);
        if(item instanceof Number number&&!Double.isFinite(number.doubleValue()))continue;
        if(item!=null)row.put(column,item);
      }
      for(String extra:List.of("_units","_source_units","_source_coordinates"))if(normalized.get(extra)!=null)row.put(extra,normalized.get(extra));
      // Keep the index from the parser's original list. Display rows may be
      // filtered and sorted by MD, but edits must always address that source row.
      Object sourceIndex=value.get("_source_index"),wellhead=value.get("_is_wellhead");
      row.put("_source_index",sourceIndex instanceof Number?((Number)sourceIndex).intValue():index++);
      if(Boolean.TRUE.equals(wellhead))row.put("_is_wellhead",true);
      if(row.get("components") instanceof List<?> componentValues){var componentRows=new ArrayList<Map<String,Object>>();int componentIndex=0;for(Object component:componentValues){var componentRow=new LinkedHashMap<>(SourceRegistryController.obj(component));componentRow.put("_source_index",componentIndex++);componentRows.add(componentRow);}row.put("components",componentRows);}
      if(row.size()>1)rows.add(row);
    }
    if(rows.isEmpty())return;
    if(rows.stream().allMatch(row->row.get("md") instanceof Number))rows.sort(Comparator.comparingDouble(row->((Number)row.get("md")).doubleValue()));
    groups.put(key,rows);titles.put(key,title);
  }
  @PutMapping("/targets/{rowIndex}/name") @RequiresPermissions("drilling:well:survey:import") @Transactional
  public Map<String,Object> renameTarget(@PathVariable Long wellGroupId,@PathVariable Long sourceId,@PathVariable int rowIndex,@RequestBody Map<String,Object> body){
    DrillingDataScope.current().requireRole(wellGroupId,"OWNER","ENGINEER");
    var rows=db.queryForList("SELECT s.metadata_json,COALESCE(r.status,'PENDING') review_status FROM "+FileSql.SOURCES+" s LEFT JOIN "+FileSql.SOURCES+" r ON r.source_id=s.source_id WHERE s.source_id=? AND "+FileSql.inGroup("s")+" FOR UPDATE",sourceId,wellGroupId);
    if(rows.isEmpty())throw new IllegalArgumentException("来源文件不属于所选井组");
    if("CONFIRMED".equals(rows.get(0).get("review_status")))throw new IllegalArgumentException("文件已确认，请在正式靶区数据中修改");
    String name=Objects.toString(body.get("name"),"").trim();if(name.isBlank()||name.length()>128)throw new IllegalArgumentException("靶点名称不能为空，最多128字");
    var metadata=SourceRegistryController.obj(rows.get(0).get("metadata_json"));var tables=SourceRegistryController.obj(metadata.get("engineering_tables"));
    if(!(tables.get("targets") instanceof List<?> values)||rowIndex<0||rowIndex>=values.size())throw new IllegalArgumentException("靶区记录已变化，请刷新后修改");
    metadata.putIfAbsent("original_engineering_tables",JSON.parse(JSON.toJSONString(tables)));
    var targets=new ArrayList<Map<String,Object>>();for(Object value:values)targets.add(new LinkedHashMap<>(SourceRegistryController.obj(value)));
    var target=targets.get(rowIndex);String previous=Objects.toString(target.get("name"),"");target.putIfAbsent("source_target_name",previous);target.put("name",name);tables.put("targets",targets);metadata.put("engineering_tables",tables);
    FileRecordStore.metadata(db,sourceId,metadata);
    db.update("INSERT INTO drilling_operation_log(well_group_id,action,resource_type,resource_id,detail_json,user_id) VALUES(?,'REVIEW_TARGET_NAME','SOURCE',?,?,?)",wellGroupId,sourceId,JSON.toJSONString(Map.of("rowIndex",rowIndex,"previous",previous,"name",name)),ShiroUtils.getUserId());
    return Map.of("name",name,"sourceRowIndex",rowIndex);
  }

  @PutMapping("/rows/{dataset}/{rowIndex}") @RequiresPermissions("drilling:well:survey:import") @Transactional
  public Map<String,Object> updateParsedRow(@PathVariable Long wellGroupId,@PathVariable Long sourceId,
      @PathVariable String dataset,@PathVariable int rowIndex,@RequestBody Map<String,Object> body){
    return mutateParsedRow(wellGroupId,sourceId,dataset,rowIndex,body,false);
  }

  @DeleteMapping("/rows/{dataset}/{rowIndex}") @RequiresPermissions("drilling:well:survey:import") @Transactional
  public Map<String,Object> deleteParsedRow(@PathVariable Long wellGroupId,@PathVariable Long sourceId,
      @PathVariable String dataset,@PathVariable int rowIndex){
    return mutateParsedRow(wellGroupId,sourceId,dataset,rowIndex,Map.of(),true);
  }

  @SuppressWarnings("unchecked")
  private Map<String,Object> mutateParsedRow(Long wellGroupId,Long sourceId,String dataset,int rowIndex,
      Map<String,Object> changes,boolean delete){
    DrillingDataScope.current().requireRole(wellGroupId,"OWNER","ENGINEER");
    if(rowIndex<(-1)||dataset==null||dataset.length()>180||dataset.contains("..")||rowIndex==-1&&!dataset.startsWith("trajectory:"))throw new IllegalArgumentException("解析记录位置无效");
    var source=db.queryForList("SELECT s.source_id FROM "+FileSql.SOURCES+" s WHERE "+FileSql.inGroup("s")+" AND s.source_id=? AND s.status<>'CONFIRMED'",wellGroupId,sourceId);
    if(source.isEmpty())throw new IllegalArgumentException("仅允许修改未确认文件中的解析数据");
    var cache=db.queryForList("SELECT parse_result_json FROM drilling_file_parse_cache WHERE file_id=? AND expires_at>NOW() FOR UPDATE",sourceId);
    if(cache.isEmpty())throw new IllegalArgumentException("解析结果已过期，请重新打开文件");
    Map<String,Object> parsed=new LinkedHashMap<>(SourceRegistryController.obj(cache.get(0).get("parse_result_json")));
    Map<String,Object> metadata=new LinkedHashMap<>(SourceRegistryController.obj(parsed.get("metadata")));
    Map<String,Object> tables=new LinkedHashMap<>(SourceRegistryController.obj(metadata.get("engineering_tables")));
    boolean changed=mutateDatasetRow(wellGroupId,sourceId,dataset,rowIndex,changes,delete,parsed,metadata,tables);
    if(!changed)throw new IllegalArgumentException("解析记录已变化，请刷新后重试");
    metadata.put("engineering_tables",tables);parsed.put("metadata",metadata);
    db.update("UPDATE drilling_file_parse_cache SET parse_result_json=?,expires_at=DATE_ADD(NOW(),INTERVAL 30 MINUTE) WHERE file_id=?",JSON.toJSONString(parsed),sourceId);
    db.update("INSERT INTO drilling_operation_log(well_group_id,action,resource_type,resource_id,detail_json,user_id) VALUES(?,?,?,?,?,?)",
        wellGroupId,delete?"DELETE_PARSED_ROW":"UPDATE_PARSED_ROW","SOURCE",sourceId,
        JSON.toJSONString(Map.of("dataset",dataset,"rowIndex",rowIndex,"fields",delete?List.of():new ArrayList<>(changes.keySet()))),ShiroUtils.getUserId());
    return Map.of("dataset",dataset,"sourceRowIndex",rowIndex,"deleted",delete);
  }

  private boolean mutateDatasetRow(Long wellGroupId,Long sourceId,String dataset,int rowIndex,Map<String,Object> changes,boolean delete,
      Map<String,Object> parsed,Map<String,Object> metadata,Map<String,Object> tables){
    List<Map<String,Object>> rows=null;Map<String,Object> parent=null;String childKey=null;int index=rowIndex;
    if(dataset.startsWith("components:")){
      int parentIndex;try{parentIndex=Integer.parseInt(dataset.substring("components:".length()));}catch(NumberFormatException error){return false;}
      Object runsRaw=tables.get("bha_runs");if(!(runsRaw instanceof List<?> runs)||parentIndex<0||parentIndex>=runs.size())return false;
      var updatedRuns=mutableRows(runs);var run=updatedRuns.get(parentIndex);Object components=run.get("components");if(!(components instanceof List<?> values)||index>=values.size())return false;
      var componentRows=mutableRows(values);if(delete)componentRows.remove(index);else if(!updateFields(componentRows.get(index),changes,"components"))return false;
      run.put("components",componentRows);updatedRuns.set(parentIndex,run);tables.put("bha_runs",updatedRuns);return true;
    }
    if(dataset.startsWith("trajectory:")){
      long extraction;try{extraction=Long.parseLong(dataset.substring("trajectory:".length()));}catch(NumberFormatException error){return false;}
      long owner=extraction/100000L,ordinal=extraction%100000L-1;
      if(owner!=sourceId||ordinal<0)return false;
      Object raw=parsed.get("trajectories");if(!(raw instanceof List<?> trajectories)||ordinal>=trajectories.size())return false;
      parent=new LinkedHashMap<>(SourceRegistryController.obj(trajectories.get((int)ordinal)));childKey="rows";
      Object values=parent.get(childKey);if(!(values instanceof List<?> list))return false;
      Map<String,Object> sourceMetadata=SourceRegistryController.obj(parsed.get("metadata"));
      boolean supplementWellhead=WellheadStation.shouldSupplement(parent,sourceMetadata);
      if(rowIndex==-1){
        if(delete||!supplementWellhead)return false;
        WellheadStation.applyChanges(parent,changes,sourceMetadata);
        var updatedReference=SourceRegistryController.obj(parent.get("reference"));
        parent.put("reference",updatedReference);
        var updatedHead=new ArrayList<Object>();updatedHead.addAll(trajectories);updatedHead.set((int)ordinal,parent);parsed.put("trajectories",updatedHead);return true;
      }
      rows=mutableRows(list);index=rowIndex;if(index>=rows.size())return false;
      if(delete){if(supplementWellhead&&WellheadStation.isWellhead(rows.get(index)))return false;rows.remove(index);}
      else if(!updateFields(rows.get(index),changes,dataset))return false;
      if(!delete&&supplementWellhead&&WellheadStation.isWellhead(rows.get(index)))WellheadStation.syncFromRow(parent,rows.get(index),sourceMetadata);
      parent.put(childKey,rows);var updated=new ArrayList<Object>();updated.addAll(trajectories);updated.set((int)ordinal,parent);parsed.put("trajectories",updated);return true;
    }
    if("mwd".equals(dataset)){
      Map<String,Object> measurements=new LinkedHashMap<>(SourceRegistryController.obj(metadata.get("business_measurements")));
      Object raw=measurements.get("records");if(!(raw instanceof List<?> list)||index>=list.size())return false;
      var records=mutableRows(list);var row=records.get(index);
      if(delete)records.remove(index);else{
        Map<String,Object> values=new LinkedHashMap<>(SourceRegistryController.obj(row.get("values")));
        for(var entry:changes.entrySet()){
          String key=entry.getKey();if(!editableKey(key,dataset))return false;
          if(Set.of("md","timestamp","observed_at").contains(key)){if(entry.getValue()==null)row.remove(key);else row.put(key,entry.getValue());}
          else if(entry.getValue()==null)values.remove(key);else values.put(key,entry.getValue());
        }
        row.put("values",values);records.set(index,row);
      }
      measurements.put("records",records);metadata.put("business_measurements",measurements);return true;
    }
    if(dataset.startsWith("section:")){
      int sectionNo;try{sectionNo=Integer.parseInt(dataset.substring("section:".length()));}catch(NumberFormatException error){return false;}
      var sectionRows=SourceRegistrySupport.orderedRows(db.queryForList("SELECT s.section_order,s.locator FROM "+FileSql.SECTIONS+" s JOIN "+FileSql.MANIFEST+" p ON p.parse_id=s.parse_id WHERE p.source_id=? AND p.parse_id=(SELECT MAX(parse_id) FROM "+FileSql.MANIFEST+" WHERE source_id=?) AND s.semantic_type IN ('TOOL_PROGRAM','MAGNETICS','UNCERTAINTY','PLANS','SURVEYS')",sourceId,sourceId),"section_order");
      var selectedSection=sectionRows.stream().filter(section->section.get("section_order") instanceof Number value&&value.intValue()==sectionNo).findFirst().orElse(null);
      if(selectedSection==null)return false;String locator=Objects.toString(selectedSection.get("locator"),"");
      Object documentValue=parsed.get("document");Map<String,Object> document=new LinkedHashMap<>(SourceRegistryController.obj(documentValue));
      if(!(document.get("blocks") instanceof List<?> blocks))return false;
      int blockIndex=-1;Map<String,Object> block=null;for(int i=0;i<blocks.size();i++){var candidate=SourceRegistryController.obj(blocks.get(i));if(Objects.equals(candidate.get("locator"),locator)){blockIndex=i;block=candidate;break;}}
      if(blockIndex<0||!(block.get("records") instanceof List<?> list))return false;rows=mutableRows(list);
      if(index>=rows.size())return false;if(delete)rows.remove(index);else if(!updateFields(rows.get(index),changes,dataset))return false;
      block.put("records",rows);var updated=new ArrayList<Object>();updated.addAll(blocks);updated.set(blockIndex,block);document.put("blocks",updated);parsed.put("document",document);return true;
    }
    Object raw=tables.get(dataset);
    if("basic".equals(dataset)&&raw instanceof Map<?,?> map){var value=new LinkedHashMap<String,Object>((Map<String,Object>)map);if(index!=0)return false;if(delete)tables.remove(dataset);else if(!updateFields(value,changes,dataset))return false;else tables.put(dataset,value);return true;}
    if(!(raw instanceof List<?> list))return false;rows=mutableRows(list);if(index>=rows.size())return false;
    if(delete)rows.remove(index);else if(!updateFields(rows.get(index),changes,dataset))return false;
    tables.put(dataset,rows);return true;
  }

  private static List<Map<String,Object>> mutableRows(List<?> values){var rows=new ArrayList<Map<String,Object>>();for(Object value:values)rows.add(new LinkedHashMap<>(SourceRegistryController.obj(value)));return rows;}
  private static boolean updateFields(Map<String,Object> row,Map<String,Object> changes,String dataset){
    if(changes.isEmpty())return false;
    for(var entry:changes.entrySet()){
      String key=entry.getKey();if(!editableKey(key,dataset))return false;
      Object value=entry.getValue();if(value instanceof Map<?,?>||value instanceof List<?>||value instanceof String text&&text.length()>2000)return false;
      if(value==null)row.remove(key);else row.put(key,value);
    }
    return true;
  }
  private static boolean editableKey(String key,String dataset){
    if(key==null||key.startsWith("_")||Set.of("source_id","source_row","source_locator","data_role","components").contains(key))return false;
    return LABELS.containsKey(key)||EngineeringTableSchema.fields(dataset).containsKey(key);
  }
}
