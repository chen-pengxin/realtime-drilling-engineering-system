package com.ruoyi.web.controller.drilling;
import org.springframework.context.annotation.*;
import org.springframework.boot.autoconfigure.condition.ConditionalOnMissingBean;
import org.springframework.scheduling.TaskScheduler;
import org.springframework.scheduling.concurrent.ThreadPoolTaskScheduler;

/** Training/network I/O must not block alarm delivery or connector polling. */
@Configuration
@DependsOn("runtimeParameters")
public class AutomationSchedulingConfiguration {
  @Bean(name="taskScheduler") @ConditionalOnMissingBean(TaskScheduler.class)
  public ThreadPoolTaskScheduler taskScheduler(){
    var scheduler=new ThreadPoolTaskScheduler();scheduler.setPoolSize(RuntimeParameters.integer("scheduler.workers"));
    scheduler.setThreadNamePrefix("drilling-schedule-");scheduler.setWaitForTasksToCompleteOnShutdown(false);return scheduler;
  }
}
