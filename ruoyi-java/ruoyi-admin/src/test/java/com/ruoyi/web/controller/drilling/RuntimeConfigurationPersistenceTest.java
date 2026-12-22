package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Assumptions;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.*;
import org.springframework.core.env.StandardEnvironment;
import org.springframework.core.env.MapPropertySource;

/** Opt-in disposable configuration database; never reads an engineering dataset. */
class RuntimeConfigurationPersistenceTest {
  @Test void databaseValuesSurviveRestartAndRejectStaleOrInvalidSaves(){
    String url=System.getenv("RDES_RUNTIME_CONFIG_JDBC");Assumptions.assumeTrue(url!=null,"isolated runtime configuration database not requested");
    var db=new JdbcTemplate(new DriverManagerDataSource(url,System.getenv().getOrDefault("MYSQL_USER","root"),System.getenv("MYSQL_PASSWORD")));
    assertTrue(db.queryForObject("SELECT DATABASE()",String.class).startsWith("drilling_verify_runtime_"));
    db.execute("CREATE TABLE sys_config(config_id INT AUTO_INCREMENT PRIMARY KEY,config_name VARCHAR(100),config_key VARCHAR(100),config_value VARCHAR(500),config_type CHAR(1),create_by VARCHAR(64),create_time DATETIME,update_by VARCHAR(64),update_time DATETIME,remark VARCHAR(500))");
    db.update("INSERT INTO sys_config(config_key,config_value) VALUES(?,?)",RuntimeParameters.PREFIX+"concurrency.planning","9");
    var manager=new DataSourceTransactionManager(db.getDataSource());var env=new StandardEnvironment();
    env.getPropertySources().addFirst(new MapPropertySource("test",Map.of("drilling.connector.workers","7")));
    var first=new RuntimeParameters(db,manager,env);assertEquals(7,RuntimeParameters.integer("connector.workers"));
    assertFalse(first.desired().containsKey("concurrency.planning"));
    assertTrue(RuntimeParameters.schema().stream().noneMatch(row->"concurrency.planning".equals(row.get("key"))));
    var changed=new LinkedHashMap<>(first.desired());changed.put("screening.queueCapacity",129);changed.put("connector.workers",6);
    first.save(1,changed,"runtime-test");assertEquals(2,first.revision());assertEquals(6,RuntimeParameters.integer("connector.workers"));
    assertEquals(128,RuntimeParameters.integer("screening.queueCapacity"));
    assertThrows(IllegalArgumentException.class,()->first.save(1,changed,"stale-test"));
    var bad=new LinkedHashMap<>(changed);bad.put("planning.workers",2.5);
    assertThrows(IllegalArgumentException.class,()->first.save(2,bad,"invalid-test"));
    assertEquals("2",db.queryForObject("SELECT config_value FROM sys_config WHERE config_key=?",String.class,RuntimeParameters.REVISION));
    env.getPropertySources().addFirst(new MapPropertySource("changed-deployment",Map.of("drilling.connector.workers","8")));
    var restarted=new RuntimeParameters(db,manager,env);assertEquals(6,RuntimeParameters.integer("connector.workers"));
    assertEquals(129,RuntimeParameters.integer("screening.queueCapacity"));assertEquals(2,restarted.revision());
    assertEquals(RuntimeParameters.schema().size()+2,db.queryForObject("SELECT COUNT(*) FROM sys_config",Integer.class));
    assertEquals("9",db.queryForObject("SELECT config_value FROM sys_config WHERE config_key=?",String.class,RuntimeParameters.PREFIX+"concurrency.planning"));
    assertEquals(0,db.queryForObject("SELECT COUNT(*) FROM (SELECT config_key FROM sys_config GROUP BY config_key HAVING COUNT(*)>1) duplicate_keys",Integer.class));
  }
}
