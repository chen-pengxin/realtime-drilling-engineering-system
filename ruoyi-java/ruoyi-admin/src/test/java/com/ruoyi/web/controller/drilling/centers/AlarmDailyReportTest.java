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
