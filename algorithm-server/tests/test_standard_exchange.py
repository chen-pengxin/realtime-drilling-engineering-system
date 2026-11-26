"""Public Volve survey round trips and actual local transport reads."""
import base64
import io
import math
import os
from pathlib import Path
import socket
import sqlite3
import threading
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.adapters.connector_pull import read_connector
from app.adapters.standard_exchange import export_data, import_data, validate_xml
from app.adapters.survey_io import parse_file
from app.adapters.welleng_reference import geomagnetic
from app.adapters.wits_ascii import decode, encode
from app.main import app
from app.shared.trajectory.min_curvature import compute_minimum_curvature


@pytest.fixture(scope="module")
def volve():
    import json
    path = Path(__file__).parent / "fixtures" / "volve_15_9_f_1_a.csv"
    meta = json.loads(path.with_suffix('.json').read_text())
    return parse_file(path, origin=(meta['origin_north'], meta['origin_east'], meta['origin_tvd']))


@pytest.mark.parametrize("format", ["csv", "xlsx", "sqlite", "las", "witsml141", "witsml20", "wits0"])
def test_volve_generated_exchange_roundtrip(volve, format):
    raw, suffix, _ = export_data(volve, format, metadata={"well_name": "15/9-F-1", "wellbore_name": "15/9-F-1 A"})
    restored = import_data(raw, suffix)
    assert len(restored) == len(volve)
    expected = [[s.md, s.inclination, s.azimuth] for s in volve]
    np.testing.assert_allclose([[s.md, s.inclination, s.azimuth] for s in restored], expected, atol=1e-9)
    if format.startswith("witsml"):
        assert validate_xml(raw)["validator"] == "komle"


def test_level1_export_uses_wellhead_relative_offsets_for_absolute_volve_coordinates(volve):
    raw, suffix, _ = export_data(volve[:3], 'wits1', metadata={'wellhead_north':volve[0].north,'wellhead_east':volve[0].east})
    from app.adapters.wits_lis import decode
    rows, partial=decode(raw,{})
    assert not partial and rows[0]['north']==pytest.approx(0.,abs=1e-5) and rows[0]['east']==pytest.approx(0.,abs=1e-5)
    assert rows[1]['north']==pytest.approx(volve[1].north-volve[0].north,abs=1e-4)


@pytest.mark.parametrize("schema", ["COMPASS", "WELLPLAN", "LANDMARK", "DRILLPLAN"])
def test_vendor_column_presets_have_readable_survey_fields(volve, schema):
    for format in ("csv", "xlsx", "sqlite"):
        raw, suffix, _ = export_data(volve, format, schema)
        rows = import_data(raw, suffix)
        assert len(rows) == len(volve)
        assert rows[-1].md == volve[-1].md


@pytest.mark.parametrize('schema', ['WELLPLAN','DRILLPLAN'])
def test_vendor_json_measured_depth_labels_are_readable(schema):
    stations=compute_minimum_curvature([(0,0,0),(30,3,10)])
    raw,_,_=export_data(stations,'json',schema)
    restored=import_data(raw,'json')
    assert len(restored)==2 and restored[-1].md==pytest.approx(30.)


def test_schema_validation_rejects_wrong_unit_or_missing_field(volve):
    raw, _, _ = export_data(volve[:2], "witsml141")
    with pytest.raises(ValueError):
        validate_xml(raw.replace(b'uom="m"', b'uom="not-a-unit"', 1))
    import re
    # Dropping mandatory nameWellbore must fail the generated write schema.
    broken = re.sub(br"<(?:\w+:)?nameWellbore>.*?</(?:\w+:)?nameWellbore>", b"", raw)
    with pytest.raises(ValueError, match="校验失败"):
        validate_xml(broken)


def test_wits_split_packet_and_units(volve):
    rows = [s.to_dict() for s in volve[:2]]
    config = {"lengthUnit": "ft", "angleUnit": "rad"}
    raw = encode(rows, config)
    a, partial = decode(raw[:20], config)
    assert not a
    b, partial = decode(raw[20:], config, partial)
    assert not partial
    assert b[-1]["md"] == pytest.approx(rows[-1]["md"])
    assert b[-1]["inclination"] == pytest.approx(rows[-1]["inclination"])
    for cut in range(1, len(raw)):
        first, partial = decode(raw[:cut], config)
        second, tail = decode(raw[cut:], config, partial)
        assert not tail and len(first + second) == len(rows)


def test_wits_tcp_uses_actual_framed_records(volve):
    raw = encode([s.to_dict() for s in volve[:3]], {})
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0)); server.listen()
        def feed():
            connection, _ = server.accept()
            with connection:
                connection.sendall(raw[:17]); connection.sendall(raw[17:])
        worker = threading.Thread(target=feed); worker.start()
        result = read_connector({"type": "WITS_TCP", "endpoint": f"tcp://127.0.0.1:{server.getsockname()[1]}"})
        worker.join(timeout=2)
    assert len(result["records"]) == 3
    assert result["records"][-1]["md"] == volve[2].md


@pytest.mark.skipif(os.name == "nt", reason="PTY simulation uses POSIX serial devices")
def test_serial_reads_actual_pty_wits_frame(volve):
    import pty
    master, slave = pty.openpty()
    payload = encode([volve[0].to_dict()], {})
    def feed():
        time.sleep(.15)  # Serial open clears the input queue.
        os.write(master, payload)
    worker = threading.Thread(target=feed); worker.start()
    try:
        result = read_connector({"type": "SERIAL", "endpoint": os.ttyname(slave), "config": {"timeoutSeconds": 1}})
        assert result["records"][0]["md"] == volve[0].md
    finally:
        worker.join(timeout=2); os.close(master); os.close(slave)


def test_sqlite_incremental_read_rejects_paths_and_mutating_identifiers(volve, tmp_path, monkeypatch):
    raw, _, _ = export_data(volve, "sqlite")
    path = tmp_path / "survey.sqlite"; path.write_bytes(raw)
    monkeypatch.setenv("DRILLING_SQLITE_ROOT", str(tmp_path))
    payload = {"type": "SQLITE", "endpoint": "sqlite://" + str(path), "config": {"table": "survey", "batchSize": 2}}
    first = read_connector(payload)
    second = read_connector(dict(payload, cursor=first["cursor"]))
    assert len(first["records"]) == 2 and second["records"][0]["md"] > first["records"][-1]["md"]
    with pytest.raises(ValueError):
        read_connector(dict(payload, endpoint="sqlite:///etc/secrets.sqlite"))
    with pytest.raises(ValueError):
        read_connector(dict(payload, config={"table": "survey; DROP TABLE survey"}))


def test_existing_anticollision_engine_uses_volve_f1a_reference(volve):
    from app.tasks.anticollision.evaluation import _prepare, ErrorModelConfig
    from wellpath.anticollision.error_models.registry import load_model_settings
    settings=load_model_settings('iscwsa')
    # The original COMPASS magnetic reference is dated 2013-08-18.
    settings['header'].update(b_total=50520.0,dip=71.62,declination=-1.14,
        latitude=58.441640888888884,longitude=1.88741875,azi_reference='true',convergence=-0.95)
    from app.adapters.survey_io import _apply_project_reference
    canonical=_apply_project_reference(volve,(volve[0].north,volve[0].east,volve[0].tvd),
        'm','deg','GRID_NORTH','D',-1.14,-0.95)
    md,positions,inc,azi,result=_prepare(canonical,30,ErrorModelConfig(model_version='iscwsa',settings=settings))
    cov=result['covariance_nev_m2']
    assert len(cov)==len(md) and np.isfinite(cov).all()
    assert np.min(np.linalg.eigvalsh(cov))>=-1e-8
    assert result['uncertainty_origin_md']==pytest.approx(145.9)
    field=geomagnetic({'latitude':58.441640888888884,'longitude':1.88741875,'date':'2026-11-24','source':'local'})
    assert field['source']=='local-wmm' and 20000<field['total_intensity_nt']<80000


def test_http_export_and_preview_are_generated_data(volve):
    client = TestClient(app)
    stations = [s.to_dict() for s in volve[:3]]
    response = client.post("/api/algorithm/survey/export", json={"stations": stations, "format": "witsml20"})
    assert response.status_code == 200
    response = client.post("/api/algorithm/survey/exchange-preview", json={"suffix": "xml", "content_base64": base64.b64encode(response.content).decode()})
    assert response.status_code == 200 and response.json()["count"] == 3
    assert client.post("/api/algorithm/survey/exchange-preview", json={"suffix": "xml", "content_base64": "invalid"}).status_code == 422


@pytest.mark.parametrize("format", ["las", "sqlite", "wits0"])
def test_generated_exchange_file_enters_existing_source_parser(volve, format, tmp_path):
    from app.adapters.source_documents import inspect_document
    raw, suffix, _ = export_data(volve[:3], format)
    path = tmp_path / ("15_9-F-1_A_survey." + suffix); path.write_bytes(raw)
    result = inspect_document(path)
    assert len(result["trajectories"]) == 1
    assert len(result["trajectories"][0]["rows"]) == 3


def test_lasio_generic_log_keeps_units_headers_and_nulls():
    from app.adapters.las_exchange import read_log, write_log
    log = {"version":2.0,"well":[{"mnemonic":"WELL","value":"15/9-F-1 A"}],"curves":[
        {"mnemonic":"DEPT","unit":"M","data":[100,101,102]},
        {"mnemonic":"GR","unit":"GAPI","data":[31.5,None,48.7]}]}
    restored = read_log(write_log(log))
    assert restored["curves"][1]["data"] == [31.5, None, 48.7]
    assert restored["curves"][1]["unit"] == "GAPI"
    assert any(x["mnemonic"]=="WELL" and x["value"]=="15/9-F-1 A" for x in restored["well"])
