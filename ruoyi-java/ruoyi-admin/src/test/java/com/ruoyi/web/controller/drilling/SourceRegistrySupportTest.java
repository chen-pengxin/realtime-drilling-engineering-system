package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

class SourceRegistrySupportTest {
  @Test void ordersNumericIdsWithoutMutatingTheQueryResultOrCopyingLargePayloads() {
    String payload = "测斜数据".repeat(300000);
    var later = Map.<String,Object>of("extraction_id",3000000001L,"payload_json",payload);
    var earlier = Map.<String,Object>of("extraction_id",2L,"payload_json","{}");
    var input = List.of(later, earlier);
    var result = SourceRegistrySupport.orderedRows(input,"extraction_id");
    assertEquals(List.of(2L,3000000001L),result.stream().map(row->row.get("extraction_id")).toList());
    assertSame(later,input.get(0));
    assertSame(payload,result.get(1).get("payload_json"));
    assertTrue(SourceRegistrySupport.orderedRows(List.of(),"extraction_id").isEmpty());
  }
}
