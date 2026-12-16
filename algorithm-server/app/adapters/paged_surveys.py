"""Logical trajectories in paginated reports. Original blocks stay addressable."""
import re
from collections import defaultdict

STATIONS = {'DESIGN_STATIONS', 'DESIGN_NODES', 'SURVEY_STATIONS'}


def _compact(value):
    return re.sub(r'\s+', '', str(value or ''))


def _adjacent(previous, block):
    if 'page' in block:
        return (block['page'] == previous.get('page', -2) + 1
                and block['locator'].endswith(':table:1')
                and (re.fullmatch(r'第\d+页·表1', _compact(block['title']))
                     or '续表' in block['title'] or block['title'] == previous['title']))
    if not all(re.fullmatch(r'table:\d+', b['locator']) for b in (previous, block)):
        return False
    return int(block['locator'].split(':')[1]) == int(previous['locator'].split(':')[1]) + 1


def _headerless(block, parent, previous):
    from .source_documents import extract_tables
    rows = block['rows']
    if (block.get('header_rows') or not rows or block.get('semantic_type') not in ('TABLE', previous['semantic_type'])
            or any(len(row) != len(parent.headers) for row in rows)):
        return None
    # Inherit labels only on a compatible grid. Retain the physical one-based
    # row number even though an extra header was used for recognition.
    edges, old = block.get('column_edges'), previous.get('column_edges')
    if edges and old and (len(edges) != len(old) or any(abs(x-y) > 4 for x,y in zip(edges, old))):
        return None
    parsed = extract_tables([parent.headers, *rows], block['locator'], kind=parent.kind)
    if len(parsed) != 1 or len(parsed[0].rows) != len(rows):
        return None
    part = parsed[0]
    for key in ('wellbore_name','north_reference'):
        if key in parent.reference:
            part.reference.setdefault(key,parent.reference[key])
    if not all(0 <= row['inclination'] <= 180 and 0 <= row['azimuth'] <= 360 for row in part.rows):
        return None
    for row in part.rows:
        row['source_row'] -= 1
    for issue in part.reference.get('unit_issues', []):
        issue['source_row'] -= 1
    return part


def _continues(parent, part):
    if (part.kind != parent.kind or parent.mapping != part.mapping
            or list(map(_compact, parent.headers)) != list(map(_compact, part.headers))
            or any(parent.reference.get(key) != part.reference.get(key)
                   for key in ('north_reference', 'source_units', 'field_units', 'wellbore_name'))):
        return False
    last = parent.rows[-1]
    first = part.rows[0]
    if first['md'] < last['md']:
        return False
    return all(b['md'] >= a['md'] for a, b in zip(part.rows, part.rows[1:]))


def _append_rows(parent, part, block):
    if parent is part:
        rows, parent.rows = part.rows, []
    else:
        rows = part.rows
        locations = parent.reference.setdefault('source_tables', [parent.rows[0]['source_locator']])
        if block['locator'] not in locations:
            locations.append(block['locator'])
        if part.reference.get('unit_issues'):
            parent.reference.setdefault('unit_issues', []).extend(part.reference['unit_issues'])
    for row in rows:
        location = dict(source_locator=block['locator'], source_row=row['source_row'])
        if 'page' in block:
            location['source_page'] = block['page']
        if parent.rows and row['raw_cells'] == parent.rows[-1]['raw_cells']:
            repeated = parent.rows[-1].setdefault('repeated_sources', [])
            repeated.append(location)
            repeated.extend(row.get('repeated_sources', []))
        else:
            parent.rows.append({**row, **location})


def join_pages(document, by_block):
    """Do not cross a new heading, survey method, bore, depth reset or unrelated table."""
    parent = previous = None
    method = ''
    bore = ''
    for block in document['blocks']:
        if block['type'] == 'TEXT':
            if 'page' in block:
                continue  # PDF text is the complete page, including its tables.
            text = _compact(block.get('text'))
            if not text or re.fullmatch(r'(?:续表\d*|第?\d+页?)', text):
                continue
            match = re.search(r'测斜方式\s*[:：]\s*([^\r\n]{1,40})', block.get('text',''))
            method = _compact(match[1]) if match else ''
            match = re.search(r'井筒名\s*[:：]\s*([^\r\n]+)', block.get('text',''))
            if match:
                bore = _compact(match[1])
            parent = previous = None
            continue
        locator = block['locator']
        parts = by_block.get(locator)
        if parts and len(parts) > 1 and block['semantic_type'] in STATIONS:
            # Word can also repeat the header inside one physical table.
            joined = []
            for part in parts:
                if 'column_layout_group' in part.reference:
                    joined.append(part)
                    continue
                if joined and 'column_layout_group' not in joined[-1].reference and _continues(joined[-1], part):
                    _append_rows(joined[-1], part, block)
                else:
                    _append_rows(part, part, block)
                    joined.append(part)
            parts[:] = joined
        if parts is None or len(parts) > 1 or (parts and 'column_layout_group' in parts[0].reference):
            parent = previous = None
            method = ''
            continue
        adjacent = parent is not None and _adjacent(previous, block)
        part = parts[0] if parts else None
        if not part and adjacent:
            part = _headerless(block, parent, previous)
            if part and _continues(parent, part):
                block['semantic_type'] = previous['semantic_type']
                block['trajectory_kind'] = parent.kind
                parts.append(part)
            else:
                part = None
        if not part or block['semantic_type'] not in STATIONS:
            parent = previous = None
            method = ''
            continue
        if bore and part.kind == 'ACTUAL':
            part.reference.setdefault('wellbore_name', bore)
        if adjacent and previous['semantic_type'] == block['semantic_type'] and _continues(parent, part):
            _append_rows(parent, part, block)
            parts.clear()
        else:
            parent = part
            _append_rows(parent, part, block)
            if part.kind == 'ACTUAL' and (method or any('测斜日期' in _compact(h) for h in part.headers)):
                part.label = '测斜记录' + (' · ' + method if method else '')
                part.reference.update(survey_source='SURVEY_RECORD', survey_source_label=part.label)
        previous = block
        method = ''
    return [part for parts in by_block.values() for part in parts]


def log_surveys(document, logs):
    """Only explicit survey MD, never daily hole depth. Keep repeated dates for export."""
    from .source_documents import ExtractedTrajectory
    from .well_history_equipment import _layered_header
    from app.shared.engineering_units import header_unit, normalized_unit
    blocks = {b['locator']:b for b in document['blocks']}
    headers = {}
    grouped = defaultdict(dict)
    scope = ''
    scopes = {}
    for block in document['blocks']:
        if block['type'] == 'TEXT':
            match = re.search(r'井筒名\s*[:：]\s*([^\r\n]+)', block.get('text',''))
            if match:
                scope = _compact(match[1])
        scopes[block['locator']] = scope
    for log in logs:
        if not all(log.get(key) is not None for key in ('survey_md','inclination','azimuth')):
            continue
        locator = log['source_locator']
        cols = log['_source_columns']
        mapping = {'md':cols['survey_md'], 'inclination':cols['inclination'], 'azimuth':cols['azimuth']}
        location = dict(source_locator=locator, source_row=log['source_row'], source_mapping=mapping)
        if 'page' in blocks[locator]:
            location['source_page'] = blocks[locator]['page']
        if locator not in headers:
            _, header = _layered_header(blocks[locator]['rows'])
            units = {}
            for field, column in mapping.items():
                label = _compact(header[column])
                unit = header_unit(label).replace('。','°')
                if not unit and field == 'md' and label.lower().endswith('m'):
                    unit = 'm'
                if unit:
                    units[field] = unit
            headers[locator] = header, units
        _, units = headers[locator]
        key = (log['survey_md'],log['inclination'],log['azimuth'])
        points = grouped[scopes[locator], tuple(units.items())]
        if key in points:
            points[key].setdefault('repeated_sources', []).append(location)
            continue
        points[key] = dict(md=key[0], inclination=key[1], azimuth=key[2], **location,
                           raw_cells=blocks[locator]['rows'][log['source_row']-1])
    for (scope, declared), points in grouped.items():
        rows = list(points.values())
        if len({r['md'] for r in rows}) < 2:
            continue
        first = rows[0]
        label = '钻井日志 · 测斜点'
        units = dict(declared)
        sources = list(dict.fromkeys(source['source_locator'] for row in rows
                                     for source in (row, *row.get('repeated_sources', []))))
        reference = dict(survey_source='DRILLING_LOG', survey_source_label=label,
                         source_units=units, field_units=units, source_tables=sources)
        if scope:
            reference['wellbore_name'] = scope
        for key, name, supported in [('md','length_unit',('m','ft')), ('inclination','angle_unit',('deg','rad'))]:
            unit = normalized_unit(units.get(key))
            if unit in supported:
                reference[name] = unit
        locator = first['source_locator']
        yield ExtractedTrajectory(locator+':log-survey', headers[locator][0],
                                  rows, first['source_mapping'], reference, 'ACTUAL', label)

def physical_rows(extraction):
    """Expand repeated measurements back into their physical slots for export."""
    for index, row in enumerate(extraction['rows']):
        yield index, row
        for location in row.get('repeated_sources', []):
            yield index, {**row, **location}
