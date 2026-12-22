"""Structured appendix data from source tables. Missing values remain unknown."""
import math
import re


def engineering_tables(document, text, metadata, *, extractions=None):
    from .source_documents import columns, number, extract_tables
    from app.domain.engineering_identity import normalize_identity
    metadata = normalize_identity(metadata)
    result = {'basic': {}, 'targets': [], 'design_nodes': [], 'design_details': [], 'survey': [], 'target_points': [], 'locators': {}}
    basic = result['basic'];column_surveys={}
    summary_design_candidates, summary_actual_candidates = [], []
    for key, candidates in {
        'block': ('block',), 'well_group': ('well_group',),
        'well': ('well',), 'wellbore': ('wellbore',),
        'project_name': ('project_name',), 'project_group': ('project_group',), 'operator_name': ('operator_name',),
        'engineer': ('engineer',), 'well_type': ('well_type',),
        'well_category': ('well_category',),
        'risk_level': ('risk_level',), 'change_reason': ('change_reason',),
        'design_basis': ('design_basis',), 'completion_status': ('completion_status',),
        'construction_status': ('construction_status',),
        'drilling_purpose': ('drilling_purpose',),
        'location': ('location',),
        'structural_position': ('structural_position',),
        'design_depth_m': ('design_depth_m',), 'design_tvd_m': ('design_tvd_m',), 'actual_depth_m': ('actual_depth_m',), 'actual_tvd_m': ('actual_tvd_m',),
        'well_bottom_north': ('well_bottom_north',), 'well_bottom_east': ('well_bottom_east',),
        'coordinate_system': ('crs', 'coordinate_system', 'coordinate_system_text'),
        'north_reference': ('north_reference',), 'depth_datum': ('depth_datum',),
        'elevation': ('ground_elevation_m',), 'kelly_bushing_elevation_m': ('kelly_bushing_elevation_m',),
        'north': ('wellhead_north',), 'east': ('wellhead_east',),
        'meridian_convergence': ('meridian_convergence',), 'magnetic_declination': ('magnetic_declination',),
    }.items():
        for candidate in candidates:
            if metadata.get(candidate) is not None:
                basic[key] = metadata[candidate]
                break
    patterns = {
        'elevation': r'地面(?:海拔|高程|高度)\s*[：:|]?\s*([+-]?\d+(?:\.\d+)?)',
        'kelly_height': r'(?:补心距|补心高度)\s*[：:|]?\s*([+-]?\d+(?:\.\d+)?)',
        'pocket_length': r'口袋长度\s*[：:|]?\s*([+-]?\d+(?:\.\d+)?)',
    }
    for key, pattern in patterns.items():
        found = re.search(pattern, text)
        if found:
            basic[key] = float(found.group(1))
    magnetic_records=[record for block in document.get('blocks',[]) if block.get('semantic_type')=='MAGNETICS' for record in block.get('records',[])]
    if len({r.get('declination') for r in magnetic_records})==1 and magnetic_records:
        basic['magnetic_declination']=magnetic_records[0]['declination']
    # Merged office cells may leave several empty cells between a label and
    # its value. Read those original cells rather than dropping the value.
    explicit_fields=set()
    for block in document.get('blocks',[]):
        if metadata.get('trajectory_kind')=='DESIGN' and '提前完钻' in str(metadata.get('change_reason','')) and '井身结构设计' in block.get('title',''):
            source_rows=block.get('rows',[])
            header=source_rows[0] if source_rows else []
            depth_col=next((i for i,v in enumerate(header) if re.sub(r'\s+','',str(v))=='井段m'),None)
            if depth_col is not None:
                depths=[]
                for index,row in enumerate(source_rows[1:],2):
                    if depth_col<len(row) and re.fullmatch(r'\d+(?:\.\d+)?',str(row[depth_col])):
                        depths.append(float(row[depth_col]))
                if depths:
                    basic.setdefault('design_depth_m',max(depths))
                    result.setdefault('basic_evidence',[]).append({'field':'design_depth_m','locator':block['locator'],'label':header[depth_col],'value':max(depths),'role':'提前完钻变更设计井段'})
        for row in block.get('rows',[]):
            for i,cell in enumerate(row):
                label=re.sub(r'\s+','',str(cell))
                key=next((k for pattern,k in ((r'地面(?:海拔|高程|高度)(?:[（(]m[）)])?','elevation'),(r'补心(?:距|高度)(?:[（(]m[）)])?','kelly_height'),(r'口袋长度(?:[（(]m[）)])?','pocket_length')) if re.fullmatch(pattern,label,re.I)),None)
                if key:
                    value=next((str(v).strip() for v in row[i+1:] if str(v).strip()),'')
                    match=re.fullmatch(r'([+-]?\d+(?:\.\d+)?)\s*(?:m|米)?',value,re.I)
                    if match:basic[key]=float(match.group(1))
                if label=='磁偏角':
                    value=next((str(v).strip() for v in row[i+1:] if str(v).strip()),'')
                    from app.shared.source_values import angle_degrees
                    try:basic['magnetic_declination']=angle_degrees(value)
                    except ValueError:pass
                field={'设计井深':'design_depth_m','设计完钻井深':'design_depth_m','实际井深':'actual_depth_m',
                       '完井井深':'actual_depth_m','完钻井深':'design_depth_m' if metadata.get('trajectory_kind')=='DESIGN' else 'actual_depth_m',
                       '钻井目的':'drilling_purpose','钻探目的':'drilling_purpose','目的层位':'formation','目的层':'formation',
                       '施工状态':'construction_status','井眼施工状态':'construction_status'}.get(label)
                if field and field not in explicit_fields:
                    value=next((str(v).strip() for v in row[i+1:] if str(v).strip()),'')
                    if field.endswith('_m'):
                        try:
                            parsed=float(re.sub(r'\s*(?:m|米)$','',value))
                            if math.isfinite(parsed) and parsed>=0:basic[field]=parsed;explicit_fields.add(field)
                        except ValueError:pass
                    elif value and value not in ('—','/','-'):basic[field]=value;explicit_fields.add(field)

    def _first_number(value):
        """Return the first numeric value in a cell, preserving unknown text."""
        if value in (None, ''):
            return None
        match = re.search(r'[-+−]?\d+(?:\.\d+)?', str(value).replace(',', ''))
        if not match:
            return None
        try:
            return float(match.group(0).replace('−', '-'))
        except (TypeError, ValueError):
            return None

    def _actual_coordinates(value):
        """Read the E/N pair used by the completion-card hit table."""
        if value in (None, ''):
            return None, None
        raw = str(value).replace('，', ',').replace('：', ':')
        east = re.search(r'(?:E|东)\s*[:：]?\s*([-+]?\d+(?:\.\d+)?)', raw, re.I)
        north = re.search(r'(?:N|北)\s*[:：]?\s*([-+]?\d+(?:\.\d+)?)', raw, re.I)
        # Some original card cells contain "E:19421273.68<TAB>4231960.89".
        # The second ordinate is still in that same actual-value cell; do
        # not substitute the neighbouring design coordinate when N is absent.
        if east and not north:
            pair=re.fullmatch(r'[\s,;]+([-+]?\d+(?:\.\d+)?)\s*',raw[east.end():])
            if pair:return _first_number(east.group(1)),_first_number(pair.group(1))
        return (_first_number(east.group(1)) if east else None,
                _first_number(north.group(1)) if north else None)

    def _completion_card_targets(rows,locator):
        """Parse the merged A.6-style completion-card table.

        The card uses one target block per group (靶点 A～F), with the third
        and fourth columns holding design and actual values.  It has no normal
        header row. Keep the design and actual columns in separate groups;
        early completion is a well-bottom observation, never a target hit.
        """
        if not rows or not any(re.search(r'靶点\s*[A-Za-z0-9一二三四五六七八九十]+', str(r[0] if r else ''), re.I) for r in rows):
            return [],[]
        result_rows,design_rows=[],[]
        current=design=None
        for source_row,row in enumerate(rows,1):
            cells = list(row) + [''] * max(0, 4 - len(row))
            marker = re.search(r'靶点\s*([A-Za-z0-9一二三四五六七八九十]+)', str(cells[0]), re.I)
            if marker:
                current = {'target_no': f'靶点{marker.group(1)}','source_locator':locator,'source_row':source_row}
                design={'name':current['target_no'],'source_locator':locator,'source_row':source_row,'coordinate_type':'ABSOLUTE'}
                result_rows.append(current)
                design_rows.append(design)
            if current is None:
                continue
            label = re.sub(r'\s+', '', str(cells[1] or '')).replace('（', '(').replace('）', ')')
            actual = cells[3] if len(cells) > 3 else ''
            design_value=cells[2]
            if re.search('提前完钻|未中靶|未到达|未钻达',str(actual)):
                current['_not_hit']=True
                basic.setdefault('completion_status',str(actual))
                # These are explicitly labelled well-bottom observations,
                # not an actual hit at the surrounding design target.
                for key,pattern in (('actual_depth_m',r'完钻井深\s*[:：；;]?\s*([\d.]+)'),('actual_tvd_m',r'完钻垂深\s*[:：；;]?\s*([\d.]+)')):
                    found=re.search(pattern,str(actual))
                    if found:basic[key]=float(found.group(1))
                east,north=_actual_coordinates(actual)
                if east is not None:basic['well_bottom_east']=east
                if north is not None:basic['well_bottom_north']=north
            if design is not None:
                design_key=next((key for pattern,key in ((r'井深|测深','md'),(r'垂深','tvd'),(r'闭合方位','closure_azimuth'),(r'靶方位','target_azimuth'),(r'水平位移','closure_distance')) if re.search(pattern,label)),None)
                if design_key:
                    parsed=_first_number(design_value)
                    if parsed is not None:design[design_key]=parsed
                elif '坐标' in label:
                    east,north=_actual_coordinates(design_value)
                    if east is not None:design['east']=east
                    if north is not None:design['north']=north
            if current.get('_not_hit'):continue
            # An empty actual cell is unknown. Never backfill it from the
            # design column and thereby manufacture a measured hit.
            if '井深' in label or '测深' in label:
                value = _first_number(actual)
                if value is not None: current['md'] = value
            elif '垂深' in label:
                value = _first_number(actual)
                if value is not None: current['tvd'] = value
            elif '坐标' in label:
                east, north = _actual_coordinates(actual)
                if east is not None: current['east'] = east
                if north is not None: current['north'] = north
            elif '左右偏差' in label or '横向偏差' in label or '横偏' in label:
                value = _first_number(actual)
                if value is not None: current['lateral_offset'] = value;current['lateral_direction']=str(actual);current.setdefault('remark','');current['remark']+='横向偏差：'+str(actual)+'；'
            elif '前后偏差' in label or '纵向偏差' in label or '纵偏' in label:
                value = _first_number(actual)
                if value is not None: current['longitudinal_offset'] = value;current['longitudinal_direction']=str(actual);current.setdefault('remark','');current['remark']+='纵向偏差：'+str(actual)+'；'
            elif '上下偏差' in label:
                value = _first_number(actual)
                if value is not None: current['vertical_offset'] = value;current['vertical_direction']=str(actual);current.setdefault('remark','');current['remark']+='上下偏差：'+str(actual)+'；'
            elif '闭合方位' in label:
                value = _first_number(actual)
                if value is not None: current['closure_azimuth'] = value
            elif '靶方位' in label:
                value = _first_number(actual)
                if value is not None: current['target_azimuth'] = value
            elif '水平位移' in label:
                value = _first_number(actual)
                if value is not None: current['closure_distance'] = value
        # A target is an A.6 record only when an actual MD is present.  This
        # avoids converting design-only target lists into measured hit data.
        return [r for r in design_rows if r.get('md') is not None], [r for r in result_rows if r.get('md') is not None and not r.get('_not_hit')]

    def _compact_header(value):
        return re.sub(r'[\s\r\n（）()：:]', '', str(value or '')).lower()

    def _header_index(header, patterns):
        return next((i for i, value in enumerate(header)
                     if any(re.search(pattern, _compact_header(value), re.I) for pattern in patterns)), None)

    def _parse_target_point_table(rows, locator):
        """Parse the appendix table appended after a survey table.

        The source workbook keeps the measured hit row below the ordinary
        survey rows. It has its own header (靶心距/中靶/靶区名称), so selecting
        the longest survey table must not discard it.
        """
        header_index = next((i for i, row in enumerate(rows)
                             if _header_index(row, (r'靶心距', r'靶区名称')) is not None
                             and _header_index(row, (r'测深', r'井深', r'\bmd\b')) is not None), None)
        if header_index is None:
            return []
        header = rows[header_index]
        mapping = {
            'md': _header_index(header, (r'测深', r'井深', r'\bmd\b')),
            'inclination': _header_index(header, (r'井斜', r'斜度', r'\binc\b')),
            'azimuth': _header_index(header, (r'网格方位', r'方位角', r'方位', r'\bazi\b')),
            'tvd': _header_index(header, (r'垂深', r'垂直深度', r'\btvd\b')),
            'north': _header_index(header, (r'北坐标', r'北位移', r'\bn\b')),
            'east': _header_index(header, (r'东坐标', r'东西', r'\be\b')),
            'closure_distance': _header_index(header, (r'闭合距', r'水平位移')),
            'closure_azimuth': _header_index(header, (r'闭合方位', r'平移方位')),
            'offset': _header_index(header, (r'靶心距', r'中靶距')),
            'status': _header_index(header, (r'中靶', r'评价', r'状态')),
            'target_no': _header_index(header, (r'靶区名称', r'靶点名称', r'目标名称')),
        }
        rows_out = []
        for row_index, row in enumerate(rows[header_index + 1:], header_index + 2):
            def cell(key):
                index = mapping.get(key)
                return row[index] if index is not None and index < len(row) else None
            md = _first_number(cell('md'))
            if md is None:
                continue
            item = {'md': md, 'source_locator': locator, 'source_row': row_index}
            for key in ('inclination', 'azimuth', 'tvd', 'north', 'east', 'closure_distance',
                        'closure_azimuth', 'offset'):
                value = _first_number(cell(key))
                if value is not None:
                    item[key] = value
            target_no = str(cell('target_no') or '').strip()
            status = str(cell('status') or '').strip()
            item['target_no'] = target_no or '靶点1'
            if status:
                item['status'] = status
            rows_out.append(item)
        return rows_out

    def _parse_design_actual_target_table(rows, locator):
        """Parse the Word target table with adjacent design/actual columns."""
        if not rows:
            return [], []
        label_row_index = next((i for i, row in enumerate(rows[:8])
                                if any('靶点' in _compact_header(value) for value in row)
                                and i + 1 < len(rows)
                                and sum('井深' in _compact_header(value) for value in rows[i + 1]) >= 2), None)
        if label_row_index is None:
            return [], []
        header = rows[label_row_index + 1]
        md_columns = [i for i, value in enumerate(header) if '井深' in _compact_header(value) or '测深' in _compact_header(value)]
        if len(md_columns) < 2:
            return [], []
        actual_start = md_columns[1]
        def index_range(start, end, patterns):
            return next((i for i in range(start, min(end, len(header)))
                         if any(re.search(pattern, _compact_header(header[i]), re.I) for pattern in patterns)), None)
        def make(value_row, start, end):
            indices = {
                'md': index_range(start, end, (r'井深', r'测深')),
                'tvd': index_range(start, end, (r'垂深', r'垂直深度')),
                'inclination': index_range(start, end, (r'井斜', r'斜度')),
                'azimuth': index_range(start, end, (r'方位', r'方位角')),
                'closure_distance': index_range(start, end, (r'水平位移', r'闭合距')),
                'radius': index_range(start, end, (r'靶半径', r'半径')),
                'width': index_range(start, end, (r'靶半宽', r'宽度')),
                'height': index_range(start, end, (r'靶半高', r'高度')),
            }
            target_name = str(value_row[0]).strip() or '靶点1'
            item = {'target_no': target_name, 'name': target_name, 'source_locator': locator}
            for key, index in indices.items():
                value = _first_number(value_row[index]) if index is not None and index < len(value_row) else None
                if value is not None:
                    item[key] = value
            return item if item.get('md') is not None else None
        designs, actuals = [], []
        for source_row, row in enumerate(rows[label_row_index + 2:], label_row_index + 3):
            if not row:
                continue
            design = make(row, 0, actual_start)
            actual = make(row, actual_start, len(header))
            if design:
                designs.append({**design, 'coordinate_type':'RELATIVE', 'source_row':source_row})
            if actual:
                actuals.append({**actual, 'source_row':source_row})
        return designs, actuals

    def _parse_summary_target_table(rows, locator):
        """Fallback for the design/actual summary tables in a well history."""
        if len(rows) < 3:
            return [], []
        text = ' '.join(_compact_header(value) for row in rows[:2] for value in row)
        if not ('中靶半径' in text and ('设计数据' in text or '实钻数据' in text)):
            return [], []
        labels = rows[1]
        values = rows[2]
        first = {}
        for index, label in enumerate(labels):
            if index >= len(values):
                continue
            key = _compact_header(label)
            value = _first_number(values[index])
            if value is not None:
                first[key] = value
        md = next((value for key, value in first.items() if key == '井深m'), None)
        tvd = next((value for key, value in first.items() if key == '垂深m'), None)
        radius = next((value for key, value in first.items() if '中靶半径' in key), None)
        if md is None:
            return [], []
        item = {'target_no': '最终靶点', 'name': '最终靶点', 'md': md, 'source_locator': locator}
        if tvd is not None: item['tvd'] = tvd
        if radius is not None: item['offset'] = radius
        is_actual = '实钻数据' in ' '.join(str(value) for value in rows[0])
        return ([], [item]) if is_actual else ([item], [])

    # Completion-card A.6 is a target block embedded in a table that is also
    # visually labelled as single-point survey data.  Parse it independently
    # of the generic semantic type, keeping the source table intact.
    for block in document.get('blocks', []):
        if block.get('type') == 'TABLE':
            card_design,card_actual=_completion_card_targets(block.get('rows', []),block.get('locator',''))
            result['targets'].extend(card_design)
            result['target_points'].extend(card_actual)
            design_targets, actual_targets = _parse_design_actual_target_table(block.get('rows', []), block.get('locator', ''))
            result['targets'].extend(design_targets)
            result['target_points'].extend(actual_targets)
            summary_design, summary_actual = _parse_summary_target_table(block.get('rows', []), block.get('locator', ''))
            summary_design_candidates.extend(summary_design)
            summary_actual_candidates.extend(summary_actual)
            result['target_points'].extend(_parse_target_point_table(block.get('rows', []), block.get('locator', '')))

    for block in document.get('blocks', []):
        if block.get('type') != 'TABLE' or block.get('template'):
            continue
        rows, title = block.get('rows', []), block.get('title', '')
        semantic = block.get('semantic_type')
        records=block.get('records') or []
        if records and semantic=='TARGETS':
            for record in records:
                target={key:record[source] for key,source in {'name':'name','north':'northing','east':'easting','tvd':'tvd','shape':'shape','remark':'notes',
                    'dip_angle':'dip_angle','dip_direction':'dip_direction','geographic_coordinates':'geographic_coordinates',
                    'offset_north':'offset_north','offset_east':'offset_east','geometry':'geometry','vertices':'vertices','source_page':'source_page'}.items() if record.get(source) is not None}
                if target.get('name') and target.get('north') is not None and target.get('east') is not None:
                    target['coordinate_type']='ABSOLUTE';result['targets'].append(target)
            continue
        if records and semantic in ('DESIGN_STATIONS','SURVEY_STATIONS'):
            values=[{**r,**({'north':r['offset_north']} if 'offset_north' in r else {}),**({'east':r['offset_east']} if 'offset_east' in r else {}),**({'apparent_horizontal_length':r['vertical_section']} if 'vertical_section' in r else {})} for r in records if all(r.get(k) is not None for k in ('md','inclination','azimuth'))]
            key='design_details' if semantic=='DESIGN_STATIONS' or block.get('trajectory_kind') == 'DESIGN' else 'survey'
            result[key]=sorted(values,key=lambda r:r['md']);continue
        if not rows:
            continue
        # Coordinates of the wellhead in a target-coordinate table are
        # explicit absolute coordinates; trajectory N/E columns are offsets.
        if semantic == 'TARGETS':
            horizontal_targets = bool(re.search(r'水平段靶点设计表', re.sub(r'\s+', '', str(title))))
            header = next((r for r in rows[:5] if any(re.search(r'控制点|靶点名称|靶点编号|靶点名|^靶点$|TargetName', re.sub(r'\s+', '', str(c)), re.I) for c in r)), None)
            if header:
                def index(pattern):
                    return next((i for i,c in enumerate(header) if re.search(pattern, re.sub(r'\s+', '', str(c)), re.I)), None)
                mapping = {'name': index('控制点|靶点名称|靶点编号|靶点名|^靶点$|TargetName'), 'north': index('纵坐标|北坐标|North'),
                           'east': index('横坐标|东坐标|East'), 'elevation': index('海拔|Elevation'),
                           'tvd': index('垂深|TVD'), 'radius': index('半径|Radius'), 'height': index('高度|Height'),
                           'width': index('宽度|Width'), 'shape': index('形状|Shape'), 'remark': index('备注|Comment')}
                plane_angles = {'target_plane_inclination_deg': index('^井斜|^Inclination'),
                                'target_plane_azimuth_deg': index('^网格方位|^方位|^Azimuth')}
                for source_row, row in enumerate(rows[rows.index(header)+1:], rows.index(header)+2):
                    ni=mapping['name']
                    if ni is None or ni>=len(row) or not str(row[ni]).strip(): continue
                    record={}
                    for key,i in mapping.items():
                        if i is None or i>=len(row) or row[i] in ('',None):continue
                        try:record[key]=str(row[i]).strip() if key in ('name','shape','remark') else number(row[i])
                        except (ValueError,TypeError):pass
                    if '井口' in record.get('name',''):
                        for key in ('north','east'): 
                            if key in record:basic[key]=record[key]
                        if record.get('elevation') is not None:
                            basic['depth_datum_elevation_m']=record['elevation']
                            if '补心' in str(record.get('remark','')):basic['kelly_bushing_elevation_m']=record['elevation']
                        continue
                    if record.get('north') is not None and record.get('east') is not None:
                        record.update(source_locator=block.get('locator',''), source_row=source_row)
                        if horizontal_targets:
                            record['name'] = re.sub(r'\s+', '', record['name'])
                            # Sand thickness and offsets to bed boundaries do not define a target window.
                            record.setdefault('shape', 'RECTANGLE')
                        dim=index('尺寸|Dimensions')
                        if dim is not None and dim<len(row):
                            text_dim=str(row[dim]);values=re.findall(r'\d+(?:\.\d+)?',text_dim)
                            if '半径' in text_dim and values:record['radius']=float(values[0])
                            elif '矩形' in record.get('shape', '') or record.get('shape', '').upper() == 'RECTANGLE':
                                for label, key in (('纵向', 'longitudinal_tolerance_m'), ('横向', 'lateral_tolerance_m'), ('上下', 'vertical_tolerance_m')):
                                    tolerance = re.search(rf'{label}\s*(?:允许偏差)?\s*±\s*(\d+(?:\.\d+)?)', text_dim)
                                    if tolerance:
                                        record[key] = float(tolerance.group(1))
                                if not any(k.endswith('_tolerance_m') for k in record) and len(values)==3:
                                    record['geometry']={'length':float(values[0]),'width':float(values[1]),'height':float(values[2])}
                            elif len(values)==3:record['geometry']={'length':float(values[0]),'width':float(values[1]),'height':float(values[2])}
                        label = record.get('shape', '')
                        if '矩形' in label or label.upper() == 'RECTANGLE':
                            for key, i in plane_angles.items():
                                if i is not None and i < len(row) and row[i] not in (None, ''):
                                    try: record[key] = number(row[i])
                                    except (ValueError, TypeError): pass
                        record['coordinate_type']='ABSOLUTE'
                        result['targets'].append(record)
        if semantic=='TARGET_POINTS':
            header=next((row for row in rows[:6] if any(re.search(r'靶点(?:名称|编号|名)?',str(v)) for v in row)),None)
            if header:
                keys={'target_no':'靶点名称|靶点编号|^靶点$','md':'井深|测深|MD','inclination':'井斜','azimuth':'方位','tvd':'垂深|TVD','status':'状态','closure_distance':'水平位移|闭合距','closure_azimuth':'平移方位|闭合方位','north':'北坐标|纵坐标','east':'东坐标|横坐标','offset':'靶心距|与设计靶心距离','longitudinal_offset':'纵偏|北偏','lateral_offset':'横偏|东偏','remark':'备注'}
                mapping={key:next((i for i,v in enumerate(header) if re.search(pattern,str(v))),None) for key,pattern in keys.items()}
                for row in rows[rows.index(header)+1:]:
                    record={}
                    for key,i in mapping.items():
                        if i is None or i>=len(row) or row[i] in ('',None):continue
                        try:record[key]=str(row[i]).strip() if key in ('target_no','remark','status') else number(row[i])
                        except (ValueError,TypeError):pass
                    if record.get('target_no') and record.get('md') is not None:result['target_points'].append(record)
            continue
        if semantic in ('DESIGN_NODES','DESIGN_STATIONS','SURVEY_STATIONS','TARGET_POINTS'):
            kind = 'DESIGN' if semantic.startswith('DESIGN') else 'ACTUAL'
            cached=None if extractions is None else extractions.get(block['locator'])
            for extraction in cached if cached is not None else extract_tables(rows, block['locator'], {}, kind):
                values=[]
                for source in extraction.rows:
                    row={k:v for k,v in source.items() if k not in ('raw_cells',)}
                    label_index=next((i for i,c in enumerate(extraction.headers) if re.fullmatch(r'站点|节点名称|节点|名称|描述|Station|Name',str(c).strip(),re.I)),None)
                    if label_index is not None and label_index<len(source.get('raw_cells',[])):
                        row['source_label']=str(source['raw_cells'][label_index]).strip()
                    remark_index=next((i for i,c in enumerate(extraction.headers) if re.search('备注|说明|Comment',str(c),re.I)),None)
                    if remark_index is not None and remark_index<len(source['raw_cells']):row['remark']=source['raw_cells'][remark_index]
                    row.setdefault('source_locator',extraction.locator)
                    if semantic=='DESIGN_NODES':
                        row['is_key_node']=True
                        row['remark']=row.get('remark') or row.get('source_label','')
                    values.append(row)
                key={'DESIGN_NODES':'design_nodes','DESIGN_STATIONS':'design_details','SURVEY_STATIONS':'survey','TARGET_POINTS':'target_points'}[semantic]
                # Keep the most complete actual survey; 25 m output is a
                # derived representation, not an independent measurement.
                if key in ('design_nodes','design_details'):
                    result[key].extend(values)
                    result['locators'].setdefault(key,extraction.locator)
                elif key == 'survey':
                    group=extraction.reference.get('column_layout_group')
                    if group:
                        column_surveys.setdefault(group,[]).extend(values)
                    elif len(values)>len(result[key]):
                        result[key]=sorted(values,key=lambda r:r['md']);result['locators'][key]=extraction.locator
    for values in column_surveys.values():
        if len(values)>len(result['survey']):
            result['survey']=sorted(values,key=lambda r:r['md']);result['locators']['survey']=values[0]['source_locator']
    result['design_details']=sorted(result.get('design_details',[]),key=lambda r:r.get('md',0))
    result['design_nodes']=sorted(result.get('design_nodes',[]),key=lambda r:r.get('md',0))
    # Explicit subject form cells outrank whole-document matches, which also
    # contain elevations and targets belonging to neighbouring wells.
    form=metadata.get('subject_basic_form') or {}
    basic.update(form.get('basic',{}))
    result['targets'].extend(form.get('targets',[]))
    # Summary rows are a fallback for old well-history files that have no
    # dedicated target table. Prefer an explicit design/actual target table
    # whenever one exists, because the summary also contains well-bottom
    # metrics that are not measured target observations.
    if not result['targets']:
        result['targets'].extend(summary_design_candidates)
    if not result['target_points']:
        result['target_points'].extend(summary_actual_candidates)
    if basic.get('kelly_height') is not None and basic.get('elevation') is not None:
        basic.setdefault('depth_datum_elevation_m',basic['elevation']+basic['kelly_height'])
    for source,target in (('survey','survey'),('design_details','design_details')):
        direction=metadata.get('vertical_section_azimuth')
        if direction is not None:
            angle=math.radians(float(direction))
            for row in result[target]:
                if row.get('north') is not None and row.get('east') is not None:
                    row.setdefault('apparent_horizontal_length',row['north']*math.cos(angle)+row['east']*math.sin(angle))
    for target in result['targets']:
        if target.get('tvd') is None and basic.get('depth_datum_elevation_m') is not None and target.get('elevation') is not None:
            target['tvd']=basic['depth_datum_elevation_m']-target['elevation']
        if all(k in target and k in basic for k in ('north','east')):
            n,e=target['north']-basic['north'],target['east']-basic['east']
            target.setdefault('closure_distance',math.hypot(n,e))
            target.setdefault('closure_azimuth',math.degrees(math.atan2(e,n))%360)
    # Preserve the first occurrence for each target/MD pair if a source table
    # also exposes a conventional A.6 header.
    unique = {}
    for row in result['target_points']:
        key = (str(row.get('target_no', '')).strip(), row.get('md'))
        unique.setdefault(key, row)
    result['target_points'] = sorted(unique.values(), key=lambda r: (float(r.get('md', 0)), str(r.get('target_no', ''))))
    # A well-history Word file can contain both a compact summary and a
    # detailed target table. Merge the same target instead of showing two
    # versions of one physical point.
    target_unique = {}
    for row in result['targets']:
        key = (str(row.get('target_no') or row.get('name') or '').strip(), row.get('md'))
        if key not in target_unique:
            target_unique[key] = dict(row)
        else:
            target_unique[key] = {**target_unique[key], **{k: v for k, v in row.items() if v not in (None, '')}}
    result['targets'] = sorted(target_unique.values(), key=lambda r: (float(r.get('md', 0)) if r.get('md') is not None else math.inf, str(r.get('target_no') or r.get('name') or '')))
    from .well_history_equipment import equipment_tables
    result.update(equipment_tables(document))
    return result
