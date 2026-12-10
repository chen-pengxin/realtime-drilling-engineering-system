"""Check human-test inputs without contacting a business service or database."""
import csv
import json
from pathlib import Path
import tempfile

import pytest
from openpyxl import load_workbook

from app.adapters.standard_exchange import import_data, validate_xml
from app.adapters.wits_ascii import decode
from tools.verification.prepare_manual_connector_fixtures import ROOT, prepare


@pytest.fixture(scope='module')
def inputs():
    runtime = ROOT / '.local-runtime'
    runtime.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='manual-input-check-', dir=runtime) as directory:
        yield prepare(Path(directory) / 'inputs')


@pytest.mark.parametrize('profile,count', [('baseline', 1), ('stage-1', 2), ('stage-2', 3), ('stage-3', 4)])
@pytest.mark.parametrize('filename', ['survey.csv', 'survey.xlsx', 'survey.lis', 'witsml141.xml', 'witsml20.xml'])
def test_human_sources_roundtrip_with_expected_points(inputs, profile, count, filename):
    manifest = json.loads((inputs / 'manifest.json').read_text())
    path = inputs / profile / filename
    raw = path.read_bytes()
    if path.suffix == '.xml':
        assert validate_xml(raw)['validator'] == 'komle'
    actual = import_data(raw, path.suffix)
    assert len(actual) == count
    for point, expected in zip(actual, manifest['profiles'][profile]['rows']):
        assert [point.md, point.inclination, point.azimuth] == pytest.approx(
            [expected['md'], expected['inclination'], expected['azimuth']], abs=1e-5)


def test_quality_sources_preserve_four_faults_and_following_valid_point(inputs):
    expected = json.loads((inputs / 'quality.json').read_text())
    with (inputs / 'quality/survey.csv').open(encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
    assert [float(row['md']) for row in rows] == [100, 110, 110, 105, 120, 130, 140]
    assert rows[4]['azimuth'] == '' and float(rows[5]['inclination']) == 181
    book = load_workbook(inputs / 'quality/survey.xlsx', read_only=True)
    try:
        values = list(book['survey'].values)
        assert values[5][2] is None and values[6][1] == 181
    finally:
        book.close()
    decoded, partial = decode((inputs / 'wits0/quality.txt').read_bytes(), {})
    assert not partial and len(decoded) == len(expected)
    assert '_parse_error' in decoded[4]
    assert decoded[5]['inclination'] == 181 and decoded[-1]['md'] == 140


def test_single_frames_and_live_starting_snapshot(inputs):
    for md in (100, 110, 120, 130, 140):
        decoded, partial = decode((inputs / f'wits0/md-{md}.txt').read_bytes(), {})
        assert not partial and [row['md'] for row in decoded] == [md]
    for path in (inputs / 'stage-1').iterdir():
        assert (inputs / 'live' / path.name).read_bytes() == path.read_bytes()
    assert json.loads((inputs / 'manifest.json').read_text())['business_records_created'] == 0


def test_refuses_overwrite_and_outputs_outside_project_runtime(inputs):
    before = (inputs / 'manifest.json').read_bytes()
    with pytest.raises(FileExistsError):
        prepare(inputs)
    assert (inputs / 'manifest.json').read_bytes() == before
    with pytest.raises(ValueError, match='inside this project'):
        prepare(ROOT / 'not-an-acceptance-output')
    assert not (ROOT / 'not-an-acceptance-output').exists()
