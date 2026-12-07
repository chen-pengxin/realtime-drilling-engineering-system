package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import jakarta.servlet.*;
import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import java.lang.reflect.Proxy;
import java.net.SocketTimeoutException;
import java.util.concurrent.atomic.AtomicBoolean;
import org.apache.shiro.SecurityUtils;
import org.apache.shiro.mgt.DefaultSecurityManager;
import org.apache.shiro.subject.Subject;
import org.apache.shiro.util.ThreadContext;
import org.junit.jupiter.api.Test;
import org.springframework.http.converter.HttpMessageNotWritableException;
import org.springframework.web.context.request.async.AsyncRequestNotUsableException;
import com.ruoyi.framework.web.exception.GlobalExceptionHandler;

class AutomationStreamSecurityContextTest {
  private HttpServletRequest request(DispatcherType dispatcher,Subject subject){
    return (HttpServletRequest)Proxy.newProxyInstance(getClass().getClassLoader(),new Class<?>[]{HttpServletRequest.class},(proxy,method,args)->switch(method.getName()){
      case "getDispatcherType"->dispatcher;
      case "getAttribute"->AutomationStreamSecurityContext.SUBJECT_ATTRIBUTE.equals(args[0])?subject:null;
      case "getRequestURI"->"/api/drilling/well-groups/1/automation/events";
      default->null;
    });
  }
  @Test void asyncCompletionRestoresOnlyTheAuthorizedSubjectAndCleansThread() throws Exception {
    var manager=new DefaultSecurityManager();var subject=new Subject.Builder(manager).buildSubject();
    assertNull(ThreadContext.getSubject());assertNull(ThreadContext.getSecurityManager());
    var called=new AtomicBoolean();
    AutomationStreamSecurityContext.continueRequest(request(DispatcherType.ASYNC,subject),null,(req,res)->{
      called.set(true);assertSame(subject,SecurityUtils.getSubject());assertSame(manager,SecurityUtils.getSecurityManager());
    });
    assertTrue(called.get());assertNull(ThreadContext.getSubject());assertNull(ThreadContext.getSecurityManager());
  }
  @Test void missingCaptureDoesNotCreateOrGrantASubject() throws Exception {
    var called=new AtomicBoolean();
    AutomationStreamSecurityContext.continueRequest(request(DispatcherType.ASYNC,null),null,(req,res)->{called.set(true);assertNull(ThreadContext.getSubject());});
    assertTrue(called.get());
  }
  @Test void filterDoesNotReplaceInitialRequestAuthentication() throws Exception {
    var subject=new Subject.Builder(new DefaultSecurityManager()).buildSubject();
    AutomationStreamSecurityContext.continueRequest(request(DispatcherType.REQUEST,subject),null,(req,res)->assertNull(ThreadContext.getSubject()));
  }
  @Test void completionFailuresKeepTheirTypeAndAlwaysCleanThread() {
    var subject=new Subject.Builder(new DefaultSecurityManager()).buildSubject();var failure=new IOException("closed");
    assertSame(failure,assertThrows(IOException.class,()->AutomationStreamSecurityContext.continueRequest(request(DispatcherType.ASYNC,subject),null,(req,res)->{throw failure;})));
    assertNull(ThreadContext.getSubject());assertNull(ThreadContext.getSecurityManager());
  }
  @Test void disconnectedResponseIsNotWrittenAgainButRealSerializationFailureRemainsAnError(){
    var handler=new GlobalExceptionHandler();
    var closed=new HttpMessageNotWritableException("response closed",new AsyncRequestNotUsableException("write failed",new SocketTimeoutException()));
    assertNull(handler.handleRuntimeException(closed,request(DispatcherType.REQUEST,null)));
    assertNotNull(handler.handleRuntimeException(new HttpMessageNotWritableException("invalid business value"),request(DispatcherType.REQUEST,null)));
  }
  @Test void checkedStreamDisconnectIsHandledWithoutHidingServerIoErrors(){
    var handler=new GlobalExceptionHandler();
    assertNull(handler.handleException(new AsyncRequestNotUsableException("response already closed"),request(DispatcherType.ASYNC,null)));
    assertNotNull(handler.handleException(new IOException("server file could not be read"),request(DispatcherType.REQUEST,null)));
  }
}
