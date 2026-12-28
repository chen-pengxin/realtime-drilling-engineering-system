"""Retained IO, reports, realtime and public-contract regressions after engine replacement."""
import asyncio
import math
import sys
import zipfile
import csv
import json
import io
from pathlib import Path
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domain.evaluation import (
    CollisionThresholds,
    ErrorModelConfig,
    scan_pair,
)
from app.domain.min_curvature import compute_minimum_curvature, interpolate_segment
from app.tasks.replanning import trajectory_planning as planning_task
from app.adapters.survey_io import parse_file
from app.adapters.survey_io import stations_to_csv, stations_to_json
from app.main import export_survey
from app.schemas import CollisionInput, PlanningInput, SurveyExportInput
from app.adapters.realtime import RealtimeIngestService, ReorderDeduplicator, normalize_event
from app.domain.reports import export_report, _parameter_label
from app.main import report_export
from app.schemas import ReportInput
from app.tasks.prediction.prediction import PredictionManager


def test_import_http_returns_canonical_reference_without_double_conversion():
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as client:
        response=client.post('/api/algorithm/survey/import',
            files={'file':('survey.csv',b'md,inclination,azimuth\n0,90,90\n100,90,90\n','text/csv')},
            data={'coordinate_system':'LOCAL_NE','length_unit':'ft','angle_unit':'deg',
                  'north_reference':'MAGNETIC_NORTH','tvd_positive':'U',
                  'magnetic_declination':5,'meridian_convergence':2,'origin_tvd':100})
    assert response.status_code==200,response.text
    result=response.json();reference=result['reference']
    assert reference['north_reference']=='GRID_NORTH'
    assert reference['length_unit']=='m' and reference['angle_unit']=='deg'
    assert reference['tvd_positive']=='D'
    assert result['stations'][-1]['azimuth']==pytest.approx(93)
    assert result['stations'][-1]['md']==pytest.approx(30.48)
    assert reference['source_reference']['north_reference']=='MAGNETIC_NORTH'
    assert reference['origin_tvd']==pytest.approx(-30.48)


def test_minimum_curvature_vertical_and_horizontal():
    vertical = compute_minimum_curvature([(0, 0, 0), (100, 0, 0)])
    assert math.isclose(vertical[-1].tvd, 100.0, abs_tol=1e-10)
    assert math.isclose(vertical[-1].north, 0.0, abs_tol=1e-10)
    horizontal = compute_minimum_curvature([(0, 90, 0), (100, 90, 0)])
    assert math.isclose(horizontal[-1].north, 100.0, abs_tol=1e-10)
    assert math.isclose(horizontal[-1].tvd, 0.0, abs_tol=1e-10)


def test_product_collision_contract_requires_both_methods_and_one_meter_default():
    survey = {"stations": [{"md": 0, "inclination": 0, "azimuth": 0}]}
    payload = CollisionInput(reference=survey, neighbor=survey)
    assert payload.mode == "BOTH"
    assert payload.step == 1.0
    with pytest.raises(ValueError):
        CollisionInput(reference=survey, neighbor=survey, mode="SPACING")


def test_prediction_not_configured_result_keeps_empty_future_fields():
    task = PredictionManager().start(9.0, "cpu", None, {}, 1, 2, 3, 4)
    assert task.status == "MODEL_NOT_CONFIGURED"
    assert task.result["sample"] is False
    assert task.result["forward_9m"] is None
    assert task.result["forward_28m"] is None
    assert task.result["toolface"] is None
    assert task.result["sliding_ratio"] is None
    assert task.result["model_evaluation"] is None


def test_planning_contract_requires_combined_collision_constraint():
    target = {"north": 0, "east": 0, "tvd": 100, "kind": "CIRCLE", "radius_m": 5}
    payload = PlanningInput(
        start_md=0, start_north=0, start_east=0, start_tvd=0,
        start_inclination=0, start_azimuth=0, target=target, minimum_sf=1.8,
    )
    assert payload.collision_constraint == "SEPARATION_FACTOR_AND_CENTER_DISTANCE"
    assert payload.centerline_min_distance_m == 5.0
    assert payload.scan_step == 1.0
    assert payload.minimum_sf == 1.8
    with pytest.raises(ValueError):
        PlanningInput(
            start_md=0, start_north=0, start_east=0, start_tvd=0,
            start_inclination=0, start_azimuth=0, target=target,
            collision_constraint="SEPARATION_FACTOR",
        )


def test_report_bundle_contains_word_pdf_and_excel():
    path = export_report("test", {"answer": 42}, "bundle")
    try:
        with zipfile.ZipFile(path) as archive:
            assert set(archive.namelist()) == {
                "drilling-report.docx",
                "drilling-report.pdf",
                "drilling-report.xlsx",
            }
            docx = zipfile.ZipFile(io.BytesIO(archive.read("drilling-report.docx")))
            xlsx = zipfile.ZipFile(io.BytesIO(archive.read("drilling-report.xlsx")))
            assert "word/document.xml" in docx.namelist()
            assert "xl/workbook.xml" in xlsx.namelist()
            assert archive.read("drilling-report.pdf").startswith(b"%PDF-")
    finally:
        path.unlink(missing_ok=True)


def test_network_report_bundle_contains_per_well_table_and_svg_curve():
    path = export_report("network", {
        "neighbor_count": 1,
        "candidate_count": 1,
        "results": [{"neighbor_well_id": 8, "neighbor_survey_version_id": 80,
                     "min_distance": 4.0, "operating_sf": 1.0,
                     "operating_risk_level": "RED", "reference_md": 20.0,
                     "neighbor_md": 21.0}],
    }, "bundle")
    try:
        with zipfile.ZipFile(path) as archive:
            assert "network-results.svg" in archive.namelist()
            assert "manifest.json" in archive.namelist()
            manifest = json.loads(archive.read("manifest.json"))
            assert "network_results" in manifest["structured_sections"]
            assert "network-results.svg" in manifest["graphics"]
    finally:
        path.unlink(missing_ok=True)


def test_anticollision_daily_report_exports_four_collision_sections_for_all_formats():
    payload = {
        "report_scope": "ANTI_COLLISION_DAILY_REPORT",
        "date": "2026-12-09",
        "from_md": 100.0,
        "to_md": 130.0,
        "point_count": 2,
        "wellbore": {"well_name": "测试井", "wellbore_name": "主井眼"},
        "reference": {"depth_datum": "KB"},
        "neighbors": [{"wellbore_name": "邻井甲"}, {"wellbore_name": "邻井乙"}],
        "collision_evaluation": {"pairs": [
            {"neighbor_well_id": 8, "neighbor_name": "邻井甲", "profile": [
                {"md": 100.0, "neighbor_md": 105.0, "center_distance": 4.0, "sf": 1.2,
                 "reference_point": [10.0, 20.0, 100.0], "neighbor_point": [11.0, 21.0, 101.0]},
                {"md": 130.0, "neighbor_md": 135.0, "center_distance": 5.0, "sf": 1.5,
                 "reference_point": [13.0, 23.0, 130.0], "neighbor_point": [14.0, 24.0, 131.0]},
            ]},
            {"neighbor_well_id": 9, "neighbor_name": "邻井乙", "profile": [
                {"md": 115.0, "neighbor_md": 116.0, "center_distance": 6.0, "sf": 2.0,
                 "reference_point": [12.0, 22.0, 115.0], "neighbor_point": [15.0, 25.0, 116.0]},
            ]},
        ]},
    }
    for file_format in ("xlsx", "pdf", "docx"):
        path = export_report("2026-12-09 防碰日报", payload, file_format)
        try:
            if file_format == "xlsx":
                from openpyxl import load_workbook
                workbook = load_workbook(path, data_only=True)
                assert "井眼基本信息" in workbook.sheetnames
                assert "井轨道防碰扫描数据" in workbook.sheetnames
                assert "邻井防碰安全系数示意图" in workbook.sheetnames
                assert "防碰井网水平投影图" in workbook.sheetnames
                basic = list(workbook["井眼基本信息"].iter_rows(values_only=True))
                basic_text = " ".join(str(value) for row in basic for value in row if value is not None)
                assert "当日新增井段 MD 100.0 至 130.0 m" in basic_text
                scan = workbook["井轨道防碰扫描数据"]
                scan_text = " ".join(str(value) for row in scan.iter_rows(values_only=True) for value in row if value is not None)
                assert "邻井甲" in scan_text and "邻井乙" in scan_text
                assert len(workbook["邻井防碰安全系数示意图"]._images) == 1
                assert len(workbook["防碰井网水平投影图"]._images) == 1
                assert "SF曲线数据" not in workbook.sheetnames
                assert "井网水平投影数据" not in workbook.sheetnames
                assert "当日实钻测斜数据" not in workbook.sheetnames
                workbook.close()
            elif file_format == "pdf":
                assert path.read_bytes().startswith(b"%PDF-")
            else:
                with zipfile.ZipFile(path) as archive:
                    xml = archive.read("word/document.xml").decode("utf-8")
                    assert "1. 井眼基本信息" in xml
                    assert "2. 井轨道防碰扫描数据" in xml
                    assert "3. 邻井防碰安全系数示意图" in xml
                    assert "4. 防碰井网水平投影图" in xml
                    assert "邻井甲" in xml and "邻井乙" in xml
        finally:
            path.unlink(missing_ok=True)

    no_new_points = {**payload, "point_count": 0, "from_md": None, "to_md": None,
        "collision_evaluation": {"pairs": [{"neighbor_well_id": 8, "neighbor_name": "邻井甲", "profile": []}]}}
    empty_path = export_report("2026-12-09 防碰日报", no_new_points, "xlsx")
    try:
        from openpyxl import load_workbook
        workbook = load_workbook(empty_path, data_only=True)
        scan_rows = list(workbook["井轨道防碰扫描数据"].iter_rows(values_only=True))
        assert len(scan_rows) == 2
        workbook.close()
    finally:
        empty_path.unlink(missing_ok=True)


def test_bundle_keeps_nested_evaluation_fields_readable_in_all_formats():
    payload = {
        "status": "COMPLETED",
        "input_is_current": True,
        "affected_md_range": [100.0, 180.0],
        "screening": {
            "method": "conservative-bound",
            "candidate_count": 50,
            "diagnostics": {"checked_segments": 180, "dependency_checked": True},
        },
        "solver_metadata": {"stop_reason": "ITERATION_LIMIT", "selected_solver": "SLSQP", "plan_id": 45},
        "daily_alarms": [{
            "alarm_id": 17,
            "well_name": "测试井",
            "wellbore_name": "主井眼",
            "alarm_code": "ANTI_COLLISION_RED",
            "severity": "RED",
            "status": "ACKNOWLEDGED",
            "message": "中心距达到红色阈值。" + "测点与评价信息。" * 250,
            "created_at": "2026-12-09 10:00:00",
        }],
    }
    path = export_report("2026-12-09 防碰日报", payload, "bundle")
    try:
        with zipfile.ZipFile(path) as archive:
            assert archive.testzip() is None
            assert {"drilling-report.docx", "drilling-report.pdf", "drilling-report.xlsx"}.issubset(archive.namelist())
            docx_bytes = archive.read("drilling-report.docx")
            with zipfile.ZipFile(io.BytesIO(docx_bytes)) as word:
                document_xml = word.read("word/document.xml").decode("utf-8")
                assert "是否为当前版本" in document_xml
                assert "受影响测深范围" in document_xml
                assert "筛选方法" in document_xml
                assert "停止原因" in document_xml
                assert "选定求解器" in document_xml
                assert "规划方案编号" in document_xml
                assert "报警内容" in document_xml
            from openpyxl import load_workbook
            workbook = load_workbook(io.BytesIO(archive.read("drilling-report.xlsx")), read_only=True, data_only=True)
            assert "防碰日报明细" in workbook.sheetnames
            audit = workbook["参数与约束审计"]
            audit_text = " ".join(str(value) for row in audit.iter_rows(values_only=True) for value in row if value is not None)
            assert "邻井粗筛设置 / 筛选方法" in audit_text
            assert all(label in audit_text for label in ("求解信息 / 停止原因", "求解信息 / 选定求解器", "求解信息 / 规划方案编号"))
            summary = workbook["评价摘要"]
            summary_text = " ".join(str(value) for row in summary.iter_rows(values_only=True) for value in row if value is not None)
            assert "输入数据是否为当前版本" in summary_text
            workbook.close()
            import fitz
            pdf = fitz.open(stream=archive.read("drilling-report.pdf"), filetype="pdf")
            pdf_text = "\n".join(page.get_text() for page in pdf)
            assert "防碰日报明细" in pdf_text
            assert "筛选方法" in pdf_text
            assert "停止原因" in pdf_text
            assert "选定求解器" in pdf_text
            assert "规划方案编号" in pdf_text
            assert "报警内容" in pdf_text
            assert "中心距达到红色阈值" in pdf_text
            pdf.close()
    finally:
        path.unlink(missing_ok=True)


def test_nested_configuration_and_source_labels_are_readable_in_export():
    assert _parameter_label("evaluation_context.defaults.quantityUnits.fieldUnits.md") == (
        "评价参数快照 / 工程参数 / 工程量单位 / 字段单位 / MD (m)"
    )
    assert _parameter_label("reference.source_business_identity.source_namespace.provider") == (
        "正钻井基准 / 来源业务标识 / 来源命名空间 / 数据提供方"
    )


def test_pdf_splits_a_long_scalar_audit_cell_without_losing_its_end():
    import fitz
    message = "工程参数复核记录。" * 1000 + "复核记录结束"
    path = export_report("防碰参数复核", {"status": "COMPLETED", "diagnostics": {"message": message}}, "pdf")
    try:
        with fitz.open(path) as report:
            text = "".join(page.get_text() for page in report)
            assert len(report) > 1
            assert "复核记录结束" in text
            assert "工程参数复核记录" in text
    finally:
        path.unlink(missing_ok=True)


@pytest.mark.parametrize("file_format,signature", [
    ("docx", b"PK"), ("xlsx", b"PK"), ("pdf", b"%PDF-"), ("json", b"{"),
])
def test_report_single_format_outputs_expected_container(file_format, signature):
    path = export_report("test", {"answer": 42}, file_format)
    try:
        content = path.read_bytes()
        assert content.startswith(signature)
        if file_format in {"docx", "xlsx"}:
            with zipfile.ZipFile(path) as archive:
                assert archive.testzip() is None
    finally:
        path.unlink(missing_ok=True)


@pytest.mark.parametrize(
    ("file_format", "media_type", "filename"),
    [
        ("bundle", "application/zip", "drilling-report.zip"),
        ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "drilling-report.docx"),
        ("pdf", "application/pdf", "drilling-report.pdf"),
        ("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "drilling-report.xlsx"),
        ("json", "application/json", "drilling-report.json"),
        ("txt", "text/plain; charset=utf-8", "drilling-report.txt"),
    ],
)
def test_report_export_route_sets_download_headers_and_returns_valid_content(file_format, media_type, filename):
    response = asyncio.run(report_export(ReportInput(title="API report", format=file_format, payload={"answer": 42})))
    path = Path(response.path)
    try:
        content = path.read_bytes()
        assert response.media_type == media_type
        assert filename in response.headers["content-disposition"]
        if file_format == "bundle":
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                assert set(archive.namelist()) == {
                    "drilling-report.docx",
                    "drilling-report.pdf",
                    "drilling-report.xlsx",
                }
        elif file_format in {"docx", "xlsx"}:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                assert archive.testzip() is None
        elif file_format == "pdf":
            assert content.startswith(b"%PDF-")
        elif file_format == "json":
            assert json.loads(content)["payload"]["answer"] == 42
        else:
            assert content.startswith(b"\xef\xbb\xbf")
            assert "评价摘要" in content.decode("utf-8-sig")
    finally:
        path.unlink(missing_ok=True)


def test_export_presets_map_compass_and_wellplan_labels():
    stations = compute_minimum_curvature([(0, 0, 0), (30, 3, 10)])
    compass = list(csv.reader(io.StringIO(stations_to_csv(stations, "COMPASS"))))
    assert compass[0] == ["MD", "INC", "AZI", "NORTH", "EAST", "TVD", "DLS", "CURVATURE"]
    wellplan = json.loads(stations_to_json(stations, "WELLPLAN"))
    assert set(wellplan[0]) == {"MeasuredDepth", "Inclination", "Azimuth", "Northing", "Easting", "TVD", "DoglegSeverity", "Curvature"}


def test_export_custom_mapping_overrides_preset_labels():
    stations = compute_minimum_curvature([(0, 0, 0), (30, 3, 10)])
    rows = list(csv.reader(io.StringIO(stations_to_csv(stations, "COMPASS", {"md": "Measured Depth"}))))
    assert rows[0][0] == "Measured Depth"


def test_export_schema_accepts_legacy_and_new_well_group_names_without_shadow_warning():
    common = {"stations": [{"md": 0, "inclination": 0, "azimuth": 0}]}
    legacy = SurveyExportInput(**common, schema="COMPASS")
    current = SurveyExportInput(**common, export_schema="WELLPLAN")
    assert legacy.export_schema == "COMPASS"
    assert current.export_schema == "WELLPLAN"
    assert legacy.model_dump(by_alias=True)["schema"] == "COMPASS"


def test_survey_export_route_accepts_legacy_schema_alias():
    response = export_survey(SurveyExportInput(
        stations=[{"md": 0, "inclination": 0, "azimuth": 0}],
        schema="COMPASS",
    ))
    assert response.body.decode("utf-8").splitlines()[0] == "MD,INC,AZI,NORTH,EAST,TVD,DLS,CURVATURE"


def test_import_converts_units_north_reference_and_tvd_sign(tmp_path):
    survey = tmp_path / "survey.csv"
    survey.write_text(
        "md,inclination,azimuth\n0,1.5707963267948966,0\n100,1.5707963267948966,0\n",
        encoding="utf-8",
    )
    stations = parse_file(
        survey,
        origin=(10, 20, 100),
        length_unit="ft",
        angle_unit="rad",
        north_reference="MAGNETIC_NORTH",
        tvd_positive="U",
        # Magnetic bearing + declination - convergence gives grid bearing;
        # all three input angles use the declared source angle unit.
        magnetic_declination=math.pi / 2,
        meridian_convergence=math.pi,
    )
    assert math.isclose(stations[-1].md, 30.48, abs_tol=1e-9)
    assert math.isclose(stations[0].north, 3.048, abs_tol=1e-9)
    assert math.isclose(stations[0].east, 6.096, abs_tol=1e-9)
    assert math.isclose(stations[0].tvd, -30.48, abs_tol=1e-9)
    assert math.isclose(stations[-1].north, stations[0].north, abs_tol=1e-8)
    assert math.isclose(stations[-1].east - stations[0].east, -30.48, abs_tol=1e-8)
    assert math.isclose(stations[-1].tvd, stations[0].tvd, abs_tol=1e-8)


def test_import_tvd_positive_up_converts_datum_and_keeps_downward_increments(tmp_path):
    survey = tmp_path / "vertical-up.csv"
    survey.write_text(
        "md,inclination,azimuth\n0,0,0\n100,0,0\n",
        encoding="utf-8",
    )
    stations = parse_file(
        survey,
        origin=(0, 0, 100),
        length_unit="m",
        angle_unit="deg",
        tvd_positive="U",
    )
    assert stations[0].tvd == pytest.approx(-100.0)
    assert stations[-1].tvd == pytest.approx(0.0)


def test_realtime_adapter_normalizes_and_reorders_idempotently():
    stream = ReorderDeduplicator(reorder_window=2.0)
    first = normalize_event({"well_id": "A", "md": 100, "inc": 1, "azi": 2}, "test")
    late = normalize_event({"well_id": "A", "md": 101, "inc": 1, "azi": 2}, "test")
    assert stream.ingest(first).accepted == ()
    assert [event.md for event in stream.ingest(late).accepted] == [100.0]
    assert stream.ingest(first).duplicate is True
    assert [event.md for event in stream.flush()] == [101.0]


def test_realtime_ingest_service_isolates_invalid_rows_and_flushes():
    service = RealtimeIngestService(default_reorder_window=2.0)
    result = service.ingest("wits", [
        {"well_id": "A", "md": 100, "inc": 1, "azi": 2},
        {"well_id": "A", "md": 101, "inc": 1, "azi": 2},
        {"well_id": "A", "md": "bad", "inc": 1, "azi": 2},
    ])
    assert [event.md for event in result.accepted] == [100.0]
    assert len(result.invalid) == 1
    flushed = service.ingest("wits", [], flush=True)
    assert [event.md for event in flushed.flushed] == [101.0]
    duplicate = service.ingest("wits", [{"well_id": "A", "md": 100, "inc": 1, "azi": 2}])
    assert duplicate.duplicates == 1


def test_realtime_adapter_isolates_station_arriving_before_emitted_watermark():
    stream = ReorderDeduplicator(reorder_window=2.0)
    assert stream.ingest(normalize_event({"well_id": "A", "md": 100, "inc": 1, "azi": 2}, "test")).accepted == ()
    assert [event.md for event in stream.ingest(
        normalize_event({"well_id": "A", "md": 102, "inc": 1, "azi": 2}, "test")
    ).accepted] == [100.0]

    late = stream.ingest(normalize_event({"well_id": "A", "md": 99, "inc": 1, "azi": 2}, "test"))
    assert late.accepted == ()
    assert late.out_of_order is True
    assert late.reason == "before emitted watermark"
    assert stream.ingest(normalize_event({"well_id": "A", "md": 99, "inc": 1, "azi": 2}, "test")).duplicate is True
    assert [event.md for event in stream.flush()] == [102.0]


def test_realtime_replay_is_stateless_after_partial_batch():
    service = RealtimeIngestService(default_reorder_window=3.0)
    first = service.ingest("gateway", [
        {"well_id": "A", "md": 100, "inc": 1, "azi": 2},
        {"well_id": "A", "md": 103, "inc": 1, "azi": 2},
    ])
    assert [event.md for event in first.accepted] == [100.0]
    # The second station was buffered in the in-process stream.  A durable
    # gateway retry must be able to replay both pending rows as one batch.
    retry = service.ingest("gateway", [
        {"well_id": "A", "md": 103, "inc": 1, "azi": 2},
    ], flush=True, replay=True)
    assert [event.md for event in retry.accepted + retry.flushed] == [103.0]


def test_realtime_http_contract_accepts_numeric_well_id_from_java_gateway():
    from app.schemas import RealtimeIngestInput

    payload = RealtimeIngestInput(
        source="WITS_TCP:rig-01:5000",
        well_id=42,
        events=[{"md": 1000, "inclination": 12.4, "azimuth": 86.1}],
    )
    assert payload.well_id == "42"
