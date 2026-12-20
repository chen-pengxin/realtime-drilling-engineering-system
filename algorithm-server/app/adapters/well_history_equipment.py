"""Well-history engineering tables, retaining original cells and source locations."""
import re
import math

GROUPS=('formations','bha_runs','stabilizers','motors','bits','drilling_time','mud_performance','drilling_logs','borehole_diameters')
EQUIPMENT_GROUPS={'bha_runs','stabilizers','motors','bits'}

def clean(value):return re.sub(r'\s+','',str(value if value is not None else ''))
def numeric(value):
    try:
        x=float(clean(value));return x if math.isfinite(x) else None
    except (ValueError,TypeError):return None

def interval(value):
    pair=re.fullmatch(r'([\d.]+)[—–~～-]([\d.]+)',clean(value))
    return {'from_md':float(pair[1]),'to_md':float(pair[2])} if pair and float(pair[2])>float(pair[1])>=0 else {}

def _header_text(value):
    return re.sub(r'[\s\r\n（）()：:％%/]', '', str(value if value is not None else '')).lower()

def _index(header, aliases, used=None):
    used=used or set()
    for alias in aliases:
        normalized=_header_text(alias)
        for i,value in enumerate(header):
            if i in used: continue
            tokens=[_header_text(v) for v in str(value).split('|')]
            if any(token==normalized or (token.startswith(normalized) and not (normalized[-1:].isdigit() and token[len(normalized):len(normalized)+1].isdigit())) for token in tokens):return i
    return None

def _cell(row, index):
    return row[index] if index is not None and index<len(row) else None

def _text(value):
    value=str(value if value is not None else '').strip()
    return value if value not in ('','—','-','/') else None

def _row_by_headers(rows, predicate, max_rows=4):
    for row_index,row in enumerate(rows[:max_rows]):
        if predicate([_header_text(value) for value in row]):
            return row_index,row
    return None,None

def _layered_header(rows):
    count=1
    for i,row in enumerate(rows[1:4],1):
        if sum(numeric(v) is not None for v in row)>=2 or any(re.fullmatch(r'\d{1,2}:\d{2}|20\d{2}[年./-]\d{1,2}[月./-]\d{1,2}日?',clean(v)) for v in row[:2]):break
        count=i+1
    width=max((len(r) for r in rows[:count]),default=0)
    return count-1,['|'.join(str(_cell(r,i) or '') for r in rows[:count]) for i in range(width)]

def _equipment_role(block, rows):
    kind=str(block.get('trajectory_kind') or block.get('data_role') or '').strip().upper()
    if kind in ('DESIGN','ACTUAL'):return kind
    title=''.join(clean(v) for row in rows[:2] for v in row)+' '+str(block.get('title') or '')
    if re.search(r'实钻|实际使用|使用记录|钻头使用|起出|纯钻|本日主要工作|钻进井段|施工记录|日报',title):return 'ACTUAL'
    if re.search(r'设计|计划|方案|推荐',title):return 'DESIGN'
    # Equipment tables without an explicit design marker describe installed or
    # used equipment. This is the safe operational default for existing data.
    return 'ACTUAL'


def _components(expression):
    components=[]
    for part in re.split(r'[+＋]',expression):
        if not part.strip():continue
        item={'name':part.strip()}
        diameter=re.search(r'[φΦ](\d+(?:\.\d+)?)',part)
        length=re.search(r'[*×](\d+(?:\.\d+)?)\s*m?\s*(?:[(（]\d+(?:[*×]\d+)?[)）])?\s*$',part)
        if diameter:item['outer_diameter_mm']=float(diameter[1])
        if length:item['length_m']=float(length[1])
        components.append(item)
    return components


def _motors(run):
    values=[]
    for part in run['components']:
        name=part['name']
        if not re.search(r'LZ|螺杆|马达',name,re.I):continue
        item={k:run[k] for k in ('from_md','to_md','data_role','combination_no','source_locator','source_row') if k in run}
        item.update(part,motor_type='螺杆钻具',source_model=name)
        if part.get('length_m') is not None:item['total_length_m']=part['length_m']
        bend_range=re.search(r'\d+(?:\.\d+)?[～~—–-]\d+(?:\.\d+)?\s*°',name)
        bend=re.search(r'(\d+(?:\.\d+)?)\s*°',name)
        if bend_range:item['source_values']={'bend_angle_deg':bend_range[0]}
        elif bend:item['bend_angle_deg']=float(bend[1])
        values.append(item)
    return values


def _legacy_tables(rows,locator):
    first=''.join(clean(v) for v in rows[0]);out={}
    def record(row,index,mapping,texts=()):
        item={'source_locator':locator,'source_row':index,'_source_columns':dict(mapping)}
        for key,col in mapping.items():
            value=_text(_cell(row,col)) if key in texts else numeric(_cell(row,col))
            if value is not None:item[key]=value
        return item
    if '地层' in first and '设计地层' in first and len(rows)>1:
        hrow=rows[1];base=_index(hrow,('底界井深',));thick=_index(hrow,('厚度',))
        if base is not None and thick is not None:
            values=[record(row,i,{'system':0,'series':1,'formation':2,'member':3,'design_base_md':base,'design_thickness_m':thick},('system','series','formation','member')) for i,row in enumerate(rows[2:],3)]
            out['formations']=[{**r,'data_role':'DESIGN'} for r in values if r.get('design_base_md') is not None]
    elif '钻头使用记录卡片' in first:
        material=next((i for i,r in enumerate(rows) if any('钻头编号' in clean(v) for v in r)),None)
        use=next((i for i,r in enumerate(rows) if any('本次使用井段' in clean(v) for v in r)),None)
        if material is not None and use is not None and max(material,use)+1<len(rows):
            item=record(rows[material+1],material+2,{'manufacturer':0,'serial_no':4,'diameter_mm':5,'model':6},('manufacturer','serial_no','model'))
            usage=rows[use+1];limits=interval(_cell(usage,5))
            if limits:
                item.update(limits,runs=numeric(_cell(usage,0)),footage_m=numeric(_cell(usage,7)),formation=_text(_cell(usage,8)),lithology=_text(_cell(usage,10)))
                work=next((i for i,r in enumerate(rows) if any('纯钻时间' in clean(v) for v in r)),None)
                if work is not None and work+1<len(rows):
                    row=rows[work+1];item['rop']=numeric(_cell(row,3))
                    for key,col in [('drilling_hours',0),('trip_hours',1),('reaming_hours',2)]:
                        raw=clean(_cell(row,col));match=re.fullmatch(r'(\d+):(\d{2})',raw)
                        if match:item[key]=float(match[1])+float(match[2])/60
                        elif numeric(raw) is not None:item[key]=numeric(raw)*24
                out['bits']=[item]
    elif '地层' in first and '层厚' in first and '岩性描述' in first:
        base=next(i for i,v in enumerate(rows[0]) if '底界' in clean(v))
        thick=next(i for i,v in enumerate(rows[0]) if '层厚' in clean(v))
        actual=base+2 if thick-base>=4 else base+1
        mapping={'system':0,'series':1,'formation':2,'member':3,'design_base_md':base,'base_md':actual,'design_thickness_m':thick,'thickness_m':thick+1,'lithology':next(i for i,v in enumerate(rows[0]) if '岩性描述' in clean(v))}
        if thick-base>=4:mapping.update(design_base_tvd=base+1,completion_base_tvd=actual+1)
        values=[record(row,i,mapping,('system','series','formation','member','lithology')) for i,row in enumerate(rows[2:],3)]
        out['formations']=[r for r in values if r.get('base_md') is not None or r.get('design_base_md') is not None]
    elif ('钻具组合' in first or '钻具结构' in first) and (('钻进井段' in first and len(rows[0])==4) or ('起始井深' in first and '结束井深' in first)):
        values=[];motors=[]
        for i,row in enumerate(rows[1:],2):
            card='起始井深' in first
            limits=({'from_md':numeric(_cell(row,2)),'to_md':numeric(_cell(row,3))} if card and numeric(_cell(row,2)) is not None and numeric(_cell(row,3)) is not None else {}) if card else interval(_cell(row,1))
            expression=_text(_cell(row,1 if card else 2))
            if not limits or not expression:continue
            run={**limits,'combination_no':str(_cell(row,0)),'purpose':_text(_cell(row,4 if card else 3)),'source_expression':expression,'components':_components(expression),'source_locator':locator,'source_row':i}
            values.append(run);motors.extend(_motors(run))
        out.update(bha_runs=values,motors=motors)
    elif '钻具组合' in first and '钻井液性能' in first and '时效分析' in first:
        parts=[]
        for i,row in enumerate(rows[2:],3):
            name=_text(_cell(row,0));size=numeric(_cell(row,1));length=numeric(_cell(row,3))
            if not name or name in ('合计','总计','备注') or size is None and length is None:continue
            item={'name':name,'source_row':i,'source_specification':_text(_cell(row,1))}
            if size is not None:item['outer_diameter_mm']=size
            if length is not None:item['length_m']=length
            parts.append(item)
        if parts:
            run={'components':parts,'source_locator':locator,'source_row':1}
            out.update(bha_runs=[run],motors=_motors(run))
    elif '钻具结构' in first and 'L1' in first and 'L2' in first:
        values=[];motors=[]
        for i,row in enumerate(rows[1:],2):
            expression=_text(_cell(row,1))
            if not expression or numeric(_cell(row,0)) is None:continue
            run={'combination_no':str(_cell(row,0)),'l1_m':numeric(_cell(row,2)),'l2_m':numeric(_cell(row,3)),
                 'purpose':_text(_cell(row,4)),'source_expression':expression,'components':_components(expression),'source_locator':locator,'source_row':i}
            values.append(run);motors.extend(_motors(run))
        out.update(bha_runs=values,motors=motors)
    elif ('开钻次序' in first or '井段' in first and '井眼尺寸' in first) and '钻具组合' in first:
        values=[];motors=[]
        for i,row in enumerate(rows[1:],2):
            expression=_text(_cell(row,2))
            if not expression:continue
            run={'combination_no':_text(_cell(row,0)),'hole_diameter_mm':numeric(_cell(row,1)),
                 'source_expression':expression,'components':_components(expression),'data_role':'DESIGN','source_locator':locator,'source_row':i}
            values.append(run);motors.extend(_motors(run))
        out.update(bha_runs=values,motors=motors)
    elif '钻头' in first and '钻进方式' in first and ('机械钻速' in first or '钻井井段' in first):
        depth=_index(rows[0],('钻井井段',));bit=_index(rows[0],('钻头型号','钻头'));motor_col=_index(rows[0],('螺杆',))
        if depth is not None and bit is not None:
            values=[];motors=[]
            for i,row in enumerate(rows[1:],2):
                limits=interval(_cell(row,depth));description=_text(_cell(row,bit))
                if not limits or not description:continue
                item={**limits,'data_role':'DESIGN','source_locator':locator,'source_row':i,'model':description}
                diameter=re.search(r'(\d+(?:\.\d+)?)\s*mm',description,re.I)
                if diameter:item['diameter_mm']=float(diameter[1])
                values.append(item)
                raw=_text(_cell(row,motor_col))
                if raw:
                    motor={**limits,'data_role':'DESIGN','source_locator':locator,'source_row':i,'motor_type':'螺杆钻具','source_model':raw}
                    size=re.match(r'(\d+)[/／]',raw);bend=re.search(r'(\d+(?:\.\d+)?)°',raw)
                    if size:motor['outer_diameter_mm']=float(size[1])
                    if bend:motor['bend_angle_deg']=float(bend[1])
                    motors.append(motor)
            out.update(bits=values,motors=motors)
    elif '推荐钻头型号' in first:
        out['bits']=[{**record(row,i,{'diameter_mm':1,'model':2,'formation':4},('model','formation')),'data_role':'DESIGN'} for i,row in enumerate(rows[1:],2) if numeric(_cell(row,1)) is not None]
    elif '钻头序号' in first and '钻头规范' in first:
        mapping={'model':1,'diameter_mm':2,'formation':3,'from_md':4,'to_md':5,'drilling_hours':6,'footage_m':7,'rop':8}
        out['bits']=[r for i,row in enumerate(rows[2:],3) if (r:=record(row,i,mapping,('model','formation'))).get('to_md') is not None]
    elif '钻头规范' in first and '钻头钻进井段' in first:
        values=[]
        for i,row in enumerate(rows[2:],3):
            limits=interval(_cell(row,6))
            if not limits:continue
            values.append({**record(row,i,{'manufacturer':2,'serial_no':3,'diameter_mm':4,'model':5,'footage_m':11,'drilling_hours':12,'rop':13},('manufacturer','serial_no','model')),**limits})
        out['bits']=values
    elif '稳定器' in first and len(rows)>1 and any('下入外径' in clean(v) for v in rows[1]):
        markers=[i for i,v in enumerate(rows[0]) if '稳定器' in clean(v)];values=[];limits={}
        for i,row in enumerate(rows[2:],3):
            limits=interval(_cell(row,1)) or limits
            for no,col in enumerate(markers,1):
                stop=markers[no] if no<len(markers) else len(rows[1]);header=rows[1][col:stop]
                aliases={'stabilizer_type':('型式',),'in_od_mm':('下入外径',),'out_od_mm':('起出外径',),'blade_length_m':('棱长',),'total_length_m':('总长',),'blade_center_from_bit_m':('棱中心距',)}
                mapping={k:col+j for k,a in aliases.items() if (j:=_index(header,a)) is not None}
                item=record(row,i,mapping,('stabilizer_type',))
                if limits and item.get('in_od_mm') is not None:values.append({**limits,**item,'stabilizer_no':str(no)})
        out['stabilizers']=values
    elif '钻进井段' in first and '喷嘴直径' in first and '尺寸' in first:
        depth=next(i for i,v in enumerate(rows[0]) if '钻进井段' in clean(v))
        mapping={'diameter_mm':1,'bit_type':2,'manufacturer':3,'from_md':depth,'to_md':depth+1,'formation':depth+2,'footage_m':depth+3,'rop':depth+4,'total_hours':depth+5,'drilling_hours':depth+6,'trip_hours':depth+7,'reaming_hours':depth+8}
        out['bits']=[r for i,row in enumerate(rows[3:],4) if (r:=record(row,i,mapping,('bit_type','manufacturer','formation'))).get('to_md') is not None]
    elif '钻时' in first and '岩性' in first and '钻井参数' in first and '迟到井深' not in first:
        values=[]
        for i,row in enumerate(rows[2:],3):
            item=record(row,i,{'md':0,'lithology':1,'drilling_time':3,'wob':4,'rpm':5,'flow_rate':6,'standpipe_pressure':7,'mud_density':8,'funnel_viscosity_s':9,'rheology_3rpm':10,'rheology_300rpm':11,'rheology_600rpm':12},('lithology',))
            if item.get('md') is None:continue
            speed=clean(_cell(row,5));item['source_rpm']=speed
            if speed=='L':item.update(drilling_mode='SLIDING',rpm=0.)
            elif (match:=re.fullmatch(r'(\d+(?:\.\d+)?)\+LZ',speed,re.I)):item.update(drilling_mode='COMPOSITE',rpm=float(match[1]))
            elif numeric(speed) is None and speed:item.setdefault('source_values',{})['rpm']=speed
            values.append(item)
        out['drilling_time']=values
    return {k:v for k,v in out.items() if v}


def _design_parameters(rows,locator,title):
    """Keep design ranges separate from sample measurements and actual parameters."""
    result={};fields={'mud_density':('密度',),'funnel_viscosity_s':('漏斗粘度','漏斗黏度','粘度','黏度'),
        'fluid_loss_ml':('API滤失量','API失水','失水','滤失量'),'filter_cake_mm':('泥饼',),
        'ph':('ph',),'sand_content_pct':('含砂量',),'plastic_viscosity_mpa_s':('塑性粘度','塑性黏度'),
        'wob':('钻压',),'rpm':('转盘转速','转速'),'flow_rate':('排量',),'standpipe_pressure':('立管压力','立压','泵压')}
    def values(row,mapping,item):
        for key,col in mapping.items():
            raw=_text(_cell(row,col))
            if raw is None:continue
            item.setdefault('source_values',{})[key]=raw
            parsed=numeric(raw)
            if parsed is not None:item[key]=parsed
    context={}
    for i,row in enumerate(rows):
        if clean(_cell(row,0))=='井段':
            context={'formation':_text(_cell(row,2)),'mud_system':_text(_cell(row,6))}
        header=[_header_text(v) for v in row]
        if i+1<len(rows) and '钻井液性能' in ''.join(header) and _index(row,('密度',)) is not None:
            mapping={k:c for k,aliases in fields.items() if (c:=_index(row,aliases)) is not None}
            item={**context,'data_role':'DESIGN','source_locator':locator,'source_row':i+2}
            values(rows[i+1],mapping,item);result.setdefault('mud_performance',[]).append(item)
            if i+3<len(rows):
                extra={k:c for k,aliases in fields.items() if (c:=_index(rows[i+2],aliases)) is not None}
                values(rows[i+3],extra,item)
        elif clean(_cell(row,0))=='井段' and _index(row,('密度',)) is not None:
            mapping={k:c for k,aliases in fields.items() if (c:=_index(row,aliases)) is not None}
            for j,data in enumerate(rows[i+1:],i+2):
                if not _text(_cell(data,0)):continue
                item={'formation':_text(_cell(data,0)),'data_role':'DESIGN','source_locator':locator,'source_row':j}
                values(data,mapping,item)
                if item.get('source_values'):result.setdefault('mud_performance',[]).append(item)
    return result


def _parse_mud_performance(rows, locator):
    row_index,header=_layered_header(rows)
    if _index(header,('工作内容','本日主要工作','日进尺')) is not None:return []
    if not (_index(header,('取样日期','时间')) is not None and _index(header,('密度',)) is not None and _index(header,('漏斗粘度','漏斗黏度')) is not None):return []
    if header is None:return []
    fields={
        'sample_date':('取样日期','日期'), 'sample_time':('时间',), 'sample_md':('取样井深','取样深度','井深'),
        'sample_point':('取样地点','取样位置'), 'formation':('层位','地层及岩性','地层'), 'temperature_c':('出口温度','温度'),
        'mud_density':('密度','泥浆密度','钻井液密度'), 'funnel_viscosity_s':('漏斗粘度','漏斗黏度'),
        'sand_content_pct':('含砂量','含砂'), 'ph':('ph值','ph'),
        'shear_10s_pa':('切力10秒','切力10s'), 'shear_10m_pa':('切力10分','切力10m'),
        'rheology_3rpm':('3转','Ø3','φ3','03'), 'rheology_6rpm':('6转','Ø6','φ6','06'), 'rheology_100rpm':('100转','Ø100','φ100','0100'),
        'rheology_200rpm':('200转','Ø200','φ200','0200'), 'rheology_300rpm':('300转','Ø300','φ300','0300'), 'rheology_600rpm':('600转','Ø600','φ600','0600'),
        'fluid_loss_ml':('失水','滤失量'), 'filter_cake_mm':('泥饼厚','泥饼mm'), 'plastic_viscosity_mpa_s':('塑性粘度','塑性黏度'),
        'friction_coefficient':('摩擦系数',),
    }
    mapping={key:_index(header,aliases) for key,aliases in fields.items()}
    result=[]
    for source_row,row in enumerate(rows[row_index+1:],row_index+2):
        if any('旋转粘度计' in clean(v) or '旋转黏度计' in clean(v) for v in row):break
        if not any(_text(value) for value in row):continue
        item={'source_locator':locator,'source_row':source_row,'_source_columns':dict(mapping)}
        for key,index in mapping.items():
            value=_cell(row,index)
            if value in (None,''):continue
            if key in ('sample_date','sample_time','sample_point','formation'):
                parsed=_text(value)
            else: parsed=numeric(value)
            if parsed is not None:item[key]=parsed
        if item.get('sample_md') is not None or (item.get('sample_date') is not None and any(key in item for key in ('mud_density','funnel_viscosity_s','ph','rheology_3rpm'))):
            result.append(item)
    for j,part in enumerate(rows):
        if not any('旋转粘度计' in clean(v) or '旋转黏度计' in clean(v) for v in part):continue
        _,secondary=_layered_header(rows[j:]);columns={key:_index(secondary,aliases) for key,aliases in fields.items() if key.startswith('rheology_') or key in ('sand_content_pct','plastic_viscosity_mpa_s','sample_time')}
        for offset,row in enumerate(rows[j+2:],j+3):
            time=_text(_cell(row,columns.get('sample_time')))
            if not time or not re.fullmatch(r'\d{1,2}:\d{2}',clean(time)):continue
            values={k:v for k,index in columns.items() if k!='sample_time' and index is not None and (v:=numeric(_cell(row,index))) is not None}
            if not values:continue
            matches=[r for r in result if clean(r.get('sample_time'))==clean(time)]
            if len(matches)==1:matches[0].update(values);matches[0]['rheology_source_row']=offset
            elif not matches:result.append({'source_locator':locator,'source_row':offset,'sample_time':time,**values})
    return result

def _parse_drilling_logs(rows, locator):
    row_index,header=_layered_header(rows)
    if not (_index(header,('钻压','转速')) is not None and (_index(header,('本日主要工作','主要工作','工作内容')) is not None or (_index(header,('日期',)) is not None and _index(header,('日进尺',)) is not None))):return []
    if header is None:return []
    fields={
        'date':('日期','日期期'), 'start_time':('自',), 'end_time':('至',), 'hole_depth_md':('井深',), 'daily_footage_m':('日进尺',),
        'bit_specification':('钻头规范','钻头尺寸'), 'wob':('钻压',), 'rpm':('转速','转盘转速'),
        'flow_rate':('排量l/s','排量',), 'standpipe_pressure':('泵压','立管压力'), 'mud_density':('密度','泥浆密度'),
        'funnel_viscosity_s':('粘度','黏度','漏斗粘度','漏斗黏度'), 'fluid_loss_ml':('失水',), 'plastic_viscosity_mpa_s':('塑粘','塑性粘度'),
        'shear_10s_pa':('切力10秒','切力10s'), 'shear_10m_pa':('切力10分','切力10m'),
        'sand_content_pct':('含砂',), 'survey_md':('测斜点井深',), 'azimuth':('方位角',),
        'inclination':('井斜角','井斜'), 'crew':('值班干部',), 'work_summary':('本日主要工作','主要工作','工作内容'),
    }
    mapping={key:_index(header,aliases) for key,aliases in fields.items()}
    depth_group=next((i for i,v in enumerate(rows[0]) if clean(v).startswith('井深')),None)
    interval_columns=[]
    if _index(header,('工作内容',)) is not None and depth_group is not None:
        interval_columns=[i for i in range(depth_group,len(header)) if any(clean(_cell(r,i)) in ('自','至') for r in rows[1:3])][:2]
    result=[]
    for source_row,row in enumerate(rows[row_index+1:],row_index+2):
        if not any(_text(value) for value in row):continue
        item={'source_locator':locator,'source_row':source_row,'_source_columns':dict(mapping)}
        for key,index in mapping.items():
            value=_cell(row,index)
            if value in (None,''):continue
            if key in ('date','start_time','end_time','bit_specification','crew','work_summary'):
                parsed=_text(value)
            else:
                parsed=numeric(value)
                if parsed is None:
                    raw=clean(value);same=re.fullmatch(r'(\d+(?:\.\d+)?)/(\d+(?:\.\d+)?)',raw)
                    motor_rpm=re.fullmatch(r'(\d+(?:\.\d+)?)\+(?:LZ|LG|螺杆)',raw,re.I) if key=='rpm' else None
                    if same and float(same[1])==float(same[2]):parsed=float(same[1])
                    elif key=='rpm' and raw.upper()=='L':parsed=0.
                    elif motor_rpm:parsed=float(motor_rpm[1])
                    else:item.setdefault('source_values',{})[key]=str(value)
            if key=='mud_density' and parsed is not None and 'mpa' in _header_text(header[index]):
                item.setdefault('source_values',{})[key]=str(value)+' [MPa]'
                item.setdefault('_unit_issues',[]).append({'field':key,'unit':'MPa'})
            elif parsed is not None:item[key]=parsed
        if len(interval_columns)==2:
            item['from_md']=numeric(_cell(row,interval_columns[0]));item['to_md']=numeric(_cell(row,interval_columns[1]))
            item['hole_depth_md']=item['to_md']
        work=str(item.get('work_summary') or '')
        mode=None
        sliding=bool(re.search(r'滑动|滑钻',work))
        composite=bool(re.search(r'复合|转盘|旋转',work))
        if sliding and not composite:mode='SLIDING'
        elif composite and not sliding:mode='COMPOSITE'
        elif not sliding and re.search(r'钻井|钻进',work) and (item.get('rpm') or 0)>0:mode='COMPOSITE'
        if mode:item['drilling_mode']=mode
        if item.get('hole_depth_md') is not None or (item.get('work_summary') and any(item.get(k) for k in ('date','start_time','end_time'))):
            result.append(item)
        elif item.get('work_summary') and result:
            result[-1]['work_summary']=(result[-1].get('work_summary') or '')+'\n'+item['work_summary']
            result[-1].setdefault('continuation_rows',[]).append(source_row)
    return result


def _diameter_columns(header):
    import unicodedata
    aliases={'井深':'md','测深':'md','md':'md','measureddepth':'md',
             '井径':'hole_diameter_m','实测井径':'hole_diameter_m','井眼直径':'hole_diameter_m',
             'caliper':'hole_diameter_m','holediameter':'hole_diameter_m',
             '钻头':'bit_diameter_m','钻头直径':'bit_diameter_m','bitdiameter':'bit_diameter_m'}
    units={'m':1.,'cm':.01,'mm':.001,'in':.0254,'米':1.,'厘米':.01,'毫米':.001,'英寸':.0254}
    columns={}
    for i,cell in enumerate(header):
        token=clean(unicodedata.normalize('NFKC',str(cell or ''))).lower()
        match=re.fullmatch(r'([^(_/]+?)(?:[(_/]([a-z]+|米|厘米|毫米|英寸)\)?)?',token)
        if match and (key:=aliases.get(match[1])):
            unit=match[2] or ('m' if key=='md' else '')
            columns[key]=(i,units.get(unit))
    return columns if {'md','hole_diameter_m'}<=columns.keys() else None


def _parse_diameter_table(rows, locator):
    for index,header in enumerate(rows[:12]):
        columns=_diameter_columns(header)
        if columns is None:continue
        result=[]
        for number,source in enumerate(rows[index+1:],index+2):
            raw={key:_cell(source,col) for key,(col,_) in columns.items()}
            if numeric(raw['md']) is None or not clean(raw['hole_diameter_m']):continue
            row={'source_locator':locator,'source_row':number}
            for key,(_,scale) in columns.items():
                value=numeric(raw[key])
                if not clean(raw[key]):continue
                if scale is not None and value is not None and (value>=0 if key=='md' else value>0):row[key]=value*scale
                else:
                    row.setdefault('source_values',{})[key]=str(raw[key])
                    row.setdefault('_unit_issues',[]).append({'field':key,'unit':'未声明' if scale is None else '无效数值'})
            result.append(row)
        return result
    return None

def equipment_tables(document):
    result={key:[] for key in GROUPS}
    report_date=None;formation_columns=None;last_formation=None
    for block in document.get('blocks',[]):
        if block.get('type')=='TEXT':
            matches=re.findall(r'(20\d{2})[年./-](\d{1,2})[月./-](\d{1,2})',clean(block.get('text','')))
            if matches:
                y,m,d=matches[-1];report_date=f'{int(y):04d}-{int(m):02d}-{int(d):02d}'
        if block.get('type')!='TABLE' or block.get('template'):continue
        from .document_structure import expanded_table_rows
        rows=expanded_table_rows(block)
        if not rows:continue
        locator=block.get('locator')
        diameter=_parse_diameter_table(rows,locator)
        if diameter is not None:
            result['borehole_diameters'].extend(diameter);continue
        equipment_role=_equipment_role(block,rows)
        heading=''.join(clean(v) for r in rows[:2] for v in r)
        if '设计分层' in heading and '垂深' in heading and '岩性简述' in heading:
            formation_columns={'system':0,'series':1,'formation':2,'member':3,'design_base_tvd':4,'design_vertical_thickness_m':5,'lithology':7};start=2
        elif formation_columns and len(rows[0])==9 and (numeric(_cell(rows[0],4)) is not None or (not clean(_cell(rows[0],4)) and clean(_cell(rows[0],7)))):
            start=0
        else:formation_columns=None
        if formation_columns:
            for i,row in enumerate(rows[start:],start+1):
                if numeric(_cell(row,4)) is not None:
                    item={'data_role':'DESIGN','source_locator':locator,'source_row':i}
                    for key,col in formation_columns.items():
                        v=numeric(_cell(row,col)) if key in ('design_base_tvd','design_vertical_thickness_m') else _text(_cell(row,col))
                        if v is not None:item[key]=v
                    result['formations'].append(item);last_formation=item
                elif last_formation and _text(_cell(row,7)):
                    last_formation['lithology']=(last_formation.get('lithology') or '')+'\n'+str(_cell(row,7))
                    last_formation.setdefault('continuation_sources',[]).append({'source_locator':locator,'source_row':i})
            continue
        design_header=''.join(clean(v) for r in rows[:2] for v in r)
        design=_design_parameters(rows,locator,block.get('title','')) if '邻井' not in str(block.get('title','')) and (block.get('trajectory_kind')=='DESIGN' or '设计' in block.get('title','') or '钻井液设计' in design_header or '钻井液参数' in design_header and '工程参数' in design_header) else {}
        if design:
            for key,values in design.items():result[key].extend(values)
            continue
        variants=_legacy_tables(rows,locator)
        if variants:
            for key,values in variants.items():
                if key in EQUIPMENT_GROUPS:
                    for value in values:value.setdefault('data_role',equipment_role)
                if report_date:
                    for value in values:value.setdefault('observation_date',report_date)
                result[key].extend(values)
            continue
        mud=_parse_mud_performance(rows,locator)
        logs=_parse_drilling_logs(rows,locator)
        for row in mud:
            if report_date:row.setdefault('sample_date',report_date)
        for row in logs:
            if report_date:row.setdefault('date',report_date)
        if mud:
            result['mud_performance'].extend(mud);continue
        if logs:
            result['drilling_logs'].extend(logs);continue
        header=''.join(clean(v) for v in rows[0]);kind=None;keys=[];skip=1;texts=set()
        if '设计底界深度' in header:
            kind='formations';keys=['sequence','erathem','system','series','formation','member','submember','design_base_md','design_thickness_m','base_md','thickness_m','completion_base_tvd','completion_vertical_thickness_m','logging_base_elevation_m'];texts=set(keys[1:7])
        elif '井眼尺寸' in header and '组合编号' in header:
            run={'components':[],'source_locator':block.get('locator'),'source_row':1};fields={'井眼尺寸':'hole_diameter_mm','组合编号':'combination_no','是否钻塞':'plug_drilling','组合类型':'combination_type'}
            for i,v in enumerate(rows[0]):
                token=clean(v);following=next((str(x).strip() for x in rows[0][i+1:] if clean(x)),None)
                if token in fields and following is not None:run[fields[token]]=numeric(following) if token=='井眼尺寸' else following
                if token.startswith('井段'):run.update(interval(following))
            keys=['name','outer_diameter_mm','inner_diameter_mm','length_m','cumulative_length_m','cumulative_weight_kn','manufacturer'];texts={'name','manufacturer'}
            indexes=[i for i,c in enumerate(rows[1]) if clean(c)]
            for source_row,source in enumerate(rows[2:],3):
                record={'source_row':source_row}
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
            record={'source_locator':block.get('locator'),'source_row':rowno+1,'_source_columns':{k:i for i,k in enumerate(keys)}}
            for i,key in enumerate(keys):
                value=source[i] if i<len(source) else None
                if clean(value):record[key]=str(value).strip() if key in texts else numeric(value)
            if kind in EQUIPMENT_GROUPS:record['data_role']=equipment_role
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
            if valid:
                if kind=='drilling_time' and record.get('drilling_time') is not None and not re.search(r'(?:min|s|秒|分).*[/／].*m',str(rows[0][3]),re.I):
                    record.setdefault('source_values',{})['drilling_time']=str(_cell(source,3))
                    record.setdefault('_unit_issues',[]).append({'field':'drilling_time','unit':'未声明'})
                    record.pop('drilling_time',None)
                result[kind].append(record)
    for row in result['formations']:
        for key in ('erathem','system','series','formation','member','submember'):
            if row.get(key):row[key]=clean(row[key])
    return {k:v for k,v in result.items() if v}


def equipment_coverage(document, tables):
    """Identify populated engineering tables that produced no business records."""
    by_locator={}
    for group in GROUPS:
        for row in tables.get(group,[]):
            by_locator.setdefault((row.get('source_locator'),group),0)
            by_locator[row.get('source_locator'),group]+=1
    result=[]
    for block in document.get('blocks',[]):
        rows=block.get('rows') or []
        if block.get('type')!='TABLE' or block.get('template') or not rows:continue
        header=clean(block.get('title','')+' '+''.join(str(v) for r in rows[:2] for v in r))
        groups=[]
        if any(_diameter_columns(row) for row in rows[:12]):groups.append('borehole_diameters')
        if any(x in header for x in ('设计底界','设计地层','设计分层')) or ('岩性描述' in header and '层厚' in header):groups.append('formations')
        if re.search(r'钻具(?:组合|结构)(?!序号)',header):groups.append('bha_runs')
        if '稳定器' in header and '下入外径' in header:groups.append('stabilizers')
        if '出厂编号' in header and '轴向' in header:groups.append('motors')
        if ('喷嘴直径' in header and '钻进井段' in header) or '钻头使用记录卡片' in header or '钻头类别' in header or '钻头序号' in header and '钻头规范' in header or '钻头钻进井段' in header or '推荐钻头型号' in header:groups.append('bits')
        if '钻时' in header and ('岩性' in header or '迟到井深' in header):groups.append('drilling_time')
        log=any(x in header for x in ('工作内容','本日主要工作','日进尺')) and ('钻压' in header or '转速' in header)
        if log:groups.append('drilling_logs')
        elif ('取样日期' in header or '时间' in header) and '密度' in header and ('漏斗粘度' in header or '漏斗黏度' in header):groups.append('mud_performance')
        populated=any(sum(numeric(v) is not None for v in row)>=2 for row in rows[1:])
        for group in groups:
            group_populated=populated
            if group=='mud_performance':
                _,sample_header=_layered_header(rows)
                sample_columns=[c for aliases in (('取样井深','取样深度','井深'),('密度',),('漏斗粘度','漏斗黏度'),('ph值','ph')) if (c:=_index(sample_header,aliases)) is not None]
                stop=next((i for i,row in enumerate(rows) if any('旋转粘度计' in clean(v) or '旋转黏度计' in clean(v) for v in row)),len(rows))
                group_populated=any(any(numeric(_cell(row,c)) is not None for c in sample_columns) for row in rows[1:stop])
            if group=='bha_runs' and '时效分析' in header:
                group_populated=any(_text(_cell(row,0)) and any(numeric(v) is not None for v in row[1:4]) for row in rows[2:])
            count=by_locator.get((block.get('locator'),group),0)
            result.append({'source_locator':block.get('locator'),'group':group,'records':count,
                           'status':'EXTRACTED' if count else 'REVIEW_REQUIRED' if group_populated else 'EMPTY'})
    return result
