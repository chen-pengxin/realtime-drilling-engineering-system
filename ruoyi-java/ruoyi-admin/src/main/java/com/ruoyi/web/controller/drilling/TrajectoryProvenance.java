package com.ruoyi.web.controller.drilling;

import org.springframework.jdbc.core.JdbcTemplate;
import java.util.*;

/** Generated snapshots use audited lineage rather than a fictitious uploaded file. */
final class TrajectoryProvenance {
  private TrajectoryProvenance() {}
  static Long confirmedRoot(JdbcTemplate db,Long version){
    var direct=db.queryForList("SELECT s.survey_version_id FROM drilling_trajectory_version s JOIN "+FileSql.SOURCES+" d ON d.file_id=s.source_file_id "
      +"JOIN "+FileSql.SOURCES+" r ON r.source_id=d.source_id JOIN "+FileSql.FILES+" f ON f.file_id=d.file_id "
      +"WHERE s.survey_version_id=? AND r.status='CONFIRMED' AND f.status='ACTIVE'",Long.class,version);
    if(!direct.isEmpty())return direct.get(0);
    var derived=db.queryForList("SELECT p.root_version_id FROM drilling_trajectory_provenance p "
      +"JOIN drilling_trajectory_version s ON s.survey_version_id=p.survey_version_id AND s.parent_version_id=p.parent_version_id "
      +"JOIN drilling_trajectory_version t ON t.survey_version_id=s.survey_version_id "
      +"JOIN drilling_trajectory_version parent ON parent.survey_version_id=p.parent_version_id AND parent.wellbore_id=t.wellbore_id AND (parent.trajectory_kind=t.trajectory_kind OR (p.provenance_kind='REALTIME_INITIAL' AND t.trajectory_kind='ACTUAL' AND parent.trajectory_kind='DESIGN')) "
      +"JOIN drilling_trajectory_version root ON root.survey_version_id=p.root_version_id "
      +"JOIN "+FileSql.SOURCES+" d ON d.file_id=root.source_file_id JOIN "+FileSql.SOURCES+" r ON r.source_id=d.source_id "
      +"JOIN "+FileSql.FILES+" f ON f.file_id=d.file_id WHERE p.survey_version_id=? AND root.well_id=s.well_id AND r.status='CONFIRMED' AND f.status='ACTIVE' "
      +"AND (p.provenance_kind='CONFIRMED_EDIT' OR (p.provenance_kind IN ('REALTIME','REALTIME_INITIAL') AND p.accepted_events>0 AND p.accepted_events="
      +"(SELECT COUNT(DISTINCT e.event_key) FROM drilling_realtime_ingest_event e WHERE e.survey_version_id=p.survey_version_id AND e.well_id=s.well_id AND CAST(e.source_name AS BINARY)=CAST(p.source_key AS BINARY) AND e.status='COMMITTED' AND e.status_message='survey version created')))",Long.class,version);
    if(derived.isEmpty())throw new IllegalArgumentException("轨迹缺少已确认来源或可核对的实时接入凭据");
    return derived.get(0);
  }
  /** The same live provenance checks for a network, without 51 separate RPCs to MySQL. */
  static Set<Long> confirmedVersions(JdbcTemplate db,Collection<Long> versions) {
    var confirmed=new HashSet<Long>();var all=new ArrayList<>(new LinkedHashSet<>(versions));
    for(int start=0;start<all.size();start+=200) {
      var batch=all.subList(start,Math.min(start+200,all.size()));String parameters=String.join(",",Collections.nCopies(batch.size(),"?"));
      confirmed.addAll(db.queryForList("SELECT s.survey_version_id FROM drilling_trajectory_version s JOIN "+FileSql.SOURCES+" d ON d.file_id=s.source_file_id "
          +"JOIN "+FileSql.SOURCES+" r ON r.source_id=d.source_id JOIN "+FileSql.FILES+" f ON f.file_id=d.file_id "
          +"WHERE s.survey_version_id IN ("+parameters+") AND r.status='CONFIRMED' AND f.status='ACTIVE'",Long.class,batch.toArray()));
      var remaining=batch.stream().filter(id->!confirmed.contains(id)).toList();if(remaining.isEmpty())continue;
      String rest=String.join(",",Collections.nCopies(remaining.size(),"?"));
      confirmed.addAll(db.queryForList("SELECT p.survey_version_id FROM drilling_trajectory_provenance p "
          +"JOIN drilling_trajectory_version s ON s.survey_version_id=p.survey_version_id AND s.parent_version_id=p.parent_version_id "
          +"JOIN drilling_trajectory_version t ON t.survey_version_id=s.survey_version_id "
          +"JOIN drilling_trajectory_version parent ON parent.survey_version_id=p.parent_version_id AND parent.wellbore_id=t.wellbore_id AND (parent.trajectory_kind=t.trajectory_kind OR (p.provenance_kind='REALTIME_INITIAL' AND t.trajectory_kind='ACTUAL' AND parent.trajectory_kind='DESIGN')) "
          +"JOIN drilling_trajectory_version root ON root.survey_version_id=p.root_version_id "
          +"JOIN "+FileSql.SOURCES+" d ON d.file_id=root.source_file_id JOIN "+FileSql.SOURCES+" r ON r.source_id=d.source_id "
          +"JOIN "+FileSql.FILES+" f ON f.file_id=d.file_id WHERE p.survey_version_id IN ("+rest+") AND root.well_id=s.well_id AND r.status='CONFIRMED' AND f.status='ACTIVE' "
          +"AND (p.provenance_kind='CONFIRMED_EDIT' OR (p.provenance_kind IN ('REALTIME','REALTIME_INITIAL') AND p.accepted_events>0 AND p.accepted_events="
          +"(SELECT COUNT(DISTINCT e.event_key) FROM drilling_realtime_ingest_event e WHERE e.survey_version_id=p.survey_version_id AND e.well_id=s.well_id AND CAST(e.source_name AS BINARY)=CAST(p.source_key AS BINARY) AND e.status='COMMITTED' AND e.status_message='survey version created')))",Long.class,remaining.toArray()));
    }
    return confirmed;
  }
  static List<Map<String,Object>> reviewStatus(JdbcTemplate db,List<Map<String,Object>> rows) {
    var ids=rows.stream().map(row->SourceRegistryController.id(row.get("survey_version_id"))).filter(Objects::nonNull).toList();
    var confirmed=confirmedVersions(db,ids);
    for(var row:rows) {
      if(confirmed.contains(SourceRegistryController.id(row.get("survey_version_id"))))row.put("source_review_status","CONFIRMED");
      else if("CONFIRMED".equals(row.get("source_review_status")))row.put("source_review_status","PENDING");
    }
    return rows;
  }
  static void realtime(JdbcTemplate db,Long version,Long parent,String source,int count,String actor){
    realtime(db,version,parent,source,count,actor,false);
  }
  static void realtime(JdbcTemplate db,Long version,Long parent,String source,int count,String actor,boolean initial){
    Long root=confirmedRoot(db,parent);
    int committed=db.queryForObject("SELECT COUNT(DISTINCT event_key) FROM drilling_realtime_ingest_event WHERE survey_version_id=? AND source_name=? AND status='COMMITTED' AND status_message='survey version created'",Integer.class,version,source);
    if(count<1||committed!=count)throw new IllegalArgumentException("实时接入凭据与正式测点数量不一致，已回滚版本");
    record(db,version,parent,root,initial?"REALTIME_INITIAL":"REALTIME",source,count,actor);
  }
  static void confirmedEdit(JdbcTemplate db,Long version,Long parent,String actor){
    record(db,version,parent,confirmedRoot(db,parent),"CONFIRMED_EDIT","已确认的轨迹数据编辑",0,actor);
  }
  private static void record(JdbcTemplate db,Long version,Long parent,Long root,String kind,String source,int count,String actor){
    db.update("INSERT INTO drilling_trajectory_provenance(survey_version_id,parent_version_id,root_version_id,provenance_kind,source_key,accepted_events,confirmed_by) VALUES(?,?,?,?,?,?,?)",version,parent,root,kind,source,count,actor);
  }
}
