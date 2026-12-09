package com.ruoyi.web.controller.drilling;

import com.alibaba.fastjson.JSON;
import java.nio.charset.StandardCharsets;
import java.util.*;
import org.springframework.core.io.ClassPathResource;

/** Shared column contract for source review and wellbore engineering tables. */
final class EngineeringTableSchema {
  private static final Map<String,Object> SCHEMA;
  static {
    try(var input=new ClassPathResource("drilling/engineeringTableSchema.json").getInputStream()){
      SCHEMA=JSON.parseObject(new String(input.readAllBytes(),StandardCharsets.UTF_8));
    }catch(java.io.IOException error){throw new ExceptionInInitializerError(error);}
  }
  static Map<String,String> fields(String group){
    var out=new LinkedHashMap<String,String>();
    if("components".equals(group)){
      Object raw=SCHEMA.get("components");
      if(raw instanceof List<?> list)for(Object item:list){var c=SourceRegistryController.obj(item);out.put(c.get("key").toString(),c.get("label").toString());}
      return out;
    }
    Object raw=SourceRegistryController.obj(SCHEMA.get("columns")).get(group);
    if(raw instanceof List<?> list)for(Object item:list){var c=SourceRegistryController.obj(item);if(c.get("children") instanceof List<?> children)for(Object child:children){var v=SourceRegistryController.obj(child);out.put(v.get("key").toString(),v.get("label").toString());}else out.put(c.get("key").toString(),c.get("label").toString());}
    return out;
  }
  static String trainingName(String key){
    if(SCHEMA.get("training") instanceof List<?> columns)for(Object item:columns){var c=SourceRegistryController.obj(item);if(key.equals(c.get("key")))return c.get("label").toString().replaceAll("[（(].*?[）)]", "");}
    return key;
  }
  static String title(String group){return Objects.toString(SourceRegistryController.obj(SCHEMA.get("labels")).get(group),group);}
  private EngineeringTableSchema(){}
}
