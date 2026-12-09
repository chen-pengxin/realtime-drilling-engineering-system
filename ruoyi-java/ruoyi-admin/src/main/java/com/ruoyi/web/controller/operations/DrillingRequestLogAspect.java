package com.ruoyi.web.controller.operations;

import org.aspectj.lang.ProceedingJoinPoint;
import org.aspectj.lang.annotation.*;
import org.springframework.stereotype.Component;
import org.springframework.web.context.request.*;

/** Technical request outcomes go to the application log; business changes log once in their transaction. */
@Aspect
@Component
public class DrillingRequestLogAspect {
  private static final org.slf4j.Logger LOG=org.slf4j.LoggerFactory.getLogger(DrillingRequestLogAspect.class);
  @Around("(within(com.ruoyi.web.controller.drilling..*) || within(com.ruoyi.web.controller.operations..*)) && @within(org.springframework.web.bind.annotation.RestController) && execution(public * *(..))")
  public Object record(ProceedingJoinPoint join) throws Throwable {
    var attrs=RequestContextHolder.getRequestAttributes();
    if(!(attrs instanceof ServletRequestAttributes request))return join.proceed();
    long start=System.nanoTime();
    try{return join.proceed();}
    catch(Throwable error){
      LOG.warn("request method={} path={} duration_ms={} error_type={}",request.getRequest().getMethod(),
        request.getRequest().getRequestURI(),(System.nanoTime()-start)/1000000,error.getClass().getSimpleName());
      throw error;
    }
  }
}
