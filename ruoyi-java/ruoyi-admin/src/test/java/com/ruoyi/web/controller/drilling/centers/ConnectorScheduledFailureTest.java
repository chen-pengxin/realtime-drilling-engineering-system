package com.ruoyi.web.controller.drilling.centers;

import static org.junit.jupiter.api.Assertions.*;
import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.Test;

class ConnectorScheduledFailureTest {
  static class Controller extends ConnectorCenterController {
    final List<Long> revoked=new ArrayList<>();
    Controller(){super(null,null,null,null,null,null);}
    @Override void disableRevoked(Long id){revoked.add(id);}
  }
  @Test void transientDatabaseFailureDoesNotRevokeAnAuthorizedReceiver(){
    var controller=new Controller();
    controller.scheduledFailure(8L,new org.springframework.dao.CannotAcquireLockException("retry"));
    controller.scheduledFailure(8L,new java.util.concurrent.ExecutionException(new java.io.IOException("transport")));
    assertTrue(controller.revoked.isEmpty());
    controller.closeWorkers();
  }
  @Test void WrappedPermissionFailureStillDisablesTheReceiver(){
    var controller=new Controller();
    controller.scheduledFailure(8L,new java.util.concurrent.ExecutionException(new org.apache.shiro.authz.UnauthorizedException()));
    controller.scheduledFailure(9L,new org.apache.shiro.authc.DisabledAccountException());
    assertEquals(List.of(8L,9L),controller.revoked);
    controller.closeWorkers();
  }
}
