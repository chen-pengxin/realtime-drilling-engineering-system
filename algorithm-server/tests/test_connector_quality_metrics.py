import sqlite3

import pytest

from app.adapters.connector_metrics import percentile, ratios, max_source_skew_ms
from app.adapters.connector_pull import read_connector
from app.adapters.realtime import RealtimeIngestService, ReconnectingAdapter
from app.main import health


def test_quality_metrics_use_nearest_rank_and_explicit_ratios():
    assert percentile([4, 1, 3, 2], 0.50) == 2
    assert percentile([4, 1, 3, 2], 0.95) == 4
    assert ratios(100, parsed=999, acknowledged=99) == {
        "completeness_ratio": 0.99,
        "parse_success_ratio": 1.0,
    }
    assert ratios(99, parsed=99, acknowledged=99, missing=1)["completeness_ratio"] == pytest.approx(0.99)
    assert ratios(99, parsed=99, acknowledged=99, missing=1)["parse_success_ratio"] == pytest.approx(1.0)
    assert ratios(0) == {"completeness_ratio": None, "parse_success_ratio": None}


def test_cross_source_timestamp_skew_over_one_second_isolated():
    service = RealtimeIngestService(default_reorder_window=0, timestamp_tolerance_seconds=1.0)
    first = service.ingest("source-a", [{"well_id": "A", "md": 100, "inc": 1, "azi": 2,
                                         "timestamp": "2026-11-26T00:00:00Z"}], flush=True)
    assert first.accepted or first.flushed
    second = service.ingest("source-b", [{"well_id": "A", "md": 100, "inc": 1, "azi": 2,
                                          "timestamp": "2026-11-26T00:00:02Z"}], flush=True)
    assert len(second.invalid) == 1
    assert "skew" in second.invalid[0]["reason"]
    assert second.timestamp_skew_ms == pytest.approx(2000)


def test_same_source_timestamp_can_advance_by_more_than_one_second():
    service = RealtimeIngestService(default_reorder_window=0, timestamp_tolerance_seconds=1.0)
    result = service.ingest("source-a", [
        {"well_id": "A", "md": 100, "inc": 1, "azi": 2, "timestamp": "2026-11-26T00:00:00Z"},
        {"well_id": "A", "md": 101, "inc": 1, "azi": 2, "timestamp": "2026-11-26T00:00:05Z"},
    ], flush=True)
    assert len(result.invalid) == 0
    assert len(result.accepted) + len(result.flushed) == 2


def test_timestamp_alignment_does_not_compare_different_wells():
    service = RealtimeIngestService(default_reorder_window=0, timestamp_tolerance_seconds=1.0)
    a = service.ingest("source-a", [{"well_id": "A", "md": 100, "inc": 1, "azi": 2,
                                      "timestamp": "2026-11-26T00:00:00Z"}], flush=True)
    b = service.ingest("source-b", [{"well_id": "B", "md": 100, "inc": 1, "azi": 2,
                                      "timestamp": "2026-11-26T00:00:05Z"}], flush=True)
    assert not a.invalid and not b.invalid
    assert len(b.accepted) + len(b.flushed) == 1


def test_timestamp_alignment_does_not_compare_different_stations_of_same_well():
    service = RealtimeIngestService(default_reorder_window=0, timestamp_tolerance_seconds=1.0)
    service.ingest("source-a", [{"well_id": "A", "md": 100, "inc": 1, "azi": 2,
                                 "timestamp": "2026-11-26T00:00:00Z"}], flush=True)
    result = service.ingest("source-b", [{"well_id": "A", "md": 101, "inc": 1, "azi": 2,
                                          "timestamp": "2026-11-26T00:00:05Z"}], flush=True)
    assert not result.invalid
    assert len(result.accepted) + len(result.flushed) == 1


def test_invalid_cross_source_timestamp_is_not_consumed_by_deduplicator():
    service = RealtimeIngestService(default_reorder_window=0, timestamp_tolerance_seconds=1.0)
    service.ingest("source-a", [{"well_id": "A", "md": 101, "inc": 1, "azi": 2,
                                 "timestamp": "2026-11-26T00:00:00Z"}], flush=True)
    bad = {"well_id": "A", "md": 101, "inc": 1, "azi": 2,
           "timestamp": "2026-11-26T00:00:05Z"}
    assert len(service.ingest("source-b", [bad]).invalid) == 1
    service._station_timestamps.pop(("A", 101.0))
    retry = service.ingest("source-b", [bad], flush=True)
    assert len(retry.invalid) == 0
    assert len(retry.accepted) + len(retry.flushed) == 1


def test_realtime_tracking_caches_are_bounded():
    service = RealtimeIngestService(max_sources=2, max_aligned_stations=2)
    for source, md in (("a", 1), ("b", 2)):
        service.ingest(source, [{"well_id": "A", "md": md, "inc": 1, "azi": 2,
                                "timestamp": "2026-11-26T00:00:00Z"}], flush=True)
    assert len(service._streams) == 2
    assert len(service._station_timestamps) == 2
    with pytest.raises(ValueError, match="source limit"):
        service.ingest("c", [{"well_id": "A", "md": 3, "inc": 1, "azi": 2}], flush=True)


def test_stopped_connector_reset_removes_timestamp_buffer_and_sequence_without_touching_peers():
    service = RealtimeIngestService(default_reorder_window=3)
    record = {"well_id": "A", "md": 100, "inc": 1, "azi": 2,
              "sequence": 1, "timestamp": "2026-12-12T00:00:00Z"}
    target = "CONNECTOR:7:wellbore:42"
    peer = "CONNECTOR:70:wellbore:42"
    other_bore = "CONNECTOR:8:wellbore:43"
    for source in (target, peer, other_bore):
        service.ingest(source, [record])
    counts = service.reset_connector(7)
    assert counts == {"streams_removed": 1, "timestamp_sources_removed": 1, "sequence_keys_removed": 1}
    assert set(service._streams) == {peer, other_bore}
    assert set(service._station_timestamps[("A:wellbore:42", 100)]) == {peer}
    assert set(service._last_sequences) == {(peer, "A"), (other_bore, "A")}
    assert not service.ingest(target, [record], flush=True).duplicates
    assert service.ingest(peer, [record], flush=True).duplicates == 1
    service.reset_connector(7)
    service.reset_connector(70)
    # The remaining bore must not establish a timestamp baseline for bore 42.
    retry = service.ingest(target, [dict(record, timestamp="2026-12-12T01:00:00Z")], flush=True)
    assert not retry.invalid and retry.timestamp_alignment_samples == 0
    assert service.reset_connector(999) == {"streams_removed": 0, "timestamp_sources_removed": 0, "sequence_keys_removed": 0}


def test_sqlite_time_cursor_can_backfill_missing_interval(tmp_path, monkeypatch):
    monkeypatch.setenv("DRILLING_SQLITE_ROOT", str(tmp_path))
    path = tmp_path / "source.sqlite"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE survey(md REAL, inclination REAL, azimuth REAL, observed_at TEXT)")
        db.executemany("INSERT INTO survey VALUES(?,?,?,?)", [
            (100, 1, 2, "2026-11-26T00:00:00Z"),
            (110, 2, 3, "2026-11-26T00:00:01Z"),
            (120, 3, 4, "2026-11-26T00:00:02Z"),
        ])
    payload = {"type": "SQLITE", "endpoint": f"sqlite://{path}",
               "config": {"table": "survey", "timestampColumn": "observed_at", "batchSize": 1}}
    first = read_connector(payload)
    assert first["records"][0]["md"] == 100
    backfill = read_connector(dict(payload, cursor=first["cursor"],
                                   backfill={"from": "2026-11-26T00:00:01Z", "to": "2026-11-26T00:00:02Z"}))
    assert [row["md"] for row in backfill["records"]] == [110]
    assert backfill["cursor"]["backfill_count"] == 1
    assert backfill["cursor"]["backfill"]["source_md"] == 110


def test_sqlite_backfill_cursor_advances_without_repeating(tmp_path, monkeypatch):
    monkeypatch.setenv("DRILLING_SQLITE_ROOT", str(tmp_path))
    path = tmp_path / "source.sqlite"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE survey(md REAL, inclination REAL, azimuth REAL, observed_at TEXT)")
        db.executemany("INSERT INTO survey VALUES(?,?,?,?)", [
            (100, 1, 2, "2026-11-26T00:00:00Z"),
            (110, 2, 3, "2026-11-26T00:00:01Z"),
            (120, 3, 4, "2026-11-26T00:00:02Z"),
        ])
    payload = {"type": "SQLITE", "endpoint": f"sqlite://{path}",
               "config": {"table": "survey", "timestampColumn": "observed_at", "batchSize": 1}}
    cursor = {"md": 120, "source_md": 120}
    first = read_connector(dict(payload, cursor=cursor,
                                backfill={"from": "2026-11-26T00:00:00Z", "to": "2026-11-26T00:00:02Z"}))
    assert first["records"][0]["md"] == 100
    assert first["cursor"]["backfill"]["source_md"] == 100
    second = read_connector(dict(payload, cursor=first["cursor"], backfill=first["cursor"]["backfill"]))
    assert second["records"][0]["md"] == 110


def test_backfill_paginates_same_timestamp_by_md_without_skipping(tmp_path, monkeypatch):
    monkeypatch.setenv("DRILLING_SQLITE_ROOT", str(tmp_path))
    path = tmp_path / "source.sqlite"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE survey(md REAL, inclination REAL, azimuth REAL, observed_at TEXT)")
        db.executemany("INSERT INTO survey VALUES(?,?,?,?)", [
            (100, 1, 2, "2026-11-26T00:00:00Z"),
            (110, 2, 3, "2026-11-26T00:00:00Z"),
            (120, 3, 4, "2026-11-26T00:00:01Z"),
        ])
    payload = {"type": "SQLITE", "endpoint": f"sqlite://{path}",
               "config": {"table": "survey", "timestampColumn": "observed_at", "batchSize": 1}}
    first = read_connector(dict(payload, backfill={"from": "2026-11-26T00:00:00Z",
                                                   "to": "2026-11-26T00:00:01Z"}))
    assert first["records"][0]["md"] == 100
    next_backfill = first["cursor"]["backfill"]
    second = read_connector(dict(payload, cursor=first["cursor"], backfill=next_backfill))
    assert second["records"][0]["md"] == 110


def test_reconnect_backoff_is_bounded_by_ten_seconds():
    adapter = ReconnectingAdapter("test")
    assert adapter._retry_delay(20) == 10
    with pytest.raises(ValueError, match="10 seconds"):
        ReconnectingAdapter("test", reconnect_max=11)


def test_skew_helper_uses_utc_normalization():
    assert max_source_skew_ms([
        {"timestamp": "2026-11-26T08:00:00+08:00"},
        {"timestamp": "2026-11-26T00:00:00.500Z"},
    ]) == pytest.approx(500)
    assert max_source_skew_ms([{"timestamp": "2026-11-26T08:00:00+08:00"}]) is None


def test_missing_sequence_records_are_reported_for_completeness_accounting():
    service = RealtimeIngestService(default_reorder_window=0)
    service.ingest("source-a", [{"well_id": "A", "md": 100, "inc": 1, "azi": 2, "sequence": "1"}], flush=True)
    result = service.ingest("source-a", [{"well_id": "A", "md": 102, "inc": 1, "azi": 2, "sequence": "3"}], flush=True)
    assert result.missing == ({"source": "source-a", "well_id": "A", "from_sequence": 2,
                               "to_sequence": 2, "reason": "missing sequence records isolated for backfill"},)
    partial_backfill = service.ingest("source-a", [{"well_id": "A", "md": 101, "inc": 1, "azi": 2, "sequence": "2"}], flush=True)
    assert partial_backfill.missing == ()
    completed_backfill = service.ingest("source-a", [{"well_id": "A", "md": 102, "inc": 1, "azi": 2, "sequence": "3"}], flush=True)
    assert completed_backfill.missing == ()


def test_health_exposes_uptime_and_process_memory_observation():
    result = health()
    assert result['status'] == 'UP'
    assert result['uptime_seconds'] >= 0
    assert result['continuous_72h_observed'] is False
    assert result['process_rss_bytes'] is None or result['process_rss_bytes'] > 0
    assert result['memory_metric_source'] in {
        'PROCESS_RSS_PROC', 'PROCESS_RSS_PSUTIL', 'PROCESS_RSS_HIGH_WATER_FALLBACK', 'UNAVAILABLE'
    }
    assert result['memory_growth_24h_pct'] is None or isinstance(result['memory_growth_24h_pct'], float)


def test_invalid_database_depth_is_isolated_and_does_not_poison_cursor(tmp_path, monkeypatch):
    import sqlite3
    from app.adapters.connector_sql import read_database
    monkeypatch.setenv('DRILLING_SQLITE_ROOT', str(tmp_path))
    path = tmp_path / 'malformed.sqlite'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE survey(md, inclination, azimuth)')
        db.executemany('INSERT INTO survey VALUES(?,?,?)', [(10, 2, 20), ('bad', 2, 20)])
    payload = {'type':'SQLITE', 'endpoint':'sqlite:///' + str(path), 'config':{}}
    first = read_database(payload, 100)
    assert first['records'][0]['md'] == 10
    assert first['records'][1]['_parse_error']
    assert first['cursor']['source_md'] == 10
    payload['cursor'] = first['cursor']
    assert read_database(payload, 100)['records'] == []
    with sqlite3.connect(path) as db:
        db.execute('INSERT INTO survey VALUES(20, 3, 21)')
    assert read_database(payload, 100)['records'][0]['md'] == 20


def test_timestamp_alignment_keeps_same_wells_different_wellbores_independent():
    service=RealtimeIngestService(default_reorder_window=0)
    service.ingest('CONNECTOR:1:wellbore:42',[{'well_id':'A','md':100,'inc':1,'azi':2,'timestamp':'2026-12-10T00:00:00Z'}],flush=True)
    independent=service.ingest('CONNECTOR:2:wellbore:43',[{'well_id':'A','md':100,'inc':1,'azi':2,'timestamp':'2026-12-10T00:05:00Z'}],flush=True)
    assert not independent.invalid and independent.timestamp_alignment_samples==0
    same_bore=service.ingest('CONNECTOR:3:wellbore:42',[{'well_id':'A','md':100,'inc':1,'azi':2,'timestamp':'2026-12-10T00:00:01.001Z'}],flush=True)
    assert len(same_bore.invalid)==1
