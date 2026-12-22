package com.ruoyi.web.controller.drilling.centers;

import static org.junit.jupiter.api.Assertions.*;

import java.sql.Timestamp;
import java.time.LocalDate;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class AlarmDailyReportTest {
  @Test
  void returnsOnlyTheSelectedCalendarDayAndCountsItsCollisionAlarms() {
    var row = Map.<String, Object>of("alarm_id", 17L, "message", "中心距达到红色阈值");
    var db = new DailyReportJdbc(row);
    var controller = new AlarmCenterController(new Support(db));

    var report = controller.dailyReport(7L, "2026-12-09");

    assertEquals("2026-12-09", report.get("date"));
    assertEquals(1, report.get("total"));
    assertEquals(List.of(row), report.get("rows"));
    assertTrue(db.sql.contains("a.create_time>=? AND a.create_time<?"));
    assertTrue(db.sql.contains("a.current_level severity"));
    assertEquals(7L, db.args[0]);
    assertEquals(Timestamp.valueOf(LocalDate.of(2026, 12, 9).atStartOfDay()), db.args[1]);
    assertEquals(Timestamp.valueOf(LocalDate.of(2026, 12, 10).atStartOfDay()), db.args[2]);
  }

  @Test
  void rejectsMalformedDateBeforeQuerying() {
    var db = new DailyReportJdbc(Map.of());
    var controller = new AlarmCenterController(new Support(db));

    var error = assertThrows(IllegalArgumentException.class, () -> controller.dailyReport(7L, "09-12-2026"));

    assertTrue(error.getMessage().contains("YYYY-MM-DD"));
    assertNull(db.sql);
  }

  @Test
  void dailyRangeUsesCanonicalSourceTimeAndReturnsExactObservedDepths() {
    var depthRows=List.<Map<String,Object>>of(Map.of("md", 0), Map.of("md", 35));
    var db = new DailyReportJdbc(Map.of()) {
      @Override public <T> T queryForObject(String sql, Class<T> type, Object... args) {
        assertTrue(sql.contains("v.trajectory_kind='ACTUAL'"));
        assertArrayEquals(new Object[]{7L, 18L, 99L}, args);
        return type.cast(1);
      }
      @Override public List<Map<String,Object>> queryForList(String sql,Object... args) {
        super.queryForList(sql,args);
        return depthRows;
      }
    };
    var controller=new AlarmCenterController(new Support(db));
    var result=controller.dailyReportRange(7L,18L,99L,"2026-12-15");
    assertEquals(List.of(0,35),result.get("stationMds"));
    assertEquals(2,result.get("pointCount"));
    assertEquals(0,result.get("fromMd"));
    assertEquals(35,result.get("toMd"));
    assertTrue(db.sql.contains("st.source_timestamp>=? AND st.source_timestamp<?"));
    assertTrue(db.sql.contains("st.source_timestamp IS NULL"));
    assertArrayEquals(new Object[]{99L,Timestamp.valueOf("2026-12-15 00:00:00"),Timestamp.valueOf("2026-12-16 00:00:00"),"2026-12-15"},db.args);
  }

  static class Support extends BusinessCenterSupport {
    Support(JdbcTemplate jdbc) { super(jdbc); }
    @Override public void access(Long wellGroupId) { assertEquals(7L, wellGroupId); }
  }

  static class DailyReportJdbc extends JdbcTemplate {
    final Map<String, Object> row;
    String sql;
    Object[] args;

    DailyReportJdbc(Map<String, Object> row) { this.row = row; }

    @Override public List<Map<String, Object>> queryForList(String sql, Object... args) {
      this.sql = sql;
      this.args = args;
      return row.isEmpty() ? List.of() : List.of(row);
    }
  }
}
