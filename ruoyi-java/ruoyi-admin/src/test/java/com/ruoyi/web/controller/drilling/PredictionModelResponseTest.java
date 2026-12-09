package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;

class PredictionModelResponseTest {
  @Test void nullOrMalformedJsonBecomesAHandledModelResultError() throws Exception {
    var parse=PredictionTaskController.class.getDeclaredMethod("object",String.class);parse.setAccessible(true);
    for(String body:List.of("null","not-json","[]")) {
      var failure=assertThrows(java.lang.reflect.InvocationTargetException.class,()->parse.invoke(null,body));
      assertInstanceOf(IllegalArgumentException.class,failure.getCause());
      assertEquals("MODEL_INVALID_RESULT",PredictionModelResponse.failure(failure.getCause()).get("code"));
    }
  }
  @Test void distinguishesTimeoutAndUnavailableWithoutExposingServerDetails(){
    assertEquals("MODEL_TIMEOUT",PredictionModelResponse.failure(new IllegalStateException(new java.net.http.HttpTimeoutException("secret"))).get("code"));
    assertEquals("MODEL_UNAVAILABLE",PredictionModelResponse.failure(new java.net.ConnectException("secret")).get("code"));
    assertFalse(PredictionModelResponse.failure(new IllegalArgumentException("secret")).toString().contains("secret"));
  }
  @Test void rejectsEmptyAndNonfiniteOutput(){
    assertThrows(IllegalArgumentException.class,()->PredictionModelResponse.validate(Map.of()));
    var point=new HashMap<String,Object>(Map.of("md",10,"inclination",2,"azimuth",30,"north",1,"east",2,"tvd",9));
    assertDoesNotThrow(()->PredictionModelResponse.validate(Map.of("predicted_stations",List.of(point))));
    point.put("north",Double.NaN);
    assertThrows(IllegalArgumentException.class,()->PredictionModelResponse.validate(Map.of("predicted_stations",List.of(point))));
  }
}
