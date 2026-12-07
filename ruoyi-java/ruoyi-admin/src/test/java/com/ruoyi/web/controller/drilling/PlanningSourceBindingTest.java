package com.ruoyi.web.controller.drilling;

import java.lang.reflect.InvocationTargetException;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import static org.junit.jupiter.api.Assertions.*;

/** Planning must accept audited live snapshots without bypassing source checks. */
class PlanningSourceBindingTest {
    static class AuditDb extends JdbcTemplate {
        int members = 1;
        boolean direct, receipts = true;
        int auditReads;
        @Override public <T> T queryForObject(String sql, Class<T> type, Object... args) {
            assertArrayEquals(new Object[]{68L, 447L, 1233L}, args);
            assertTrue(sql.contains("drilling_well_group_wellbore"));
            assertTrue(sql.contains("PLANNED_RELIEF"));
            return type.cast(members);
        }
        @Override public <T> List<T> queryForList(String sql, Class<T> type, Object... args) {
            auditReads++;
            assertArrayEquals(new Object[]{1233L}, args);
            assertTrue(sql.contains("r.status='CONFIRMED'"));
            assertTrue(sql.contains("f.status='ACTIVE'"));
            if (sql.contains("drilling_trajectory_provenance")) {
                assertTrue(sql.contains("e.status='COMMITTED'"));
                assertTrue(sql.contains("parent.wellbore_id=t.wellbore_id"));
                return receipts ? List.of(type.cast(1230L)) : List.of();
            }
            return direct ? List.of(type.cast(1233L)) : List.of();
        }
    }
    private void validate(AuditDb db) throws Throwable {
        var gateway = new AlgorithmGatewayController(db, new DataSourceTransactionManager());
        var method = AlgorithmGatewayController.class.getDeclaredMethod("requireWellSurvey", Long.class, Long.class, Long.class);
        method.setAccessible(true);
        try { method.invoke(gateway, 68L, 447L, 1233L); }
        catch (InvocationTargetException e) { throw e.getCause(); }
    }
    @Test void confirmedUploadAndAuditedLiveVersionAreAccepted() throws Throwable {
        var db = new AuditDb(); db.direct = true;
        validate(db); assertEquals(1, db.auditReads);
        db.direct = false; db.auditReads = 0;
        validate(db); assertEquals(2, db.auditReads);
    }
    @Test void missingReceiptsAndWrongFieldAreRejected() {
        var db = new AuditDb(); db.receipts = false;
        assertThrows(IllegalArgumentException.class, () -> validate(db));
        db.members = 0; db.auditReads = 0;
        assertThrows(IllegalArgumentException.class, () -> validate(db));
        assertEquals(0, db.auditReads);
    }
}
