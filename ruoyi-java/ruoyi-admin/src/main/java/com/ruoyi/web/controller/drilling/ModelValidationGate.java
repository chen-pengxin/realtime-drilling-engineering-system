package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import java.util.*;

/** Automatic activation requires an actual holdout, evaluated against the same baseline. */
final class ModelValidationGate {
  private ModelValidationGate(){}
  static Map<?,?> latest(Object raw){
    if(raw instanceof String s){try{return latest(JSON.parse(s));}catch(Exception e){return Map.of();}}
    if(raw instanceof List<?> values){for(int i=values.size()-1;i>=0;i--){var m=latest(values.get(i));if(m.containsKey("validation_loss")||m.containsKey("val_loss")||m.containsKey("validation_mse"))return m;}return Map.of();}
    return raw instanceof Map<?,?> m?m:Map.of();
  }
  private static Double number(Object raw){try{double n=Double.parseDouble(String.valueOf(raw));return Double.isFinite(n)&&n>=0?n:null;}catch(Exception e){return null;}}
  static Double loss(Object raw){var m=latest(raw);for(var key:List.of("validation_loss","val_loss","validation_mse"))if(m.containsKey(key))return number(m.get(key));return null;}
  static String rejection(Object metrics,Object parent,Map<String,Object> policy){
    var row=latest(metrics);Double next=loss(metrics),samples=number(row.get("validation_samples")),previous=number(row.get("baseline_validation_loss"));
    if(next==null)return "新模型缺少有限的验证集损失，保留原模型，等待人工检查";
    if(samples==null||samples<1||samples!=Math.rint(samples))return "新模型缺少真实验证样本数，保留原模型";
    if(previous==null)return "缺少原模型在同一验证集上的损失，不能自动比较不同批次的历史指标，保留原模型";
    if(next>Double.parseDouble(policy.getOrDefault("maximumValidationLoss",1.).toString()))return "验证集损失超过允许上限，保留原模型";
    if(next>Math.max(1e-12,previous)*Double.parseDouble(policy.getOrDefault("maximumRegressionRatio",1.05).toString()))return "同一验证集上的结果较原模型退化，保留原模型";
    return null;
  }
}
