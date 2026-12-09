package com.ruoyi.web.controller.drilling;

import java.util.List;
import java.util.Map;

/** Reject incomplete model output before it can appear as a successful prediction. */
final class PredictionModelResponse {
  static void validate(Map<String,Object> result) {
    Object raw=result==null?null:result.get("predicted_stations");
    List<?> points=raw instanceof List<?> rows?rows:
        result!=null&&result.get("predicted_pose") instanceof Map<?,?> pose?List.of(pose):List.of();
    if(points.isEmpty())throw new IllegalArgumentException("模型未返回有效预测测点");
    double previous=-Double.MAX_VALUE;
    for(Object item:points){
      if(!(item instanceof Map<?,?> p))throw new IllegalArgumentException("模型预测测点格式错误");
      for(String key:List.of("md","inclination","azimuth","north","east","tvd"))
        if(!(p.get(key) instanceof Number n)||!Double.isFinite(n.doubleValue()))
          throw new IllegalArgumentException("模型预测测点缺少有限数值："+key);
      double md=((Number)p.get("md")).doubleValue(),inc=((Number)p.get("inclination")).doubleValue(),azi=((Number)p.get("azimuth")).doubleValue();
      if(md<0||md<=previous||inc<0||inc>180||azi<0||azi>360)throw new IllegalArgumentException("模型预测测点超出范围或测深未递增");
      previous=md;
    }
  }

  static Map<String,Object> failure(Throwable error) {
    String code="MODEL_INVALID_RESULT",message="模型返回异常或配置无效，请检查模型与推理适配器";
    for(Throwable cause=error;cause!=null;cause=cause.getCause()){
      if(cause instanceof java.net.http.HttpTimeoutException||cause instanceof java.net.SocketTimeoutException)
        return Map.of("code","MODEL_TIMEOUT","message","预测模型请求超时，请稍后手动重试","retryable",true);
      if(cause instanceof java.io.IOException||cause instanceof IllegalStateException){code="MODEL_UNAVAILABLE";message="预测模型服务暂时不可用，请检查服务后重试";}
    }
    return Map.of("code",code,"message",message,"retryable",code.equals("MODEL_UNAVAILABLE"));
  }
}
