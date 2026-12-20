package com.ruoyi.web.controller.drilling;

import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;

/** One location for file-to-business-record relationships; record values are never copied here. */
final class FileDataSources {
  static final Set<String> TABLES=Set.of("drilling_block","drilling_well_group","drilling_well","drilling_trajectory_version","drilling_target","drilling_trajectory_target_point","drilling_wellbore_basic","drilling_formation","drilling_bha_run","drilling_stabilizer","drilling_motor","drilling_bit","drilling_time","drilling_mud_property","drilling_daily_log","drilling_borehole_diameter","drilling_mwd_measurement");
  static void link(JdbcTemplate db,Object file,String table,Object record,String location){
    link(db,file,table,record,location,null);
  }
  static void link(JdbcTemplate db,Object file,String table,Object record,String location,Object sourceRow){
    if(file==null||record==null)return;if(!TABLES.contains(table))throw new IllegalArgumentException("不支持的数据来源表");
    // Trajectory versions already have a typed file foreign key. Keep that single relationship;
    // never also register the same version in the generic record relationship table.
    if(table.equals("drilling_trajectory_version")){db.update("UPDATE drilling_trajectory_version SET source_file_id=? WHERE survey_version_id=?",file,record);return;}
    String pk=switch(table){case "drilling_block"->"block_id";case "drilling_well_group"->"well_group_id";case "drilling_well"->"well_id";case "drilling_trajectory_version"->"survey_version_id";case "drilling_target"->"target_id";case "drilling_trajectory_target_point"->"target_point_id";case "drilling_wellbore_basic"->"wellbore_id";case "drilling_mwd_measurement"->"measurement_id";default->"record_id";};
    if(db.queryForObject("SELECT COUNT(*) FROM "+table+" WHERE "+pk+"=?",Integer.class,record)!=1)throw new IllegalArgumentException("来源关联的正式数据不存在");
    db.update("INSERT IGNORE INTO drilling_file_data_source(file_id,data_table,data_record_id,source_location,source_row_no) VALUES(?,?,?,?,?)",file,table,record,Objects.toString(location,""),sourceRow==null?0:Integer.parseInt(sourceRow.toString()));
  }
  static void inheritTrajectory(JdbcTemplate db,Object child,Object parent){
    db.update("UPDATE drilling_trajectory_version child JOIN drilling_trajectory_version parent ON parent.survey_version_id=? SET child.source_file_id=parent.source_file_id WHERE child.survey_version_id=?",parent,child);
  }
  private FileDataSources(){}
}
