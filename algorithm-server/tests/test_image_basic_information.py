"""Reference extraction uses independent source data and never a business DB."""
import hashlib
import io
import math

import pytest
from PIL import Image

from app.adapters.image_basic_information import fields_from_lines
from app.adapters.source_documents import inspect_document
from app.adapters.survey_metadata import survey_metadata
from app.domain.engineering_documents import describe_document
from app.shared.source_values import angle_degrees
from app.shared.trajectory.reduction import reduce_trajectory


def lines(*rows):
    result = []
    for y, row in enumerate(rows):
        words = [{'text': text, 'x0': x * 100, 'x1': x * 100 + 80,
                  'top': y * 40, 'bottom': y * 40 + 20, 'confidence': .9}
                 for x, text in enumerate(row)]
        result.append({'text': ' '.join(row), 'words': words, 'ocr': True})
    return result


@pytest.mark.parametrize('raw,expected', [
    ('西偏： 4.10 度', -4.1), ('西偏: -4.10°', -4.1), ('东偏：4.10度', 4.1),
    ('（西偏）－3°41＇', -3-41/60), ('−0°30′', -.5), ('4.10deg', 4.1),
])
def test_direction_punctuation_and_unicode_signs(raw, expected):
    assert angle_degrees(raw) == pytest.approx(expected)
    assert describe_document('测试25-30井井斜数据.xls', '磁偏角 ' + raw)['magnetic_declination'] == pytest.approx(expected)


def test_malformed_direction_never_falls_back_to_positive_magnitude():
    assert describe_document('测试25-30井井斜数据.xls', '磁偏角 西偏：4.10度未知')['magnetic_declination'] is None


@pytest.mark.parametrize('raw,expected', [
    ('西偏： 4.10 度', -4.1), ('4.10° W', -4.1), ('－4.10°', -4.1),
    ('（西偏）-3°41＇', -3-41/60), ('东偏：4.10度', 4.1),
])
def test_metadata_uses_same_direction_and_full_dms_value(raw, expected):
    metadata = survey_metadata('磁偏角：' + raw + '\n子午线收敛角：1°30′')
    assert metadata['magnetic_declination'] == pytest.approx(expected)
    assert metadata['meridian_convergence'] == 1.5


def test_metadata_does_not_read_partial_malformed_angle():
    assert 'magnetic_declination' not in survey_metadata('磁偏角：4.10° W 未知')


def test_inline_reference_fields_keep_directions_and_minutes():
    metadata = survey_metadata('磁偏角：西偏4°30′ 子午线收敛角：1°30′ Surface NS: 1000m')
    assert metadata['magnetic_declination'] == -4.5
    assert metadata['meridian_convergence'] == 1.5
    assert metadata['wellhead_north'] == 1000


def test_ocr_row_layout_only_extracts_required_fields_and_keeps_leading_zero():
    source = lines(['测试25-30基本信息表'], ['仪器号', '012', '磁偏角（⑦', '-4.10', '测井时间', '2025-5-14'],
                   ['靶号', '设计垂深', '测量深度', '真方位', '中靶半径'], ['0', '3873.00m', '3988.12m', '111.74°', '17.58m'])
    fields, evidence, issues = fields_from_lines(source, '测试25-30', 'figure:基本信息表')
    assert fields == {'magnetic_declination': -4.1, 'survey_tool.serial_number': '012', 'survey_date': '2025-05-14'}
    assert len(evidence) == 3 and not issues
    assert all(item['box'] and item['source_well'] == '测试25-30' for item in evidence)
    assert not fields_from_lines(source, '邻井1', 'figure:基本信息表')[0]


def test_ocr_split_chinese_label_is_matched():
    fields, _, _ = fields_from_lines(lines(['测试1基本信息表'],
        ['磁', '偏', '角', '西偏：4.10度']), '测试1', 'figure:test')
    assert fields == {'magnetic_declination': -4.1}


@pytest.mark.parametrize('value', ['（西偏）4.10°', '(WEST) 4.10°', '（⑦ -4.10'])
def test_ocr_unit_cleanup_preserves_west_direction_and_sign(value):
    fields, _, _ = fields_from_lines(lines(['测试1基本信息表'],
        ['磁偏角', value]), '测试1', 'figure:test')
    assert fields == {'magnetic_declination': -4.1}


def test_image_reference_numbers_and_datum_are_explicit_and_conflicts_stay_unknown():
    source = lines(['测试1井基本信息表'], ['井口北坐标', '1000m', '井口东坐标', '2000m'],
                   ['地面海拔', '1200m', '补心高', '8m'], ['方位参考', '磁北', '坐标系统', 'EPSG:21418'],
                   ['深度基准', '转盘面', '子午线收敛角', '1.2°'])
    fields, _, issues = fields_from_lines(source, '测试1', 'figure:test')
    assert not issues
    assert fields['wellhead_north'] == 1000 and fields['wellhead_east'] == 2000
    assert fields['north_reference'] == 'MAGNETIC_NORTH'
    assert fields['coordinate_system_text'] == 'EPSG:21418'
    assert fields['meridian_convergence'] == 1.2
    duplicate = source + lines(['磁偏角', '-4.1'], ['磁偏角', '4.1'])
    # Place the duplicate records below the original rows.
    for row in duplicate[len(source):]:
        for word in row['words']:
            word['top'] += 500; word['bottom'] += 500
    fields, _, issues = fields_from_lines(duplicate, '测试1', 'figure:test')
    assert 'magnetic_declination' not in fields
    assert any(item['code'] == 'IMAGE_BASIC_FIELD_CONFLICT' for item in issues)


def test_workbook_image_fields_reach_all_trajectory_references_without_changing_rows(tmp_path, monkeypatch):
    from openpyxl import Workbook
    from openpyxl.drawing.image import Image as ExcelImage
    book = Workbook(); book.active.title = '实钻数据'
    for row in [['测试25-30井单点测斜数据'], ['MD', 'INC', 'AZI'], [0, 30, 100], [100, 30, 100],
                ['磁偏角 西偏：4.10 度']]:
        book.active.append(row)
    picture = io.BytesIO(); Image.new('RGB', (800, 300), 'white').save(picture, 'PNG'); picture.seek(0)
    book.create_sheet('基本信息表').add_image(ExcelImage(picture), 'A1')
    path = tmp_path / '测试25-30井井斜.xlsx'; book.save(path)
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    monkeypatch.setattr('app.adapters.document_ocr.recognize_pillow_image', lambda image: lines(
        ['测试25-30基本信息表'], ['仪器号', '012', '磁偏角', '-4.10', '测井时间', '2025-5-14']))
    parsed = inspect_document(path)
    assert parsed['engineering']['magnetic_declination'] == -4.1
    assert parsed['metadata']['engineering_tables']['basic']['magnetic_declination'] == -4.1
    ref = parsed['trajectories'][0]['reference']
    assert ref['survey_tool']['serial_number'] == '012' and ref['survey_date'] == '2025-05-14'
    assert parsed['status'] == 'REVIEW_REQUIRED'
    assert len(parsed['metadata']['image_basic_information']['evidence']) == 3
    rows = parsed['trajectories'][0]['rows']
    assert [r['azimuth'] for r in rows] == [100, 100]
    reduced = reduce_trajectory(rows, {**ref, 'north_reference': 'MAGNETIC_NORTH', 'meridian_convergence': 1})
    assert reduced[-1].azimuth == pytest.approx(94.9)
    assert reduced[-1].east == pytest.approx(50 * math.sin(math.radians(94.9)))
    assert parsed['sha256'] == before == hashlib.sha256(path.read_bytes()).hexdigest()


def test_standalone_basic_image_uses_existing_ocr_once(tmp_path, monkeypatch):
    calls = []
    def recognize(image):
        calls.append(True)
        return lines(['测试1基本信息表'], ['磁偏角', '西偏：4.10度', '仪器号', '012'])
    monkeypatch.setattr('app.adapters.document_ocr.recognize_pillow_image', recognize)
    path = tmp_path / '测试1基本信息.png'; Image.new('RGB', (800, 300), 'white').save(path)
    parsed = inspect_document(path)
    assert len(calls) == 1
    assert parsed['metadata']['magnetic_declination'] == -4.1
    assert parsed['metadata']['survey_tool']['serial_number'] == '012'


def test_ocr_failure_keeps_original_and_station_extraction(tmp_path, monkeypatch):
    from openpyxl import Workbook
    from openpyxl.drawing.image import Image as ExcelImage
    book = Workbook(); book.active.append(['MD', 'INC', 'AZI']); book.active.append([0, 0, 0]); book.active.append([30, 1, 2])
    picture = io.BytesIO(); Image.new('RGB', (200, 100), 'white').save(picture, 'PNG'); picture.seek(0)
    book.create_sheet('基本信息表').add_image(ExcelImage(picture), 'A1')
    path = tmp_path / '测试1井.xlsx'; book.save(path)
    def fail(image):
        raise ValueError('OCR组件不可用')
    monkeypatch.setattr('app.adapters.document_ocr.recognize_pillow_image', fail)
    parsed = inspect_document(path)
    assert len(parsed['trajectories'][0]['rows']) == 2
    assert any(b['type'] == 'FIGURE' for b in parsed['document']['blocks'])
    assert any(d['code'] == 'IMAGE_BASIC_OCR_FAILED' for d in parsed['diagnostics'])


def test_only_subject_basic_figures_are_ocr_candidates_and_cross_image_conflicts_are_excluded(monkeypatch):
    from app.adapters.image_basic_information import extract_image_basic_information
    def block(sheet, value, owner='测试1'):
        return {'type': 'FIGURE', 'sheet': sheet, 'locator': 'figure:' + sheet,
                'ocr_lines': lines([owner+'基本信息表'], ['磁偏角', value])}
    result = extract_image_basic_information(b'', 'test.xlsx', {'blocks': [
        block('井径图', '-9'), block('基本信息表', '-4.1'),
        block('基础信息表', '-4.2'), block('基本信息表', '2', '邻井1'),
    ]}, '测试1')
    assert result['values'] == {}
    assert [e['value'] for e in result['evidence']] == [-4.1, -4.2]
    assert any(d['code'] == 'IMAGE_BASIC_FIELD_CONFLICT' for d in result['diagnostics'])


def test_text_image_disagreement_keeps_explicit_source_and_requests_review(tmp_path, monkeypatch):
    from openpyxl import Workbook
    from openpyxl.drawing.image import Image as ExcelImage
    book = Workbook(); book.active.title = '实钻数据'
    for row in [['测试1井单点测斜数据'], ['MD', 'INC', 'AZI'], [0, 0, 0], [100, 10, 20],
                ['磁偏角 西偏：4.10 度']]:
        book.active.append(row)
    picture = io.BytesIO(); Image.new('RGB', (800, 300), 'white').save(picture, 'PNG'); picture.seek(0)
    book.create_sheet('基本信息表').add_image(ExcelImage(picture), 'A1')
    path = tmp_path / '测试1井井斜.xlsx'; book.save(path)
    monkeypatch.setattr('app.adapters.document_ocr.recognize_pillow_image', lambda image: lines(
        ['测试1基本信息表'], ['磁偏角', '东偏4.10度']))
    parsed = inspect_document(path)
    assert parsed['engineering']['magnetic_declination'] == -4.1
    assert parsed['metadata']['engineering_tables']['basic']['magnetic_declination'] == -4.1
    assert any(d['code'] == 'IMAGE_BASIC_FIELD_CONFLICT' for d in parsed['diagnostics'])
