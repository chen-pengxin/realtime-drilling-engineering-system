"""Allowlisted reference fields from a subject well's basic-information image."""
import io
import math
import re
from datetime import date

from app.shared.source_values import angle_degrees
from app.shared import subprocess_safe as subprocess


LABELS = {
    '磁偏角': 'magnetic_declination', '子午线收敛角': 'meridian_convergence',
    '井口北坐标': 'wellhead_north', '井口纵坐标': 'wellhead_north',
    '井口东坐标': 'wellhead_east', '井口横坐标': 'wellhead_east',
    '地面海拔': 'ground_elevation_m', '地面高程': 'ground_elevation_m',
    '补心高': 'kelly_height', '补心高度': 'kelly_height', '补心距': 'kelly_height',
    '补心海拔': 'kelly_bushing_elevation_m', '转盘面海拔': 'kelly_bushing_elevation_m',
    '基准高程': 'depth_datum_elevation_m', '垂深参考': 'depth_datum', '深度基准': 'depth_datum',
    '坐标系统': 'coordinate_system_text', '坐标参考系': 'coordinate_system_text',
    '方位参考': 'north_reference', '方位基准': 'north_reference',
    '测量日期': 'survey_date', '测斜日期': 'survey_date', '测井时间': 'survey_date',
    '仪器号': 'survey_tool.serial_number', '仪器编号': 'survey_tool.serial_number',
    '测斜工具': 'survey_tool.name', '仪器型号': 'survey_tool.code',
}
_CAPTION = re.compile(r'基本信息|基础信息|基本数据|基础数据|坐标基准|测量参数')
_LABEL = re.compile('|'.join(r'\s*'.join(map(re.escape, label))
                             for label in sorted(LABELS, key=len, reverse=True)))


def _compact(text):
    return re.sub(r'\s+', '', str(text))


def _value(key, raw):
    raw = raw.strip(' ：:')
    # OCR can damage a degree symbol inside the label's parentheses. Only
    # discard that unit prefix; never remove a sign from the numeric value.
    prefix = re.match(r'^[（(][^\d+＋−－-]*[）)]?\s*', raw)
    if prefix and not re.search(r'东|西|\b(?:WEST|EAST|W|E)\b', prefix[0], re.I):
        raw = raw[prefix.end():].strip(' ：:')
    if key in ('magnetic_declination', 'meridian_convergence'):
        value = angle_degrees(raw)
        if abs(value) > 180:
            raise ValueError('角度超出范围')
        return value
    if key in ('wellhead_north', 'wellhead_east', 'ground_elevation_m', 'kelly_height',
               'kelly_bushing_elevation_m', 'depth_datum_elevation_m'):
        match = re.fullmatch(r'([+−－-]?\d+(?:\.\d+)?)\s*(m|米|ft|英尺)?', raw, re.I)
        if not match:
            raise ValueError('长度数值或单位无效')
        value = float(match[1].replace('−', '-').replace('－', '-'))
        if match[2] and match[2].lower() in ('ft', '英尺'):
            value *= .3048
        if not math.isfinite(value):
            raise ValueError('长度数值无效')
        return value
    if key == 'survey_date':
        match = re.fullmatch(r'(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})日?', raw)
        if not match:
            raise ValueError('测斜日期无效')
        return date(*map(int, match.groups())).isoformat()
    if key == 'north_reference':
        values = {'网格北': 'GRID_NORTH', '真北': 'TRUE_NORTH', '磁北': 'MAGNETIC_NORTH'}
        if raw not in values:
            raise ValueError('指北方向未明确')
        return values[raw]
    if key == 'coordinate_system_text' and re.fullmatch(r'EPSG\s*[:：]\s*\d{4,6}', raw, re.I):
        from pyproj import CRS
        return CRS.from_user_input(raw.replace('：', ':')).to_string()
    if not raw or len(raw) > 120:
        raise ValueError('字段值无效')
    return raw


def fields_from_lines(lines, well, locator):
    """Read only explicit label/value pairs on the same visual row."""
    words = [word for line in lines for word in line.get('words', [])]
    texts = [_compact(line.get('text', '')) for line in lines]
    owners = set()
    for text in texts:
        match = re.fullmatch(r'(.+?)(?:井)?(?:基本信息|基础信息|基本数据|基础数据)表?', text)
        if match:
            owners.add(match[1].removesuffix('井'))
        match = re.fullmatch(r'(?:井号|井名)[:：]?(.+)', text)
        if match:
            owners.add(match[1].removesuffix('井'))
    expected = _compact(well).removesuffix('井')
    if not expected or owners != {expected}:
        return {}, [], []
    rows = []
    for word in sorted(words, key=lambda w: ((w['top']+w['bottom'])/2, w['x0'])):
        center = (word['top']+word['bottom'])/2
        row = next((r for r in rows if abs(r['center']-center) <= max(3, (word['bottom']-word['top'])*.4)), None)
        if row is None:
            row = {'center': center, 'words': []}
            rows.append(row)
        row['words'].append(word)
    values, evidence, issues = {}, [], []
    for row in rows:
        row_words = sorted(row['words'], key=lambda w: w['x0'])
        text = ' '.join(word['text'] for word in row_words)
        matches = list(_LABEL.finditer(text))
        for index, match in enumerate(matches):
            key = LABELS[_compact(match[0])]
            raw = text[match.end():matches[index+1].start() if index+1 < len(matches) else len(text)].strip()
            try:
                value = _value(key, raw)
            except ValueError:
                issues.append({'code': 'IMAGE_BASIC_FIELD_INVALID', 'locator': locator,
                               'message': f'基本信息图片的{match[0]}无法可靠识别，请对照原图核对'})
                continue
            item = {'field': key, 'label': match[0], 'raw_value': raw, 'value': value,
                    'locator': locator, 'source_well': expected, 'ocr': True,
                    'box': [min(w['x0'] for w in row_words), min(w['top'] for w in row_words),
                            max(w['x1'] for w in row_words), max(w['bottom'] for w in row_words)]}
            evidence.append(item)
            if key in values and values[key] != value:
                issues.append({'code': 'IMAGE_BASIC_FIELD_CONFLICT', 'locator': locator,
                               'message': f'基本信息图片的{match[0]}存在不同取值，请核对'})
            else:
                values[key] = value
    conflicted = {e['field'] for e in evidence if any(other['field'] == e['field'] and other['value'] != e['value'] for other in evidence)}
    return {k: v for k, v in values.items() if k not in conflicted}, evidence, issues


def extract_image_basic_information(data, name, document, well):
    from PIL import Image
    from .document_ocr import recognize_pillow_image
    from .document_structure import read_asset
    values, evidence, diagnostics = {}, [], []
    for block in document.get('blocks', []):
        image_text = block.get('type') == 'TEXT' and block.get('ocr') and block.get('asset', {}).get('image_page')
        if not (image_text and _CAPTION.search(block.get('text', '')[:500]) or
                block.get('type') == 'FIGURE' and _CAPTION.search(block.get('sheet', '') + ' ' + block.get('title', ''))):
            continue
        locator = block['locator']
        try:
            lines = block.get('ocr_lines')
            if lines is None:
                content, _ = read_asset(data, name, block['asset'])
                with Image.open(io.BytesIO(content)) as image:
                    lines = recognize_pillow_image(image.convert('RGB'))
            fields, source_evidence, issues = fields_from_lines(lines, well, locator)
            evidence.extend(source_evidence)
            diagnostics.extend(issues)
            for key, value in fields.items():
                if key in values and values[key] != value:
                    diagnostics.append({'code': 'IMAGE_BASIC_FIELD_CONFLICT', 'locator': locator,
                                        'message': '基本信息图片之间的同一字段存在不同取值，请核对'})
                else:
                    values[key] = value
        except (ValueError, OSError, RuntimeError, TimeoutError, subprocess.TimeoutExpired) as error:
            diagnostics.append({'code': 'IMAGE_BASIC_OCR_FAILED', 'locator': locator,
                                'message': '基本信息图片识别失败：' + str(error)[:200]})
    conflicted = {e['field'] for e in evidence if any(other['field'] == e['field'] and other['value'] != e['value'] for other in evidence)}
    return {'values': {k: v for k, v in values.items() if k not in conflicted},
            'evidence': evidence, 'diagnostics': diagnostics}
