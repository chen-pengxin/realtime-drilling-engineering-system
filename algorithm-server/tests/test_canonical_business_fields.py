from pathlib import Path
import re
import pytest
from app.domain.engineering_identity import IDENTITY_ALIASES, normalize_identity
from app.domain.engineering_documents import describe_document
from app.adapters.business_fields import FIELDS, _field, measurements
from app.adapters.source_documents import inspect_document


def test_one_field_even_when_every_legacy_alias_is_present():
    before = {"well_group": "井组A", "site": "井组A", "field": "井组A", "site_name": "井组A",
              "location": "盐池", "administrative_location": "盐池"}
    after = normalize_identity(before)
    assert after == {"well_group": "井组A", "location": "盐池"}
    assert "site" in before
    assert normalize_identity(after) == after


def test_blank_canonical_key_does_not_mask_a_valid_legacy_value():
    assert normalize_identity({"well_group": "  ", "field": "井组A"}) == {"well_group": "井组A"}


def test_conflicting_alias_is_not_silently_discarded_or_another_site():
    result = normalize_identity({"well_group": "李21-23", "field": "李20-24"})
    assert result["well_group"] == "李21-23"
    assert "field" not in result
    assert result["field_alias_conflicts"] == [{
        "field": "well_group", "canonical_value": "李21-23",
        "source_key": "field", "source_value": "李20-24"}]
    assert normalize_identity(result) == result
    with pytest.raises(ValueError, match="冲突"):
        normalize_identity({"field": "A", "site": "B"}, strict=True)


def test_only_business_envelopes_change_raw_cells_and_coordinates_survive():
    raw = {"rows": [["site", "well_group"], ["A", "B"]], "mapping": {"site": 0},
           "source_namespace": {"FIELD": "SLEIPNER", "site": "raw-value"},
           "engineering": {"site": "Volve F"},
           "trajectories": [{"reference": {"site_name": "Volve F", "northing": 123,
                                          "offset_north": 3, "ground_elevation_m": 8,
                                          "kelly_bushing_elevation_m": 16}}]}
    result = normalize_identity(raw)
    assert result["engineering"] == {"well_group": "Volve F"}
    assert result["rows"] == raw["rows"] and result["mapping"] == raw["mapping"]
    assert result["source_namespace"] == raw["source_namespace"]
    reference = result["trajectories"][0]["reference"]
    assert reference["well_group"] == "Volve F" and reference["northing"] == 123
    assert reference["offset_north"] == 3
    assert reference["ground_elevation_m"] == 8 and reference["kelly_bushing_elevation_m"] == 16


def test_chinese_identity_and_manifest_use_field_only():
    result = describe_document("李20-24井设计.docx", "青石峁地区\n李20-24井\n（李20-24井组，共2口）")
    assert result["well_group"] == "李20-24"
    assert not {"site", "field", "administrative_location", "geological_structure"} & result.keys()


def test_upload_persists_only_canonical_identity(tmp_path):
    path = tmp_path / "井斜.csv"
    path.write_text("区块名称：区块A\n井场名称：井组A\n井号：A-1\n测深,井斜,方位\n0,0,0\n30,2,90\n")
    parsed = inspect_document(path)
    assert parsed["engineering"]["well_group"] == "井组A"
    assert not {"site", "field"} & parsed["engineering"].keys()
    assert not {"site", "field"} & parsed["metadata"].get("engineering_tables", {}).get("basic", {}).keys()


def test_flow_alias_has_one_cleaned_key():
    assert {_field(label) for label in ["Flow", "flow_rate", "排量", "流量"]} == {"flow_rate"}
    document = {"blocks": [{"locator": "sheet:1", "rows": [
        ["测深", "排量"], [30, 25]], "columns": [{"unit": "m"}, {"unit": "L/s"}]}]}
    records = measurements(document)["records"]
    assert records[0]["values"]["flow_rate"] == 25 and "flow" not in records[0]["values"]


def test_python_and_java_identity_alias_contracts_match():
    root = Path(__file__).resolve().parents[2]
    java = (root / "ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/EngineeringFieldNames.java").read_text()
    java_aliases = {key: tuple(re.findall(r'"([^"]+)"', names))
                    for key, names in re.findall(r'aliases.put\("([^"]+)",List.of\(([^)]+)\)\)', java)}
    assert java_aliases == IDENTITY_ALIASES


@pytest.mark.parametrize('key', FIELDS)
def test_every_canonical_measurement_key_can_be_imported_again(key):
    assert _field(key) == key
    assert _field(key.upper() + ' (unit)') == key


def test_pressure_channels_and_observation_time_remain_distinct():
    document = {'blocks': [{'locator': 'sheet:1', 'rows': [
        ['md', 'timestamp', 'SPP', 'pressure'], [30, '2026-12-03T10:00:00+08:00', 100, 200]],
        'columns': [{'unit': unit} for unit in ('m', '', 'bar', 'bar')]}]}
    record = measurements(document)['records'][0]
    assert record['values']['standpipe_pressure'] == 10
    assert record['values']['pressure'] == 20
    assert record['values']['timestamp'] == '2026-12-03T10:00:00+08:00'
    assert record['units']['standpipe_pressure'] == record['units']['pressure'] == 'MPa'


def test_canonical_trajectory_columns_are_recognized_without_translated_headers():
    from app.adapters.source_documents import ALIASES, columns
    for key in ALIASES:
        assert columns([key]).get(key) == 0


def test_dogleg_angle_severity_and_curvature_keep_their_own_units():
    import math
    from app.shared.trajectory.min_curvature import compute_minimum_curvature, resample_trajectory, SurveyStation
    from app.adapters.standard_exchange import export_data
    import csv, io
    stations = compute_minimum_curvature([(0, 0, 0), (60, 6, 0)])
    point = stations[-1].to_dict()
    assert point['dogleg_angle'] == pytest.approx(6)
    assert point['dogleg'] == pytest.approx(3)
    assert point['curvature'] == pytest.approx(math.radians(6) / 60)
    assert SurveyStation.from_record(point).to_dict() == point
    legacy = {'md': 60, 'inclination': 6, 'azimuth': 0, 'dogleg': 6, 'curvature': point['curvature']}
    restored = SurveyStation.from_record(legacy).to_dict()
    assert restored['dogleg'] == pytest.approx(3)
    assert 'dogleg_angle' not in restored and legacy['dogleg'] == 6
    samples = resample_trajectory(stations, 15)
    assert sum(row.to_dict()['dogleg_angle'] for row in samples) == pytest.approx(6)
    assert all(row.to_dict()['dogleg'] == pytest.approx(3) for row in samples[1:])
    for schema, name in [('CANONICAL', 'dogleg'), ('COMPASS', 'DLS'), ('WELLPLAN', 'DoglegSeverity')]:
        raw, _, _ = export_data(stations, 'csv', schema)
        rows = list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
        assert float(rows[-1][name]) == pytest.approx(3)


def test_python_java_frontend_identity_contracts_match():
    import json, subprocess
    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(['node', '--input-type=module', '-e',
        "import {sourceIdentityAliases} from './ruoyi-vue3/src/utils/sourceImport.js'; console.log(JSON.stringify(sourceIdentityAliases))"],
        cwd=root, capture_output=True, text=True, check=True)
    assert {k: tuple(v) for k, v in json.loads(result.stdout).items()} == IDENTITY_ALIASES


def test_cleaned_data_api_can_label_all_parser_measurement_fields():
    root = Path(__file__).resolve().parents[2]
    java = (root / 'ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/SourceParsedDataController.java').read_text()
    labels = set(re.findall(r'\{"([a-z_]+)","', java))
    assert set(FIELDS) <= labels
