package com.ruoyi.web.controller.drilling;

import jakarta.servlet.*;
import java.io.IOException;
import java.util.concurrent.Callable;
import org.apache.shiro.subject.ExecutionException;
import org.apache.shiro.subject.Subject;
import org.springframework.boot.web.servlet.FilterRegistrationBean;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.Ordered;

/** Restore only this already-authorized SSE request's subject during async completion. */
@Configuration(proxyBeanMethods=false)
public class AutomationStreamSecurityContext {
  static final String SUBJECT_ATTRIBUTE=AutomationStreamSecurityContext.class.getName()+".subject";

  @Bean public FilterRegistrationBean<Filter> automationAsyncSubjectFilter(){
    var registration=new FilterRegistrationBean<Filter>(AutomationStreamSecurityContext::continueRequest);
    registration.setName("automationAsyncSubject");
    registration.addUrlPatterns("/api/drilling/*");
    registration.setDispatcherTypes(DispatcherType.ASYNC);
    registration.setAsyncSupported(true);
    registration.setOrder(Ordered.HIGHEST_PRECEDENCE+10);
    return registration;
  }

  static void continueRequest(ServletRequest request,ServletResponse response,FilterChain chain) throws IOException,ServletException {
    if(request.getDispatcherType()!=DispatcherType.ASYNC||!(request.getAttribute(SUBJECT_ATTRIBUTE) instanceof Subject subject)){
      chain.doFilter(request,response);return;
    }
    try{
      subject.execute((Callable<Void>)()->{chain.doFilter(request,response);return null;});
    }catch(ExecutionException error){
      var cause=error.getCause();
      if(cause instanceof IOException io)throw io;
      if(cause instanceof ServletException servlet)throw servlet;
      if(cause instanceof RuntimeException runtime)throw runtime;
      throw new ServletException(cause);
    }
  }
}
