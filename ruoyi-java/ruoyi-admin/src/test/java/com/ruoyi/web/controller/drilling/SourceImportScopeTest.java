package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import com.alibaba.fastjson.JSON;
import com.ruoyi.common.utils.spring.SpringUtils;
import com.ruoyi.framework.security.DrillingDataScope;
import java.lang.reflect.InvocationTargetException;
import java.util.*;
import org.apache.shiro.authz.UnauthorizedException;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.support.DefaultListableBeanFactory;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;

/** Staged original ownership and trajectory destination are independent scopes. No real database. */
class SourceImportScopeTest {
  static final long SOURCE=2134,EXTRACTION=213400001,BORE=501,WELL=401;
  static class Fixture extends JdbcTemplate {
    long sourceGroup=80;
    boolean denySource,denyDestination;
    final List<Long> reads=new ArrayList<>(),writes=new ArrayList<>();
    Map<String,Object> preview;
    final Map<String,Object> payload=Map.of("kind","ACTUAL","locator","sheet:survey:header:1",
        "rows",List.of(Map.of("md",0,"inclination",0,"azimuth",0),Map.of("md",100,"inclination",10,"azimuth",0)),"reference",Map.of("length_unit","m"));
    @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
      if(sql.startsWith("SELECT e.*")){
        assertEquals(EXTRACTION,((Number)args[0]).longValue());
        return Objects.equals(args[1],sourceGroup)?List.of(new LinkedHashMap<>(Map.of("source_id",SOURCE,"extraction_id",EXTRACTION,"source_well_group_id",sourceGroup,"payload_json",JSON.toJSONString(payload)))):List.of();
      }
      if(sql.startsWith("SELECT r.*")){
        assertEquals(sourceGroup,args[0]);assertEquals(SOURCE,args[1]);
        return List.of(new LinkedHashMap<>(Map.of("source_id",SOURCE,"well_group_id",sourceGroup,"status","CONFIRMED","metadata_json","{}","confirmed_json","{\"reference_edited\":true}")));
      }
      if(sql.startsWith("SELECT f.*"))return List.of(Map.of("file_id",SOURCE,"well_group_id",sourceGroup));
      if(sql.startsWith("SELECT extraction_id,payload_json"))return List.of(Map.of("extraction_id",EXTRACTION,"payload_json",JSON.toJSONString(payload)));
      if(sql.startsWith("SELECT extraction_id,locator"))return List.of(Map.of("extraction_id",EXTRACTION,"payload_json",JSON.toJSONString(payload)));
      if(sql.startsWith("SELECT b.*")){
        assertEquals(81L,args[0]);assertEquals(BORE,args[1]);return List.of(Map.of("wellbore_id",BORE,"well_id",WELL));
      }
      if(sql.startsWith("SELECT b.wellbore_id,b.well_id,w.well_code"))return List.of();
      throw new AssertionError(sql);
    }
    @Override public <T>T queryForObject(String sql,Class<T> type,Object... args){
      assertEquals("SELECT well_group_id FROM drilling_well WHERE well_id=?",sql);return type.cast(81L);
    }
    @Override public int update(String sql,Object... args){throw new AssertionError("The preview cannot write business data");}
    SourceRegistryController controller(){
      var registry=new SourceRegistrySupport(this);
      var content=new SourceContentService(registry){@Override public void ensure(Long source){assertEquals(SOURCE,source);}};
      var library=new EngineeringLibraryService(registry,null){@Override public List<Map<String,Object>> sourceAssociations(Long source){return List.of();}};
      var versions=new TrajectoryVersionSupport(registry){
        @Override public void lockWell(Long well){assertEquals(WELL,well);}
        @Override public Long head(Long bore,String kind){assertEquals(BORE,bore);assertEquals("ACTUAL",kind);return null;}
      };
      var engine=new NativeEngineSupport(this){
        @Override public Map<String,Object> config(Long group){assertEquals(81L,group);return Map.of();}
        @Override public Map<String,Object> json(String path,Object body){assertEquals("/source/preview",path);preview=SourceRegistryController.obj(body);return Map.of("has_error",true);}
      };
      return new SourceRegistryController(registry,engine,null,versions,null,library,content,null,new DataSourceTransactionManager());
    }
  }
  static Map<String,Object> request(){return Map.of("wellboreId",BORE,"kind","ACTUAL","importMode","FULL");}
  static Object invoke(Object target,String name,Class<?>[] types,Object... args)throws Throwable{
    var method=SourceRegistryController.class.getDeclaredMethod(name,types);method.setAccessible(true);
    try{return method.invoke(target,args);}catch(InvocationTargetException e){throw e.getCause();}
  }
  interface Check {void run()throws Throwable;}
  static void withScope(Fixture fixture,Check check)throws Throwable{
    var field=SpringUtils.class.getDeclaredField("beanFactory");field.setAccessible(true);var previous=field.get(null);
    var factory=new DefaultListableBeanFactory();factory.registerSingleton("scope",new DrillingDataScope(fixture,null){
      @Override public void requireAccess(Long group){fixture.reads.add(group);if(group==80L&&fixture.denySource)throw new UnauthorizedException("source denied");assertTrue(group==80L||group==81L);}
      @Override public void requireRole(Long group,String... roles){fixture.writes.add(group);assertEquals(81L,group);if(fixture.denyDestination)throw new UnauthorizedException("destination denied");}
    });new SpringUtils().postProcessBeanFactory(factory);
    try{check.run();}finally{field.set(null,previous);}
  }
  @Test void automaticPublicationReadsStagedSourceAndChecksDestinationSeparately()throws Throwable{
    var f=new Fixture();withScope(f,()->{
      var error=assertThrows(IllegalArgumentException.class,()->invoke(f.controller(),"autoCreateTrajectoryVersion",new Class<?>[]{Long.class,Map.class,Long.class,String.class},81L,Map.of("wellbore_id",BORE,"well_id",WELL),SOURCE,"ACTUAL"));
      assertEquals("存在冲突或非法点，请处理后提交",error.getMessage());
      assertNotNull(f.preview);assertEquals("ACTUAL",f.preview.get("kind"));assertEquals(f.payload.get("rows"),f.preview.get("rows"));
      assertTrue(f.reads.contains(80L));assertTrue(f.reads.contains(81L));assertTrue(f.writes.contains(81L));
    });
  }
  @Test void directEndpointsCannotReadAFileFromAnotherGroup()throws Throwable{
    var f=new Fixture();withScope(f,()->{
      assertThrows(IllegalArgumentException.class,()->f.controller().preview(81L,EXTRACTION,request()));
      assertThrows(IllegalArgumentException.class,()->f.controller().commit(81L,EXTRACTION,request()));
      assertNull(f.preview);
    });
  }
  @Test void automaticPublicationStillRequiresAccessToOriginal()throws Throwable{
    var f=new Fixture();f.denySource=true;withScope(f,()->{
      assertThrows(UnauthorizedException.class,()->invoke(f.controller(),"commitFromSource",new Class<?>[]{Long.class,Long.class,Long.class,Map.class},81L,80L,EXTRACTION,request()));
      assertNull(f.preview);
    });
  }
  @Test void automaticPublicationStillRequiresDestinationWritePermission()throws Throwable{
    var f=new Fixture();f.denyDestination=true;withScope(f,()->{
      assertThrows(UnauthorizedException.class,()->invoke(f.controller(),"commitFromSource",new Class<?>[]{Long.class,Long.class,Long.class,Map.class},81L,80L,EXTRACTION,request()));
      assertNull(f.preview);
    });
  }
  @Test void sameGroupImportKeepsItsOriginalPreviewValidation()throws Throwable{
    var f=new Fixture();f.sourceGroup=81;withScope(f,()->{
      var error=assertThrows(IllegalArgumentException.class,()->f.controller().commit(81L,EXTRACTION,request()));
      assertEquals("存在冲突或非法点，请处理后提交",error.getMessage());assertNotNull(f.preview);
    });
  }
  @Test void reviewResponseUsesCurrentFileOwnerAfterAssociationMovesIt()throws Throwable{
    var f=new Fixture();withScope(f,()->{
      var controller=f.controller();
      assertEquals(80L,invoke(controller,"sourceReadGroup",new Class<?>[]{Long.class,Long.class},SOURCE,80L));
      f.sourceGroup=81;
      var group=(Long)invoke(controller,"sourceReadGroup",new Class<?>[]{Long.class,Long.class},SOURCE,80L);
      assertEquals(81L,group);assertEquals(81L,controller.reviewSummary(group,SOURCE).get("source_well_group_id"));
    });
  }
}
