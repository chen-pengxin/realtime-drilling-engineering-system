package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import com.alibaba.fastjson.JSON;
import com.ruoyi.common.utils.spring.SpringUtils;
import com.ruoyi.framework.security.DrillingDataScope;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.support.DefaultListableBeanFactory;
import org.springframework.jdbc.core.JdbcTemplate;

/** Exercise the parsed-data API without a connection to any business database. */
class SourceParsedDataControllerTest {
  @Test void imageReferenceFieldsReachParsedBasicColumnsWithoutWrites() throws Exception {
    withScope(() -> {
      String metadata=JSON.toJSONString(Map.of("survey_date","2025-05-14","survey_tool",Map.of("serial_number","012"),"engineering_tables",Map.of("basic",Map.of("magnetic_declination",-4.1))));
      var jdbc=new JdbcTemplate(){
        @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
          if(sql.contains("SELECT metadata_json"))return List.of(Map.of("metadata_json",metadata,"diagnostics_json","[]","parse_status","REVIEW_REQUIRED"));
          if(sql.contains("drilling_import_candidate")||sql.contains("SELECT s.section_order"))return List.of();
          throw new AssertionError(sql);
        }
        @Override public int update(String sql,Object... args){throw new AssertionError("查看不能写入数据");}
      };
      var controller=new SourceParsedDataController(new SourceRegistrySupport(jdbc),new SourceContentService(new SourceRegistrySupport(jdbc)){@Override public void ensure(Long source){}});
      var result=controller.view(1L,2L,"basic",1,20);
      assertEquals("仪器编号",label(result,"serial_number"));
      assertEquals("测斜日期",label(result,"survey_date"));
      assertEquals("012",rows(result).get(0).get("serial_number"));
      assertEquals("2025-05-14",rows(result).get(0).get("survey_date"));
      assertEquals(-4.1,((Number)rows(result).get(0).get("magnetic_declination")).doubleValue());
    });
  }

  @Test void elevationsAndTargetLimitsReachTheirOwnColumns() throws Exception {
    withScope(() -> {
      var controller = controller();
      var basic = controller.view(1L, 2L, "basic", 1, 20);
      assertEquals("地面海拔（m）", label(basic, "elevation"));
      assertEquals("补心海拔（m）", label(basic, "kelly_bushing_elevation_m"));
      var row = rows(basic).get(0);
      assertEquals(1470.5, ((Number) row.get("elevation")).doubleValue());
      assertEquals(1478.5, ((Number) row.get("kelly_bushing_elevation_m")).doubleValue());
      assertFalse(row.containsKey("kelly_height"));
      assertEquals(3916.0, ((Number) row.get("design_tvd_m")).doubleValue());
      var targets = controller.view(1L, 2L, "targets", 1, 20);
      assertEquals("海拔高度（m）", label(targets, "elevation"));
      assertEquals(-2288.5, ((Number) rows(targets).get(0).get("elevation")).doubleValue());
      assertEquals("≤", rows(targets).get(0).get("radius_operator"));
      assertEquals(50.0, ((Number) rows(targets).get(0).get("radius")).doubleValue());
    });
  }

  @Test void nodeRowsKeepStationNamesAndPageInMeasuredDepthOrder() throws Exception {
    withScope(() -> {
      var result = controller().view(1L, 2L, "design_nodes", 2, 1);
      assertEquals(3, result.get("total"));
      assertEquals(460.0, ((Number) rows(result).get(0).get("md")).doubleValue());
      assertEquals("调整完", rows(result).get(0).get("remark"));
      assertEquals(2, rows(result).get(0).get("_source_index"));
      var groups = (List<?>) result.get("datasets");
      assertEquals(1, groups.stream().filter(item -> "design_nodes".equals(((Map<?, ?>) item).get("key"))).count());
      assertTrue(groups.stream().noneMatch(item -> ((Map<?, ?>) item).get("key").toString().startsWith("trajectory:")));
    });
  }

  @Test void fullTrajectoryPayloadsKeepOrderAndPaginationWithoutDatabaseJsonSorting() throws Exception {
    var stations = new ArrayList<Map<String,Object>>();
    for(int i=3000;i>=0;i--)stations.add(Map.of("md",i,"inclination",35.0,"azimuth",80.0,"remark","模拟实钻测点"));
    String large = JSON.toJSONString(Map.of("kind","ACTUAL","rows",stations));
    withScope(() -> {
      var jdbc = new JdbcTemplate() {
        @Override public List<Map<String,Object>> queryForList(String sql,Object... args) {
          if(sql.contains("SELECT metadata_json"))return List.of(Map.of("metadata_json","{}"));
          if(sql.contains("drilling_import_candidate")) {
            assertFalse(sql.toUpperCase(Locale.ROOT).contains("ORDER BY"),"大JSON不得进入数据库排序");
            return List.of(Map.of("extraction_id",20L,"payload_json",large),Map.of("extraction_id",3L,"payload_json",JSON.toJSONString(Map.of("kind","DESIGN","rows",List.of(Map.of("md",0))))));
          }
          if(sql.contains("SELECT s.section_order")) {
            assertFalse(sql.toUpperCase(Locale.ROOT).contains("ORDER BY"));
            return List.of();
          }
          throw new AssertionError("Unexpected query: "+sql);
        }
        @Override public int update(String sql,Object... args){throw new AssertionError("查看不能写入数据");}
      };
      var result = new SourceParsedDataController(new SourceRegistrySupport(jdbc),new SourceContentService(new SourceRegistrySupport(jdbc)){@Override public void ensure(Long source){}}).view(1L,2L,"trajectory:20",2,2);
      assertEquals(3001,result.get("total"));
      assertEquals(List.of("trajectory:3","trajectory:20"),((List<?>)result.get("datasets")).stream().map(SourceRegistryController::obj).map(row->row.get("key")).toList());
      assertEquals(List.of(2,3),rows(result).stream().map(row->((Number)row.get("md")).intValue()).toList());
    });
  }

  @Test void actualTrajectoryAddsEditableWellheadAsFirstRowAndFillsMissingValues() throws Exception {
    withScope(()->{
      var sourceRows=List.of(Map.of("md",120,"inclination",12,"azimuth",70),Map.of("md",240,"inclination",18,"azimuth",75));
      var payload=Map.of("kind","ACTUAL","rows",sourceRows,"reference",Map.of());
      var jdbc=new JdbcTemplate(){@Override public List<Map<String,Object>> queryForList(String sql,Object... args){
        if(sql.contains("SELECT metadata_json"))return List.of(Map.of("metadata_json","{}"));
        if(sql.contains("SELECT extraction_id"))return List.of(Map.of("extraction_id",200001L,"payload_json",JSON.toJSONString(payload)));
        if(sql.contains("SELECT s.section_order"))return List.of();throw new AssertionError(sql);
      }};
      var result=new SourceParsedDataController(new SourceRegistrySupport(jdbc),new SourceContentService(new SourceRegistrySupport(jdbc)){@Override public void ensure(Long source){}}).view(1L,2L,"trajectory:200001",1,20);
      var displayed=rows(result);
      assertEquals(3,result.get("total"));
      assertEquals(0,((Number)displayed.get(0).get("md")).doubleValue());
      assertEquals("井口",displayed.get(0).get("remark"));
      assertEquals(true,displayed.get(0).get("_is_wellhead"));
      assertEquals(-1,displayed.get(0).get("_source_index"));
      for(String field:WellheadStation.FIELDS)assertEquals(0,((Number)displayed.get(0).get(field)).doubleValue(),field);
      assertEquals(0,((Number)displayed.get(1).get("_source_index")).intValue());
      for(String field:WellheadStation.FIELDS)assertTrue(((List<?>)result.get("columns")).stream().map(SourceRegistryController::obj).anyMatch(c->field.equals(c.get("key"))),field);
    });
  }

  @Test void parsingCacheSkipsWellheadNormalizationForExcludedMainBore() {
    String[] savedTrajectories={null};
    var jdbc=new JdbcTemplate(){
      @Override public List<Map<String,Object>> queryForList(String sql,Object... args){return List.of(Map.of("file_id",args[0]));}
      @Override public int update(String sql,Object... args){
        if(sql.contains("JSON_SET(parse_result_json")){savedTrajectories[0]=args[1].toString();return 1;}
        return 1;
      }
    };
    var payload=Map.of("kind","ACTUAL","rows",List.of(Map.of("md",120,"inclination",12,"azimuth",70)),"reference",Map.of());
    var metadata=Map.of("import_scope_path","下步规划模拟区块 / 临时节点 / 下步规划参考算例 / 参考井组 / 下步规划参考井 / 主井眼");
    new SourceContentService(new SourceRegistrySupport(jdbc)).save(2L,null,Map.of("metadata",metadata,"trajectories",List.of(payload)));
    assertNotNull(savedTrajectories[0]);
    var cached=SourceRegistryController.obj(JSON.parseArray(savedTrajectories[0]).get(0));
    assertEquals(1,((List<?>)cached.get("rows")).size());
    assertFalse(SourceRegistryController.obj(cached.get("reference")).containsKey("wellhead_station"));
  }

  @Test void excludedReferenceMainBoreDoesNotReceiveSyntheticWellhead() throws Exception {
    withScope(()->{
      var sourceRows=List.of(Map.of("md",120,"inclination",12,"azimuth",70));
      var payload=Map.of("kind","ACTUAL","rows",sourceRows,"reference",Map.of());
      String metadata=JSON.toJSONString(Map.of("import_scope_path","下步规划模拟区块 / 临时节点 / 下步规划参考算例 / 参考井组 / 下步规划参考井 / 主井眼"));
      var jdbc=new JdbcTemplate(){@Override public List<Map<String,Object>> queryForList(String sql,Object... args){
        if(sql.contains("SELECT metadata_json"))return List.of(Map.of("metadata_json",metadata));
        if(sql.contains("SELECT extraction_id"))return List.of(Map.of("extraction_id",200001L,"payload_json",JSON.toJSONString(payload)));
        if(sql.contains("SELECT s.section_order"))return List.of();throw new AssertionError(sql);
      }};
      var result=new SourceParsedDataController(new SourceRegistrySupport(jdbc),new SourceContentService(new SourceRegistrySupport(jdbc)){@Override public void ensure(Long source){}}).view(1L,2L,"trajectory:200001",1,20);
      assertEquals(1,result.get("total"));
      assertEquals(120,((Number)rows(result).get(0).get("md")).doubleValue());
      assertFalse(rows(result).get(0).containsKey("_is_wellhead"));
    });
  }

  @Test void excludedScopeRejectsVirtualWellheadEditButLeavesRealZeroMdRowEditable() throws Exception {
    var zeroMd=Map.of("md",0,"inclination",0,"azimuth",0,"tvd",0,"north",2,"east",3);
    var trajectory=new LinkedHashMap<String,Object>(Map.of("kind","ACTUAL","rows",new ArrayList<>(List.of(zeroMd,Map.of("md",100,"inclination",10,"azimuth",20))),"reference",Map.of()));
    var parsed=new LinkedHashMap<String,Object>();parsed.put("trajectories",new ArrayList<>(List.of(trajectory)));
    parsed.put("metadata",Map.of("import_scope_path","下步规划模拟区块 / 临时节点 / 下步规划参考算例 / 参考井组 / 下步规划参考井 / 主井眼"));
    var method=SourceParsedDataController.class.getDeclaredMethod("mutateDatasetRow",Long.class,Long.class,String.class,int.class,Map.class,boolean.class,Map.class,Map.class,Map.class);
    method.setAccessible(true);
    assertEquals(false,method.invoke(controller(),1L,2L,"trajectory:200001",-1,Map.of("north",45),false,parsed,new LinkedHashMap<>(),new LinkedHashMap<>()));
    assertEquals(true,method.invoke(controller(),1L,2L,"trajectory:200001",0,Map.of("north",45),false,parsed,new LinkedHashMap<>(),new LinkedHashMap<>()));
    var updated=SourceRegistryController.obj(((List<?>)parsed.get("trajectories")).get(0));
    assertEquals(45,((Number)SourceRegistryController.obj(((List<?>)updated.get("rows")).get(0)).get("north")).doubleValue());
  }

  @Test void editingSyntheticWellheadUpdatesReferenceAndLeavesMeasuredRowsAlone() throws Exception {
    var sourceRows=List.of(Map.of("md",120,"inclination",12,"azimuth",70));
    var trajectory=new LinkedHashMap<String,Object>(Map.of("kind","ACTUAL","rows",sourceRows,"reference",Map.of()));
    var parsed=new LinkedHashMap<String,Object>();parsed.put("trajectories",new ArrayList<>(List.of(trajectory)));
    var controller=controller();
    var method=SourceParsedDataController.class.getDeclaredMethod("mutateDatasetRow",Long.class,Long.class,String.class,int.class,Map.class,boolean.class,Map.class,Map.class,Map.class);
    method.setAccessible(true);
    assertEquals(true,method.invoke(controller,1L,2L,"trajectory:200001",-1,Map.of("north",45,"east",-12,"md",0),false,parsed,new LinkedHashMap<>(),new LinkedHashMap<>()));
    var updated=SourceRegistryController.obj(((List<?>)parsed.get("trajectories")).get(0));
    assertEquals(sourceRows,updated.get("rows"));
    var wellhead=SourceRegistryController.obj(SourceRegistryController.obj(updated.get("reference")).get("wellhead_station"));
    assertEquals(45,((Number)wellhead.get("north")).doubleValue());assertEquals(-12,((Number)wellhead.get("east")).doubleValue());
    assertEquals(0,((Number)wellhead.get("md")).doubleValue());
  }

  @Test void emptyActualTrajectoryStillShowsZeroedWellhead() {
    var payload=new LinkedHashMap<String,Object>();payload.put("kind","ACTUAL");payload.put("rows",List.of());payload.put("reference",Map.of());
    var displayed=WellheadStation.displayRows(payload,Map.of());
    assertEquals(1,displayed.size());assertTrue(WellheadStation.isWellhead(displayed.get(0)));
    for(String field:WellheadStation.FIELDS)assertEquals(0,((Number)displayed.get(0).get(field)).doubleValue(),field);
  }

  @Test void existingMdZeroStationAwayFromFirstCanBeEditedButCannotBeDeleted() throws Exception {
    var rows=new ArrayList<Map<String,Object>>(List.of(Map.of("md",30,"inclination",3,"azimuth",40),Map.of("md",0,"inclination",0,"azimuth",0,"tvd",0,"north",2,"east",3)));
    var trajectory=new LinkedHashMap<String,Object>(Map.of("kind","ACTUAL","rows",rows,"reference",Map.of()));
    var parsed=new LinkedHashMap<String,Object>();parsed.put("trajectories",new ArrayList<>(List.of(trajectory)));parsed.put("metadata",Map.of());
    var method=SourceParsedDataController.class.getDeclaredMethod("mutateDatasetRow",Long.class,Long.class,String.class,int.class,Map.class,boolean.class,Map.class,Map.class,Map.class);
    method.setAccessible(true);
    assertEquals(true,method.invoke(controller(),1L,2L,"trajectory:200001",1,Map.of("north",45),false,parsed,new LinkedHashMap<>(),new LinkedHashMap<>()));
    assertEquals(false,method.invoke(controller(),1L,2L,"trajectory:200001",1,Map.of(),true,parsed,new LinkedHashMap<>(),new LinkedHashMap<>()));
    var updated=SourceRegistryController.obj(((List<?>)parsed.get("trajectories")).get(0));
    assertEquals(2,((List<?>)updated.get("rows")).size());
    assertEquals(45,((Number)SourceRegistryController.obj(((List<?>)updated.get("rows")).get(1)).get("north")).doubleValue());
    assertEquals(45,((Number)SourceRegistryController.obj(SourceRegistryController.obj(updated.get("reference")).get("wellhead_station")).get("north")).doubleValue());
  }

  @Test void existingMdZeroStationIsMovedToFirstAndReusedWithoutDuplication() {
    var payload=new LinkedHashMap<String,Object>();payload.put("kind","ACTUAL");
    payload.put("rows",List.of(Map.of("md",30,"inclination",3,"azimuth",40),Map.of("md",0,"inclination",0,"azimuth",0,"tvd",0)));
    payload.put("reference",Map.of("wellhead_station",Map.of("md",0,"inclination",0,"azimuth",0,"north",9,"east",8,"tvd",0)));
    var displayed=WellheadStation.displayRows(payload,Map.of());
    assertEquals(2,displayed.size());assertEquals(0,((Number)displayed.get(0).get("md")).doubleValue());
    assertEquals(1,((Number)displayed.get(0).get("_source_index")).intValue());
    assertEquals(9,((Number)displayed.get(0).get("north")).doubleValue());
    assertEquals(30,((Number)displayed.get(1).get("md")).doubleValue());
  }

  @Test void storageErrorsDoNotExposeSqlOrConnectionDetails() {
    var error = new org.springframework.jdbc.UncategorizedSQLException("read","SELECT payload_json FROM private_table",new java.sql.SQLException("Out of sort memory","HY001",1038));
    var response = controller().storageError(error);
    assertEquals(503,response.getStatusCode().value());
    assertEquals("解析资料读取失败，请稍后重试",response.getBody().get("msg"));
    assertFalse(response.getBody().toString().contains("SELECT"));
  }

  @Test void drillingReportsHaveTheirOwnGroupsAndRetainBothElevationMeanings() throws Exception {
    withScope(() -> {
      String metadata=JSON.toJSONString(Map.of("engineering",Map.of("well","15/9-F-9 A","wellbore","15/9-F-9 A"),"engineering_tables",Map.of("basic",Map.of("kelly_bushing_elevation_m",54.9,"wellhead_elevation_m",20.9),"drilling_reports",List.of(Map.of("report_no","4","well","15/9-F-9 A","summary_24h","作业摘要提及F-15 D","operator_name","Maersk Drilling")),"drilling_activities",List.of(Map.of("from_time","2016-10-16T15:45:00+02:00","remark","作业记录")))));
      var jdbc=new JdbcTemplate(){
        @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
          if(sql.contains("SELECT metadata_json"))return List.of(Map.of("metadata_json",metadata,"diagnostics_json","[]","parse_status","PARSED"));
          if(sql.contains("drilling_import_candidate")||sql.contains("SELECT s.section_order"))return List.of();
          throw new AssertionError(sql);
        }
      };
      var controller=new SourceParsedDataController(new SourceRegistrySupport(jdbc),new SourceContentService(new SourceRegistrySupport(jdbc)){@Override public void ensure(Long source){}});
      var basic=controller.view(1L,2L,"basic",1,20);
      assertEquals("井口海拔（m）",label(basic,"wellhead_elevation_m"));
      assertEquals(54.9,((Number)rows(basic).get(0).get("kelly_bushing_elevation_m")).doubleValue());
      var report=controller.view(1L,2L,"drilling_reports",1,20);
      assertEquals(1,report.get("total"));assertEquals("15/9-F-9 A",rows(report).get(0).get("well"));
      assertEquals("当日作业摘要",label(report,"summary_24h"));assertEquals("PARSED",report.get("parseStatus"));
      assertEquals(List.of(),report.get("diagnostics"));
    });
  }

  @Test void surveyGeometryIsDisplayedOnceWithCanonicalNames() throws Exception {
    withScope(()->{
      var point=Map.of("md",100,"inclination",20,"azimuth",30,"tvd",90);
      var metadata=JSON.toJSONString(Map.of("engineering_tables",Map.of(),"business_measurements",Map.of("records",List.of(Map.of("md",100,"values",Map.of("inclination",20,"azimuth",30,"tvd",90))))));
      var jdbc=new JdbcTemplate(){@Override public List<Map<String,Object>> queryForList(String sql,Object... args){
        if(sql.contains("SELECT metadata_json"))return List.of(Map.of("metadata_json",metadata));
        if(sql.contains("SELECT extraction_id"))return List.of(Map.of("extraction_id",7,"payload_json",JSON.toJSONString(Map.of("kind","ACTUAL","rows",List.of(point)))));
        if(sql.contains("SELECT s.section_order"))return List.of();throw new AssertionError(sql);
      }};
      var view=new SourceParsedDataController(new SourceRegistrySupport(jdbc),new SourceContentService(new SourceRegistrySupport(jdbc)){@Override public void ensure(Long source){}}).view(1L,2L,"",1,20);
      var groups=((List<?>)view.get("datasets")).stream().map(SourceRegistryController::obj).toList();
      assertEquals(1,groups.size());assertEquals("实际轨迹测斜数据",groups.get(0).get("title"));assertTrue(groups.stream().noneMatch(g->"mwd".equals(g.get("key"))));
    });
  }

  @Test void parserMeasurementKeysHaveVisibleColumnsWithoutDuplicateSurveyGroups() throws Exception {
    withScope(()->{
      var values=new LinkedHashMap<String,Object>();
      values.put("md",30);values.put("timestamp","2026-12-03T10:00:00+08:00");
      values.put("flow_rate",25);values.put("standpipe_pressure",10);values.put("pressure",20);
      values.put("total_gravity",9.8);values.put("total_magnetic",48000);
      values.put("channels",Map.of("SPP",10));
      var metadata=Map.<String,Object>of("business_measurements",Map.of("records",List.of(Map.of("values",values))));
      var result=controller(metadata).view(1L,2L,"mwd",1,20);
      assertEquals("采集时间",label(result,"timestamp"));assertEquals("排量（L/s）",label(result,"flow_rate"));
      assertEquals(10,rows(result).get(0).get("standpipe_pressure"));assertEquals(20,rows(result).get(0).get("pressure"));
      assertEquals("总重力（m/s²）",label(result,"total_gravity"));assertEquals("总磁场（nT）",label(result,"total_magnetic"));
      assertFalse(rows(result).get(0).containsKey("observed_at"));
    });
  }

  @Test void originalChannelsDoNotCreateAnExtraMwdTableForPureSurveyGeometry() throws Exception {
    withScope(()->{
      var geometry=Map.of("md",30,"inclination",2,"azimuth",90,"timestamp","2026-12-03T10:00:00Z","channels",Map.of("INC",2));
      var metadata=Map.<String,Object>of("engineering_tables",Map.of("survey",List.of(Map.of("md",30,"inclination",2,"azimuth",90))),
          "business_measurements",Map.of("records",List.of(Map.of("values",geometry))));
      var result=controller(metadata).view(1L,2L,"",1,20);
      var groups=((List<?>)result.get("datasets")).stream().map(SourceRegistryController::obj).toList();
      assertEquals(1,groups.size());assertEquals("survey",groups.get(0).get("key"));
    });
  }

  @Test void projectedCoordinatesRemainEvidenceAndBusinessCoordinatesStayRelative() throws Exception {
    withScope(()->{
      var point=Map.of("md",30,"north",10,"east",20,"northing",6478000,"easting",435000,"offset_n",3,"offset_e",4);
      var result=controller(Map.of("engineering_tables",Map.of("design_nodes",List.of(point)))).view(1L,2L,"design_nodes",1,20);
      var row=rows(result).get(0);
      assertEquals(10,row.get("north"));assertEquals(6478000,SourceRegistryController.obj(row.get("_source_coordinates")).get("northing"));assertEquals(3,row.get("offset_north"));
      assertEquals(20,row.get("east"));assertEquals(435000,SourceRegistryController.obj(row.get("_source_coordinates")).get("easting"));assertEquals(4,row.get("offset_east"));
      assertFalse(row.containsKey("northing"));assertEquals("南北位移（m）",label(result,"offset_north"));
    });
  }

  @Test void configured_display_base_changes_both_value_and_its_unit() throws Exception {
    withScope(()->{
      var record=Map.of("values",Map.of("md",25,"inclination",1,"azimuth",90,"dogleg",1.2),
          "units",Map.of("dogleg","deg/30m"),"source_units",Map.of("dogleg","°/25m"));
      var controller=controller(Map.of("business_measurements",Map.of("records",List.of(record))));
      try{
        var field=SourceParsedDataController.class.getDeclaredField("engineeringConfig");field.setAccessible(true);
        field.set(controller,new EngineeringConfigService(new JdbcTemplate()){
          @Override public Map<String,Object> defaults(){return Map.of("quantityUnits",Map.of("doglegIntervalM",25));}
        });
      }catch(ReflectiveOperationException e){throw new AssertionError(e);}
      var result=controller.view(1L,2L,"mwd",1,20);
      assertEquals(1.,((Number)rows(result).get(0).get("dogleg")).doubleValue(),1e-12);
      assertEquals("狗腿度（°/25m）",label(result,"dogleg"));
      var column=((List<?>)result.get("columns")).stream().map(SourceRegistryController::obj).filter(c->"dogleg".equals(c.get("key"))).findFirst().orElseThrow();
      assertEquals("°/25m",column.get("unit"));assertEquals("°/25m",column.get("sourceUnit"));
    });
  }

  @Test void missing_pressure_unit_is_visible_as_unknown_and_not_silently_labelled_mpa() throws Exception {
    withScope(()->{
      var result=controller(Map.of("business_measurements",Map.of("records",List.of(Map.of("values",Map.of("md",30,"pressure",100),"units",Map.of("pressure","")))))).view(1L,2L,"mwd",1,20);
      assertEquals("压力（未声明）",label(result,"pressure"));
    });
  }

  @Test void everyEngineeringGroupUsesTheBusinessTableColumnsAndKeepsNativeUnits() throws Exception {
    withScope(()->{
      var groups=new LinkedHashMap<String,Object>();
      for(String group:EngineeringEquipmentData.GROUPS){
        var row=new LinkedHashMap<String,Object>();
        for(String field:EngineeringTableSchema.fields(group).keySet())row.put(field,field.equals("mud_density")?1.25:field.equals("from_md")?0:field.equals("to_md")?100:field.equals("md")?10:"原件值");
        if(group.equals("bha_runs"))row.put("components",List.of(Map.of("name","钻铤","length_m",9.5)));
        row.put("source_locator","table:1");row.put("source_row",3);row.put("data_role","ACTUAL");
        groups.put(group,List.of(row));
      }
      var controller=controller(Map.of("engineering_tables",groups));
      for(String group:EngineeringEquipmentData.GROUPS){
        var view=controller.view(1L,2L,group,1,20);assertEquals(1,view.get("total"),group);
        var columns=((List<?>)view.get("columns")).stream().map(SourceRegistryController::obj).toList();
        assertEquals(new ArrayList<>(EngineeringTableSchema.fields(group).keySet()),columns.stream().map(c->c.get("key")).toList());
        for(var c:columns)assertEquals(EngineeringTableSchema.fields(group).get(c.get("key")),c.get("label"));
        assertEquals("table:1",rows(view).get(0).get("source_locator"));
        if(group.equals("mud_performance"))assertEquals(1.25,((Number)rows(view).get(0).get("mud_density")).doubleValue());
        if(group.equals("bha_runs"))assertEquals(9.5,((Number)((Map<?,?>)((List<?>)rows(view).get(0).get("components")).get(0)).get("length_m")).doubleValue());
      }
      var partial=controller(Map.of("engineering_tables",Map.of("motors",List.of(Map.of("outer_diameter_mm",185))))).view(1L,2L,"motors",1,20);
      assertEquals(1,partial.get("total"));assertEquals(EngineeringTableSchema.fields("motors").size(),((List<?>)partial.get("columns")).size());
      assertFalse(rows(partial).get(0).containsKey("bend_angle_deg"));
    });
  }

  @Test void parsedOriginalsReachEveryEngineeringTableWithoutFieldLoss() throws Exception {
    String directory=System.getProperty("drilling.audit.sources");
    org.junit.jupiter.api.Assumptions.assumeTrue(directory!=null);
    var input=java.nio.file.Path.of(directory);
    var output=java.nio.file.Path.of(System.getProperty("drilling.audit.output"));
    java.nio.file.Files.createDirectories(output);
    var counts=new LinkedHashMap<String,Object>();
    var manifest=input.resolve("after-full.json");
    Set<String> originalNames=new HashSet<>();
    if(java.nio.file.Files.exists(manifest))for(Object entry:JSON.parseArray(java.nio.file.Files.readString(manifest)))originalNames.add(SourceRegistryController.obj(entry).get("name")+".parsed.json");
    try(var files=java.nio.file.Files.newDirectoryStream(input,"*.parsed.json")){
      for(var file:files){
        if(!originalNames.isEmpty()&&!originalNames.contains(file.getFileName().toString()))continue;
        var parsed=JSON.parseObject(java.nio.file.Files.readString(file));
        var metadata=SourceRegistryController.obj(parsed.get("metadata"));
        var tables=SourceRegistryController.obj(metadata.get("engineering_tables"));
        withScope(()->{
          var controller=controller(metadata);var views=new LinkedHashMap<String,Object>();
          for(String group:EngineeringEquipmentData.GROUPS){
            var sourceRows=tables.get(group) instanceof List<?> list?list:List.of();
            if(sourceRows.isEmpty())continue;
            var collected=new ArrayList<Map<String,Object>>();
            Map<String,Object> first=null;
            for(int page=1;collected.size()<sourceRows.size();page++){
              var view=controller.view(1L,2L,group,page,100);if(first==null)first=view;
              assertEquals(sourceRows.size(),view.get("total"),file.getFileName()+" "+group);
              var pageRows=rows(view);assertFalse(pageRows.isEmpty());collected.addAll(pageRows);
            }
            for(var row:collected){
              var raw=EngineeringFieldNames.normalizeEngineering(group,SourceRegistryController.obj(sourceRows.get(((Number)row.get("_source_index")).intValue())));
              for(String key:EngineeringTableSchema.fields(group).keySet())if(raw.get(key)!=null){
                Object expected=raw.get(key),actual=row.get(key);
                if(expected instanceof Number n){assertNotNull(actual,key);assertEquals(n.doubleValue(),((Number)actual).doubleValue(),0.,file.getFileName()+" "+group+" "+key);}
                else assertEquals(expected,actual,file.getFileName()+" "+group+" "+key);
              }
            }
            views.put(group,first);counts.put(file.getFileName()+"/"+group,collected.size());
          }
          try{java.nio.file.Files.writeString(output.resolve(file.getFileName()),JSON.toJSONString(views));}catch(java.io.IOException e){throw new RuntimeException(e);}
        });
      }
    }
    java.nio.file.Files.writeString(output.resolve("counts.json"),JSON.toJSONString(counts));
    assertTrue(counts.size()>20);
  }

  @Test void pagedHistoryExposesOneDatasetPerSourceAndKeepsEditIndices() throws Exception {
    withScope(()->{
      var jdbc=new JdbcTemplate(){
        @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
          if(sql.contains("SELECT metadata_json"))return List.of(Map.of("metadata_json","{}"));
          if(sql.contains("SELECT s.section_order"))return List.of();
          if(!sql.contains("SELECT extraction_id"))throw new AssertionError(sql);
          var paths=new ArrayList<Map<String,Object>>();
          for(int i=1;i<=2;i++){
            var rows=new ArrayList<Map<String,Object>>();
            for(int n=0;n<(i==1?295:35);n++)rows.add(Map.of("md",n*10,"inclination",1,"azimuth",3));
            var ref=Map.of("survey_source",i==1?"SURVEY_RECORD":"DRILLING_LOG","survey_source_label",i==1?"测斜记录 · 无线随钻":"钻井日志 · 测斜点");
            paths.add(Map.of("extraction_id",200000L+i,"payload_json",JSON.toJSONString(Map.of("reference",ref,"rows",rows,"kind","ACTUAL"))));
          }
          return paths;
        }
      };
      var controller=new SourceParsedDataController(new SourceRegistrySupport(jdbc),new SourceContentService(new SourceRegistrySupport(jdbc)){@Override public void ensure(Long source){}});
      var result=controller.view(1L,2L,"trajectory:200001",3,100);
      assertEquals(295,result.get("total"));assertEquals(95,rows(result).size());
      assertEquals(200,rows(result).get(0).get("_source_index"));
      var daily=controller.view(1L,2L,"trajectory:200002",1,100);
      assertEquals(35,daily.get("total"));assertTrue(daily.get("datasets").toString().contains("钻井日志 · 测斜点"));
    });
  }

  private static SourceParsedDataController controller(Map<String,Object> metadata){
    var jdbc=new JdbcTemplate(){
      @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
        if(sql.contains("SELECT metadata_json"))return List.of(Map.of("metadata_json",JSON.toJSONString(metadata)));
        if(sql.contains("SELECT extraction_id")||sql.contains("SELECT s.section_order"))return List.of();
        throw new AssertionError(sql);
      }
      @Override public int update(String sql,Object... args){throw new AssertionError("查看不得修改数据库");}
    };
    return new SourceParsedDataController(new SourceRegistrySupport(jdbc),new SourceContentService(new SourceRegistrySupport(jdbc)){@Override public void ensure(Long source){}});
  }

  private static List<Map<String,Object>> rows(Map<String,Object> result) {
    return ((List<?>) result.get("rows")).stream().map(SourceRegistryController::obj).toList();
  }
  private static String label(Map<String,Object> result, String key) {
    return ((List<?>) result.get("columns")).stream().map(SourceRegistryController::obj)
        .filter(column -> key.equals(column.get("key"))).findFirst().orElseThrow().get("label").toString();
  }
  private static SourceParsedDataController controller() {
    var nodes = List.of(Map.of("md",3986.77,"remark","井底"), Map.of("md",0,"remark","井口"), Map.of("md",460,"remark","调整完"));
    var tables = Map.of("basic",Map.of("elevation",1470.5,"kelly_bushing_elevation_m",1478.5,"design_tvd_m",3916),
        "targets",List.of(Map.of("name","靶心","elevation",-2288.5,"radius",50,"radius_operator","≤")),
        "design_nodes",nodes,"locators",Map.of("design_nodes","nodes:header:1"));
    var metadata = JSON.toJSONString(Map.of("engineering_tables",tables));
    var jdbc = new JdbcTemplate() {
      @Override public List<Map<String,Object>> queryForList(String sql,Object... args) {
        if(sql.contains("SELECT metadata_json")) return List.of(Map.of("metadata_json",metadata));
        if(sql.contains("SELECT extraction_id")) return List.of(Map.of("extraction_id",3L,"payload_json",JSON.toJSONString(Map.of("locator","nodes:header:1","kind","DESIGN","rows",nodes))));
        if(sql.contains("SELECT s.section_order")) return List.of();
        throw new AssertionError("Unexpected database query: " + sql);
      }
      @Override public int update(String sql,Object... args) { throw new AssertionError("A preview must not write data"); }
    };
    return new SourceParsedDataController(new SourceRegistrySupport(jdbc),new SourceContentService(new SourceRegistrySupport(jdbc)){@Override public void ensure(Long source){}});
  }
  private static void withScope(Runnable body) throws Exception {
    var field = SpringUtils.class.getDeclaredField("beanFactory");field.setAccessible(true);var previous = field.get(null);
    var factory = new DefaultListableBeanFactory();
    factory.registerSingleton("scope",new DrillingDataScope(new JdbcTemplate(),null) {
      @Override public void requireAccess(Long wellGroupId) { assertEquals(1L,wellGroupId); }
    });
    new SpringUtils().postProcessBeanFactory(factory);
    try { body.run(); } finally { field.set(null,previous); }
  }
}
