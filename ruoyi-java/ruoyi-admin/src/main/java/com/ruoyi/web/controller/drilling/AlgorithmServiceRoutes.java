package com.ruoyi.web.controller.drilling;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/** Explicit LAN service addresses; an unset role retains the monolith address. */
@Component
public class AlgorithmServiceRoutes {
  @Value("${drilling.algorithm.url:http://localhost:8000}") private String fallback;
  @Value("${drilling.parsing.url:}") private String parsing;
  @Value("${drilling.prediction.url:}") private String prediction;
  @Value("${drilling.planning.url:}") private String planning;
  @Value("${drilling.training.url:}") private String training;
  @Value("${drilling.connector.url:}") private String connector;
  @Value("${drilling.collision.url:}") private String collision;
  public String endpoint(String path){
    String role=role(path);
    String selected=switch(role){case "parsing"->parsing;case "prediction"->prediction;
      case "planning"->planning;case "training"->training;case "connector"->connector;
      case "collision"->collision;default->fallback;};
    String base=(selected==null||selected.isBlank()?fallback:selected).replaceAll("/api/algorithm/?$","").replaceAll("/$","");
    var uri=java.net.URI.create(base);
    if(!"http".equals(uri.getScheme())&&!"https".equals(uri.getScheme()))throw new IllegalStateException("计算服务地址必须使用 HTTP 或 HTTPS");
    return base+(path.startsWith("/internal/")?path:"/api/algorithm"+path);
  }
  public java.util.Map<String,String> healthEndpoints(){
    var urls=new java.util.LinkedHashMap<String,String>();
    for(var path:new String[]{"/survey/calculate","/internal/connectors/read","/infer","/train/tasks","/trajectory-plan/solve","/anti-collision/network-scan"}){
      String address=endpoint(path);String marker=path.startsWith("/internal/")?path:"/api/algorithm"+path;
      urls.put(role(path),address.substring(0,address.length()-marker.length())+"/health");
    }return urls;
  }
  public static String role(String path){
    if(path.startsWith("/internal/connectors")||path.startsWith("/realtime/"))return "connector";
    if(path.startsWith("/internal/sources")||path.startsWith("/source/")||path.startsWith("/survey/"))return "parsing";
    if(path.startsWith("/trajectory-plan/")||path.startsWith("/internal/trajectory-plan/"))return "planning";
    if(path.startsWith("/anti-collision/")||path.startsWith("/engine/"))return "collision";
    if(path.equals("/infer")||path.startsWith("/prediction/"))return "prediction";
    if(path.startsWith("/train/")||path.startsWith("/models")||path.startsWith("/files")||path.equals("/resources"))return "training";
    return "default";
  }
}
