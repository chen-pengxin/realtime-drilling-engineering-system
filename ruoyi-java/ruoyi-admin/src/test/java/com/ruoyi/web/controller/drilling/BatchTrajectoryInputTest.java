package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import java.lang.reflect.Proxy;
import java.sql.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.PreparedStatementCreator;
import org.springframework.jdbc.core.ResultSetExtractor;
import org.springframework.beans.factory.support.DefaultListableBeanFactory;
import com.ruoyi.common.utils.spring.SpringUtils;
import com.ruoyi.framework.security.DrillingDataScope;

class BatchTrajectoryInputTest {
  @Test void boundedCacheEvictionCannotRemoveThisRequestsStations() throws Exception {
    var beanFactory=SpringUtils.class.getDeclaredField("beanFactory");beanFactory.setAccessible(true);
    var previous=beanFactory.get(null);var factory=new DefaultListableBeanFactory();int[] access={0},reads={0};
    factory.registerSingleton("scope",new DrillingDataScope(new JdbcTemplate(),null){
      @Override public void requireAccess(Long field){assertEquals(13L,field);access[0]++;}
    });
    new SpringUtils().postProcessBeanFactory(factory);
    try {
      var db=new JdbcTemplate(){
        @Override public List<Map<String,Object>> queryForList(String sql,Object... args){
          reads[0]++;
          if(sql.contains("FROM drilling_trajectory_version"))return List.of(1L,2L,3L).stream().map(id->new HashMap<String,Object>(Map.of("survey_version_id",id,"reference_json","{}"))).map(row->(Map<String,Object>)row).toList();
          throw new AssertionError("Station rows must stream instead of materializing JDBC maps");
        }
        @Override public <T>T query(PreparedStatementCreator creator,ResultSetExtractor<T> extractor){
          reads[0]++;
          return stream(creator,extractor,List.of(2L,3L),2);
        }
      };
      var inputs=new TrajectoryInputSupport(db,null);var cache=new TrajectoryStationCache(1,10);
      cache.put("1",List.of(Map.of("md",0),Map.of("md",10)));
      var stored=TrajectoryInputSupport.class.getDeclaredField("storedCache");stored.setAccessible(true);stored.set(inputs,cache);
      var versions=inputs.versions(13L,List.of(1L,2L,3L));
      for(var v:versions.values())assertEquals(2,AutomationInputs.rows(v.get("stations")).size());
      assertEquals(10.,AutomationInputs.rows(versions.get(2L).get("stations")).get(1).get("md"));
      assertThrows(UnsupportedOperationException.class,()->AutomationInputs.rows(versions.get(2L).get("stations")).get(0).put("md",99));
      assertEquals(1,access[0]);assertEquals(2,reads[0]);assertEquals(1,cache.size());
    } finally {beanFactory.set(null,previous);}
  }

  @Test void concurrentColdReadsShareFullImmutableGeometryAndRetainNulls() throws Exception {
    var reads=new AtomicInteger();var membershipReads=new AtomicInteger();
    var db=new JdbcTemplate(){
      @Override public List<Map<String,Object>> queryForList(String sql,Object...args){
        assertTrue(sql.contains("FROM drilling_trajectory_version"));membershipReads.incrementAndGet();
        return List.of(new HashMap<>(Map.of("survey_version_id",7L,"reference_json","{}")));
      }
      @Override public <T>T query(PreparedStatementCreator creator,ResultSetExtractor<T> extractor){
        reads.incrementAndGet();return stream(creator,extractor,List.of(7L),10000);
      }
    };
    var inputs=new TrajectoryInputSupport(db,null);var cache=new TrajectoryStationCache(2,20000);
    var field=TrajectoryInputSupport.class.getDeclaredField("storedCache");field.setAccessible(true);field.set(inputs,cache);
    try(var workers=Executors.newFixedThreadPool(8)){
      var start=new CountDownLatch(1);var futures=new ArrayList<Future<List<Map<String,Object>>>>();
      for(int i=0;i<8;i++)futures.add(workers.submit(()->{start.await();return AutomationInputs.rows(inputs.versionsForAutomation(13L,List.of(7L)).get(7L).get("stations"));}));
      start.countDown();var first=futures.get(0).get(10,TimeUnit.SECONDS);
      for(var future:futures)assertSame(first,future.get(10,TimeUnit.SECONDS));
      assertEquals(10000,first.size());assertEquals(99990.,first.get(9999).get("md"));
      assertNull(first.get(0).get("north"));assertEquals(10.,first.get(1).get("north"));
      assertEquals(109.69776007593912,first.get(9999).get("azimuth"));
      assertThrows(UnsupportedOperationException.class,()->first.clear());
      assertEquals(1,reads.get());assertEquals(8,membershipReads.get());
    }
  }

  @SuppressWarnings("unchecked")
  private static <T>T proxy(Class<T> type,java.lang.reflect.InvocationHandler handler){return (T)Proxy.newProxyInstance(type.getClassLoader(),new Class<?>[]{type},handler);}

  private static <T>T stream(PreparedStatementCreator creator,ResultSetExtractor<T> extractor,List<Long> ids,int count){
    try{
      var bindings=new TreeMap<Integer,Long>();int[] fetchSize={0};
      PreparedStatement statement=proxy(PreparedStatement.class,(p,m,a)->switch(m.getName()){
        case "setLong"->{bindings.put((Integer)a[0],(Long)a[1]);yield null;}
        case "setFetchSize"->{fetchSize[0]=(Integer)a[0];yield null;}
        case "close"->null;
        default->throw new AssertionError(m.getName());
      });
      Connection connection=proxy(Connection.class,(p,m,a)->{
        assertEquals("prepareStatement",m.getName());assertTrue(a[0].toString().contains("ORDER BY survey_version_id,md"));
        assertEquals(ResultSet.TYPE_FORWARD_ONLY,a[1]);assertEquals(ResultSet.CONCUR_READ_ONLY,a[2]);return statement;
      });
      creator.createPreparedStatement(connection);assertEquals(Integer.MIN_VALUE,fetchSize[0]);assertEquals(ids,new ArrayList<>(bindings.values()));
      int[] row={-1};boolean[] wasNull={false};
      ResultSet result=proxy(ResultSet.class,(p,m,a)->switch(m.getName()){
        case "next"->++row[0]<ids.size()*count;
        case "getLong"->ids.get(row[0]/count);
        case "getDouble"->{
          int column=(Integer)a[0],index=row[0]%count;wasNull[0]=column==5&&index==0;
          yield wasNull[0]?0.:switch(column){case 2,5,7->index*10.;case 4->109.69776007593912;default->0.;};
        }
        case "wasNull"->wasNull[0];
        default->throw new AssertionError(m.getName());
      });
      return extractor.extractData(result);
    }catch(SQLException failure){throw new AssertionError(failure);}
  }
}
