package com.ruoyi.web.controller.drilling;

import com.ruoyi.common.config.RuoYiConfig;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Objects;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import org.springframework.web.server.ResponseStatusException;

/** Discard originals that have never passed engineering confirmation. */
@Service
public class StagedSourceCleanup {
  private final JdbcTemplate db;
  private final DrillingObjectStorage storage;
  public StagedSourceCleanup(JdbcTemplate db,DrillingObjectStorage storage){this.db=db;this.storage=storage;}

  @Transactional(rollbackFor=Exception.class)
  public boolean discard(Long fileId,String creator) throws IOException {
    var rows=db.queryForList("SELECT * FROM data_file WHERE file_id=? FOR UPDATE",fileId);
    if(rows.isEmpty())return false;
    var file=rows.get(0);
    if(file.get("confirmed_at")!=null)throw new ResponseStatusException(HttpStatus.CONFLICT,"文件已确认，不能作为未确认上传移除");
    if(creator!=null&&!Objects.equals(creator,file.get("create_by")))throw new ResponseStatusException(HttpStatus.FORBIDDEN,"只能取消本人尚未确认的上传文件");
    EngineeringUsageGuard.requireFileUnused(db,fileId);
    if(db.queryForObject("SELECT COUNT(*) FROM drilling_trajectory_version WHERE source_file_id=?",Integer.class,fileId)>0)
      throw new ResponseStatusException(HttpStatus.CONFLICT,"文件已有轨迹版本，不能作为未确认上传移除");
    if(db.queryForObject("SELECT COUNT(*) FROM drilling_file_data_source WHERE file_id=?",Integer.class,fileId)>0)
      throw new ResponseStatusException(HttpStatus.CONFLICT,"文件已有工程业务数据引用，不能作为未确认上传移除");
    String key=Objects.toString(file.get("object_key"),"");
    Path root=Path.of(RuoYiConfig.getProfile()).toAbsolutePath().normalize(),path=root.resolve(key).normalize();
    if(key.isBlank()||!path.startsWith(root)||path.equals(root))throw new IllegalArgumentException("上传文件路径无效");
    boolean shared=db.queryForObject("SELECT COUNT(*) FROM data_file WHERE object_key=? AND file_id<>?",Integer.class,key,fileId)>0;
    byte[] original=null;
    if(!shared){
      if(Files.exists(path))original=Files.readAllBytes(path);
      else if(storage.enabled())try(var object=storage.get(key)){original=object.stream().readAllBytes();}
    }
    db.update("DELETE FROM drilling_file_parse_cache WHERE file_id=?",fileId);
    db.update("DELETE FROM drilling_file_purpose WHERE file_id=?",fileId);
    db.update("DELETE FROM data_file WHERE file_id=? AND confirmed_at IS NULL",fileId);
    if(!shared){
      byte[] backup=original;
      String contentType=Objects.toString(file.get("content_type"),"application/octet-stream");
      // Metadata and original bytes must survive a rolled-back confirmation
      // or discard transaction together, including a failed remote deletion.
      if(backup!=null&&TransactionSynchronizationManager.isSynchronizationActive())
        TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization(){
          @Override public void afterCompletion(int status){
            if(status!=STATUS_ROLLED_BACK)return;
            try{
              Files.createDirectories(path.getParent());Files.write(path,backup);
              storage.put(key,new java.io.ByteArrayInputStream(backup),backup.length,contentType);
            }catch(IOException error){throw new IllegalStateException("未能恢复上传原件",error);}
          }
        });
      storage.remove(key);
      Files.deleteIfExists(path);
    }
    return true;
  }
}
