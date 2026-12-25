package com.ruoyi.web.controller.drilling;

import java.util.Map;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class OrtMdbProjectionTest {
  @Test void confirmedUnitsMapRopAndDrillingTimeSeparately(){
    var source=Map.<String,Object>of("Md","110","Tvd","108","OnBtm","TRUE","Rop","12","RopEdit","13");
    assertEquals(Map.of("md",110d,"tvd",108d,"rop",12d,"drilling_time",5d),OrtMdbProjection.drillingTime("rop",source,Map.of("mdbRateUnit","m/h")));
    var imperial=OrtMdbProjection.drillingTime("depth",source,Map.of("mdbRateUnit","ft/h","lengthUnit","ft"));
    assertEquals(33.528,((Number)imperial.get("md")).doubleValue(),1e-10);
    assertEquals(3.6576,((Number)imperial.get("rop")).doubleValue(),1e-10);
    var perMetre=OrtMdbProjection.drillingTime("rop",Map.of("Md","100","Rop","120"),Map.of("mdbRateUnit","s/m"));
    assertEquals(30d,perMetre.get("rop"));assertEquals(2d,perMetre.get("drilling_time"));
  }
  @Test void unknownAndRejectedValuesAreNotMadeIntoEngineeringRecords(){
    assertTrue(OrtMdbProjection.drillingTime("rop",Map.of("Md","100","Rop","12"),Map.of()).isEmpty());
    assertTrue(OrtMdbProjection.drillingTime("rop",Map.of("Md","100","Rop","12","OnBtm","FALSE"),Map.of("mdbRateUnit","m/h")).isEmpty());
    assertTrue(OrtMdbProjection.drillingTime("rop",Map.of("Md","100","Rop","12","Bad","TRUE"),Map.of("mdbRateUnit","m/h")).isEmpty());
    assertFalse(OrtMdbProjection.drillingTime("rop",Map.of("Md","100","Rop","0"),Map.of("mdbRateUnit","m/h")).containsKey("drilling_time"));
    assertEquals(Map.of("gamma_up",73d),OrtMdbProjection.measurements("dirgamma",Map.of("UpApi","73","UpCnt","1000"),Map.of()));
    assertTrue(OrtMdbProjection.measurements("res",Map.of("Amp","4","Phase","5"),Map.of()).isEmpty());
  }
}
