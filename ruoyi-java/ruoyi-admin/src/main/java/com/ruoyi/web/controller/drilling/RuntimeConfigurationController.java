package com.ruoyi.web.controller.drilling;

import java.util.Map;
import org.apache.shiro.authz.annotation.RequiresPermissions;
import org.springframework.web.bind.annotation.*;
import com.ruoyi.common.annotation.Log;
import com.ruoyi.common.enums.BusinessType;
import com.ruoyi.common.utils.ShiroUtils;

@RestController
@RequestMapping("/api/drilling/runtime-config")
public class RuntimeConfigurationController {
  private final RuntimeConfigurationService service;
  public RuntimeConfigurationController(RuntimeConfigurationService service){this.service=service;}
  @GetMapping @RequiresPermissions("system:config:list") public Map<String,Object> status(){return service.status();}
  @PutMapping @RequiresPermissions("system:config:edit")
  @Log(title="系统运行配置",businessType=BusinessType.UPDATE)
  public Map<String,Object> save(@RequestBody Map<String,Object> body){
    Object revision=body.get("revision");
    if(!(revision instanceof Number number)||number.longValue()<1||number.doubleValue()!=number.longValue())throw new IllegalArgumentException("运行配置修订号无效");
    if(!(body.get("values") instanceof Map<?,?>))throw new IllegalArgumentException("缺少运行参数");
    return service.save(number.longValue(),SourceRegistryController.obj(body.get("values")),ShiroUtils.getLoginName());
  }
  @PostMapping("/sync") @RequiresPermissions("system:config:edit") public Map<String,Object> sync(){return service.retry();}
}
