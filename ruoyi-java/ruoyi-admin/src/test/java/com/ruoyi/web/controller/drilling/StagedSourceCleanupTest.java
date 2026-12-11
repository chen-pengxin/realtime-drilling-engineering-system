package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import com.ruoyi.common.config.RuoYiConfig;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import org.junit.jupiter.api.*;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.support.*;
import org.springframework.web.server.ResponseStatusException;

class StagedSourceCleanupTest {
  @TempDir Path directory;
  String previousProfile;
  Database db;
  Storage storage;
  StagedSourceCleanup cleanup;
  Path original;

  @BeforeEach void setup() throws IOException {
    previousProfile=RuoYiConfig.getProfile();new RuoYiConfig().setProfile(directory.toString());
    db=new Database();storage=new Storage();cleanup=new StagedSourceCleanup(db,storage);
    original=directory.resolve("drilling-files/1/original.docx");
    Files.createDirectories(original.getParent());Files.writeString(original,"original bytes");
    TransactionSynchronizationManager.initSynchronization();
  }
  @AfterEach void teardown(){
    TransactionSynchronizationManager.clearSynchronization();
    new RuoYiConfig().setProfile(previousProfile);
  }

  @Test void removesOriginalCachePurposesAndFileRow() throws Exception {
    assertTrue(cleanup.discard(71L,"admin"));
    assertFalse(Files.exists(original));assertEquals(List.of("drilling-files/1/original.docx"),storage.removed);
    assertEquals(3,db.deletes.size());assertTrue(db.deletes.get(2).contains("data_file"));
    complete(TransactionSynchronization.STATUS_COMMITTED);
    assertFalse(Files.exists(original));
  }
  @Test void sharedOriginalIsPreservedWhileOnlySelectedMetadataIsRemoved() throws Exception {
    db.shared=true;
    assertTrue(cleanup.discard(71L,null));
    assertEquals("original bytes",Files.readString(original));assertTrue(storage.removed.isEmpty());
    assertEquals(3,db.deletes.size());
  }
  @Test void confirmedOrAnotherOperatorsUploadCannotBeCancelled(){
    db.file.put("confirmed_at","2026-12-11");
    assertThrows(ResponseStatusException.class,()->cleanup.discard(71L,"admin"));
    db.file.remove("confirmed_at");
    assertThrows(ResponseStatusException.class,()->cleanup.discard(71L,"other"));
    assertTrue(db.deletes.isEmpty());assertTrue(Files.exists(original));
  }
  @Test void businessReferencesAndHistoricalTrajectoryProtectOriginal(){
    for(String match:List.of("drilling_trajectory_head","drilling_neighbor_selection","anti_collision_task_well","trajectory_plan","prediction_task","WHERE source_file_id=?","drilling_file_data_source")){
      db.reference=match;
      assertThrows(ResponseStatusException.class,()->cleanup.discard(71L,null),match);
      assertTrue(db.deletes.isEmpty());assertTrue(Files.exists(original));assertTrue(storage.removed.isEmpty());
    }
  }
  @Test void pathOutsideProfileIsRejected(){
    db.file.put("object_key","../outside.docx");
    assertThrows(IllegalArgumentException.class,()->cleanup.discard(71L,null));
    assertTrue(db.deletes.isEmpty());assertTrue(Files.exists(original));
  }
  @Test void outerTransactionRollbackRestoresOriginalBytes() throws Exception {
    cleanup.discard(71L,null);assertFalse(Files.exists(original));
    complete(TransactionSynchronization.STATUS_ROLLED_BACK);
    assertEquals("original bytes",Files.readString(original));
    assertArrayEquals("original bytes".getBytes(),storage.restored);
  }
  @Test void remoteDeletionFailureIsPropagatedAndRollbackRestoresRemoteCopy(){
    storage.fail=true;
    assertThrows(IOException.class,()->cleanup.discard(71L,null));
    complete(TransactionSynchronization.STATUS_ROLLED_BACK);
    assertEquals("original bytes",assertDoesNotThrow(()->Files.readString(original)));
    assertArrayEquals("original bytes".getBytes(),storage.restored);
  }
  @Test void databaseFailureDoesNotDeleteOriginal(){
    db.failDelete=true;
    assertThrows(IllegalStateException.class,()->cleanup.discard(71L,null));
    assertTrue(Files.exists(original));assertTrue(storage.removed.isEmpty());
  }
  @Test void alreadyAbsentFileIsHarmless() throws Exception {
    db.absent=true;assertFalse(cleanup.discard(71L,null));assertTrue(db.deletes.isEmpty());
  }
  void complete(int status){for(var sync:TransactionSynchronizationManager.getSynchronizations())sync.afterCompletion(status);}

  static final class Database extends JdbcTemplate {
    Map<String,Object> file=new HashMap<>(Map.of("file_id",71L,"create_by","admin","object_key","drilling-files/1/original.docx"));
    List<String> deletes=new ArrayList<>();boolean shared,absent,failDelete;String reference="";
    @Override public List<Map<String,Object>> queryForList(String sql,Object...args){assertTrue(sql.contains("FOR UPDATE"));return absent?List.of():List.of(file);}
    @Override public <T>T queryForObject(String sql,Class<T> type,Object...args){return type.cast(sql.contains("object_key=?")?(shared?1:0):!reference.isEmpty()&&sql.contains(reference)?1:0);}
    @Override public int update(String sql,Object...args){if(failDelete)throw new IllegalStateException("database unavailable");deletes.add(sql);return 1;}
  }
  static final class Storage extends DrillingObjectStorage {
    List<String> removed=new ArrayList<>();byte[] restored;boolean fail;
    Storage(){super("","","","");}
    @Override public void remove(String key) throws IOException {removed.add(key);if(fail)throw new IOException("remote unavailable");}
    @Override public void put(String key,InputStream stream,long size,String type) throws IOException {restored=stream.readAllBytes();}
  }
}
