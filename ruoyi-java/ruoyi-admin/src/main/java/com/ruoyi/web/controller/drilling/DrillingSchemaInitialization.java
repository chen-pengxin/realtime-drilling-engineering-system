package com.ruoyi.web.controller.drilling;

import java.sql.Connection;
import java.sql.PreparedStatement;
import java.util.LinkedHashSet;
import javax.sql.DataSource;
import org.springframework.beans.factory.config.BeanFactoryPostProcessor;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.event.EventListener;

/** Serialize incremental schema initialization across application instances. */
@Configuration(proxyBeanMethods=false)
public class DrillingSchemaInitialization {
  @Bean static BeanFactoryPostProcessor drillingSchemaDependencies(){
    return factory->{
      for(String name:factory.getBeanDefinitionNames()){
        var definition=factory.getBeanDefinition(name);String type=definition.getBeanClassName();
        if(type==null||type.equals(DrillingSchemaInitialization.class.getName()))continue;
        if(type.startsWith("com.ruoyi.web.controller.drilling.")||type.startsWith("com.ruoyi.framework.security.Drilling")){
          var dependencies=new LinkedHashSet<String>();
          if(definition.getDependsOn()!=null)java.util.Collections.addAll(dependencies,definition.getDependsOn());
          dependencies.add("drillingSchemaLease");definition.setDependsOn(dependencies.toArray(String[]::new));
        }
      }
    };
  }
  @Bean SchemaLease drillingSchemaLease(DataSource source) throws Exception{return new SchemaLease(source);}
  static final class SchemaLease implements AutoCloseable {
    private Connection connection;
    private final String name;
    SchemaLease(DataSource source) throws Exception {
      Connection candidate=source.getConnection();
      try{
        String database=candidate.getCatalog();
        name="drilling-schema-"+Integer.toUnsignedString(java.util.Objects.hashCode(database),16);
        try(PreparedStatement statement=candidate.prepareStatement("SELECT GET_LOCK(?,0)")){
          statement.setString(1,name);
          long deadline=System.nanoTime()+java.util.concurrent.TimeUnit.SECONDS.toNanos(60);
          for(;;){
            try(var result=statement.executeQuery()){if(result.next()&&result.getInt(1)==1)break;}
            if(System.nanoTime()>=deadline)throw new IllegalStateException("等待数据库结构初始化超时");
            Thread.sleep(100);
          }
        }
        new DatabaseConsolidation(new org.springframework.jdbc.core.JdbcTemplate(source)).migrate();
        new FirstVersionDataModel(new org.springframework.jdbc.core.JdbcTemplate(source)).migrate();
        new FileManagementMigration(new org.springframework.jdbc.core.JdbcTemplate(source)).migrate();
        IncidentLogSchema.migrate(new org.springframework.jdbc.core.JdbcTemplate(source));
        connection=candidate;
      }catch(Exception error){candidate.close();throw error;}
    }
    @EventListener(ApplicationReadyEvent.class) public void ready(){close();}
    @Override public synchronized void close(){
      Connection held=connection;connection=null;if(held==null)return;
      try(PreparedStatement statement=held.prepareStatement("SELECT RELEASE_LOCK(?)")){
        statement.setString(1,name);statement.execute();
      }catch(Exception error){org.slf4j.LoggerFactory.getLogger(getClass()).warn("数据库结构初始化锁释放失败",error);}
      finally{try{held.close();}catch(Exception ignored){}}
    }
  }
}
