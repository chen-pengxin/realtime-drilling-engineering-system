package com.ruoyi.web.controller.drilling;

import com.ruoyi.framework.security.DrillingDataScope;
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
  private static final Map<String,String> LABELS=new LinkedHashMap<>();
  static {
    String[][] names={{"block","区块"},{"field","井场"},{"site","井场"},{"well","井"},{"wellbore","井眼"},{"project_name","项目名称"},{"project_group","项目组"},{"operator_name","施工单位"},{"engineer","工程师"},{"well_type","井型"},{"well_category","井别"},{"well_group","井组"},{"risk_level","风险级别"},{"change_reason","变更原因"},{"design_basis","设计依据"},{"completion_status","完井状态"},{"drilling_purpose","钻探目的"},{"location","地理位置"},{"structural_position","构造位置"},{"design_depth_m","设计井深（m）"},{"design_tvd_m","设计垂深（m）"},{"actual_depth_m","完井井深（m）"},{"well_bottom_north","井底纵坐标（m）"},{"well_bottom_east","井底横坐标（m）"},{"name","名称"},{"target_no","靶点编号"},{"md","井深（m）"},{"inclination","井斜（°）"},{"azimuth","方位（°）"},{"true_azimuth","真方位（°）"},{"total_azimuth","总方位（°）"},{"tvd","垂深（m）"},{"north","北坐标（m）"},{"east","东坐标（m）"},{"northing","北坐标（m）"},{"easting","东坐标（m）"},{"elevation","海拔高度（m）"},{"kelly_bushing_elevation_m","补心海拔（m）"},{"kelly_height","补心距（m）"},{"radius","靶区半径（m）"},{"radius_operator","半径限制"},{"coordinate_type","坐标类型"},{"coordinate_system","大地坐标系"},{"north_reference","指北方向"},{"depth_datum","深度基准"},{"depth_datum_elevation_m","基准高程（m）"},{"magnetic_declination","磁偏角（°）"},{"meridian_convergence","子午线收敛角（°）"},{"closure_distance","闭合距（m）"},{"closure_azimuth","闭合方位（°）"},{"horizontal_length","投影位移（m）"},{"total_displacement","总位移（m）"},{"vertical_section","垂直剖面位移（m）"},{"apparent_horizontal_length","视平长（m）"},{"dogleg","井眼曲率（°/30m）"},{"dls","井眼曲率（°/30m）"},{"build_rate","造斜率（°/30m）"},{"turn_rate","转向率（°/30m）"},{"offset_north","南北位移（m）"},{"offset_east","东西位移（m）"},{"target_azimuth","靶向（°）"},{"vertical_offset","垂向偏差（m）"},{"tolerance","容差"},{"status","状态"},{"remark","说明"},{"observed_at","观测时间"},{"elapsed_time_s","相对时间（s）"},{"toolface","工具面（°）"},{"toolface_deg","工具面（°）"},{"rpm","转速（r/min）"},{"wob","钻压"},{"rop","机械钻速"},{"flow_rate","流量"},{"standpipe_pressure","立管压力（MPa）"},{"pressure","压力（MPa）"},{"temperature","温度（℃）"},{"gamma","伽马"},{"resistivity","电阻率"},{"magnetic_x","磁场X"},{"magnetic_y","磁场Y"},{"magnetic_z","磁场Z"},{"gravity_x","重力X"},{"gravity_y","重力Y"},{"gravity_z","重力Z"},{"shock","冲击"},{"vibration","振动"}};
    for(var item:names)LABELS.put(item[0],item[1]);
  }
  @GetMapping @RequiresPermissions("drilling:file:list")
  public Map<String,Object> view(@PathVariable Long fieldId,@PathVariable Long sourceId,
      @RequestParam(defaultValue="") String dataset,@RequestParam(defaultValue="1") int pageNum,@RequestParam(defaultValue="20") int pageSize){
    DrillingDataScope.current().requireAccess(fieldId);
    var sources=db.queryForList("SELECT metadata_json FROM drilling_source_document WHERE field_id=? AND source_id=?",fieldId,sourceId);
    if(sources.isEmpty())throw new IllegalArgumentException("来源文件不属于所选井场");
    var metadata=SourceRegistryController.obj(sources.get(0).get("metadata_json"));var tables=SourceRegistryController.obj(metadata.get("engineering_tables"));
    Map<String,List<Map<String,Object>>> groups=new LinkedHashMap<>();Map<String,String> titles=new LinkedHashMap<>();
    var basic=new LinkedHashMap<String,Object>(SourceRegistryController.obj(tables.get("basic")));
    var engineering=SourceRegistryController.obj(metadata.get("engineering"));
    for(String key:List.of("block","field","site","well","wellbore","project_name","project_group","operator_name","engineer","well_type","well_category","well_group","risk_level","change_reason","design_basis","completion_status","drilling_purpose","location","structural_position")){
      if("site".equals(key)&&"WELL_GROUP".equals(Objects.toString(engineering.get("site_kind"),"")))continue;
      if(engineering.get(key)!=null)basic.put(key,engineering.get(key));
    }
    add(groups,titles,"basic","基础数据",basic.isEmpty()?List.of():List.of(basic));
    for(String[] entry:new String[][]{{"targets","靶区数据"},{"design_nodes","设计轨道节点数据"},{"design_details","设计轨道详细数据"},{"survey","实际轨迹测斜数据"},{"target_points","实钻轨迹入靶数据"}}){
      if(tables.get(entry[0]) instanceof List<?> rows)add(groups,titles,entry[0],entry[1],rows.stream().map(SourceRegistryController::obj).toList());
    }
    var extractions=db.queryForList("SELECT extraction_id,payload_json FROM drilling_source_extraction WHERE source_id=? ORDER BY extraction_id",sourceId);
    if(!extractions.isEmpty()){groups.remove("survey");groups.remove("design_details");}
    for(var extraction:extractions){
      var payload=SourceRegistryController.obj(extraction.get("payload_json"));
      // The engineering node table and its extraction are the same parsed
      // dataset. Keep the dedicated node category without listing it twice.
      if(groups.containsKey("design_nodes")&&Objects.equals(SourceRegistryController.obj(tables.get("locators")).get("design_nodes"),payload.get("locator")))continue;
      if(payload.get("rows") instanceof List<?> rows){String key="trajectory:"+extraction.get("extraction_id");add(groups,titles,key,("DESIGN".equals(payload.get("kind"))?"设计轨迹":"实测轨迹")+" · "+Objects.toString(payload.get("label"),"测点数据"),rows.stream().map(SourceRegistryController::obj).toList());}
    }
    var measurements=SourceRegistryController.obj(metadata.get("business_measurements"));
    if(measurements.get("records") instanceof List<?> records){List<Map<String,Object>> measured=new ArrayList<>();for(Object value:records){var row=SourceRegistryController.obj(value);var flat=new LinkedHashMap<String,Object>();for(String key:List.of("md","observed_at"))if(row.get(key)!=null)flat.put(key,row.get(key));flat.putAll(SourceRegistryController.obj(row.get("values")));measured.add(flat);}add(groups,titles,"mwd","随钻测量数据",measured);}
    String selected=groups.containsKey(dataset)?dataset:groups.keySet().stream().findFirst().orElse("");List<Map<String,Object>> rows=groups.getOrDefault(selected,List.of());
    pageSize=Math.max(1,Math.min(100,pageSize));pageNum=Math.max(1,pageNum);int from=(int)Math.min(rows.size(),(long)(pageNum-1)*pageSize),to=Math.min(rows.size(),from+pageSize);
    List<Map<String,Object>> catalogue=new ArrayList<>();for(String key:groups.keySet())catalogue.add(Map.of("key",key,"title",titles.get(key),"total",groups.get(key).size()));
    Set<String> columns=new LinkedHashSet<>();for(String key:LABELS.keySet())if(rows.stream().anyMatch(row->row.containsKey(key)))columns.add(key);
    return Map.of("datasets",catalogue,"selected",selected,"columns",columns.stream().map(key->Map.of("key",key,"label","basic".equals(selected)&&"elevation".equals(key)?"地面海拔（m）":LABELS.get(key))).toList(),"rows",rows.subList(from,to),"total",rows.size(),"pageNum",pageNum,"pageSize",pageSize);
  }
  private static void add(Map<String,List<Map<String,Object>>> groups,Map<String,String> titles,String key,String title,List<Map<String,Object>> values){
    List<Map<String,Object>> rows=new ArrayList<>();for(var value:values){var row=new LinkedHashMap<String,Object>();for(String column:LABELS.keySet()){Object item=value.get(column);if(item instanceof Number number&&!Double.isFinite(number.doubleValue()))continue;if(item!=null)row.put(column,item);}if(!row.isEmpty())rows.add(row);}
    if(rows.isEmpty())return;
    if(rows.stream().allMatch(row->row.get("md") instanceof Number))rows.sort(Comparator.comparingDouble(row->((Number)row.get("md")).doubleValue()));
    groups.put(key,rows);titles.put(key,title);
  }
}
