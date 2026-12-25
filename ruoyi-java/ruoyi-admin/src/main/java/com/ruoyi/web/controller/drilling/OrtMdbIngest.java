package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import com.alibaba.fastjson.serializer.SerializerFeature;
import com.ruoyi.web.controller.drilling.centers.ConnectorRunLease;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.sql.Timestamp;
import java.util.*;
import org.springframework.context.annotation.DependsOn;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.core.ConnectionCallback;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.init.ScriptUtils;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@DependsOn("businessCenterSupport")
public class OrtMdbIngest {
  private final JdbcTemplate db;
  public OrtMdbIngest(JdbcTemplate db){this.db=db;}

  @jakarta.annotation.PostConstruct void initialize(){
    db.execute((ConnectionCallback<Void>) c->{ScriptUtils.executeSqlScript(c,new ClassPathResource("drilling/connector-mdb.sql"));return null;});
  }

  @Transactional public Map<String,Integer> receive(long group,long connector,long bore,String lease,Map<String,Object> config,List<?> pages){
    // Fence writes with the same lease as the trajectory gateway and forbid a
    // detached or retargeted connector from writing to the previous wellbore.
    if(db.queryForList("""
      SELECT c.connector_id FROM drilling_realtime_connector c
      JOIN drilling_wellbore b ON b.well_id=c.well_id AND b.wellbore_id=?
      JOIN drilling_well_group_wellbore x ON x.wellbore_id=b.wellbore_id AND x.well_group_id=c.well_group_id
      WHERE c.connector_id=? AND c.well_group_id=? AND c.connector_type='ACCESS_MDB' AND c.status<>'DISABLED'
        AND c.run_owner=? AND c.run_lease_until>CURRENT_TIMESTAMP(3) FOR UPDATE
      """,bore,connector,group,lease).isEmpty())throw new ConnectorRunLease.Lost();
    var raw=new ArrayList<Object[]>();var mwd=new ArrayList<Object[]>();
    var rateRows=new ArrayList<RateRow>();int tables=0;
    for(Object input:pages){
      var page=obj(input);String fileKey=Objects.toString(page.get("file_key")),fileName=Objects.toString(page.get("file_name"));
      if(!fileKey.matches("[a-f0-9]{64}"))throw new IllegalArgumentException("MDB 源文件标识无效");
      var catalog=new HashMap<String,Long>();
      for(Object tableItem:list(page.get("tables"))){
        var table=obj(tableItem);String name=Objects.toString(table.get("table"));
        db.update("""
          INSERT INTO drilling_connector_mdb_table(connector_id,wellbore_id,file_key,file_name,table_name,columns_json,source_row_count,read_row_count)
          VALUES(?,?,?,?,?,?,?,?) ON DUPLICATE KEY UPDATE file_name=VALUES(file_name),columns_json=VALUES(columns_json),
          source_row_count=VALUES(source_row_count),read_row_count=VALUES(read_row_count),observed_at=CURRENT_TIMESTAMP(3)
          """,connector,bore,fileKey,fileName,name,JSON.toJSONString(table.get("columns")),table.get("row_count"),table.get("read_count"));
        catalog.put(name,db.queryForObject("SELECT table_id FROM drilling_connector_mdb_table WHERE connector_id=? AND wellbore_id=? AND file_key=? AND table_name=?",Long.class,connector,bore,fileKey,name));
        tables++;
      }
      for(Object rowItem:list(page.get("rows"))){
        var row=obj(rowItem);String name=Objects.toString(row.get("table")),table=name.toLowerCase(Locale.ROOT);
        Long id=catalog.get(name);if(id==null)throw new IllegalArgumentException("MDB 数据行不属于已读取的源表");
        var values=obj(row.get("values"));String digest=Objects.toString(row.get("row_hash"));
        int index=((Number)row.get("row_no")).intValue();
        var rate=OrtMdbProjection.drillingTime(table,values,config);
        var measured=OrtMdbProjection.measurements(table,values,config);
        String destination="SOURCE";
        if(!measured.isEmpty()){
          Double md=OrtMdbProjection.length(values.get("Md"),Objects.toString(config.get("lengthUnit"),"m"));
          Timestamp at=timestamp(values.get("Ts"));
          if((md!=null&&md>=0)||at!=null){
            if(md!=null&&md<0)md=null;
            var units=new LinkedHashMap<String,Object>();
            measured.keySet().forEach(k->units.put(k,k.startsWith("gamma")?"API":"rop".equals(k)?"m/h":"deg"));
            OrtMdbProjection.put(measured,"md",md);if(md!=null)units.put("md","m");
            if(at!=null)measured.put("timestamp",at.toLocalDateTime().toString());
            String hash=NativeEngineSupport.hash(SurveyVersionMetadata.canonical(List.of(id,index,digest,measured,units)));
            mwd.add(new Object[]{group,bore,"CONNECTOR:"+connector+":MDB", "mdb:"+id+":"+name,index,hash,md,at,JSON.toJSONString(measured),JSON.toJSONString(units)});
            destination="MEASUREMENT";
          }
        }
        if(!rate.isEmpty()){
          rateRows.add(new RateRow(id,index,table,rate));destination="DRILLING_TIME";
        }else if(OrtMdbProjection.RATE_TABLES.contains(table)&&Objects.toString(config.get("mdbRateUnit"),"").isBlank()){
          destination="UNIT_REQUIRED";
        }else if("path".equals(table)||"well".equals(table))destination="SURVEY_SOURCE";
        raw.add(new Object[]{id,index,digest,JSON.toJSONString(values,SerializerFeature.WriteMapNullValue),destination});
      }
    }
    DrillingRowInsert.insert(db,"INSERT INTO drilling_connector_mdb_row(table_id,source_row,row_hash,values_json,projection_status) VALUES",raw," ON DUPLICATE KEY UPDATE projection_status=VALUES(projection_status)");
    DrillingRowInsert.insert(db,"INSERT INTO drilling_mwd_measurement(well_group_id,wellbore_id,source_name,locator,source_row,record_sha256,md,observed_at,values_json,units_json) VALUES",mwd," ON DUPLICATE KEY UPDATE measurement_id=measurement_id");
    return Map.of("tables",tables,"raw_rows",raw.size(),"drilling_time_rows",storeRates(bore,connector,rateRows),"measurement_rows",mwd.size());
  }

  private record RateRow(Long table,int row,String kind,Map<String,Object> values){}
  private int storeRates(long bore,long connector,List<RateRow> input){
    if(input.isEmpty())return 0;
    var existing=new HashMap<BigDecimal,Map<String,Object>>();int nextOrder=0;
    for(var row:db.queryForList("SELECT record_id,row_order,record_json FROM drilling_time WHERE wellbore_id=? ORDER BY row_order",bore)){
      var data=obj(row.get("record_json"));Double md=OrtMdbProjection.number(data.get("md"));
      if(md!=null)existing.putIfAbsent(depth(md),row);
      nextOrder=Math.max(nextOrder,((Number)row.get("row_order")).intValue()+1);
    }
    int changed=0;
    for(var rate:input){
      var values=rate.values();var md=depth((Double)values.get("md"));var prior=existing.get(md);
      var current=prior==null?new LinkedHashMap<String,Object>():obj(prior.get("record_json"));
      var provenance=obj(current.get("_mdb_source"));
      int priority=OrtMdbProjection.ratePriority(rate.kind());
      if(prior!=null){
        // Never replace a manually maintained or separately imported row.
        if(!Long.toString(connector).equals(Objects.toString(provenance.get("connector")))||
            priority<((Number)provenance.getOrDefault("priority",0)).intValue())continue;
        if(priority==((Number)provenance.getOrDefault("priority",0)).intValue()&&
            Objects.equals(rate.table().longValue(),longValue(provenance.get("table")))&&
            rate.row()<((Number)provenance.getOrDefault("row",0)).intValue())continue;
      }
      var next=new LinkedHashMap<>(current);
      next.remove("drilling_time");next.putAll(values);
      next.put("_mdb_source",Map.of("connector",connector,"table",rate.table(),"row",rate.row(),"priority",priority));
      if(SurveyVersionMetadata.canonical(next).equals(SurveyVersionMetadata.canonical(current)))continue;
      String json=JSON.toJSONString(next);
      if(prior==null){
        db.update("INSERT INTO drilling_time(wellbore_id,row_order,record_json) VALUES(?,?,?)",bore,nextOrder++,json);
        existing.put(md,Map.of("record_id",db.queryForObject("SELECT LAST_INSERT_ID()",Long.class),"record_json",json));
      }else{
        db.update("UPDATE drilling_time SET record_json=? WHERE record_id=? AND wellbore_id=?",json,prior.get("record_id"),bore);
        existing.put(md,Map.of("record_id",prior.get("record_id"),"record_json",json));
      }
      changed++;
    }
    return changed;
  }
  private static Long longValue(Object value){return value instanceof Number n?n.longValue():null;}
  private static BigDecimal depth(double n){return BigDecimal.valueOf(n).setScale(6,RoundingMode.HALF_UP);}
  private static Map<String,Object> obj(Object value){return SourceRegistryController.obj(value);}
  private static List<?> list(Object value){return value instanceof List<?> rows?rows:List.of();}
  private static Timestamp timestamp(Object value){
    if(value==null)return null;
    try{var time=java.time.LocalDateTime.parse(value.toString());return time.getYear()>=1000?Timestamp.valueOf(time):null;}
    catch(java.time.DateTimeException e){return null;}
  }
}
