package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import com.alibaba.fastjson.JSON;

class SourceReviewSummaryTest {
  @Test void summaryKeepsIdentityAndSelectableDatasetsWithoutMutatingFullReview(){
    var stations=java.util.stream.IntStream.range(0,4000).mapToObj(i->Map.of("md",i,"raw_cells",List.of(i,"0","90"))).toList();
    var metadata=Map.of("engineering",Map.of("well","井1"),"engineering_tables",Map.of("basic",Map.of("construction_status","已完成"),"survey",stations,"locators",Map.of("survey","sheet:轨迹")),"business_measurements",Map.of("records",stations,"catalogue",List.of(Map.of("locator","log:1","point_count",4000))));
    var full=Map.<String,Object>of("source_id",1,"metadata",metadata,"proposed",metadata,"extractions",List.of(Map.of("extraction_id",2,"row_count",4000,"reference",metadata)),"metadata_json",JSON.toJSONString(metadata));
    var summary=SourceReviewSummary.compact(full);
    assertTrue(JSON.toJSONString(summary).length()<2000);
    assertTrue(JSON.toJSONString(full).length()>100000);
    assertEquals(metadata.get("engineering"),((Map<?,?>)summary.get("metadata")).get("engineering"));
    assertEquals(4000,((Map<?,?>)((List<?>)summary.get("extractions")).get(0)).get("row_count"));
    assertFalse(summary.containsKey("metadata_json"));
    assertEquals(4000,stations.size());
  }
  @Test void skipsOnlyTheMirroredTrajectoryAndKeepsSeparateBusinessSections(){
    var metadata=Map.of("engineering_tables",Map.of("basic",Map.of(),"survey",List.of(Map.of("md",10)),
        "design_details",List.of(Map.of("md",20)),"target_points",List.of(Map.of("target_no","A"))));
    var actual=Map.of("kind","ACTUAL","row_count",1);
    var design=Map.of("kind","DESIGN","row_count",1);
    assertEquals(List.of(Map.of("key","design_details","count",1),Map.of("key","target_points","count",1)),
        SourceReviewSummary.compact(Map.of("metadata",metadata,"extractions",List.of(actual))).get("import_categories"));
    assertEquals(List.of(Map.of("key","target_points","count",1)),
        SourceReviewSummary.compact(Map.of("metadata",metadata,"extractions",List.of(actual,design))).get("import_categories"));
  }
}
