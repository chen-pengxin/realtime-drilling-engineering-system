package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

/** Shares version heads with the legacy import/realtime APIs without changing old snapshots. */
@Service
public class TrajectoryVersionSupport {
  private final JdbcTemplate db;
  @org.springframework.beans.factory.annotation.Autowired(required=false) private AutomationOutbox automation;

  public TrajectoryVersionSupport(SourceRegistrySupport registry) {
    db = registry.jdbc;
  }

  public void lockWell(Long well) {
    if (db.queryForList("SELECT well_id FROM drilling_well WHERE well_id=? FOR UPDATE", well)
        .isEmpty()) throw new IllegalArgumentException("井不存在");
  }

  public Long head(Long bore, String kind) {
    return db.query(
        "SELECT survey_version_id FROM drilling_trajectory_head WHERE wellbore_id=? AND"
            + " trajectory_kind=? FOR UPDATE",
        rs -> rs.next() ? rs.getLong(1) : null,
        bore,
        kind);
  }

  /** Call under the owning well lock in the same transaction as the insert. */
  public int nextNumber(Long bore, String kind) {
    var latest=db.queryForList("SELECT trajectory_version_no FROM drilling_trajectory_version WHERE wellbore_id=? AND trajectory_kind=? ORDER BY trajectory_version_no DESC LIMIT 1 FOR UPDATE",Integer.class,bore,kind);
    return latest.isEmpty()?1:latest.get(0)+1;
  }

  /** Internal storage sequence; never shown as the public trajectory number. */
  public int nextSnapshotNumber(Long well) {
    var latest=db.queryForList("SELECT version_no FROM drilling_trajectory_version WHERE well_id=? ORDER BY version_no DESC LIMIT 1 FOR UPDATE",Integer.class,well);
    return latest.isEmpty()?1:latest.get(0)+1;
  }

  /** Call under the well lock, inside the same transaction as the version write. */
  @org.springframework.transaction.annotation.Transactional
  public void setHead(Long bore, String kind, Long version, Long well) {
    Long previous=automation==null?null:head(bore,kind);
    Integer valid =
        db.queryForObject(
            "SELECT COUNT(*) FROM drilling_trajectory_version t JOIN drilling_trajectory_version s ON"
                + " s.survey_version_id=t.survey_version_id WHERE t.survey_version_id=? AND"
                + " t.wellbore_id=? AND t.trajectory_kind=? AND s.well_id=?",
            Integer.class,
            version,
            bore,
            kind,
            well);
    if (valid == null || valid != 1) throw new IllegalArgumentException("当前版本与井眼/轨道类型不符");
    Integer unavailable=db.queryForObject("SELECT COUNT(*) FROM drilling_trajectory_version v JOIN data_file f ON f.file_id=v.source_file_id WHERE v.survey_version_id=? AND (f.status='DELETED' OR (EXISTS(SELECT 1 FROM drilling_file_source sd JOIN drilling_engineering_document_file df ON df.source_id=sd.source_id JOIN drilling_engineering_document d ON d.document_id=df.document_id JOIN drilling_engineering_node n ON n.node_id=d.node_id WHERE sd.file_id=f.file_id AND n.wellbore_id=? AND df.usage_state IN ('FORBIDDEN','WITHDRAWN','DELETED')) AND NOT EXISTS(SELECT 1 FROM drilling_file_source sd JOIN drilling_engineering_document_file df ON df.source_id=sd.source_id JOIN drilling_engineering_document d ON d.document_id=df.document_id JOIN drilling_engineering_node n ON n.node_id=d.node_id WHERE sd.file_id=f.file_id AND n.wellbore_id=? AND df.usage_state IN ('ACTIVE','HISTORICAL','DRAFT'))))",Integer.class,version,bore,bore);
    if(unavailable!=null&&unavailable>0)throw new IllegalArgumentException("所选版本的来源文件已停用或删除，不能设为当前版本");
    db.update(
        "INSERT INTO drilling_trajectory_head(wellbore_id,trajectory_kind,survey_version_id)"
            + " VALUES(?,?,?) ON DUPLICATE KEY UPDATE survey_version_id=VALUES(survey_version_id)",
        bore,
        kind,
        version);
    db.update("UPDATE drilling_engineering_document_file df JOIN drilling_file_source sd ON sd.source_id=df.source_id JOIN drilling_trajectory_version s ON s.source_file_id=sd.file_id JOIN drilling_engineering_document d ON d.document_id=df.document_id JOIN drilling_engineering_node n ON n.node_id=d.node_id SET df.usage_state='ACTIVE' WHERE s.survey_version_id=? AND n.wellbore_id=? AND df.usage_state IN ('DRAFT','HISTORICAL')",version,bore);
    // is_current remains the selected actual bore for legacy realtime clients.
    // Other bores' independent ACTUAL/DESIGN heads are never removed.
    if ("ACTUAL".equals(kind)) {
      db.update(
          "UPDATE drilling_trajectory_version SET is_current='0' WHERE well_id=? AND is_current='1'",
          well);
      db.update(
          "UPDATE drilling_trajectory_version SET is_current='1' WHERE survey_version_id=?", version);
    }
    if(automation!=null&&!Objects.equals(previous,version))automation.changed(bore,kind,version);
  }

  /** Every old import/stream append must also be visible to the new version page. */
  @org.springframework.transaction.annotation.Transactional
  public void registerActualSnapshot(Long version, Long parent, String mode, Double affectedFrom) {
    registerActualSnapshot(version,parent,mode,affectedFrom,null);
  }

  @org.springframework.transaction.annotation.Transactional
  public void registerInitialRealtimeSnapshot(Long version,Long design,Long bore) {
    registerActualSnapshot(version,design,"INCREMENTAL",0.0,bore);
  }

  private void registerActualSnapshot(Long version,Long parent,String mode,Double affectedFrom,Long initialBore) {
    var snapshot =
        db.queryForMap("SELECT * FROM drilling_trajectory_version WHERE survey_version_id=?", version);
    Long well = SourceRegistryController.id(snapshot.get("well_id"));
    Long bore = null;
    Map<String, Object> reference = new LinkedHashMap<>();
    String quality = "REVIEW_REQUIRED";
    if (parent != null) {
      var inherited =
          db.queryForList(
              "SELECT wellbore_id,reference_json,quality_status FROM drilling_trajectory_version"
                  + " WHERE survey_version_id=? AND trajectory_kind=?"+(initialBore==null?"":" AND wellbore_id="+initialBore),
              parent,initialBore==null?"ACTUAL":"DESIGN");
      if (!inherited.isEmpty()) {
        bore = SourceRegistryController.id(inherited.get(0).get("wellbore_id"));
        reference = SourceRegistryController.obj(inherited.get(0).get("reference_json"));
        if(initialBore!=null) {
          for(String key:List.of("design_nodes","design_details","design_business_version","source_business_identity","source_engineering_basic","extracted_reference","subject_basic_form"))reference.remove(key);
          reference.put("trajectory_kind","ACTUAL");reference.put("coordinate_reference_version_id",parent);
        }
        if ("INCREMENTAL".equals(mode)) quality = inherited.get(0).get("quality_status").toString();
      }
    }
    if(initialBore!=null && !initialBore.equals(bore))throw new IllegalArgumentException("首次实时接入的设计参考与井眼不一致");
    if (bore == null) {
      var bores =
          db.queryForList("SELECT wellbore_id FROM drilling_wellbore WHERE well_id=?", well);
      if (bores.size() > 1) throw new IllegalArgumentException("同一井有多个井眼，请在井与测斜数据页面明确选择井眼后导入");
      if (bores.isEmpty()) {
        db.update(
            "INSERT INTO drilling_wellbore(well_id,wellbore_code,wellbore_name,engineering_status)"
                + " SELECT well_id,'MAIN',well_name,'UNKNOWN' FROM drilling_well WHERE well_id=?",
            well);
        bore =
            db.queryForObject(
                "SELECT wellbore_id FROM drilling_wellbore WHERE well_id=?", Long.class, well);
      } else bore = SourceRegistryController.id(bores.get(0).get("wellbore_id"));
      reference.put("reference_status", "LEGACY_REVIEW_REQUIRED");
    }
    db.update(
        "INSERT IGNORE INTO drilling_well_group_wellbore(well_group_id,wellbore_id) SELECT well_group_id,?"
            + " FROM drilling_well WHERE well_id=?",
        bore,
        well);
    int publicNumber=nextNumber(bore,"ACTUAL");
    var metadata=RealtimeDataVersions.summary(snapshot.get("quality_summary_json"));
    if("REALTIME".equals(snapshot.get("source_format")) && metadata.get("realtime_series_key")!=null
        && metadata.get("data_version_no")==null) {
      metadata.put("data_version_no",publicNumber);
      db.update("UPDATE drilling_trajectory_version SET quality_summary_json=? WHERE survey_version_id=?",JSON.toJSONString(metadata),version);
    }
    db.update(
        "INSERT INTO"
            + " drilling_trajectory_version(survey_version_id,wellbore_id,trajectory_kind,trajectory_version_no,content_sha256,reference_json,quality_status,label)"
            + " VALUES(?,?,'ACTUAL',?,?,?,?,?) ON DUPLICATE KEY UPDATE wellbore_id=VALUES(wellbore_id),trajectory_kind=VALUES(trajectory_kind),trajectory_version_no=VALUES(trajectory_version_no),content_sha256=VALUES(content_sha256),reference_json=VALUES(reference_json),quality_status=VALUES(quality_status),label=VALUES(label)",
        version,
        bore,
        publicNumber,
        NativeEngineSupport.hash("legacy:" + version),
        JSON.toJSONString(reference),
        quality,
        "实钻 v" + publicNumber);
    db.update(
        "INSERT INTO"
            + " drilling_trajectory_revision(survey_version_id,revision_type,parent_version_id,changed_from_md,changed_to_md)"
            + " VALUES(?,?,?,?,?)",
        version,
        mode,
        parent,
        affectedFrom,
        snapshot.get("max_md"));
    setHead(bore, "ACTUAL", version, well);
  }
}
