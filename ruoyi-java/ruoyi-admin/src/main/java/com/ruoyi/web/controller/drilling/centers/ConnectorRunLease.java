package com.ruoyi.web.controller.drilling.centers;

import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;

/** Database time and per-attempt tokens fence readers across Java instances. */
@Service
@org.springframework.context.annotation.DependsOn("businessCenterSupport")
public class ConnectorRunLease {
  private final JdbcTemplate db;
  private final ConcurrentHashMap<Long,String> held=new ConcurrentHashMap<>();
  public ConnectorRunLease(JdbcTemplate db){this.db=db;}
  @jakarta.annotation.PostConstruct public void initialize(){
    column("run_owner","VARCHAR(64) NULL");column("run_lease_until","TIMESTAMP(3) NULL");
  }
  private void column(String name,String definition){
    if(db.queryForObject("SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='drilling_realtime_connector' AND COLUMN_NAME=?",Integer.class,name)==0){
      try{db.execute("ALTER TABLE drilling_realtime_connector ADD COLUMN "+name+" "+definition);}
      catch(org.springframework.dao.DataAccessException e){
        if(db.queryForObject("SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='drilling_realtime_connector' AND COLUMN_NAME=?",Integer.class,name)==0)throw e;
      }
    }
  }
  public String acquire(Long field,Long id,boolean reading){
    String token=UUID.randomUUID().toString();
    int updated=db.update("UPDATE drilling_realtime_connector SET run_owner=?,run_lease_until=TIMESTAMPADD(SECOND,"+com.ruoyi.web.controller.drilling.RuntimeParameters.integer("connector.leaseSeconds")+",CURRENT_TIMESTAMP(3)) WHERE connector_id=? AND well_group_id=? AND (run_lease_until IS NULL OR run_lease_until<=CURRENT_TIMESTAMP(3))"+(reading?" AND status IN ('ENABLED','CONNECTED','RECONNECTING')":""),token,id,field);
    if(updated==0)return null;
    held.put(id,token);return token;
  }
  public java.util.Map<String,Object> lockConfiguration(Long field,Long id){
    var rows=db.queryForList("SELECT *,run_lease_until>CURRENT_TIMESTAMP(3) AS lease_active FROM drilling_realtime_connector WHERE connector_id=? AND well_group_id=? FOR UPDATE",id,field);
    if(rows.isEmpty())throw new IllegalArgumentException("连接器不存在或不属于当前井场");
    var row=rows.get(0);Object active=row.remove("lease_active");
    if(Boolean.TRUE.equals(active)||active instanceof Number n&&n.intValue()!=0)throw new IllegalArgumentException("连接器仍在完成本次读取，请稍后修改");
    return row;
  }
  public boolean busy(Long id){
    return Boolean.TRUE.equals(db.queryForObject("SELECT EXISTS(SELECT 1 FROM drilling_realtime_connector WHERE connector_id=? AND run_lease_until>CURRENT_TIMESTAMP(3))",Boolean.class,id));
  }
  public void release(Long id,String token){
    held.remove(id,token);
    db.update("UPDATE drilling_realtime_connector SET run_owner=NULL,run_lease_until=NULL WHERE connector_id=? AND run_owner=?",id,token);
  }
  @Scheduled(fixedDelayString="#{@runtimeParameters.integer('connector.heartbeatMs')}",initialDelay=20000) public void heartbeat(){
    for(var e:held.entrySet())db.update("UPDATE drilling_realtime_connector SET run_lease_until=TIMESTAMPADD(SECOND,"+com.ruoyi.web.controller.drilling.RuntimeParameters.integer("connector.leaseSeconds")+",CURRENT_TIMESTAMP(3)) WHERE connector_id=? AND run_owner=? AND run_lease_until>CURRENT_TIMESTAMP(3)",e.getKey(),e.getValue());
  }
  public void checkpoint(Long id,String token,String sql,Object... values){
    Object[] args=java.util.Arrays.copyOf(values,values.length+1);args[values.length]=token;
    if(db.update(sql+" AND run_owner=? AND run_lease_until>CURRENT_TIMESTAMP(3)",args)!=1)throw new Lost();
  }
  public static class Lost extends IllegalStateException {public Lost(){super("连接器处理租约已失效，本次游标未提交");}}
}
