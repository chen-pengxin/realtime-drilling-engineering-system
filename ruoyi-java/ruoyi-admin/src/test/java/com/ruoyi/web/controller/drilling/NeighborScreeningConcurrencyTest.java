package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;

class NeighborScreeningConcurrencyTest {
  @Test void simultaneousRequestsPrepareAnImmutableDescriptorOnceAndFailuresCanRetry() throws Exception {
    var calls=new AtomicInteger();var entered=new CountDownLatch(1);var release=new CountDownLatch(1);
    var engine=new NativeEngineSupport(null){
      @Override public Map<String,Object> json(String path,Object body){
        assertEquals("/anti-collision/screening/describe",path);calls.incrementAndGet();entered.countDown();
        try{assertTrue(release.await(3,TimeUnit.SECONDS));}catch(InterruptedException e){throw new IllegalStateException(e);}
        return Map.of("segments",List.of(Map.of("md",List.of(0,30))));
      }
    };
    var inputs=new TrajectoryInputSupport(null,engine){
      @Override Map<String,Object> prepareNeighbor(Map<String,Object> v,Map<String,Object> t,Map<String,Object> d){return Map.of("stations",List.of());}
    };
    var support=new NeighborScreeningSupport(inputs,engine);
    var describe=NeighborScreeningSupport.class.getDeclaredMethod("describe",Map.class,Map.class,Map.class);describe.setAccessible(true);
    var pool=Executors.newFixedThreadPool(8);
    try{
      var requests=new ArrayList<Future<Object>>();
      for(int i=0;i<8;i++)requests.add(pool.submit(()->describe.invoke(support,Map.of("survey_version_id",1L),Map.of("meridian_convergence",0.),DrillingAlgorithmDefaults.create())));
      assertTrue(entered.await(3,TimeUnit.SECONDS));release.countDown();
      for(var request:requests)assertEquals(Map.of("segments",List.of(Map.of("md",List.of(0,30)))),request.get(3,TimeUnit.SECONDS));
      assertEquals(1,calls.get());
    }finally{release.countDown();pool.shutdownNow();}
    var failures=new AtomicInteger();var failing=new NativeEngineSupport(null){@Override public Map<String,Object> json(String path,Object body){if(failures.getAndIncrement()==0)throw new IllegalStateException("temporary connection failure");return Map.of("segments",List.of());}};
    var retry=new NeighborScreeningSupport(inputs,failing);
    assertThrows(java.lang.reflect.InvocationTargetException.class,()->describe.invoke(retry,Map.of("survey_version_id",2L),Map.of(),DrillingAlgorithmDefaults.create()));
    assertEquals(Map.of("segments",List.of()),describe.invoke(retry,Map.of("survey_version_id",2L),Map.of(),DrillingAlgorithmDefaults.create()));
    assertEquals(2,failures.get());
  }
}
