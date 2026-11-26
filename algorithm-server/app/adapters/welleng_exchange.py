"""Reuse welleng's Landmark COMPASS WBP importer and writer."""
from pathlib import Path
import tempfile
import math


def inspect_witsml_package(path,selection=None):
    """Native welleng lazy log catalogue/curve reader, excluding tubulars."""
    import tempfile,zipfile,io,re
    import xml.etree.ElementTree as ET
    from welleng.exchange.witsml import WITSMLReader
    from app.domain.engineering_documents import identity_name
    from .business_fields import _field
    selection=selection or {};source=Path(path);temporary=None;reader=None
    if not zipfile.is_zipfile(source):
        temporary=tempfile.TemporaryDirectory();copy=Path(temporary.name)/'source.xml';copy.write_bytes(source.read_bytes());target=temporary.name
    else:target=str(source)
    try:
        reader=WITSMLReader.open(target);blocks=[];catalogue=[];trajectories=[]
        for log in reader.logs:
            if selection.get('well') and identity_name(log.well)!=identity_name(selection['well']):continue
            if selection.get('wellbore') and identity_name(log.wellbore)!=identity_name(selection['wellbore']):continue
            wanted=[m for m in log.mnemonics if _field(m)]
            if not any(_field(m) not in ('md','timestamp','inclination','azimuth') for m in wanted):continue
            if reader._zip is not None:
                info=reader._zip.getinfo(log.member)
                if info.file_size>256*1024*1024:raise ValueError('所选WITSML日志解压后超过256MiB，请按日志分段接入')
                raw=reader._zip.read(log.member)
            else:raw=Path(log.member).read_bytes()
            if re.search(br'<!\s*(?:DOCTYPE|ENTITY)\b',raw,re.I):raise ValueError('WITSML日志禁止包含DOCTYPE或ENTITY')
            root=ET.fromstring(raw);local=lambda tag:tag.rsplit('}',1)[-1].lower();units={}
            if root.tag.split('}',1)[0].lstrip('{')!='http://www.witsml.org/schemas/1series':raise ValueError('WITSML日志必须声明标准1series命名空间')
            for node in root.iter():
                if local(node.tag)=='logcurveinfo':
                    fields={local(e.tag):(e.text or '') for e in node};units[fields.get('mnemonic','')]=fields.get('unit','')
                if local(node.tag)=='logdata':
                    fields={local(e.tag):(e.text or '') for e in node if local(e.tag) in ('mnemoniclist','unitlist')}
                    units.update(dict(zip(fields.get('mnemoniclist','').split(','),fields.get('unitlist','').split(','))))
            curves=log.curves(wanted);names=list(curves)
            if not names:continue
            locator='witsml:log:'+str(len(blocks)+1)
            def scalar(value):
                if getattr(getattr(value,'dtype',None),'kind',None)=='M':
                    return None if str(value)=='NaT' else str(value)+'Z'
                value=value.item() if hasattr(value,'item') else value
                return None if isinstance(value,(float,int)) and not math.isfinite(value) else value
            rows=[[scalar(v) for v in values] for values in zip(*(curves[n] for n in names))]
            # Keep source cells and their own units together. A depth log can
            # use feet while its angle channels use radians; assuming SI here
            # silently changes both trajectory geometry and MWD measurements.
            mapped={_field(n):n for n in names if _field(n)}
            depth_unit=units.get(mapped.get('md',''),'').strip().lower()
            angle_units={units.get(mapped[k],'').strip().lower() for k in ('inclination','azimuth') if k in mapped}
            reference={'well_name':log.well,'wellbore_name':log.wellbore,'source_log_locator':locator,'column_units':{n:units.get(n,'') for n in names}}
            if depth_unit in ('m','metre','meter','ft','feet'):reference['length_unit']='ft' if depth_unit in ('ft','feet') else 'm'
            if len(angle_units)==1 and next(iter(angle_units)) in ('rad','deg','dega','degree','degrees'):reference['angle_unit']='rad' if 'rad' in angle_units else 'deg'
            blocks.append({'locator':locator,'type':'TABLE','semantic_type':'LOG_CURVES','title':f'{log.wellbore} · {log.name}','rows':[names]+rows,'columns':[{'label':n,'unit':units.get(n,'')} for n in names],'reference':reference})
            catalogue.append({'locator':locator,'name':log.name,'well':log.well,'wellbore':log.wellbore,'index_type':log.index_type,'start':log.start,'end':log.end,'mnemonics':names,'point_count':len(rows)})
            if {'md','inclination','azimuth'}<=mapped.keys():
                from .witsml_pds import _number
                points=[];mapping={key:names.index(mapped[key]) for key in ('md','inclination','azimuth')}
                for index,row in enumerate(rows,2):
                    if any(row[column] is None for column in mapping.values()):continue
                    point={'source_row':index,'raw_cells':row}
                    for key,column in mapping.items():
                        node=ET.Element(key,{'uom':units.get(names[column],'')});node.text=str(row[column])
                        point[key]=_number(node,angle=key!='md')
                    points.append(point)
                if len(points)>=2:
                    trajectories.append({'locator':locator,'headers':names,'rows':points,'mapping':mapping,'reference':{**reference,'length_unit':'m','angle_unit':'deg'},'kind':'ACTUAL','label':f'{log.wellbore} · {log.name}'})
        return {'parser_version':'welleng-witsml-log-reader','format':'witsml-log','status':'PARSED','blocks':blocks,'metadata':{'witsml_log_catalogue':catalogue,'excluded_domains':['TUBULAR','CASING']},'warnings':[]},trajectories
    finally:
        if reader is not None:reader.close()
        if temporary:temporary.cleanup()


def inspect_edm(path,selection=None):
    """Use welleng's streaming EDM reader for system-owned survey objects.

    Casing, assemblies, loads and geopressure are explicitly NOT indexed.
    An optional selected well/bore limits station materialisation while the
    source identity/tool catalogue remains available for the import review.
    """
    import re
    from dataclasses import asdict
    from app.domain.engineering_documents import identity_name
    from welleng.exchange.edm_stream import EDMReader
    selection=selection or {};prefix=Path(path).open('rb').read(65536)
    if re.search(br'<!\s*(?:DOCTYPE|ENTITY)\b',prefix,re.I):raise ValueError('EDM XML禁止包含DOCTYPE或ENTITY')
    unit=selection.get('source_units') or 'feet'
    if unit not in ('feet','meters'):raise ValueError('EDM长度单位必须为英尺或米')
    reader=EDMReader(str(path),source_units=unit,with_tool_terms=True)
    length=.3048 if unit=='feet' else 1.;blocks=[];trajectories=[];relations=[];count=0
    def select(value,expected):return not expected or identity_name(value)==identity_name(str(expected))
    for wb in reader.wellbores.values():
        well=reader.wells.get(wb.well_id,{})
        well_name=well.get('well_common_name') or wb.well_legal_name or wb.name
        if not select(well_name,selection.get('well')) or not select(wb.name,selection.get('wellbore')):continue
        for h in reader.survey_headers(wb,kind=None):
            if not h.n_stations or h.phase not in ('ACTUAL','PLAN','PROTOTYPE'):continue
            # Keep the selected typed header authoritative when an old EDM
            # export reuses an id for several phase/header records.
            reader.headers[h.header_id]=h
            survey=reader.survey(wb,kind=h.kind,phase=h.phase,header_id=h.header_id)
            rows=[]
            for i,s in enumerate(survey.stations,1):
                if any(v is None or not math.isfinite(float(v)) for v in (s.md,s.inc,s.azi)):continue
                r={'md':s.md*length,'inclination':s.inc,'azimuth':s.azi,'source_row':i}
                for name in ('north','east','tvd'):
                    if getattr(s,name) is not None:r[name]=getattr(s,name)*length
                if s.covariance is not None:
                    # EDM x/y/z are East/North/Vertical; canonical storage is NEV.
                    r['source_covariance_nev_m2']=(s.covariance[[1,0,2]][:,[1,0,2]]*length**2).tolist()
                if s.tool:r['source_tool_name']=s.tool.name
                rows.append(r)
            if len(rows)<2:continue
            if len({r['md'] for r in rows})!=len(rows):
                raise ValueError(f'EDM井眼 {wb.name} 的测量记录标识重复且MD冲突，请选择独立测量记录导出')
            count+=len(rows)
            if count>200000:raise ValueError('EDM包含超过20万个测点，请在井或井眼层级导入所需数据')
            rows.sort(key=lambda r:r['md'])
            position=reader.well_position(wb.well_id)
            n0=float(position.north or 0)*length;e0=float(position.east or 0)*length
            for row in rows:
                if row.get('north') is not None:row['north']+=n0
                if row.get('east') is not None:row['east']+=e0
            kind='ACTUAL' if h.phase=='ACTUAL' else 'DESIGN';locator=f'edm:{wb.wellbore_id}:{h.kind}:{h.header_id}:{h.phase}'
            intervals=[]
            for iv in reader.programs.get(h.header_id,[]):
                values=asdict(iv);values['from_md']=values.pop('md_top',None);values['to_md']=values.pop('md_base',None)
                for bound in ('from_md','to_md'):
                    if values[bound] is not None:values[bound]*=length
                values.pop('tool',None)
                if iv.tool:values['tool_name']=iv.tool.name
                intervals.append(values)
            intervals.sort(key=lambda iv:(iv['from_md'] if iv['from_md'] is not None else -math.inf,iv.get('sequence_no') or 0))
            reference={'length_unit':'m','angle_unit':'deg','north_reference':'GRID_NORTH','well_name':well_name,'wellbore_name':wb.name,'wellhead_north':n0,'wellhead_east':e0,'origin_north':rows[0].get('north',n0),'origin_east':rows[0].get('east',e0),'origin_tvd':rows[0].get('tvd',0),'edm_source_units':unit,'edm_units_basis':'EDM读取器默认英尺；可在导入参数中指定米','edm_header_kind':h.kind,'edm_header_id':h.header_id,'survey_tool_program':intervals}
            tool_ids={iv.survey_tool_id for iv in reader.programs.get(h.header_id,[]) if iv.survey_tool_id}
            if h.survey_tool_id:tool_ids.add(h.survey_tool_id)
            reference['source_tool_error_terms']=[{k:v for k,v in asdict(term).items() if k!='raw'} for tool_id in sorted(tool_ids) for term in reader.tool_terms(tool_id)]
            magnetic=reader.magnetics(wb)
            if magnetic:
                reference['source_geomagnetic_reference']={k:v for k,v in asdict(magnetic).items() if k!='raw'}
                for source,destination in (('b_total','magnetic_field_strength'),('dip','magnetic_dip'),('declination','magnetic_declination')):
                    value=getattr(magnetic,source)
                    if value is not None:reference[destination]=value
            reference['source_depth_datums']=reader.datum_set(wb.well_id)
            if h.survey_tool_id in reader.tools:reference['survey_tool']={'name':reader.tools[h.survey_tool_id].name,'code':h.survey_tool_id}
            columns=['md','inclination','azimuth','north','east','tvd']
            blocks.append({'locator':locator,'type':'TABLE','semantic_type':'TABLE','title':f'{well_name} / {wb.name} / {h.name or h.header_id}','rows':[columns]+[[r.get(k) for k in columns] for r in rows]})
            trajectories.append({'locator':locator,'headers':columns,'rows':rows,'mapping':dict(zip(columns,range(6))),'reference':reference,'kind':kind,'label':f'{wb.name} · {h.name or h.header_id} · {h.phase}'})
            relations.append({'well':well_name,'wellbore':wb.name,'trajectory_kind':kind,'locator':locator,'label':h.name,'point_count':len(rows)})
    return {'parser_version':'welleng-edm-stream','format':'edm','status':'PARSED','blocks':blocks,'metadata':{'edm_source_units':unit,'engineering_relations':relations,'excluded_domains':['CASING','TUBULAR','ASSEMBLY','LOAD_CASE','GEOPRESSURE']},'warnings':[]},trajectories


def write_wbp(stations,metadata):
    import welleng.survey as survey
    from welleng.exchange import wbp
    if len(stations)<2:raise ValueError('WBP至少需要两个轨迹点')
    label=str(metadata.get('wellbore_name') or metadata.get('well_name') or 'trajectory').replace('\n',' ').replace('\r',' ')[:60]
    ref={'grid north':'grid','true north':'true','magnetic north':'magnetic'}.get(metadata.get('north_reference'),'grid')
    if ref=='magnetic' and metadata.get('magnetic_declination') is None:raise ValueError('磁北轨迹导出需要磁偏角')
    header=survey.SurveyHeader(name=label,azi_reference=ref,
        convergence=float(metadata.get('meridian_convergence',0)),declination=float(metadata.get('magnetic_declination',0)))
    geometry=survey.Survey(md=[s.md for s in stations],inc=[s.inclination for s in stations],
        azi=[s.azimuth for s in stations],header=header,error_model=None,
        start_nev=[stations[0].north,stations[0].east,stations[0].tvd])
    plan=wbp.WellPlan(survey=geometry,plan_name=label,location_type='compass_well',targets=[])
    # Preserve every stored point. WBP's S entries require uncertainty fields;
    # use control points instead of fabricating zero covariance for surveys
    # which have no evaluated error model attached to the export.
    def finite(value):return float(value) if math.isfinite(float(value)) else 0.
    plan.steps=[survey.TurnPoint(md=s.md,inc=s.inclination,azi=s.azimuth,
        build_rate=finite(geometry.build_rate[i]),turn_rate=finite(geometry.turn_rate[i]),
        dls=math.degrees(s.curvature)*30,toolface=math.degrees(finite(geometry.toolface[i])),
        method='0',tie_on=(i==0),location=[s.east,s.north,-s.tvd]) for i,s in enumerate(stations)]
    return ('\n'.join(wbp.export(plan,comments=['Generated from the selected immutable trajectory version.']))+'\n').encode('utf-8')


def read_wbp(raw):
    from welleng.exchange import wbp
    from dataclasses import replace
    from ..shared.trajectory.min_curvature import compute_minimum_curvature
    with tempfile.TemporaryDirectory() as directory:
        path=Path(directory)/'trajectory.wbp';path.write_bytes(raw)
        plans=wbp.load(str(path))
    if len(plans)!=1:raise ValueError('WBP包含多条井眼，请先选择单个井眼文件')
    plan=plans[0]
    scale=.3048 if plan.depth_unit=='feet' else 1.
    lateral=.3048 if plan.surface_unit=='feet' else 1.
    rows=[{'md':p.md*scale,'inclination':p.inc,'azimuth':p.azi} for p in plan.steps]
    calculated=compute_minimum_curvature(rows)
    return [replace(s,north=float(p.location[1])*lateral,east=float(p.location[0])*lateral,
        tvd=-float(p.location[2])*scale) for s,p in zip(calculated,plan.steps)]
