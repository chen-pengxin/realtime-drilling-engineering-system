"""Allowlisted business measurements; casing/tubular data never enters this model."""
import csv
import io
import math
import re

FIELDS={
 'md':('md','dept','depth','measureddepth','井深','测深','测量深度'),
 'timestamp':('time','timestamp','dtime','datetime','时间','采集时间'),
 'inclination':('inc','incl','inclination','井斜','井斜角'),
 'azimuth':('azi','azim','azimuth','方位','方位角','真方位','总方位'),
 'tvd':('tvd','垂深','垂直深度'),
 'dogleg':('dls','dogleg','doglegrate','狗腿度','井眼曲率'),
 'build_rate':('buildrate','造斜率','增斜率'), 'turn_rate':('turnrate','转向率'),
 'horizontal_length':('horizontallength','水平长度','投影位移','投影长度'),
 'total_displacement':('totaldisplacement','总位移'),
 'offset_north':('offsetnorth','南北','南北位移','北向位移','n/s','ns'),
 'offset_east':('offseteast','东西','东西位移','东向位移','e/w','ew'),
 'closure_distance':('水平位移','闭合距'),
 'closure_azimuth':('平移方位','闭合方位'),
 'northing':('utmns','utmnorthing','原文投影北坐标'),
 'easting':('utmew','utmeasting','原文投影东坐标'),
 'north':('n坐标','北坐标','north'), 'east':('e坐标','东坐标','east'),
 'toolface':('tf','toolface','工具面','工具面角'),
 'rpm':('rpm','转速','rotaryspeed'), 'wob':('wob','钻压','weightonbit'),
 'rop':('rop','钻速','机械钻速','rateofpenetration'),
 'flow_rate':('flow','flowrate','flowin','排量','流量'),
 'standpipe_pressure':('spp','standpipepressure','立管压力','泵压'),
 'pressure':('pressure','压力','bhpr','ddpress','fpress'),
 'temperature':('temp','temperature','温度','井下温度'),
 'gamma':('gr','gamma','gammaray','自然伽马','伽马'),
 'resistivity':('res','resistivity','电阻率','racehm','racelm','rd','rm','rpcehm','rpcelm','rt'),
 'gravity_x':('gx','ax','重力x'),'gravity_y':('gy','ay','重力y'),'gravity_z':('gz','azg','重力z'),
 'magnetic_x':('hx','bx','mx','磁场x'),'magnetic_y':('hy','by','my','磁场y'),'magnetic_z':('hz','bz','mz','磁场z'),
 'total_gravity':('gtot','gtotal','总重力'),'total_magnetic':('btot','btotal','总磁场'),
 'shock':('shock','冲击'),'vibration':('vibration','振动'),
 'torque':('torque','扭矩','钻头扭矩'), 'mud_density':('mudweight','mud density','mudweightin','泥浆密度','钻井液密度'),
 'viscosity':('viscosity','动力黏度','动力粘度'), 'plastic_viscosity':('plasticviscosity','塑性黏度','塑性粘度'), 'apparent_viscosity':('apparentviscosity','表观黏度','表观粘度'),
}
GEOMETRY_FIELDS = {'md','timestamp','inclination','azimuth','tvd','horizontal_length','total_displacement',
                   'offset_north','offset_east','closure_distance','closure_azimuth','northing','easting',
                   'north','east','dogleg','build_rate','turn_rate'}
MWD = set(FIELDS) - GEOMETRY_FIELDS

ENTITY_FIELDS={
 'operator_name':('施工单位','作业单位','钻井作业单位','钻井单位','承钻单位','drillingcontractor','operator'),
 'structural_position':('所属构造','构造位置','structuralposition'),
 'location':('区块位置','井场位置','地理位置','location'),
 'description':('说明','description'), 'province':('省份','省区','province'),
 'well_type':('井型','welltype'), 'engineer':('工程师','责任工程师','drillingengineer'),
 'project_name':('项目名称','工程名称','projectname'),
 'risk_level':('风险级别','风险等级','risklevel'),
 'change_reason':('设计变更原因','变更原因','changereason'),
 'design_basis':('设计依据','变更依据','designbasis'),
 'completion_status':('完井状态','完钻状态','completionstatus'),
 'drilling_purpose':('钻探目的','钻井目的','作业目的','drillingpurpose'),
 'design_depth_m':('设计井深','设计完钻井深'),'actual_depth_m':('完钻井深','实际井深'),
 'formation':('目的层','目的层位','目标层位','formation'),
 'well_category':('井别','wellcategory'),
}


def entity_basic(document,engineering=None,basic=None):
    engineering=engineering or {};basic=basic or {}
    result={};evidence=[]
    for block in document.get('blocks',[]):
        if block.get('semantic_type')=='CASING':continue
        rows=block.get('rows') or []
        title=str(block.get('title',''))
        context='BLOCK' if re.search(r'区块|油田|block|project',title,re.I) else 'WELL_GROUP' if re.search(r'井场|site',title,re.I) else 'WELLBORE' if re.search(r'井眼|wellbore',title,re.I) else 'WELL'
        for index,row in enumerate(rows,1):
            for col,label in enumerate(row):
                normalized=re.sub(r'[\s:：|]','',str(label)).lower()
                key=next((k for k,aliases in ENTITY_FIELDS.items() if normalized in aliases),None)
                if not key:continue
                value=next((str(v).strip() for v in row[col+1:] if v not in ('',None)),'')
                if not value or len(value)>500 or value in ('—','-','未填写'):continue
                scope='BLOCK' if '区块' in normalized else 'WELL_GROUP' if '井场' in normalized else context
                if key in ('engineer','well_type','design_depth_m','actual_depth_m','formation'):scope='WELL'
                if key=='actual_depth_m' and normalized=='完钻井深' and engineering.get('trajectory_kind')=='DESIGN':key='design_depth_m'
                if key in ('design_depth_m','actual_depth_m'):
                    try:value=float(re.sub(r'\s*(?:m|米)$','',value))
                    except ValueError:continue
                    if not math.isfinite(value) or value<0:continue
                result.setdefault(scope,{})[key]=value
                evidence.append({'scope':scope,'field':key,'locator':block.get('locator'),'source_row':index})
    # Subject business values already carry role-aware cleaning. Use the same
    # values for the well entity; never propagate single-well data to parents.
    well_keys=set(ENTITY_FIELDS)|{'coordinate_system','north_reference','depth_datum','elevation',
        'kelly_bushing_elevation_m','kelly_height','magnetic_declination','meridian_convergence',
        'north','east','design_tvd_m','actual_tvd_m','well_bottom_north','well_bottom_east'}
    for key in sorted(well_keys):
        if basic.get(key) not in (None,''):
            value=basic[key]
            if key=='structural_position':value=re.sub(r'(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])','',str(value))
            result.setdefault('WELL',{})[key]=value
            evidence.append({'scope':'WELL','field':key,'source_path':'engineering_tables.basic.'+key})
    if engineering.get('well_type'):
        result.setdefault('WELL',{})['well_type']={'垂直井':'直井'}.get(engineering['well_type'],engineering['well_type'])
    return {'values':result,'evidence':evidence}


def _field_label(label):
    from app.shared.engineering_units import header_unit
    text=re.split(r'[\[(（]',str(label))[0]
    unit=header_unit(text)
    if unit:text=text.replace(unit,'')
    return re.sub(r'[\s_/-]','',text).lower()


# Normalize both sides. Every canonical system key must be accepted on import,
# not just the human or vendor labels listed alongside it.
_FIELD_LOOKUP={}
for _key,_aliases in FIELDS.items():
    for _alias in (_key,*_aliases):
        _label=_field_label(_alias)
        if _label in _FIELD_LOOKUP and _FIELD_LOOKUP[_label]!=_key:
            raise ValueError(f'业务字段别名冲突: {_alias}')
        _FIELD_LOOKUP[_label]=_key


def _field(label):
    return _FIELD_LOOKUP.get(_field_label(label))


def measurements(document,raw=b'',name=''):
    from app.shared.engineering_units import convert_quantity,header_unit
    tables=[]
    for block in document.get('blocks',[]):
        if block.get('semantic_type') in ('CASING','DESIGN_NODES','DESIGN_STATIONS','TARGETS','TARGET_POINTS') or block.get('trajectory_kind')=='DESIGN':continue
        rows=block.get('rows') or []
        for i,row in enumerate(rows[:15]):
            mapping={j:_field(value) for j,value in enumerate(row) if _field(value)}
            if MWD.intersection(mapping.values()) and set(mapping.values()) & {'md','timestamp'}:
                # Do not read a second table using the preceding survey/log headers.
                def new_header(candidate):
                    fields = {_field(cell) for cell in candidate}
                    return 'md' in fields and len(fields - {None}) >= 3
                stop = next((j for j in range(i+1,len(rows)) if new_header(rows[j])), len(rows))
                tables.append((block.get('locator'),row,mapping,rows[i+1:stop],i+2,block.get('columns',[])));break
    if name.lower().endswith(('.witsml','.xml')) and document.get('format') not in ('edm','witsml-log'):
        if re.search(br'<!\s*(?:DOCTYPE|ENTITY)\b',raw,re.I):raise ValueError('XML禁止包含DOCTYPE或ENTITY')
        from xml.etree import ElementTree as ET
        from .witsml_pds import _local
        root=ET.fromstring(raw)
        for index,log in enumerate((e for e in root.iter() if _local(e.tag)=='log'),1):
            for data in (e for e in log.iter() if _local(e.tag)=='logdata'):
                values={_local(e.tag):(e.text or '') for e in data}
                headers=next(csv.reader([values.get('mnemoniclist','')]))
                units=next(csv.reader([values.get('unitlist','')]))
                rows=[next(csv.reader([e.text or ''])) for e in data if _local(e.tag)=='data']
                mapping={j:_field(v) for j,v in enumerate(headers) if _field(v)}
                if set(mapping.values())&MWD:tables.append((f'xml:log:{index}',headers,mapping,rows,1,[{'unit':u} for u in units]))
    records=[];issues=[]
    las_headers={str(v.get('mnemonic','')).upper():v for v in document.get('metadata',{}).get('las',{}).get('well',[])}
    fixed_depth=las_headers.get('DEPTHMD')
    for locator,headers,mapping,rows,first,columns in tables:
        for i,row in enumerate(rows,first):
            values={};units={};source_units={};channels={};channel_units={}
            for col,key in mapping.items():
                if col>=len(row) or row[col] in ('',None):continue
                text=str(row[col]).strip()
                if text.lower() in ('null','none','nan','n/a','na','-999.25','-9999','-999.00'):continue
                unit=columns[col].get('unit','') if col<len(columns) else ''
                if not unit:
                    unit=header_unit(headers[col])
                source_units[key]=unit
                units[key]=unit
                if key=='timestamp':
                    if unit.lower() in ('s','sec','seconds','ms','min','h'):
                        try:
                            value=float(text)*{'ms':.001,'min':60,'h':3600}.get(unit.lower(),1)
                            if math.isfinite(value):values['elapsed_time_s']=value;units['elapsed_time_s']='s';units.pop('timestamp',None);channels[str(headers[col])]=value;channel_units[str(headers[col])]='s'
                        except ValueError:issues.append({'locator':locator,'source_row':i,'field':key,'reason':'相对时间无效'})
                        continue
                    try:
                        from datetime import datetime
                        values[key]=datetime.fromisoformat(text.replace('Z','+00:00')).isoformat()
                    except ValueError:issues.append({'locator':locator,'source_row':i,'field':key,'reason':'时间格式无效'})
                    continue
                try:
                    value=float(text.replace(',',''))
                    if not math.isfinite(value):raise ValueError()
                    value,units[key]=convert_quantity(value,key,unit)
                    if key=='md' and value<0 or key=='inclination' and not 0<=value<=180 or key=='azimuth' and not 0<=value<=360:raise ValueError()
                    values[key]=value
                    channels[str(headers[col])]=value;channel_units[str(headers[col])]=units[key]
                except (ValueError,TypeError) as error:issues.append({'locator':locator,'source_row':i,'field':key,'source_unit':unit,'reason':'数值或单位无效，已隔离：'+str(error)})
            if fixed_depth and 'md' not in values:
                try:
                    depth=float(fixed_depth['value']);unit=str(fixed_depth.get('unit','')).lower()
                    if unit in ('ft','feet'):depth*=.3048
                    elif unit not in ('m','meter','metre'):raise ValueError()
                    if math.isfinite(depth) and depth>=0:values['md']=depth;units['md']='m'
                except (ValueError,TypeError,KeyError):pass
            if set(values)&MWD and set(values)&{'md','timestamp','elapsed_time_s'}:
                values['channels']=channels;units['channels']=channel_units
                records.append({'locator':locator,'source_row':i,'values':values,'units':units,'source_units':source_units})
    catalogue=[]
    for block in document.get('blocks',[]):
        if any(r['locator']==block.get('locator') for r in records):
            reference=block.get('reference') or {};catalogue.append({'locator':block['locator'],'name':block.get('title'),'well':reference.get('well_name'),'wellbore':reference.get('wellbore_name'),'point_count':sum(r['locator']==block['locator'] for r in records)})
    return {'records':records,'catalogue':catalogue,'issues':issues,'allowed_fields':list(FIELDS),'excluded_business_types':['CASING','TUBULAR']}
