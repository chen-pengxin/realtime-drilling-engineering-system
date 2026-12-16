"""Source-aware multi-document trajectory extraction. Originals are never rewritten.

Every extracted row retains table/sheet/page, source row and cell coordinates.
Unrecognized documents remain managed attachments with explicit diagnostics, not
fabricated surveys. Word and PDF engineering documents may contain many unrelated
tables; a trajectory table needs an unambiguous MD/INC/AZI header.
"""
from __future__ import annotations
from app.shared.runtime_configuration import get as runtime_value
from functools import lru_cache
from dataclasses import dataclass,field,asdict
from pathlib import Path
import csv,hashlib,io,json,math,re,tempfile,zipfile,time
from app.shared import subprocess_safe as subprocess
from copy import copy, deepcopy
from typing import Any
from app.shared.trajectory.min_curvature import compute_minimum_curvature

BUSINESS_PARSER_VERSION='source-business-2026.12.16.1'

ALIASES={
 'md':('measureddepth','measured depth','md','depth','测深','井深','测量深度'),
 'inclination':('inclination','incl','inc','井斜角','井斜','斜度'),
 'azimuth':('azimuth','azim','azi','az','网格方位','井眼方位','方位角','方位','真方位','磁方位'),
 'north':('northing','north','n','n坐标','utmn/s','北坐标','北位移','（N）值','N/S'),
 'east':('easting','east','e','e坐标','utme/w','东坐标','东位移','（E）值','E/W'),
 'tvd':('tvd','垂深','垂直深度'),
 'dogleg':('dogleg','dls','狗腿度','井眼曲率','全角变化率'),
 'closure_distance':('水平位移','闭合距'),
 'closure_azimuth':('平移方位','闭合方位'),
 'horizontal_length':('水平长度','投影位移','投影长度'),
 'target_no':('靶点编号','靶点名称','靶区名称','目标名称'),
 'offset':('靶心距','中靶半径','靶半径'),
 'status':('中靶评价','中靶','评价','状态'),
 'apparent_horizontal_length':('视平长','视平移'),
 'total_displacement':('总位移','total displacement'),
 'offset_north':('offset north','offset_north','+N/-S','南北','南北位移','北向位移','N/S'),
 'offset_east':('offset east','offset_east','+E/-W','东西','东西位移','东向位移','E/W'),
 'northing':('utmnorthing','utmns','原文投影北坐标'),
 'easting':('utmeasting','utmew','原文投影东坐标'),
 'true_azimuth':('true azimuth','真方位','真方位角'),
 'total_azimuth':('total azimuth','总方位','总方位角'),
 'build_rate':('build rate','增斜率'), 'turn_rate':('turn rate','转向率'),
}
def norm(x):return _norm_text(str(x or ''))
@lru_cache(maxsize=4096)
def _norm_text(x):return re.sub(r'[\s_（）()°/\\\-\r\n\[\]]','',str(x or '')).lower()
def columns(row):
 from app.shared.engineering_units import header_unit,convert_quantity,CANONICAL_UNITS
 out={}
 for key,aliases in ALIASES.items():
  for i,v in enumerate(row):
   label=str(v or '');unit=header_unit(label)
   if unit and key in CANONICAL_UNITS:
    try:
     convert_quantity(1,key,unit);label=label.replace(unit,'')
    except ValueError:pass
   text=norm(label)
   if not text:continue
   if any(text==norm(a) or text.startswith(norm(a)) and (len(norm(a))>3 or any('\u4e00'<=c<='\u9fff' for c in a) or text[len(norm(a)):].startswith(('m','deg','rad','rkb'))) for a in (key,*aliases)):out[key]=i;break
 return out

def number(x):
 if isinstance(x,(float,int)):return float(x)
 s=str(x).strip().replace(',','').replace('−','-').replace('–','-')
 if any(mark in s for mark in ('°','º','＇','西偏','东偏')):
  from app.shared.source_values import angle_degrees
  return angle_degrees(s)
 return float(re.sub(r'[°º]$','',s))

def decode(data):
 from .document_structure import decode_text
 text,encoding=decode_text(data)
 return text,('utf-8' if encoding=='utf-8-sig' and not data.startswith(b'\xef\xbb\xbf') else encoding)

@dataclass
class ExtractedTrajectory:
 locator:str
 headers:list
 rows:list
 mapping:dict
 reference:dict=field(default_factory=dict)
 kind:str='ACTUAL'
 label:str=''
 def to_dict(self):return asdict(self)

def extract_tables(rows,locator,metadata=None,kind='ACTUAL',*,_split_columns=True):
 from .survey_metadata import survey_metadata
 from app.shared.engineering_units import header_unit,convert_quantity,RATE_FIELDS,CANONICAL_UNITS
 # Printed reports often place the continuation in a second column group.
 # Each extraction retains its actual source columns for review and roundtrip.
 if _split_columns:
  for ri,header in enumerate(rows[:12]):
   starts=[i for i,v in enumerate(header) if 'md' in columns([v])]
   if len(starts)<2:continue
   stops=starts[1:]+[max(map(len,rows),default=len(header))]
   if not all({'md','inclination','azimuth'}<=columns(header[a:b]).keys() for a,b in zip(starts,stops)):continue
   split=[]
   for a,b in zip(starts,stops):
    for table in extract_tables([r[a:b] for r in rows],locator,metadata,kind,_split_columns=False):
     table.locator+=f':columns:{a+1}-{b}'
     table.mapping={k:v+a for k,v in table.mapping.items()}
     table.headers=list(map(str,header))
     table.reference['column_layout_group']=f'{locator}:header:{ri+1}'
     for row in table.rows:row['raw_cells']=[str(v if v is not None else '') for v in rows[row['source_row']-1]]
     split.append(table)
   return split
 tables=[];active=None;context=[]
 for ri,row in enumerate(rows):
  row=list(row)
  # Once a header is known, numerical stations cannot be another header.
  # Avoid running all multilingual label regexes over thousands of data rows.
  numeric_station=False
  if active:
   try:
    numeric_station=all(active.mapping[k]<len(row) and math.isfinite(number(row[active.mapping[k]])) for k in ('md','inclination','azimuth'))
   except (ValueError,TypeError,IndexError):pass
  mapping={} if numeric_station else columns(row)
  if {'md','inclination','azimuth'}<=mapping.keys() and re.search(r'日进尺|工作内容|本日主要工作',norm(''.join(map(str,row)))):
   mapping={}
  if {'md','inclination','azimuth'}<=mapping.keys():
   if active and active.rows:tables.append(active)
   header=' '.join(str(v) for v in row)
   ref={**(metadata or {}),**survey_metadata('\n'.join(context))}
   ref['source_units']={key:header_unit(row[col]) for key,col in mapping.items() if header_unit(row[col])}
   for field in ('md','tvd','offset_north','offset_east','closure_distance'):
    if field in mapping and re.search(r'\s+m$',str(row[mapping[field]]).strip()):
     ref['source_units'].setdefault(field,'m')
   ref['field_units']=dict(ref['source_units'])
   for key,ref_key in (('md','length_unit'),('inclination','angle_unit')):
    unit=ref['source_units'].get(key)
    if unit in ('m','ft','rad','deg','°'):ref[ref_key]='deg' if unit=='°' else unit
   context=[]
   # Reference belongs to the selected azimuth column. A neighbouring true
   # azimuth column must never change the meaning of the ordinary azimuth.
   azimuth_header=norm(row[mapping['azimuth']])
   if '网格' in azimuth_header:ref['north_reference']='GRID_NORTH'
   elif re.search('磁方位|磁北',azimuth_header):ref['north_reference']='MAGNETIC_NORTH'
   elif re.search('真方位|真北',azimuth_header):ref['north_reference']='TRUE_NORTH'
   active=ExtractedTrajectory(f'{locator}:header:{ri+1}',[str(v or '') for v in row],[],mapping,ref,kind,locator);continue
  if not active:
   context.append(' | '.join(str(v or '') for v in row));context=context[-100:];continue
  if not active.rows and not numeric_station:
   # A second header row often carries units separately from field names.
   for key,col in active.mapping.items():
    if key not in CANONICAL_UNITS:continue
    unit=(header_unit(row[col]) or str(row[col] or '').strip()) if col<len(row) else ''
    try:
     if unit:convert_quantity(1,key,unit)
     else:continue
    except ValueError:continue
    active.reference['source_units'][key]=unit;active.reference['field_units'][key]=unit
   for key,ref_key in (('md','length_unit'),('inclination','angle_unit')):
    unit=active.reference['source_units'].get(key)
    if unit in ('m','ft','rad','deg','°'):active.reference[ref_key]='deg' if unit=='°' else unit
  try:
   values={k:number(row[c]) for k,c in active.mapping.items() if c<len(row) and str(row[c]).strip() not in ('','None')}
   if not {'md','inclination','azimuth'}<=values.keys():
    context.append(' | '.join(str(v or '') for v in row));context=context[-100:];continue
   for key in RATE_FIELDS & values.keys():
    unit=active.reference['source_units'].get(key)
    if unit:
     try:values[key],active.reference['field_units'][key]=convert_quantity(values[key],key,unit)
     except ValueError as error:
      active.reference.setdefault('unit_issues',[]).append({'field':key,'source_unit':unit,'source_row':ri+1,'message':str(error)})
      values.pop(key)
    else:
     active.reference.setdefault('unit_issues',[]).append({'field':key,'source_unit':'未声明','source_row':ri+1,'message':'变化率未声明基长，已隔离原值；发布轨迹时由有效测点计算'})
     values.pop(key)
   # Extended source units are normalized before reduction. Existing m/ft and
   # deg/rad declarations retain their established reduction contract.
   for key in list(values):
    unit=active.reference['source_units'].get(key)
    if not unit or key in RATE_FIELDS or key not in CANONICAL_UNITS:continue
    from app.shared.engineering_units import dimension,normalized_unit
    dim=dimension(key)
    if dim=='length' and normalized_unit(unit) in ('m','ft','feet') or dim=='angle' and normalized_unit(unit) in ('deg','dega','rad'):continue
    try:
     values[key],active.reference['field_units'][key]=convert_quantity(values[key],key,unit)
     if key=='md':active.reference['length_unit']='m'
     if key=='inclination':active.reference['angle_unit']='deg'
    except ValueError as error:
     active.reference.setdefault('unit_issues',[]).append({'field':key,'source_unit':unit,'source_row':ri+1,'message':str(error)})
     values.pop(key)
   if not {'md','inclination','azimuth'}<=values.keys():continue
   active.rows.append({**values,'source_row':ri+1,'raw_cells':[str(v if v is not None else '') for v in row]})
   context=[]
  except (ValueError,TypeError):
   context.append(' | '.join(str(v or '') for v in row));context=context[-100:];continue
 if active and active.rows:tables.append(active)
 return tables

def parse_statoil(text):
 meta={}
 for line in text.splitlines():
  if ':' in line:
   k,v=line.split(':',1);meta[k.strip()]=v.strip()
 if 'SURVEY LIST' not in text:return []
 rows=[]
 for i,line in enumerate(text.splitlines()):
  cells=line.split()
  if len(cells)<3:continue
  try:
   values=list(map(number,cells))
   if len(values)<3:continue
   row=dict(zip(('md','inclination','azimuth','tvd','offset_e','offset_n','east','north','dogleg'),values));row['source_row']=i+1;row['raw_cells']=cells;rows.append(row)
  except ValueError:continue
 ref={'north_reference':'GRID_NORTH' if meta.get('North Reference','').lower()=='grid' else 'TRUE_NORTH','length_unit':'m','angle_unit':'deg','coordinate_system':f"{meta.get('Geo Datum','UNKNOWN')} / {meta.get('Map-Zone','UNKNOWN')}",'depth_datum':meta.get('Datum Name'),'vertical_section_azimuth':None,'metadata':meta}
 try:ref['vertical_section_azimuth']=number(meta.get('Vertical Section Direction','0').replace('deg',''))
 except ValueError:pass
 if rows:
  ref['origin_north']=rows[0].get('north',0.);ref['origin_east']=rows[0].get('east',0.);ref['origin_tvd']=rows[0].get('tvd',0.);ref['origin_md']=rows[0]['md'];ref['reference_status']='READY' if rows[0]['md']==0 else 'NEEDS_MD0_HISTORY'
  for axis,source,offset in (('north','Surface NS','offset_n'),('east','Surface EW','offset_e')):
   if meta.get(source):ref['wellhead_'+axis]=number(re.sub(r'\s*m$','',meta[source],flags=re.I))
   if axis in rows[0] and offset in rows[0]:ref['source_offset_origin_'+axis]=rows[0][axis]-rows[0][offset]
  for row in rows:
   for old,new in (('offset_n','offset_north'),('offset_e','offset_east')):
    if old in row:row[new]=row[old]
 fields=('md','inclination','azimuth','tvd','offset_e','offset_n','east','north','dogleg')
 return [ExtractedTrajectory('SURVEY LIST',list(fields),rows,dict(zip(fields,range(len(fields)))),ref,'ACTUAL',meta.get('Survey Name',''))] if rows else []

def _text_tables(text,kind='ACTUAL'):
 native=parse_statoil(text)
 if native:
  for t in native:t.kind=kind
  return native
 lines=text.splitlines();rows=[]
 for line in lines:
  if re.match(r'^\s*[^\d+\-].*[:：=]',line):rows.append([line])
  elif '\t' in line:rows.append(next(csv.reader([line],delimiter='\t')))
  elif ',' in line:rows.append(next(csv.reader([line])))
  elif ';' in line:rows.append(next(csv.reader([line],delimiter=';')))
  else:rows.append(line.split())
 return extract_tables(rows,'text',{},kind)

def inspect_document(path,*,original_name=None,default_kind=None,selection=None,source_unit_evidence=None):
 started=time.perf_counter()
 result=_inspect_document(path,original_name=original_name,default_kind=default_kind,selection=selection,source_unit_evidence=source_unit_evidence)
 from app.domain.engineering_identity import normalize_identity
 result=normalize_identity(result)
 if result.get('engineering',{}).get('field_alias_conflicts'):
  result['diagnostics'].append({'code':'FIELD_ALIAS_CONFLICT','message':'工程层级别名存在不同取值，请人工确认统一字段'})
  result['status']='REVIEW_REQUIRED'
 result.setdefault('timings',{})['parse_total_ms']=(time.perf_counter()-started)*1000
 result['metadata']['parse_timings']=result['timings']
 result['metadata']['business_parser_version']=BUSINESS_PARSER_VERSION
 from app.shared.engineering_units import current_custom_units
 result['metadata']['parser_custom_units']=current_custom_units()
 for trajectory in result.get('trajectories',[]):trajectory.setdefault('reference',{})['parser_custom_units']=current_custom_units()
 return result

def _inspect_document(path,*,original_name=None,default_kind=None,selection=None,source_unit_evidence=None):
 started=time.perf_counter();timings={}
 p=Path(path);data=p.read_bytes();name=original_name or p.name;suffix=Path(name).suffix.lower();kind=default_kind or ('DESIGN' if any(x in name.upper() for x in ('PLAN','PROTOTYPE','设计')) and 'ACTUAL' not in name.upper() else 'ACTUAL')
 result={'name':name,'sha256':hashlib.sha256(data).hexdigest(),'size':len(data),'format':suffix.lstrip('.') or 'text','trajectories':[],'diagnostics':[],'metadata':{},'text_excerpt':''}
 tables=[];alltext='';block_extractions={}
 try:
  from .document_structure import inspect_structure
  edm=bool(suffix=='.xml' and (str(name).lower().endswith('.edm.xml') or b'DB_Version=EDM' in data[:5000] or re.search(br'<(?:\w+:)?CD_(?:PROJECT|WELL|SITE)\b',data[:500000])))
  if edm:
   from .welleng_exchange import inspect_edm
   document,specialized=inspect_edm(p,selection)
  elif suffix=='.zip' or suffix in ('.xml','.witsml') and re.search(br'<(?:\w+:)?log(?:s|\s|>)',data[:30000]) and b'1series' in data[:30000]:
   from .welleng_exchange import inspect_witsml_package
   document,specialized=inspect_witsml_package(p,selection)
   if not document['blocks']:document,specialized=inspect_structure(data,name,kind)
  elif suffix in ('.xml','.witsml'):
   from .witsml_reports import inspect_report
   report=inspect_report(data)
   document,specialized=report if report is not None else inspect_structure(data,name,kind)
  else:document,specialized=inspect_structure(data,name,kind)
  timings['decode_and_structure_ms']=(time.perf_counter()-started)*1000
  stage=time.perf_counter()
  result['document']=document
  result['format']=document['format']
  result['metadata'].update(document.get('metadata',{}))
  result['diagnostics'].extend(document.get('warnings',[]))
  texts=[]
  for block in document['blocks']:
   if block['type']=='TEXT':texts.append(block.get('text',''))
   if block['type']=='TABLE':
    # Identity detection needs log headers, not millions of numerical curve
    # cells. Keep the complete curves in the structured source instead.
    texts.extend(' | '.join(str(c) for c in row) for row in (block.get('rows',[])[:1] if block.get('semantic_type')=='LOG_CURVES' else block.get('rows',[])))
    if not specialized and block.get('semantic_type')!='LOG_CURVES' and not block.get('template') and not block['locator'].startswith('text:') and block['locator']!='text':
     table_kind=block.get('trajectory_kind') or kind
     extracted=[] if block.get('paired_target_table') else extract_tables(block.get('rows',[]),block['locator'],block.get('reference',{}),table_kind)
     tables+=extracted;block_extractions[block['locator']]=extracted
  if not specialized and result['format'] in ('pdf','docx'):
   from .paged_surveys import join_pages
   tables=join_pages(document,block_extractions)
  alltext='\n'.join(texts)
  tables += [ExtractedTrajectory(**t) for t in specialized]
  if result['format'] in ('xls','xlsx'):
   if any(b.get('sheet')=='基本信息' and any(r[:2]==['测斜数据范围','完整模拟井段'] for r in b.get('rows',[])) for b in document['blocks']):
    for table in tables:
     if table.kind=='ACTUAL' and table.rows and table.rows[0]['md']==0:
      table.reference['complete_simulation']=True
   result['metadata']['workbook_sheets']=list(dict.fromkeys(b['sheet'] for b in document['blocks'] if b.get('sheet')))
  if result['format'] in ('text','txt','csv','tsv','asc','dat','mwd','survey','md'):
   alltext,enc=decode(data);result['metadata']['encoding']=enc;tables=_text_tables(alltext,kind)
  elif suffix in ('.las','.sqlite','.sqlite3','.db','.wits','.lis','.wbp'):
   from .standard_exchange import import_data
   generic_log=False
   if suffix=='.las':
    names={str(name).upper() for name in result['metadata'].get('las_curve_names',[])}
    generic_log=not (names&{'DEPT','DEPTH','MD'} and names&{'INC','INCL','INCLINATION'} and names&{'AZI','AZIM','AZIMUTH'})
   parsed=[] if generic_log else import_data(data,suffix)
   rows=[{**station.to_dict(),'source_row':i+1} for i,station in enumerate(parsed)]
   reference={'length_unit':'m','angle_unit':'deg'}
   tables=[]
   if rows:tables.append(ExtractedTrajectory('exchange:survey',list(ALIASES),rows,{'md':0,'inclination':1,'azimuth':2},reference,kind,Path(name).stem))
  elif suffix in ('.xml','.witsml') and not edm and result['format'] not in ('witsml-log','witsml-report'):
   from .standard_exchange import validate_xml
   from .witsml_pds import inspect_witsml
   inspected=inspect_witsml(data)
   if inspected['trajectories']:validate_xml(data,'read')
   elif inspected['version']=='UNKNOWN':raise ValueError('缺少标准WITSML命名空间')
   result['document']['parser_version']='source-content-2026.11.24.witsml.1'
   result['metadata']['witsml_validator']='komle'
   references=[t.get('reference',{}) for t in inspected['trajectories']]
   result['metadata']['structured_engineering']={'document_role':'ENGINEERING_REPORT' if kind=='DESIGN' else 'TRAJECTORY_DATA','trajectory_kind':kind}
   for source,target in [('well_name','well'),('wellbore_name','wellbore')]:
    values={r[source] for r in references if r.get(source)}
    if len(values)==1:result['metadata']['structured_engineering'][target]=next(iter(values))
   for ti,trajectory in enumerate(inspected['trajectories'],1):
    rows=[{**row,'source_row':si+1} for si,row in enumerate(trajectory['stations'])]
    if rows:
     reference={**trajectory.get('reference',{}),'witsml_version':inspected['version'],'trajectory_uid':trajectory.get('uid')}
     tables.append(ExtractedTrajectory(f'xml:trajectory:{ti}',list(ALIASES),rows,{'md':0,'inclination':1,'azimuth':2},reference,kind,trajectory.get('name') or trajectory.get('uid') or ''))
   if not tables and not any(o.get('type') in ('log','mudlog') for o in inspected.get('objects',[])):raise ValueError('WITSML XML中没有系统所需的轨迹或测量数据')
  elif document['status']=='UNSUPPORTED':result['diagnostics'].append({'code':'ATTACHMENT_ONLY','message':'原件归档；此文件类型未提取正文或表格'})
 except Exception as exc:
  from .document_structure import PARSER_VERSION
  diagnostic={'code':'PARSE_ERROR','message':str(exc)[:500]}
  result['diagnostics'].append(diagnostic)
  result['document']={'parser_version':PARSER_VERSION,'format':result['format'],'title':Path(name).stem,'source_sha256':result['sha256'],'status':'FAILED','blocks':[],'warnings':[diagnostic]}
 # Extract explicit reference metadata, never assume a projection/height datum.
 from .survey_metadata import survey_metadata
 result['metadata'].update(survey_metadata(alltext))
 for key,pattern in {'wellhead_north':r'纵坐标\s*[（(]?X[)）]?\s*[：:]\s*([\d.]+)','wellhead_east':r'横坐标\s*[（(]?Y[)）]?\s*[：:]\s*([\d.]+)'}.items():
  found=re.search(pattern,alltext,re.I)
  if found:result['metadata'][key]=float(found.group(1))
 from .engineering_tables import engineering_tables
 timings['trajectory_extract_ms']=(time.perf_counter()-started)*1000-timings.get('decode_and_structure_ms',0)
 stage=time.perf_counter()
 result['text_excerpt']=alltext[:250000]
 from app.domain.engineering_documents import describe_document
 # An HTTP upload lives in a random server temporary directory. Only the
 # caller's original relative path is identity evidence, never that directory.
 identity_path=str(name).replace('\\','/') if original_name is not None else str(p)
 # XML identity comes from declared object fields, never from narrative or markup.
 structured_xml=suffix in ('.xml','.witsml')
 result['engineering']=describe_document(Path(name).name,'' if structured_xml else result['text_excerpt'],identity_path)
 result['engineering'].update(result['metadata'].get('structured_engineering',{}))
 from .engineering_forms import subject_basic_form
 source_form=subject_basic_form(result.get('document',{}),result['engineering'].get('well',''))
 result['engineering'].update(source_form['engineering'])
 if result['engineering'].get('well_type')=='水平井':result['engineering']['well_type']='定向井'
 if source_form['evidence']:result['metadata']['subject_basic_form']=source_form
 from .image_basic_information import extract_image_basic_information
 image_basic=extract_image_basic_information(data,name,result.get('document',{}),result['engineering'].get('well',''))
 result['diagnostics'].extend(image_basic['diagnostics'])
 if image_basic['evidence']:
  result['metadata']['image_basic_information']=image_basic
  result['diagnostics'].append({'code':'OCR_REVIEW_REQUIRED','message':'基本信息图片识别结果需要对照原图核对数值、符号和单位'})
  for key,value in image_basic['values'].items():
   target=result['metadata'];field=key
   if key.startswith('survey_tool.'):
    target=target.setdefault('survey_tool',{});field=key.split('.',1)[1]
   existing=target.get(field)
   if existing in (None,''):existing=result['engineering'].get(key)
   if existing not in (None,'') and existing!=value:
    result['diagnostics'].append({'code':'IMAGE_BASIC_FIELD_CONFLICT','message':f'基本信息图片的{key}与表格或正文记录不同，请核对'})
    continue
   target[field]=value
   if key in result['engineering']:result['engineering'][key]=value
   if key=='coordinate_system_text' and str(value).startswith('EPSG:'):
    result['metadata'].setdefault('crs',value)
  basic_aliases={'ground_elevation_m':'elevation','kelly_height':'kelly_height','kelly_bushing_elevation_m':'kelly_bushing_elevation_m','wellhead_north':'north','wellhead_east':'east','magnetic_declination':'magnetic_declination','meridian_convergence':'meridian_convergence','depth_datum':'depth_datum','depth_datum_elevation_m':'depth_datum_elevation_m','north_reference':'north_reference','coordinate_system_text':'coordinate_system'}
  basic=result['metadata'].setdefault('subject_basic_form',{'engineering':{},'basic':{},'targets':[],'evidence':[]})
  for key,alias in basic_aliases.items():
   if key in image_basic['values'] and result['metadata'].get(key)==image_basic['values'][key]:basic['basic'].setdefault(alias,image_basic['values'][key])
 if result['format']=='las':
  headers={str(v.get('mnemonic','')).upper():v.get('value') for v in result['metadata'].get('las',{}).get('well',[])}
  if headers.get('WELL') and not result['engineering'].get('well'):result['engineering']['well']=str(headers['WELL'])
  if headers.get('FLD') and not result['engineering'].get('source_project'):result['engineering']['source_project']=str(headers['FLD'])
  if result['document'].get('blocks') and not tables:result['engineering']['document_role']='PRODUCTION_DATA'
 from app.domain.engineering_identity import normalize_identity
 relations=[normalize_identity(r) for r in result['metadata'].get('engineering_relations') or []]
 if relations:
  for key in ('well','wellbore','trajectory_kind'):
   values={r.get(key) for r in relations if r.get(key)}
   if len(values)==1:result['engineering'][key]=next(iter(values))
  result['engineering']['document_role']='TRAJECTORY_DATA'
  result['engineering']['covered_wellbores']=list(dict.fromkeys(r['wellbore'] for r in relations if r.get('wellbore')))
  fields={r.get('well_group') for r in relations if r.get('well_group')}
  if len(fields)==1:result['engineering']['well_group']=next(iter(fields))
  if result['metadata'].get('project'):result['engineering']['source_project']=result['metadata']['project']
 if not result['engineering'].get('block_code') and result['metadata'].get('block_code'):result['engineering']['block_code']=result['metadata']['block_code']
 # Engineering documents carry the coordinate/elevation evidence alongside
 # trajectory rows.  Preserve it as source metadata; a missing CRS or vertical
 # datum is intentionally left unresolved rather than guessed from coordinate
 # magnitudes.
 engineering=result['engineering']
 result['metadata']['document_role']=engineering.get('document_role')
 result['metadata']['trajectory_kind']=engineering.get('trajectory_kind','') if result['format']=='witsml-report' else engineering.get('trajectory_kind') or kind
 result['metadata']['source_phase']=engineering.get('phase')
 if engineering.get('trajectory_kind')=='DESIGN' and result['format']=='text':
  for old,new in (('actual_depth_m','design_depth_m'),('actual_tvd_m','design_tvd_m')):
   if old in result['metadata']:result['metadata'][new]=result['metadata'].pop(old)
 for key in ('block','well_group','well','wellbore','project_name','project_group','operator_name','engineer',
             'well_type','well_category','risk_level','change_reason','design_basis','completion_status','drilling_purpose',
             'basin','structural_position','oilfield','location',
             'coordinate_system_text','coordinate_datum_name','wellhead_north',
             'wellhead_east','well_bottom_north','well_bottom_east','ground_elevation_m','kelly_bushing_elevation_m',
             'latitude','longitude','design_depth_m','design_tvd_m','actual_depth_m',
             'formation','magnetic_declination','target_metadata','multi_well'):
  value=engineering.get(key)
  if value not in (None,''):
   result['metadata'][key]=value
 result['metadata']['engineering_tables']=engineering_tables(result.get('document',{}),alltext,result['metadata'],extractions=block_extractions)
 if result['format'] in ('docx','pdf') and result['document'].get('status')!='FAILED' and not specialized:
  from .paged_surveys import log_surveys
  tables.extend(log_surveys(document,result['metadata']['engineering_tables'].get('drilling_logs',[])))
 from .source_unit_evidence import apply_units
 result['metadata']['source_unit_declarations']=apply_units(result['metadata']['engineering_tables'],result.get('document',{}),source_unit_evidence)
 from .well_history_equipment import equipment_coverage
 coverage=equipment_coverage(result.get('document',{}),result['metadata']['engineering_tables'])
 result['metadata']['engineering_table_coverage']=coverage
 unit_issues=[{'group':group,'locator':row.get('source_locator'),'source_row':row.get('source_row'),**issue} for group,rows in result['metadata']['engineering_tables'].items() if isinstance(rows,list) for row in rows for issue in row.get('_unit_issues',[])]
 if unit_issues:
  result['metadata']['engineering_unit_issues']=unit_issues
  result['diagnostics'].append({'code':'ENGINEERING_UNIT_MISMATCH','message':f'工程表中有{len(unit_issues)}项原件单位未声明或与字段量纲不符，已保留原值并隔离数值'})
 for item in coverage:
  if item['status']=='REVIEW_REQUIRED':result['diagnostics'].append({'code':'ENGINEERING_TABLE_UNMAPPED','message':f"{item['source_locator']}：工程数据表尚未提取完整，请核对原件与字段映射",'group':item['group'],'locator':item['source_locator']})
 if any(b.get('ocr') for b in result.get('document',{}).get('blocks',[])):
  result['diagnostics'].append({'code':'OCR_REVIEW_REQUIRED','message':'扫描件识别结果需要对照原图核对数值和单位'})
 unit_metadata={}
 for group in ('design_nodes','design_details','survey'):
  locator=result['metadata']['engineering_tables'].get('locators',{}).get(group)
  matches=[t for t in tables if locator and t.locator==locator]
  if matches:unit_metadata[group]={k:v for k,v in matches[0].reference.items() if k in ('source_units','field_units','length_unit','angle_unit','wellhead_north','wellhead_east','coordinates_are_offsets')}
 result['metadata']['engineering_tables']['unit_metadata']=unit_metadata
 for table in tables:
  for issue in table.reference.get('unit_issues',[]):result['diagnostics'].append({'code':'UNIT_MISMATCH','message':f"{table.locator} 第{issue['source_row']}行 {issue['field']} 的单位无效，已隔离该值：{issue['source_unit']}"})
 report_business=result['metadata'].get('witsml_business',{})
 for group in ('drilling_reports','drilling_activities'):
  if report_business.get(group):result['metadata']['engineering_tables'][group]=report_business[group]
 result['metadata']['engineering_tables']['basic'].update(report_business.get('basic',{}))
 business_basic=result['metadata']['engineering_tables']['basic']
 for key in ('magnetic_declination','formation','drilling_purpose','construction_status','design_depth_m','design_tvd_m','actual_depth_m','actual_tvd_m','kelly_bushing_elevation_m'):
  if business_basic.get(key) not in (None,''):result['metadata'][key]=business_basic[key];engineering[key]=business_basic[key]
 from .business_fields import measurements,entity_basic
 result['metadata']['business_measurements']=measurements(result.get('document',{}),data,name) if result.get('document',{}).get('status')!='FAILED' else {'records':[],'issues':[]}
 result['metadata']['entity_basic']=entity_basic(result.get('document',{}),engineering,result['metadata']['engineering_tables']['basic'])
 # Exclude non-business sections from structured storage. Archived bytes are
 # immutable and still provide the original preview and original download.
 blocks=result.get('document',{}).get('blocks',[])
 excluded=[b.get('locator') for b in blocks if b.get('semantic_type')=='CASING']
 result['document']['blocks']=[b for b in blocks if b.get('semantic_type')!='CASING']
 from .business_fields import _field
 for block in result['document']['blocks']:
  if block.get('semantic_type')=='LOG_CURVES' and block.get('rows'):
   keep=[i for i,v in enumerate(block['rows'][0]) if _field(v)]
   block['rows']=[[row[i] if i<len(row) else None for i in keep] for row in block['rows']]
   block['columns']=[block.get('columns',[])[i] for i in keep if i<len(block.get('columns',[]))]
 result['metadata']['business_cleaning']={'excluded_semantic_types':['CASING'],'excluded_locators':excluded,'original_preserved':True}
 timings['business_clean_and_identity_ms']=(time.perf_counter()-stage)*1000
 for table in tables:
  table.reference={**{k:v for k,v in result['metadata'].items() if k not in ('engineering_tables','business_measurements','entity_basic','witsml_log_catalogue','engineering_relations','source_unit_declarations','engineering_unit_issues','engineering_table_coverage')},**table.reference}
  table.reference['business_parser_version']=BUSINESS_PARSER_VERSION
  if engineering.get('coordinate_system_text'):
   table.reference.setdefault('coordinate_system_text',engineering['coordinate_system_text'])
  if engineering.get('coordinate_datum_name'):
   table.reference.setdefault('coordinate_datum_name',engineering['coordinate_datum_name'])
 # Identical node/detail tables are separate source locators; import policy
 # selects/labels them, rather than silently concatenating trajectories.
 result['trajectories']=[t.to_dict() for t in tables]
 attachment_codes={'ATTACHMENT_ONLY','BINARY_ATTACHMENT'}
 result['status']='REVIEW_REQUIRED' if any(d['code'] not in attachment_codes for d in result['diagnostics']) else 'PARSED' if tables or result.get('document',{}).get('blocks') else 'ATTACHMENT'
 roles=[]
 for role in [engineering.get('document_role'),*(['ENGINEERING_REPORT'] if any(t.kind=='DESIGN' for t in tables) else []),*(['TRAJECTORY_DATA'] if any(t.kind=='ACTUAL' for t in tables) else []),*(['WELL_SUMMARY'] if result['metadata']['engineering_tables'].get('target_points') else [])]:
  if role in ('ENGINEERING_REPORT','TRAJECTORY_DATA','PRODUCTION_DATA','CEMENTING_DATA','WELL_SUMMARY') and role not in roles:roles.append(role)
 engineering['document_roles']=roles;result['metadata']['document_roles']=roles
 result['timings']=timings
 if result['format']=='witsml-report':result['format']='xml'
 return result

def map_source_table(data: bytes, original_name: str, selection: dict | None = None) -> dict:
 """Offer original cells and create an immutable, explicitly mapped extraction.

 No rows are accepted from the browser. Row/column coordinates are validated
 against the archived source bytes so a manual mapping retains real provenance.
 """
 suffix=Path(original_name).suffix.lower();tables=[]
 def add(locator,rows):
  cells=[[str(v) if v is not None else '' for v in row] for row in rows]
  if cells:tables.append((locator,cells))
 if data.startswith(b'PK') and suffix in ('.xlsx','.xlsm','.xls'):
  from openpyxl import load_workbook
  book=load_workbook(io.BytesIO(data),read_only=True,data_only=True)
  try:
   for sheet in book:add('sheet:'+sheet.title,sheet.iter_rows(values_only=True))
  finally:book.close()
 elif suffix=='.xls' and data.startswith(bytes.fromhex('D0CF11E0')):
  import xlrd
  book=xlrd.open_workbook(file_contents=data,on_demand=True)
  try:
   for sheet in book.sheets():add('sheet:'+sheet.name,(sheet.row_values(i) for i in range(sheet.nrows)))
  finally:book.release_resources()
 elif suffix=='.docx':
  from docx import Document
  for i,table in enumerate(Document(io.BytesIO(data)).tables,1):add(f'table:{i}',([c.text for c in row.cells] for row in table.rows))
 elif suffix in ('.doc','.wps'):
  with tempfile.TemporaryDirectory() as td:
   source=Path(td)/('source'+suffix);source.write_bytes(data)
   converted=Path(td)/'source.docx'
   import shutil
   if shutil.which('textutil'):subprocess.run(['textutil','-convert','docx','-output',str(converted),str(source)],check=True,capture_output=True,timeout=runtime_value('parsing.convertSeconds'))
   elif shutil.which('libreoffice'):subprocess.run(['libreoffice','-env:UserInstallation=file://'+td+'/profile','--headless','--convert-to','docx','--outdir',td,str(source)],check=True,capture_output=True,timeout=runtime_value('parsing.convertSeconds'))
   else:raise ValueError('旧Word解析需要 textutil 或 LibreOffice')
   return map_source_table(converted.read_bytes(),'converted.docx',selection)
 elif suffix=='.pdf':
  import pdfplumber
  with pdfplumber.open(io.BytesIO(data)) as pdf:
   for i,page in enumerate(pdf.pages,1):
    for j,rows in enumerate(page.extract_tables() or [],1):add(f'page:{i}:table:{j}',rows)
 elif suffix in ('','.txt','.csv','.tsv','.asc','.dat','.mwd','.survey','.md'):
  text,_=decode(data);rows=[]
  for line in text.splitlines():
   delimiter=next((d for d in ('\t',',',';') if d in line),None)
   rows.append(next(csv.reader([line],delimiter=delimiter)) if delimiter else line.split())
  add('text',rows)
 else:raise ValueError('此格式不支持手工列映射；请下载原件复核或提供可读表格')
 catalog=[{'locator':loc,'row_count':len(rows),'column_count':max(map(len,rows)),
           'preview':[{'source_row':i+1,'cells':r} for i,r in enumerate(rows[:100])]} for loc,rows in tables]
 if not selection:return {'tables':catalog}
 lookup=dict(tables);loc=selection.get('locator');rows=lookup.get(loc)
 if rows is None:raise ValueError('来源表定位不存在')
 mapping=selection.get('mapping') or {}
 if not {'md','inclination','azimuth'}<=mapping.keys() or not set(mapping)<=set(ALIASES):raise ValueError('必须选择 MD、井斜、方位列')
 if any(type(v) is not int or v<0 or v>=max(map(len,rows)) for v in mapping.values()) or len(set(mapping.values()))!=len(mapping):raise ValueError('字段列号越界或重复')
 header=selection.get('header_row',1);start=selection.get('start_row',header+1);end=selection.get('end_row',len(rows))
 if any(type(v) is not int for v in (header,start,end)) or not 1<=header<start<=end<=len(rows):raise ValueError('表头和数据起止行无效')
 measurements=[]
 for i in range(start-1,end):
  row=rows[i];values={key:row[column] if column<len(row) else '' for key,column in mapping.items()}
  if not any(str(values[k]).strip() for k in ('md','inclination','azimuth')):continue
  for key,value in list(values.items()):
   try:values[key]=number(value)
   except (ValueError,TypeError):pass  # preview/cleaning reports invalid cells
  measurements.append({**values,'source_row':i+1,'raw_cells':row})
 if not measurements:raise ValueError('所选范围没有测点')
 token=hashlib.sha256(json.dumps(selection,sort_keys=True).encode()).hexdigest()[:12]
 extraction=ExtractedTrajectory(f'{loc}:header:{header}:manual:{token}',rows[header-1],measurements,mapping,{},'ACTUAL','人工字段映射').to_dict()
 extraction['manual_mapping']=selection
 return {'extraction':extraction,'count':len(measurements)}


def clean_rows(rows,policy=None,*,check_anomalies=True):
 policy={'duplicate_tolerance':1e-6,'max_dls_deg_per_30m':30.,'remove_anomalies':False,**(policy or {})};accepted=[];issues=[]
 for key in ('duplicate_tolerance','max_dls_deg_per_30m'):
  try:policy[key]=float(policy[key])
  except (TypeError,ValueError):raise ValueError('清洗容差和狗腿度阈值必须为正有限数值')
  if not math.isfinite(policy[key]) or policy[key]<=0:raise ValueError('清洗容差和狗腿度阈值必须为正有限数值')
 if not isinstance(policy['remove_anomalies'],bool):raise ValueError('剔除异常点必须为布尔值')
 valid=[]
 for row in rows:
  try:
   r={**row,**{k:number(row[k]) for k in ('md','inclination','azimuth')}}
   if not all(math.isfinite(r[k]) for k in ('md','inclination','azimuth')) or r['md']<0 or not 0<=r['inclination']<=180 or not 0<=r['azimuth']<=360:raise ValueError('测深或角度超出有效范围')
  except (ValueError,TypeError,KeyError) as exc:issues.append({'type':'INVALID_POINT','severity':'ERROR','row':row,'action':'EXCLUDED','message':str(exc)});continue
  valid.append(r)
 for r in sorted(valid,key=lambda r:r['md']):
  old=accepted[-1] if accepted and r['md']-accepted[-1]['md']<=policy['duplicate_tolerance'] else None
  if old:
   same=abs(old['inclination']-r['inclination'])<=1e-7 and abs((old['azimuth']-r['azimuth']+180)%360-180)<=1e-7
   issues.append({'type':'DUPLICATE_POINT' if same else 'MD_CONFLICT','severity':'INFO' if same else 'ERROR','row':r,'action':'EXCLUDED' if same else 'QUARANTINED'});continue
  r['azimuth']%=360;accepted.append(r)
 accepted.sort(key=lambda r:r['md']);out=[]
 for r in accepted:
  if out and check_anomalies:
   from app.shared.trajectory.min_curvature import minimum_curvature_increment
   try:_,dogleg,_=minimum_curvature_increment(r['md']-out[-1]['md'],out[-1]['inclination'],out[-1]['azimuth'],r['inclination'],r['azimuth']);dls=dogleg*30/(r['md']-out[-1]['md'])
   except ValueError:dls=math.inf
   if dls>policy['max_dls_deg_per_30m']:
    issues.append({'type':'DLS_OUTLIER','severity':'WARNING','row':r,'dls':dls if math.isfinite(dls) else None,'action':'EXCLUDED' if policy['remove_anomalies'] else 'REVIEW'})
    if policy['remove_anomalies']:continue
  out.append(r)
 return out,issues


def _export_number(value: Any) -> str:
    """Render a stored station value without changing source units/labels."""
    if value is None:
        return ""
    if isinstance(value, float):
        if not math.isfinite(value):
            return ""
        return format(value, ".12g")
    return str(value)


def _station_values(row: dict, mapping: dict) -> dict:
    return {
        key: _export_number(row.get(key))
        for key in mapping
        if key in set(ALIASES)|{"remark","offset_n","offset_e","dls","northing","easting","latitude","longitude","vertical_section"}
    }


def _select_extraction(extraction: dict | None, trajectories: list[dict]) -> dict:
    if extraction:
        return extraction
    if len(trajectories) != 1:
        raise ValueError("源文件包含多个测斜表，必须明确 locator")
    return trajectories[0]


def _patch_rows(rows: list[list[Any]], extraction: dict, stations: list[dict], *, numeric: bool = False) -> list[list[Any]]:
    """Patch only the selected source table, retaining all unrelated cells."""
    mapping = {str(k): int(v) for k, v in (extraction.get("mapping") or {}).items()}
    if mapping.get('true_azimuth') == mapping.get('azimuth'):
        mapping.pop('true_azimuth', None)
    source_rows = extraction.get("rows") or []
    if not mapping or not source_rows:
        raise ValueError("来源提取表没有可回写的字段映射")
    # source_row is one-based as presented to the operator; convert once to
    # the zero-based list index used by csv/worksheet rows.
    positions = [int(row['source_row']) - 1 for row in source_rows]
    if positions != sorted(set(positions)) or not positions or positions[0] < 0 or positions[-1] >= len(rows):
        raise ValueError('来源行定位失效，请重新解析原件')
    # Address actual source rows. Notes between measurements are never used as
    # data slots. Extra rows are inserted before the footer/next table.
    extra = max(0, len(stations) - len(positions))
    insertion = positions[-1] + 1
    rows[insertion:insertion] = [[] for _ in range(extra)]
    positions.extend(range(insertion, insertion + extra))
    for index, station in enumerate(stations):
        target_index = positions[index]
        target = list(rows[target_index])
        width = max(len(target), max(mapping.values()) + 1)
        target.extend([""] * (width - len(target)))
        values = _station_values(station, mapping)
        for key, column in mapping.items():
            if key in values:
                target[column] = float(values[key]) if numeric and key!="remark" and values[key] != "" else values[key]
        rows[target_index] = target
    # Clear stale rows when the new immutable snapshot is shorter. Keep raw
    # non-trajectory columns (remarks/source IDs) and remove mapped values only.
    for index in positions[len(stations):]:
        target = list(rows[index])
        for column in mapping.values():
            if column < len(target):
                target[column] = ""
        rows[index] = target
    return rows


def _source_units(stations, reference, source_rows=None):
    """Invert the import normalization; source headers must describe the values."""
    unit = reference.get('length_unit', 'm')
    angle = reference.get('angle_unit', 'deg')
    scale = .3048 if unit == 'ft' else 1.
    angular_scale = math.pi / 180 if angle == 'rad' else 1.
    north = reference.get('north_reference', 'GRID_NORTH')
    correction = 0 if north == 'GRID_NORTH' else -float(reference.get('meridian_convergence', 0)) + (float(reference.get('magnetic_declination', 0)) if north == 'MAGNETIC_NORTH' else 0)
    result = []
    first=(source_rows or [{}])[0]
    # Statoil offset zero can differ from the first measured station. Derive
    # that translation from paired source columns, never from an MD=0 guess.
    n0=float(reference.get('wellhead_north',reference.get('site_north',float(first.get('north',0))-float(first.get('offset_n',first.get('offset_north',0))))))
    e0=float(reference.get('wellhead_east',reference.get('site_east',float(first.get('east',0))-float(first.get('offset_e',first.get('offset_east',0))))))
    n0=float(reference.get('source_offset_origin_north',n0));e0=float(reference.get('source_offset_origin_east',e0))
    for row in stations:
        item = dict(row)
        for key in ('md', 'north', 'east', 'tvd', 'closure_distance', 'horizontal_length', 'apparent_horizontal_length'):
            if item.get(key) is not None:
                offset=float(reference.get('origin_'+key,0)) if key in ('north','east') and reference.get('coordinates_are_offsets') else 0.
                item[key] = (float(item[key])-offset) / scale
        if item.get('inclination') is not None:item['inclination'] = float(item['inclination']) * angular_scale
        if item.get('azimuth') is not None:item['azimuth'] = ((float(item['azimuth']) - correction) % 360) * angular_scale
        for axis,origin,short in (('north',n0,'n'),('east',e0,'e')):
            if row.get(axis) is not None:
                value=(float(row[axis])-origin)/scale
                item['offset_'+axis]=value;item['offset_'+short]=value;item['northing' if axis=='north' else 'easting']=item[axis]
        from app.shared.engineering_units import convert_quantity,RATE_FIELDS
        for key in RATE_FIELDS & item.keys():
            original_unit=reference.get('source_units',{}).get(key)
            if original_unit:
                factor,_=convert_quantity(1,key,original_unit,{'customUnits':reference.get('parser_custom_units',[])})
                item[key]=float(item[key])/factor
        from app.shared.engineering_units import convert_between,dimension,CANONICAL_BY_DIMENSION
        for key,declared_unit in reference.get('source_units',{}).items():
            dim=dimension(key)
            if key not in item or dim is None or key in RATE_FIELDS or item[key] is None:continue
            canonical_value=float(item[key])*scale if dim=='length' else float(item[key])/angular_scale if dim=='angle' else float(item[key])
            item[key]=convert_between(canonical_value,dim,CANONICAL_BY_DIMENSION[dim],declared_unit,{'customUnits':reference.get('parser_custom_units',[])})
        if item.get('dogleg') is not None:item['dls']=item['dogleg']
        if item.get('offset_n') is not None and item.get('offset_e') is not None:
            n,e=item['offset_n'],item['offset_e'];item['closure_distance']=math.hypot(n,e);item['closure_azimuth']=math.degrees(math.atan2(e,n))%360
            if reference.get('vertical_section_azimuth') is not None:
                a=math.radians(float(reference['vertical_section_azimuth']));item['vertical_section']=item['apparent_horizontal_length']=n*math.cos(a)+e*math.sin(a)
        if result:
            length=float(item['md'])-float(result[-1]['md'])
            if length>0:
                item['build_rate']=(float(item['inclination'])-float(result[-1]['inclination']))/angular_scale/length*(100 if unit=='ft' else 30)
                item['turn_rate']=((float(item['azimuth'])-float(result[-1]['azimuth']))/angular_scale+180)%360-180
                item['turn_rate']*= (100 if unit=='ft' else 30)/length
        result.append(item)
    return result


def export_source_document(data: bytes, original_name: str, stations: list[dict],
                           extraction: dict | None = None, *, mode: str = "PATCHED", source_reference: dict | None = None) -> tuple[bytes, str, str]:
    """Export a trajectory while preserving the source document family.

    ``ORIGINAL`` is byte-for-byte and is used for audit/download. ``PATCHED``
    rewrites only the selected trajectory table and keeps sheets, paragraphs,
    delimiters, encodings and unrelated content. PDF tables are replaced at
    verified source cell positions. Legacy Word uses an isolated Office copy;
    legacy binary XLS is handled by the Java workbook adapter.
    """
    if mode.upper() == "ORIGINAL":
        return data, original_name, "application/octet-stream"
    if mode.upper() != "PATCHED":
        raise ValueError("export mode must be ORIGINAL or PATCHED")
    suffix = Path(original_name).suffix.lower()
    # The Java gateway passes the already selected extraction. Do not parse the
    # source again here: parsing can be expensive and could choose a different
    # table after an operator has explicitly selected a locator.
    if not extraction:
        raise ValueError("PATCHED 导出必须明确来源表 locator、headers 和 mapping")
    locator = str(extraction.get("locator", ""))
    mapping = extraction.get("mapping") or {}
    if not locator or not mapping:
        raise ValueError("来源提取表缺少 locator 或字段映射")
    if suffix=='.las':
        from .las_exchange import patch_survey
        reference=source_reference or extraction.get('reference') or {}
        # LAS curves can use mixed units (MD in ft, N/E in m). Invert only
        # the source frame here; the LAS adapter restores units per curve.
        rows=_source_units(stations,{**reference,'length_unit':'m','angle_unit':'deg'})
        return patch_survey(data,rows),original_name,'text/plain'
    if suffix in ('.xml','.witsml'):
        from .witsml_pds import patch_witsml
        reference=source_reference or extraction.get('reference') or {}
        rows=_source_units(stations,{**reference,'length_unit':'m','angle_unit':'deg','coordinates_are_offsets':False})
        if locator.startswith('xml:drillReport:'):
            from .witsml_reports import patch_report_survey
            return patch_report_survey(data,rows,locator),original_name,'application/xml'
        return patch_witsml(data,rows,locator,reference),original_name,'application/xml'
    if suffix=='.doc' and data.startswith(bytes.fromhex('D0CF11E0')):
        from .legacy_word import word_blocks,patch_word
        blocks,_=word_blocks(data,'ACTUAL')
        match=re.search(r'(?:legacy:)?table:(\d+)',locator)
        if not match:raise ValueError('旧Word来源表定位缺失')
        table_index=int(match.group(1));block=next((b for b in blocks if b['locator']==f'legacy:table:{table_index}'),None)
        if block is None:raise ValueError('旧Word来源表不存在')
        values=deepcopy(block['rows']);converted=_source_units(stations,source_reference or extraction.get('reference') or {})
        _patch_rows(values,extraction,converted)
        return patch_word(data,table_index,values),original_name,'application/msword'
    if suffix in (".doc", ".wps", ".rtf"):
        from .office_conversion import convert_office
        converted=convert_office(data,suffix,'docx',preserve_tables=True)
        # Re-identify the same source table after the Office conversion. Do
        # not assume row positions survive merged-cell normalization.
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'source.docx';path.write_bytes(converted)
            candidates=inspect_document(path)['trajectories']
        mds=[round(float(r['md']),6) for r in extraction['rows']]
        matches=[t for t in candidates if [round(float(r['md']),6) for r in t['rows']]==mds]
        if len(matches)!=1:raise ValueError('旧Word中的来源轨迹表无法唯一定位，已停止回写')
        patched,_,_=export_source_document(converted,'source.docx',stations,matches[0],mode='PATCHED',source_reference=source_reference or extraction.get('reference'))
        return convert_office(patched,'.docx',suffix.lstrip('.')),original_name,'application/msword' if suffix=='.doc' else 'application/octet-stream'
    if locator=='SURVEY LIST':
        extraction=deepcopy(extraction)
        fields=('md','inclination','azimuth','tvd','offset_e','offset_n','east','north','dogleg')
        extraction['mapping']=dict(zip(fields,range(len(fields))))
    reference = source_reference or extraction.get('reference') or {}
    if suffix == '.pdf' and locator.startswith('compass:'):
        # COMPASS contains separate absolute and site-offset columns. The
        # gateway's generic Chinese-header hint must not subtract the wellhead
        # from the absolute coordinates before those columns are mapped.
        reference = {**reference, 'coordinates_are_offsets': False}
    stations = _source_units(stations, reference, extraction.get('rows'))

    if suffix=='.pdf':
        from .pdf_source_export import patch_pdf
        return patch_pdf(data,stations,extraction,reference),original_name,'application/pdf'

    if suffix in (".xlsx", ".xlsm") or data.startswith(b"PK") and suffix in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook
        keep_vba = suffix == ".xlsm"
        wb = load_workbook(io.BytesIO(data), keep_vba=keep_vba)
        if not locator.startswith("sheet:"):
            raise ValueError("Excel 来源表 locator 无效")
        sheet_name = locator.split(":", 1)[1].split(":header", 1)[0]
        if sheet_name not in wb.sheetnames:
            raise ValueError("Excel 来源工作表不存在")
        ws = wb[sheet_name]
        values = [[cell.value for cell in row] for row in ws.iter_rows()]
        _patch_rows(values, extraction, stations, numeric=True)
        old_rows = extraction.get('rows') or []
        extra = max(0, len(stations) - len(old_rows))
        if extra:
            last = int(old_rows[-1]['source_row'])
            ws.insert_rows(last + 1, extra)
            for r in range(last + 1, last + extra + 1):
                ws.row_dimensions[r].height = ws.row_dimensions[last].height
                for c in range(1, ws.max_column + 1):
                    ws.cell(r,c)._style = copy(ws.cell(last,c)._style)
        for r, row in enumerate(values, 1):
            for c, value in enumerate(row, 1):
                if ws.cell(r,c).value != value:ws.cell(r, c).value = value
        out = io.BytesIO(); wb.save(out)
        return out.getvalue(), original_name, (
            "application/vnd.ms-excel.sheet.macroEnabled.12" if keep_vba
            else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    if suffix == ".docx" or (data.startswith(b"PK") and b"word/" in data[:10000]):
        from docx import Document
        document = Document(io.BytesIO(data))
        if not locator.startswith("table:"):
            raise ValueError("Word 来源表 locator 无效")
        from .paged_surveys import physical_rows
        groups = {}
        for index, row in physical_rows(extraction):
            target = row.get('source_locator', locator)
            match = re.fullmatch(r'table:(\d+)(?::header:\d+)?', target)
            if not match:
                raise ValueError("Word 来源表 locator 无效")
            table_index = int(match[1]) - 1
            if table_index < 0 or table_index >= len(document.tables):
                raise ValueError("Word 来源表不存在")
            sources, replacements = groups.setdefault(table_index, ([], []))
            sources.append(row)
            if index < len(stations):
                replacements.append(stations[index])
        if not groups:
            raise ValueError("来源提取表没有可回写的字段映射")
        groups[max(groups)][1].extend(stations[len(extraction['rows']):])
        for table_index, (sources, replacements) in groups.items():
            segment = {**extraction, 'rows':sources, 'mapping':sources[0].get('source_mapping', extraction['mapping'])}
            table = document.tables[table_index]
            values = [[cell.text for cell in row.cells] for row in table.rows]
            _patch_rows(values, segment, replacements)
            old_rows = sources
            extra = max(0, len(replacements) - len(old_rows))
            if extra:
                anchor = table.rows[int(old_rows[-1]['source_row']) - 1]._tr
                for _ in range(extra):
                    clone=deepcopy(anchor);anchor.addnext(clone);anchor=clone
            for r, row in enumerate(values):
                cells = table.rows[r].cells
                for c, value in enumerate(row):
                    if c < len(cells) and cells[c].text != str(value):
                        # Keep cell borders, paragraph properties and first-run
                        # font formatting instead of replacing the whole cell.
                        paragraphs = cells[c].paragraphs
                        first = paragraphs[0]
                        runs = first.runs
                        if runs:runs[0].text=str(value)
                        else:first.add_run(str(value))
                        for run in first.runs[1:]:run.text=''
                        for paragraph in paragraphs[1:]:
                            for run in paragraph.runs:run.text=''
        out = io.BytesIO(); document.save(out)
        return out.getvalue(), original_name, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    if suffix in (".csv", ".tsv", ".txt", ".asc", ".dat", ".mwd", ".survey", ""):
        text, encoding = decode(data)
        newline = "\r\n" if "\r\n" in text else "\n"
        raw_lines = text.splitlines()
        # Detect from the mapped table rather than the suffix: field exports
        # commonly use semicolons in .csv or tabs in .txt. Notes outside the
        # table must not influence the dialect used for newly inserted rows.
        header_index = int((extraction.get('rows') or [{}])[0].get('source_row', 1)) - 1
        sample = raw_lines[header_index] if 0 <= header_index < len(raw_lines) else ''
        minimum_columns=max(int(v) for v in extraction['mapping'].values())+1
        delimiter = next((d for d in ('\t', ',', ';') if d in sample and len(next(csv.reader([sample],delimiter=d)))>=minimum_columns), None)
        rows: list[list[str]] = []
        for line in raw_lines:
            if delimiter:
                rows.append(next(csv.reader([line], delimiter=delimiter)))
            else:
                rows.append(line.split())
        original_rows = deepcopy(rows)
        _patch_rows(rows, extraction, stations)
        old_positions=[int(r['source_row'])-1 for r in extraction.get('rows',[])]
        extra=max(0,len(stations)-len(old_positions));insert_at=old_positions[-1]+1
        output_lines: list[str] = []
        for index,row in enumerate(rows):
            original_index=index-extra if index>=insert_at+extra else index
            if (index<insert_at or index>=insert_at+extra) and original_index<len(original_rows) and row==original_rows[original_index]:
                output_lines.append(raw_lines[original_index]);continue
            if delimiter:
                stream = io.StringIO(); csv.writer(stream, delimiter=delimiter, lineterminator="").writerow(row)
                output_lines.append(stream.getvalue())
            else:
                # Retain each existing whitespace delimiter, including leading
                # indentation, when the field count is unchanged.
                original_line=raw_lines[original_index] if index<insert_at or index>=insert_at+extra else ''
                parts=re.split(r'(\s+)',original_line)
                slots=[i for i,v in enumerate(parts) if v and not v.isspace()]
                if len(slots)==len(row):
                    for slot,value in zip(slots,row):parts[slot]=str(value)
                    output_lines.append(''.join(parts))
                else:output_lines.append("  ".join(row))
        return (newline.join(output_lines) + (newline if text.endswith(("\n", "\r")) else "")).encode(encoding), original_name, "text/plain; charset=" + encoding

    raise ValueError("该来源格式尚无可靠的轨迹表回写器，原件已保留")
