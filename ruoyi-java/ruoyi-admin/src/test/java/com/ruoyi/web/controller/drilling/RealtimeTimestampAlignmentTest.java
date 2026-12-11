package com.ruoyi.web.controller.drilling;

import static org.junit.jupiter.api.Assertions.*;
import java.time.Instant;
import org.junit.jupiter.api.Test;

class RealtimeTimestampAlignmentTest {
 @Test void equivalentOffsetsAndOneSecondBoundaryAreAccepted(){
  var alignment=new RealtimeTimestampAlignment();alignment.seed("A",100,"2026-12-10T08:00:00+08:00");
  alignment.check("B",100,"2026-12-10T00:00:01Z");
  assertEquals(1,alignment.samples());assertEquals(1000,alignment.maxSkewMs());
 }
 @Test void differentStationsAndConsecutiveSameSourceDoNotShareAClockConstraint(){
  var alignment=new RealtimeTimestampAlignment();alignment.seed("A",100,"2026-12-10T00:00:00Z");
  alignment.check("A",100,"2026-12-10T00:05:00Z");alignment.check("B",101,"2026-12-10T01:00:00Z");
  assertEquals(0,alignment.samples());
 }
 @Test void overOneSecondAndInvalidTimestampRejectWithoutLosingValidBaseline(){
  var alignment=new RealtimeTimestampAlignment();alignment.seed("A",100,"2026-12-10T00:00:00Z");
  assertThrows(IllegalArgumentException.class,()->alignment.check("B",100,"2026-12-10T00:00:01.001Z"));
  assertThrows(IllegalArgumentException.class,()->alignment.check("B",100,"invalid"));
  assertDoesNotThrow(()->alignment.check("B",100,"2026-12-10T00:00:00.500Z"));
  assertThrows(IllegalArgumentException.class,()->alignment.check("B",100,"2300-12-10T00:00:00Z"));
 }
 @Test void naiveSourceDateUsesUtcRatherThanHostTimeZone(){
  assertEquals(Instant.parse("2026-12-10T00:00:00.123Z"),RealtimeTimestampAlignment.instant("2026-12-10 00:00:00.123"));
 }
}
