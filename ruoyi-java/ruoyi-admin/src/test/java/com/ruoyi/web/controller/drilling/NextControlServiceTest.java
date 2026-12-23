package com.ruoyi.web.controller.drilling;

import java.time.Duration;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.server.ResponseStatusException;

import static org.junit.jupiter.api.Assertions.*;

class NextControlServiceTest {
    private static final Map<String,Object> HEADS = Map.of("engineering_status", "DRILLING", "well_status", "ACTIVE",
        "actual_id", 10L, "design_id", 11L);
    private static final NextControlService.Limits LIMITS = new NextControlService.Limits(6., -6., 6., 1.5, 5.);
    private static final NextControlService.Request REQUEST = new NextControlService.Request(1L, 2L, 10L, 11L,
        3, null, 6., 0., 27., LIMITS, null, "all", "PREDICTED_INTERVAL_RISK", null);

    private static class HeadsDb extends JdbcTemplate {
        List<Map<String,Object>> rows = List.of(HEADS);
        int reads;

        @Override public List<Map<String,Object>> queryForList(String sql, Object... args) {
            assertTrue(sql.contains("x.well_group_id=? AND b.wellbore_id=?"));
            assertArrayEquals(new Object[]{1L, 2L}, args);
            reads++;
            return rows;
        }
        @Override public <T> List<T> queryForList(String sql, Class<T> type, Object... args) {
            assertTrue(sql.contains("r.status='CONFIRMED'"));
            return List.of(type.cast(args[0]));
        }
    }

    @Test void foreignOrStaleVersionsNeverReachTheWorker() {
        var db = new HeadsDb();
        var service = new NextControlService(db, null, null, null, null);
        db.rows = List.of();
        assertEquals(HttpStatus.NOT_FOUND, assertThrows(ResponseStatusException.class,
            () -> service.calculate(REQUEST)).getStatusCode());
        db.rows = List.of(HEADS);
        var stale = new NextControlService.Request(1L, 2L, 9L, 11L, null, null, null, null, null, null, null, null, null, null);
        assertEquals(HttpStatus.CONFLICT, assertThrows(ResponseStatusException.class,
            () -> service.calculate(stale)).getStatusCode());
    }

    @Test void forwardsPreparedCoordinatesAndBindsResultToSourceVersions() {
        var db = new HeadsDb();
        var frame = Map.<String,Object>of("north_reference", "GRID_NORTH");
        var first = station(0.);
        var last = station(9.);
        var reference = List.of(first, station(40.));
        var inputs = new TrajectoryInputSupport(db, null) {
            @Override public Map<String,Object> version(Long field, Long id) {
                assertEquals(1L, field);
                return Map.of("wellbore_id", 2L, "trajectory_kind", id==10L ? "ACTUAL" : "DESIGN",
                    "quality_status", "READY", "version_no", 1, "reference", frame);
            }
            @Override Map<String,Object> prepareNeighbor(Map<String,Object> version, Map<String,Object> target, Map<String,Object> defaults) {
                assertEquals(frame, target);
                return Map.of("stations", "ACTUAL".equals(version.get("trajectory_kind")) ? List.of(first, last) : reference);
            }
        };
        var worker = new NativeEngineSupport(db) {
            @Override public Map<String,Object> json(String path, Object body, Duration timeout) {
                assertEquals(NextControlService.WORKER_PATH, path);
                var payload = AutomationInputs.obj(body);
                assertEquals(last, payload.get("current_station"));
                assertEquals(Map.of("canonical_coordinates", true, "stations", reference), payload.get("design_trajectory"));
                assertEquals(81., payload.get("forecast_length_m"));
                assertEquals(LIMITS.payload(), payload.get("engineering_limits"));
                assertEquals("all", payload.get("scan_method"));
                assertEquals("PREDICTED_INTERVAL_RISK", payload.get("collision_scene_method"));
                return Map.of("single_instructions", List.of());
            }
        };
        var config = new EngineeringConfigService(db) {
            @Override public Map<String,Object> defaults() { return DrillingAlgorithmDefaults.merged(null); }
        };
        var registry = new SourceRegistryController(new SourceRegistrySupport(db), worker, null, null, inputs,
            null, null, null, new org.springframework.jdbc.datasource.DataSourceTransactionManager()) {
            @Override public List<Map<String,Object>> neighbors(Long field, Long id) { return List.of(); }
        };
        var service = new NextControlService(db, inputs, worker, config, registry);
        var sources = AutomationInputs.obj(service.calculate(REQUEST).get("sources"));
        assertEquals(11L, sources.get("design_survey_version_id"));
        assertEquals(10L, sources.get("actual_survey_version_id"));
        assertEquals(2, db.reads);
    }

    @Test void settingsExposeIndependentNextControlEngineeringDefaults() {
        var defaults=DrillingAlgorithmDefaults.merged(null);
        var settings=NextControlService.settings(defaults);
        assertEquals(9.0,settings.get("single_length_m"));
        assertEquals(3.0,settings.get("singles_per_stand"));
        assertEquals(18.0,settings.get("max_continuous_slide_m"));
        assertEquals("STANDS",settings.get("default_length_mode"));
        var limits=(Map<?,?>)settings.get("engineering_limits");
        assertEquals(6.0,limits.get("max_dls"));
        assertEquals(1.5,limits.get("minimum_sf"));
        assertEquals(Map.of("path_position", 1.0, "terminal_position", 2.5, "path_inclination", 5.0,
            "path_direction", 7.5, "terminal_direction", 12.5, "sliding", 0.2, "toolface_smoothness", 1.0),
            settings.get("objective_weights"));
        assertEquals("all", settings.get("scan_method"));
        assertEquals("PREDICTED_INTERVAL_RISK", settings.get("collision_scene_method"));
    }

    @Test void metersAndSignedRotaryRateReachTheSampleWorker() {
        var worker = new NativeEngineSupport(null) {
            @Override public Map<String,Object> json(String path, Object body, Duration timeout) {
                var payload = AutomationInputs.obj(body);
                assertEquals(NextControlService.WORKER_PATH + "/sample", path);
                assertEquals(81.25, payload.get("forecast_length_m"));
                assertEquals(1.5, payload.get("rotary_dogleg_deg_per_30m"));
                assertEquals(180., payload.get("rotary_toolface_deg"));
                assertEquals(Boolean.TRUE, payload.get("with_neighbor"));
                return Map.of();
            }
        };
        var service = new NextControlService(null, null, worker, null, null);
        service.sample(new NextControlService.Sample(1L, true, null, 81.25, 6., -1.5, 0., LIMITS, null));
        assertThrows(IllegalArgumentException.class, () -> service.sample(
            new NextControlService.Sample(1L, true, 3, 81.25, 6., -1.5, 0., LIMITS, null)));
    }

    private static Map<String,Object> station(double md) {
        return Map.of("md", md, "tvd", md, "north", 0., "east", 0., "inclination", 0., "azimuth", 0.);
    }
}
