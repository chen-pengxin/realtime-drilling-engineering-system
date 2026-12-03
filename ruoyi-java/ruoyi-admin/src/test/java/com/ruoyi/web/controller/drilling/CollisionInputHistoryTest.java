package com.ruoyi.web.controller.drilling;
import static org.junit.jupiter.api.Assertions.*;
import com.ruoyi.web.controller.drilling.centers.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class CollisionInputHistoryTest {
  @Test void immutableVersionsReplaceGeometryButFutureSuffixAndAnchorRemain() throws Exception {
    var service=new CenterTaskSnapshots(new BusinessCenterSupport(new JdbcTemplate()));
    var method=CenterTaskSnapshots.class.getDeclaredMethod("auditInput",String.class,Map.class);method.setAccessible(true);
    var anchor=Map.of("md",100,"north",0);
    var future=Map.of("md",110,"north",1,"predicted",true);
    var payload=Map.<String,Object>of("reference",Map.of("stations",List.of(Map.of("md",0),anchor,future)),"neighbors",List.of(Map.of("stations",List.of(Map.of("md",0)))),
        "input_versions",List.of(Map.of("role","REFERENCE","survey_version_id",7,"source_reference",Map.of("document","large input"))));
    var compact=(Map<?,?>)method.invoke(service,"COLLISION",payload);
    assertFalse(compact.containsKey("reference"));assertFalse(compact.containsKey("neighbors"));
    assertEquals(List.of(anchor,future),compact.get("predicted_extension"));
    assertEquals(List.of(Map.of("role","REFERENCE","survey_version_id",7)),compact.get("input_versions"));
    assertEquals(payload,method.invoke(service,"OTHER",payload));
    var standalone=Map.of("reference",Map.of("stations",List.of(anchor,future)));
    assertEquals(standalone,method.invoke(service,"COLLISION",standalone));
  }
}
