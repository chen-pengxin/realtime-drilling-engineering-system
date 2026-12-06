from app.adapters.connector_pull import _snapshot_page


def stations(*depths):
    return [{'md': float(md), 'inclination': 10., 'azimuth': 90.} for md in depths]


def test_growing_snapshot_and_legacy_cursor():
    first, cursor = _snapshot_page(stations(0, 1, 2), {}, 2)
    assert [row['md'] for row in first] == [0, 1]
    second, cursor = _snapshot_page(stations(0, 1, 2, 3), cursor, 2)
    assert [row['md'] for row in second] == [2, 3]
    assert _snapshot_page(stations(0, 1, 2, 3), cursor, 2)[0] == []
    assert _snapshot_page(stations(0, 1, 2), {'offset': 2}, 2)[0] == stations(2)


def test_constant_size_rolling_snapshot_follows_anchor():
    _, cursor = _snapshot_page(stations(0, 1, 2), {}, 3)
    batch, cursor = _snapshot_page(stations(1, 2, 3), cursor, 3)
    assert batch == stations(3)
    batch, cursor = _snapshot_page(stations(2, 3, 4), cursor, 3)
    assert batch == stations(4)


def test_missing_anchor_replays_retained_snapshot_for_ingest_to_check():
    _, cursor = _snapshot_page(stations(0, 1, 2), {}, 3)
    batch, cursor = _snapshot_page(stations(5, 6, 7), cursor, 2)
    assert batch == stations(5, 6)
    assert cursor['snapshot_reset'] is True
    assert _snapshot_page(stations(5, 6, 7), cursor, 2)[0] == stations(7)


def test_insertion_before_cursor_and_backwards_compatibility():
    _, cursor = _snapshot_page(stations(2, 3, 4), {}, 2)
    assert _snapshot_page(stations(0, 2, 3, 4, 5), cursor, 5)[0] == stations(4, 5)
    assert _snapshot_page(stations(0), {'offset': 5}, 2)[0] == stations(0)
