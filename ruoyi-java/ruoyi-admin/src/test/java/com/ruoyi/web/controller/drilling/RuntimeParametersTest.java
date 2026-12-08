package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import java.util.concurrent.*;
import org.junit.jupiter.api.Test;

class RuntimeParametersTest {
  private Map<String,Object> defaults(){var values=new LinkedHashMap<String,Object>();for(var spec:RuntimeParameters.schema())values.put(spec.get("key").toString(),spec.get("default"));return values;}
  @Test void rejectsInvalidConfigBeforeItCanChangeAnyResource(){
    var values=defaults();assertEquals(values,RuntimeParameters.validate(values));
    values.put("planning.workers",2.5);assertThrows(IllegalArgumentException.class,()->RuntimeParameters.validate(values));
    values.put("planning.workers",2);values.put("parsing.outstanding",1);assertThrows(IllegalArgumentException.class,()->RuntimeParameters.validate(values));
    values.put("parsing.outstanding",4);values.put("training.callbackMaxDelaySeconds",0.1);assertThrows(IllegalArgumentException.class,()->RuntimeParameters.validate(values));
    values.put("training.callbackMaxDelaySeconds",8);values.put("hidden",1);assertThrows(IllegalArgumentException.class,()->RuntimeParameters.validate(values));
  }
  @Test void loweringWorkerLimitCompletesRunningAndQueuedWorkWithoutReplacingTheQueue() throws Exception {
    var pool=new ThreadPoolExecutor(2,2,0,TimeUnit.SECONDS,new ArrayBlockingQueue<>(4));
    var entered=new CountDownLatch(2);var finish=new CountDownLatch(1);var completed=new java.util.concurrent.atomic.AtomicInteger();
    try{
      var first=pool.submit(()->{entered.countDown();try{assertTrue(finish.await(3,TimeUnit.SECONDS));}catch(InterruptedException e){throw new RuntimeException(e);}completed.incrementAndGet();});
      var second=pool.submit(()->{entered.countDown();try{assertTrue(finish.await(3,TimeUnit.SECONDS));}catch(InterruptedException e){throw new RuntimeException(e);}completed.incrementAndGet();});
      assertTrue(entered.await(2,TimeUnit.SECONDS));var queued=pool.submit(completed::incrementAndGet);var original=pool.getQueue();
      RuntimeParameters.resize(pool,1);assertSame(original,pool.getQueue());finish.countDown();first.get(3,TimeUnit.SECONDS);second.get(3,TimeUnit.SECONDS);queued.get(3,TimeUnit.SECONDS);
      assertEquals(3,completed.get());assertEquals(1,pool.getMaximumPoolSize());
      RuntimeParameters.resize(pool,3);assertEquals(3,pool.getCorePoolSize());assertEquals(3,pool.getMaximumPoolSize());
    }finally{finish.countDown();pool.shutdownNow();}
  }
}
