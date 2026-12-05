"""Well-history engineering tables, retaining original cells and source locations."""
import re
import math

GROUPS=('formations','bha_runs','stabilizers','motors','bits','drilling_time')

def clean(value):return re.sub(r'\s+','',str(value or ''))
def numeric(value):
    try:
        x=float(clean(value));return x if math.isfinite(x) else None
    except (ValueError,TypeError):return None

def interval(value):
    pair=re.fullmatch(r'([\d.]+)[—–~～-]([\d.]+)',clean(value))
    return {'from_md':float(pair[1]),'to_md':float(pair[2])} if pair else {}

def equipment_tables(document):
    result={key:[] for key in GROUPS}
    for block in document.get('blocks',[]):
        if block.get('type')!='TABLE' or block.get('template'):continue
        rows=block.get('rows') or []
        if not rows:continue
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
