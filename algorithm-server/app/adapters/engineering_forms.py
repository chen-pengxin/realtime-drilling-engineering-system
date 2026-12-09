"""Read labelled cells in the subject well's basic form, without calculation.

Merged headings define whether X/Y belongs to the wellhead or the target.
Neighbour tables are excluded by the explicit 井号 in the same form.
"""
import math
import re


def _compact(value):
    return re.sub(r'\s+', '', str(value or ''))


def _label(value):
    return re.sub(r'[（(][^()（）]*[)）]', '', _compact(value)).strip('：:（）()')


def _number(value):
    match = re.match(r'\s*[≤≥<>]?\s*([+-]?\d+(?:\.\d+)?)', str(value))
    if not match:
        return None
    number = float(match[1])
    return number if math.isfinite(number) else None


def subject_basic_form(document, well):
    engineering, basic, evidence, targets = {}, {}, [], []
    labels = {
        '井号': ('well', 'well'), '井名': ('well', 'well'),
        '井名称': ('well', 'well'), '井口名': ('well', 'well'),
        '区块': ('block', 'block'), '区块名称': ('block', 'block'),
        '井组': ('well_group', 'well_group'), '井场': ('well_group', 'well_group'), '井场名称': ('well_group', 'well_group'),
        '井眼名称': ('wellbore', 'wellbore'), '井眼名': ('wellbore', 'wellbore'),
        '井口纵坐标N': ('wellhead_north', 'north'), '井口横坐标E': ('wellhead_east', 'east'),
        '井口纵坐标': ('wellhead_north', 'north'), '井口横坐标': ('wellhead_east', 'east'),
        '井型': ('well_type', 'well_type'), '井别': ('well_category', 'well_category'),
        '构造位置': ('structural_position', 'structural_position'),
        '地理位置': ('location', 'location'),
        '地面海拔': ('ground_elevation_m', 'elevation'),
        '地面高程': ('ground_elevation_m', 'elevation'),
        '补心海拔': ('kelly_bushing_elevation_m', 'kelly_bushing_elevation_m'),
        '转盘面海拔': ('kelly_bushing_elevation_m', 'kelly_bushing_elevation_m'),
        '磁偏角': ('magnetic_declination', 'magnetic_declination'),
        '设计井深': ('design_depth_m', 'design_depth_m'),
        '设计垂深': ('design_tvd_m', 'design_tvd_m'),
        '完钻层位': ('formation', 'formation'),
    }
    numeric = {'elevation', 'kelly_bushing_elevation_m', 'magnetic_declination',
               'design_depth_m', 'design_tvd_m', 'north', 'east'}
    target_labels = {'靶区半径': 'radius', '中靶垂深': 'tvd', '靶心海拔': 'elevation',
                     '靶点位移': 'closure_distance', '靶点方位': 'closure_azimuth'}
    for block in document.get('blocks', []):
        if block.get('type') != 'TABLE':
            continue
        rows = block.get('rows', [])
        owners = [_compact(row[i + 1]).removesuffix('井') for row in rows
                  for i, cell in enumerate(row[:-1]) if _label(cell) in ('井号', '井名')]
        # OCR may split the well identity and its basic table into separate
        # blocks. Require an unambiguous well number on that same page.
        if not owners and block.get('ocr') and block.get('page') is not None:
            page_text='\n'.join(b.get('text','') for b in document.get('blocks',[])
                                if b.get('type')=='TEXT' and b.get('page')==block['page'])
            page_owners=re.findall(r'井号\s*[:：]?\s*([^\s]+)',page_text)
            if page_owners and {_compact(v).removesuffix('井') for v in page_owners}=={_compact(well).removesuffix('井')}:
                owners=[_compact(well).removesuffix('井')]
        # An arbitrary numeric or neighbour table must never override this well.
        key_value = bool(rows and _label(rows[0][0]) == '字段' and len(set(owners)) == 1)
        if (not key_value and _compact(well).removesuffix('井') not in owners) or not any(
                re.search(r'井口.*坐标', _compact(cell)) for row in rows for cell in row):
            continue
        target, coordinate_group = {}, ''
        for row_index, row in enumerate(rows, 1):
            # A vertically merged coordinate heading may be centered in the
            # second printed row. Its first ordinate belongs to that heading.
            if row and not _compact(row[0]) and row_index<len(rows):
                following=_label(rows[row_index][0]) if rows[row_index] else ''
                if following in ('靶心坐标','井底坐标') and any(re.fullmatch(r'纵坐标|北坐标|X',_label(c),re.I) for c in row):
                    coordinate_group=following
            for i, cell in enumerate(row):
                label = _label(cell)
                if label in ('井口坐标', '靶心坐标', '井底坐标'):
                    coordinate_group = label
                    continue
                value_index = next((j for j in range(i + 1, len(row))
                                    if row[j] not in ('', None)), None)
                if value_index is None:
                    continue
                raw = str(row[value_index]).strip()
                value, key = None, None
                if label in labels:
                    eng_key, key = labels[label]
                    value = _number(raw) if key in numeric else _compact(raw)
                    if key=='magnetic_declination':
                        from app.shared.source_values import angle_degrees
                        try:value=angle_degrees(raw)
                        except ValueError:value=None
                    if key=='well_type':value={'水平井':'定向井','垂直井':'直井'}.get(value,value)
                    if value is not None:
                        engineering[eng_key] = value
                        basic[key] = value
                elif label in target_labels:
                    key, value = target_labels[label], _number(raw)
                    if value is not None:
                        target[key] = value
                        if key == 'radius' and raw.lstrip().startswith(('≤', '<', '≥', '>')):
                            target['radius_operator'] = raw.lstrip()[0]
                elif re.fullmatch(r'(?:纵坐标|北坐标|X)', label, re.I):
                    key, value = 'north', _number(raw)
                elif re.fullmatch(r'(?:横坐标|东坐标|Y)', label, re.I):
                    key, value = 'east', _number(raw)
                if key in ('north', 'east') and value is not None:
                    if coordinate_group == '靶心坐标':
                        target[key] = value
                    elif coordinate_group == '井口坐标':
                        engineering['wellhead_' + key] = value
                        basic[key] = value
                    elif coordinate_group == '井底坐标':
                        engineering['well_bottom_' + key] = value
                        basic['well_bottom_' + key] = value
                if key and value is not None:
                    evidence.append({'locator': block['locator'], 'source_row': row_index,
                                     'source_column': value_index + 1, 'label': str(cell),
                                     'raw_value': raw, 'field': key, 'value': value,
                                     'coordinate_group': coordinate_group if key in ('north', 'east') else None})
        if target.get('north') is not None and target.get('east') is not None:
            targets.append({**target, 'name': '靶心', 'coordinate_type': 'ABSOLUTE',
                            'source_locator': block['locator']})
        # The first explicit subject form precedes general/offset-well sections.
        break
    return {'engineering': engineering, 'basic': basic, 'targets': targets, 'evidence': evidence}
