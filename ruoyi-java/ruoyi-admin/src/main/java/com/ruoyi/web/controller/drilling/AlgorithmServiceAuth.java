package com.ruoyi.web.controller.drilling;

import java.net.URI;
import java.net.http.HttpRequest;

/** Internal compute-service identity; never forwards the user's database password. */
public final class AlgorithmServiceAuth {
  private AlgorithmServiceAuth() {}
  public static HttpRequest.Builder request(URI uri){
    var builder=HttpRequest.newBuilder(uri);
    String token=System.getenv("DRILLING_SERVICE_TOKEN");
    if(token!=null&&!token.isBlank())builder.header("X-Algorithm-Token",token);
    return builder;
  }
}
