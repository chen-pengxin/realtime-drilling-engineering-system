package com.ruoyi.web.controller.drilling.centers;

import static org.junit.jupiter.api.Assertions.*;
import org.junit.jupiter.api.Test;

class ConnectorRetryPolicyTest {
 @Test void failureRetryIsCappedIndependentlyOfFailureCount(){
  for(int failure:new int[]{1,2,3,100,1000000}){
   long retry=ConnectorCenterController.retryDelayMillis(failure);
   assertTrue(retry>=1000&&retry<=2000);
  }
 }
}
