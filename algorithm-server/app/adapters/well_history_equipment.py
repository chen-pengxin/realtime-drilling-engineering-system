"""Well-history engineering tables, retaining original cells and source locations."""
import re
import math

GROUPS=('formations','bha_runs','stabilizers','motors','bits','drilling_time','mud_performance','drilling_logs')

def clean(value):return re.sub(r'\s+','',str(value if value is not None else ''))
def numeric(value):
    try:
        x=float(clean(value));return x if math.isfinite(x) else None
    except (ValueError,TypeError):return None

def interval(value):
    pair=re.fullmatch(r'([\d.]+)[—–~～-]([\d.]+)',clean(value))
    return {'from_md':float(pair[1]),'to_md':float(pair[2])} if pair else {}

def _header_text(value):
    return re.sub(r'[\s\r\n（）()：:％%/]', '', str(value if value is not None else '')).lower()

def _index(header, aliases, used=None):
    used=used or set()
    for i,value in enumerate(header):
        if i in used: continue
        token=_header_text(value)
        if any(token==_header_text(alias) or token.startswith(_header_text(alias)) for alias in aliases):
            return i
    return None

def _cell(row, index):
    return row[index] if index is not None and index<len(row) else None

def _text(value):
    value=str(value if value is not None else '').strip()
    return value if value not in ('—','-','/') else None

def _row_by_headers(rows, predicate, max_rows=4):
    for row_index,row in enumerate(rows[:max_rows]):
        if predicate([_header_text(value) for value in row]):
            return row_index,row
    return None,None

def _parse_mud_performance(rows, locator):
    row_index,header=_row_by_headers(rows,lambda h:any('取样日期' in v for v in h) and any('密度' in v for v in h) and any(('漏斗粘度' in v or '漏斗黏度' in v) for v in h) and any('3转' in v for v in h))
    if header is None:return []
    fields={
        'sample_date':('取样日期','日期'), 'sample_md':('取样井深','取样深度','井深'),
        'sample_point':('取样地点','取样位置'), 'formation':('层位','地层'), 'temperature_c':('出口温度','温度'),
        'mud_density':('密度','泥浆密度','钻井液密度'), 'funnel_viscosity_s':('漏斗粘度','漏斗黏度'),
        'sand_content_pct':('含砂量','含砂'), 'ph':('ph值','ph'),
        'shear_10s_pa':('切力10秒','切力10s'), 'shear_10m_pa':('切力10分','切力10m'),
        'rheology_3rpm':('3转',), 'rheology_6rpm':('6转',), 'rheology_100rpm':('100转',),
        'rheology_200rpm':('200转',), 'rheology_300rpm':('300转',), 'rheology_600rpm':('600转',),
        'fluid_loss_ml':('失水',), 'filter_cake_mm':('泥饼',), 'plastic_viscosity_mpa_s':('塑性粘度','塑性黏度'),
        'friction_coefficient':('摩擦系数',),
    }
    mapping={key:_index(header,aliases) for key,aliases in fields.items()}
    result=[]
    for source_row,row in enumerate(rows[row_index+1:],row_index+2):
        if not any(_text(value) for value in row):continue
        item={'source_locator':locator,'source_row':source_row}
        for key,index in mapping.items():
            value=_cell(row,index)
            if value in (None,''):continue
            if key in ('sample_date','sample_point','formation'):
                parsed=_text(value)
            else: parsed=numeric(value)
            if parsed is not None:item[key]=parsed
        if item.get('sample_md') is not None or item.get('sample_date') is not None:
            result.append(item)
    return result

def _parse_drilling_logs(rows, locator):
    row_index,header=_row_by_headers(rows,lambda h:any(('日进尺' in v or '钻头规范' in v) for v in h) and any(('钻压' in v or '转速' in v) for v in h) and any(('本日主要工作' in v or '主要工作' in v) for v in h))
    if header is None:return []
    fields={
        'date':('日期','日期期'), 'hole_depth_md':('井深',), 'daily_footage_m':('日进尺',),
        'bit_specification':('钻头规范','钻头尺寸'), 'wob':('钻压',), 'rpm':('转速','转盘转速'),
        'flow_rate':('排量',), 'standpipe_pressure':('泵压','立管压力'), 'mud_density':('密度','泥浆密度'),
        'viscosity':('粘度','黏度'), 'fluid_loss_ml':('失水',), 'plastic_viscosity_mpa_s':('塑粘','塑性粘度'),
        'shear_10s_pa':('切力10秒','切力10s'), 'shear_10m_pa':('切力10分','切力10m'),
        'sand_content_pct':('含砂',), 'survey_md':('测斜点井深',), 'azimuth':('方位角',),
        'inclination':('井斜角','井斜'), 'crew':('值班干部',), 'work_summary':('本日主要工作','主要工作'),
    }
    mapping={key:_index(header,aliases) for key,aliases in fields.items()}
    result=[]
    for source_row,row in enumerate(rows[row_index+1:],row_index+2):
        if not any(_text(value) for value in row):continue
        item={'source_locator':locator,'source_row':source_row}
        for key,index in mapping.items():
            value=_cell(row,index)
            if value in (None,''):continue
            if key in ('date','bit_specification','crew','work_summary'):
                parsed=_text(value)
            else: parsed=numeric(value)
            if parsed is not None:item[key]=parsed
        work=str(item.get('work_summary') or '')
        mode=None
        sliding=bool(re.search(r'滑动|滑钻',work))
        composite=bool(re.search(r'复合|转盘|旋转',work))
        if sliding and not composite:mode='SLIDING'
        elif composite and not sliding:mode='COMPOSITE'
        elif not sliding and re.search(r'钻井|钻进',work) and (item.get('rpm') or 0)>0:mode='COMPOSITE'
        if mode:item['drilling_mode']=mode
        if item.get('hole_depth_md') is not None or item.get('date') is not None:
            result.append(item)
    return result

def equipment_tables(document):
    result={key:[] for key in GROUPS}
    for block in document.get('blocks',[]):
        if block.get('type')!='TABLE' or block.get('template'):continue
        rows=block.get('rows') or []
        if not rows:continue
        locator=block.get('locator')
        mud=_parse_mud_performance(rows,locator)
        logs=_parse_drilling_logs(rows,locator)
        if mud:
            result['mud_performance'].extend(mud);continue
        if logs:
            result['drilling_logs'].extend(logs);continue
        header=''.join(clean(v) for v in rows[0]);kind=None;keys=[];skip=1;texts=set()
        if '设计底界深度' in header:
            kind='formations';keys=['sequence','erathem','system','series','formation','member','submember','design_base_md','design_thickness_m','base_md','thickness_m','completion_base_tvd','completion_vertical_thickness_m','logging_base_elevation_m'];texts=set(keys[1:7])
        elif '井眼尺寸' in header and '组合编号' in header:
            run={'components':[],'source_locator':block.get('locator')};fields={'井眼尺寸':'hole_diameter_mm','组合编号':'combination_no','是否钻塞':'plug_drilling','组合类型':'combination_type'}
            for i,v in enumerate(rows[0]):
                token=clean(v);following=next((str(x).strip() for x in rows[0][i+1:] if clean(x)),None)
                if token in fields and following is not None:run[fields[token]]=numeric(following) if token=='井眼尺寸' else following
                if token.startswith('井段'):run.update(interval(following))
            keys=['name','outer_diameter_mm','inner_diameter_mm','length_m','cumulative_length_m','cumulative_weight_kn','manufacturer'];texts={'name','manufacturer'}
            indexes=[i for i,c in enumerate(rows[1]) if clean(c)]
            for source in rows[2:]:
                record={}
                for key,i in zip(keys,indexes):
                    value=source[i] if i<len(source) else None
                    if clean(value):record[key]=str(value).strip() if key in texts else numeric(value)
                if record.get('name'):run['components'].append(record)
            result['bha_runs'].append(run);continue
        elif '稳定器' in header and '下入外径' in header:
            kind='stabilizers';keys=['range','stabilizer_no','stabilizer_type','model','in_od_mm','out_od_mm','blade_length_m','total_length_m','blade_center_from_bit_m'];texts={'range','stabilizer_no','stabilizer_type','model'}
        elif '使用井段' in header and '出厂编号' in header and '轴向' in header:
            kind='motors';skip=2;keys=['range','motor_type','source_specification','source_model','manufacturer','serial_no','drilling_hours','reaming_hours','rop','in_axial_clearance_mm','out_axial_clearance_mm','damage'];texts={'range','motor_type','source_specification','source_model','manufacturer','serial_no','damage'}
        elif '钻头类别' in header and '入井次数' in header:
            kind='bits';skip=3;keys=['sequence','diameter_mm','bit_type','model','manufacturer','from_md','to_md','formation','footage_m','rop','total_hours','drilling_hours','trip_hours','reaming_hours','runs'];texts={'bit_type','model','manufacturer','formation'}
        elif '迟到井深' in header and '钻时' in header:
            kind='drilling_time';keys=['md','tvd','lag_md','drilling_time','wob','rpm','standpipe_pressure','total_pump_speed','pump_strokes','flow_rate','torque','bit_diameter_mm','hook_load','rop','lithology'];texts={'lithology'}
        if kind is None:continue
        for rowno,source in enumerate(rows[skip:],skip):
            record={'source_locator':block.get('locator'),'source_row':rowno+1}
            for i,key in enumerate(keys):
                value=source[i] if i<len(source) else None
                if clean(value):record[key]=str(value).strip() if key in texts else numeric(value)
            if 'range' in record:record.update(interval(record.pop('range')))
            if kind=='motors':
                # This history form stores diameter under 型号 and bend under 规格.
                # Keep both original cells; never fabricate a complete model designation.
                diameter=numeric(record.get('source_model'));spec=numeric(record.get('source_specification'))
                if spec is not None and spec>=38:
                    record['outer_diameter_mm']=spec
                    if record.get('source_model'):record['model']=record['source_model']
                elif diameter is not None and diameter>=38:
                    record['outer_diameter_mm']=diameter
                    if spec is not None and 0<=spec<=5:record['bend_angle_deg']=spec
                elif record.get('source_model'):record['model']=record['source_model']
            valid=(kind=='formations' and record.get('base_md') is not None) or (kind=='drilling_time' and record.get('md') is not None) or (kind in ('stabilizers','motors','bits') and record.get('to_md') is not None)
            if valid:result[kind].append(record)
    return {k:v for k,v in result.items() if v}
