"""WITSML/DDRS drill reports: declared identities, report fields and optional surveys.

This is a structural reader for legacy 1series reports, not a claim that the
komle 1.4.1/2.0 schemas validate the NPD 1.4.0.0 profile. Original bytes remain
in the file registry; only allowlisted business fields enter cleaned datasets.
"""
from __future__ import annotations
import hashlib,json,math,re
from copy import deepcopy
from xml.etree import ElementTree as ET
from .witsml_pds import _local as _xml_local,_number

def _local(tag):
 return _xml_local(tag) if isinstance(tag,str) else ''

NAMESPACE='http://www.witsml.org/schemas/1series'
MISSING={-999.99,-999.25,-9999.,-999.}
LABELS={'well':'井','wellbore':'井眼','report_no':'报告编号','observed_at':'报告时间',
 'from_time':'开始时间','to_time':'结束时间','spud_date':'开钻日期','completion_date':'完钻日期',
 'operator_name':'施工单位','source_operator':'运营方','rig_name':'钻机名称','md':'井深（m）',
 'design_depth_m':'设计井深（m）','kickoff_md':'造斜点井深（m）',
 'kelly_bushing_elevation_m':'补心海拔（m）','wellhead_elevation_m':'井口海拔（m）',
 'water_depth_m':'水深（m）','rop':'机械钻速（m/h）','summary_24h':'当日作业摘要',
 'forecast_24h':'次日作业计划','phase':'作业阶段','activity_code':'作业类型',
 'activity_state':'作业状态','remark':'说明'}

def _text(node,path):
 for key in path.split('/'):
  node=next((e for e in node if _local(e.tag)==key.lower()),None) if node is not None else None
  if node is None:return ''
 return (node.text or '').strip()

def _name(value):
 value=re.sub(r'^NO\s+','',value.strip(),flags=re.I)
 if any(c in value for c in '<>'):raise ValueError('井名或井眼名包含非法标记，请核对原件')
 return value

def _safe_root(data):
 if not data or len(data)>256*1024*1024:raise ValueError('XML原文为空或超过256MiB')
 if re.search(br'<!\s*(?:DOCTYPE|ENTITY)\b',data,re.I):raise ValueError('XML禁止包含DOCTYPE或ENTITY')
 return ET.fromstring(data)

def inspect_report(data):
 root=_safe_root(data)
 if root.tag.split('}',1)[0].lstrip('{')!=NAMESPACE:return None
 reports=[root] if _local(root.tag)=='drillreport' else [n for n in root if _local(n.tag)=='drillreport']
 if not reports:return None
 version=root.get('version') or 'UNKNOWN';summary=[];activities=[];tables=[];issues=[];warnings=[];excluded=[];blocks=[]
 def numeric(node,path,locator,*,angle=False):
  parent=node
  for key in path.split('/'):
   parent=next((e for e in parent if _local(e.tag)==key.lower()),None) if parent is not None else None
  if parent is None or not (parent.text or '').strip():return None
  raw=parent.text.strip()
  try:
   value=float(raw)
   if value in MISSING or not math.isfinite(value):raise ValueError('缺失值或非有限数')
   value=_number(parent,angle=angle)
   if not angle and value<0 and path.split('/')[-1].lower() not in ('elevkelly','wellheadelevation'):raise ValueError('深度或速率为负数')
   return value
  except (ValueError,TypeError) as error:
   issues.append({'locator':locator,'field':path,'raw_value':raw,'reason':str(error)})
   return None
 for index,report in enumerate(reports,1):
  loc=f'xml:drillReport:{index}';well=_name(_text(report,'nameWell'));bore=_name(_text(report,'nameWellbore'))
  if not well or not bore:warnings.append({'code':'MISSING_ENGINEERING_IDENTITY','message':'日报缺少明确的井名或井眼名，请人工核对关联'})
  record={'well':well,'wellbore':bore}
  for key,path in {'report_no':'statusInfo/reportNo','observed_at':'statusInfo/dTim','from_time':'dTimStart','to_time':'dTimEnd','spud_date':'wellboreInfo/dTimSpud','completion_date':'wellboreInfo/dateDrillComplete','operator_name':'wellboreInfo/drillContractor','source_operator':'wellboreInfo/operator','rig_name':'wellboreInfo/rigAlias/name','summary_24h':'statusInfo/sum24Hr','forecast_24h':'statusInfo/forecast24Hr'}.items():
   value=_text(report,path)
   if value and value.lower() not in ('none','null','n/a'):record[key]=value
  for key,path in {'md':'statusInfo/md','design_depth_m':'statusInfo/mdPlanned','kickoff_md':'statusInfo/mdKickoff','kelly_bushing_elevation_m':'statusInfo/elevKelly','wellhead_elevation_m':'statusInfo/wellheadElevation','water_depth_m':'statusInfo/waterDepth'}.items():
   value=numeric(report,path,loc)
   if value is not None:record[key]=value
  rate=_text(report,'statusInfo/ropCurrent')
  if rate:
   try:
    value=float(rate);node=next(e for p in report if _local(p.tag)=='statusinfo' for e in p if _local(e.tag)=='ropcurrent');unit=node.get('uom','m/h').lower()
    if value in MISSING or not math.isfinite(value) or value<0:raise ValueError('缺失值或无效钻速')
    if unit=='ft/h':value*=.3048
    elif unit!='m/h':raise ValueError('不支持的钻速单位：'+unit)
    record['rop']=value
   except (ValueError,StopIteration) as error:issues.append({'locator':loc,'field':'statusInfo/ropCurrent','raw_value':rate,'reason':str(error)})
  summary.append(record)
  for number,node in enumerate((n for n in report if _local(n.tag)=='activity'),1):
   row={'well':well,'wellbore':bore}
   for key,path in {'from_time':'dTimStart','to_time':'dTimEnd','phase':'phase','activity_code':'proprietaryCode','activity_state':'state','remark':'comments'}.items():
    value=_text(node,path)
    if value:row[key]=value
   value=numeric(node,'md',f'{loc}:activity:{number}')
   if value is not None:row['md']=value
   activities.append(row)
  stations=[]
  for number,node in enumerate((n for n in report if _local(n.tag)=='surveystation'),1):
   row={'source_row':number}
   for key,path in {'md':'md','inclination':'incl','azimuth':'azi','tvd':'tvd'}.items():
    value=numeric(node,path,f'{loc}:survey:{number}',angle=key in ('inclination','azimuth'))
    if value is not None:row[key]=value
   when=_text(node,'dTim')
   if when:row['observed_at']=when
   if {'md','inclination','azimuth'}<=row.keys() and 0<=row['inclination']<=180 and 0<=row['azimuth']<=360:stations.append(row)
   else:issues.append({'locator':f'{loc}:survey:{number}','reason':'测点缺少有效井深、井斜或方位，已隔离'})
  stations.sort(key=lambda row:row['md'])
  if stations:
   if len({s['md'] for s in stations})!=len(stations):raise ValueError('同一日报的测点井深重复，请人工核对')
   locator=loc+':survey';reference={'length_unit':'m','angle_unit':'deg','well_name':well,'wellbore_name':bore,'witsml_version':version,'origin_md':stations[0]['md'],'reference_status':'NEEDS_MD0_HISTORY' if stations[0]['md']>0 else 'NEEDS_COORDINATE_REFERENCE'}
   tables.append({'locator':locator,'headers':['md','inclination','azimuth','tvd'],'rows':stations,'mapping':{'md':0,'inclination':1,'azimuth':2,'tvd':3},'reference':reference,'kind':'ACTUAL','label':bore+' · 日报测斜记录'})
   blocks.append({'locator':locator,'title':'日报测斜记录','type':'TABLE','semantic_type':'SURVEY_STATIONS','trajectory_kind':'ACTUAL','header_rows':1,'rows':[['井深（m）','井斜（°）','方位（°）','垂深（m）']]+[[r.get(k) for k in ('md','inclination','azimuth','tvd')] for r in stations]})
  for parent in report.iter():
   for n in parent:
    if any(part in _local(n.tag) for part in ('csg','casing','tubular')):excluded.append(loc+':'+_local(n.tag))
 def block(key,title,rows):
  if not rows:return
  keys=[k for k in LABELS if any(k in r for r in rows)]
  blocks.append({'locator':'xml:'+key,'title':title,'type':'TABLE','semantic_type':key.upper(),'header_rows':1,'rows':[[LABELS[k] for k in keys]]+[[r.get(k,'') for k in keys] for r in rows]})
 block('drilling_reports','钻井报表',summary);block('drilling_activities','作业记录',activities)
 common={}
 for key in ('well','wellbore','operator_name','kelly_bushing_elevation_m','wellhead_elevation_m'):
  values={r[key] for r in summary if r.get(key) not in ('',None)}
  if len(values)==1:common[key]=next(iter(values))
 engineering={k:common.get(k,'') for k in ('well','wellbore')};engineering.update(document_role='PRODUCTION_DATA',trajectory_kind='ACTUAL' if tables else '',phase='ACTUAL' if tables else '',multi_well=len({r['well'] for r in summary})>1,covered_wellbores=list(dict.fromkeys(r['wellbore'] for r in summary if r['wellbore'])))
 metadata={'witsml_schema_version':version,'witsml_validator':'XML结构与业务字段校验','structured_engineering':engineering,'witsml_business':{'basic':common,'drilling_reports':summary,'drilling_activities':activities},'witsml_cleaning':{'issues':issues,'excluded_locators':excluded,'original_preserved':True}}
 doc={'parser_version':'witsml-drill-report-2026.11.29.1','format':'witsml-report','status':'PARTIAL' if warnings else 'PARSED','source_sha256':hashlib.sha256(data).hexdigest(),'metadata':metadata,'blocks':blocks,'warnings':warnings}
 doc['content_sha256']=hashlib.sha256(json.dumps(doc,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
 return doc,tables

def patch_report_survey(data,stations,locator):
 """Restore selected surveyStation values in the retained report and source units."""
 from lxml import etree as XML
 _safe_root(data)
 match=re.fullmatch(r'xml:drillReport:(\d+):survey',locator)
 if not match:raise ValueError('日报测斜表定位不正确')
 root=XML.fromstring(data,XML.XMLParser(resolve_entities=False,no_network=True,remove_blank_text=False))
 reports=[root] if _local(root.tag)=='drillreport' else [n for n in root if _local(n.tag)=='drillreport']
 index=int(match[1])-1
 if not 0<=index<len(reports):raise ValueError('来源日报不存在')
 report=reports[index];old=[n for n in report if _local(n.tag)=='surveystation']
 if not old:raise ValueError('原日报没有测斜记录，不能把作业记录伪装成轨迹')
 templates={_number(n.find('{*}md')):n for n in old};at=list(report).index(old[0])
 for n in old:report.remove(n)
 for i,row in enumerate(stations):
  if not all(math.isfinite(float(row[k])) for k in ('md','inclination','azimuth')) or row['md']<0 or not 0<=row['inclination']<=180 or not 0<=row['azimuth']<=360:raise ValueError('恢复测点的井深或角度无效')
  node=deepcopy(templates.get(float(row['md']),old[min(i,len(old)-1)]))
  for key,tag in {'md':'md','inclination':'incl','azimuth':'azi','tvd':'tvd'}.items():
   if row.get(key) is None:continue
   value=float(row[key])
   if not math.isfinite(value):raise ValueError('恢复测点含非有限数')
   child=next((e for e in node if _local(e.tag)==tag),None)
   if child is None:
    if key=='tvd':continue
    child=XML.SubElement(node,'{'+NAMESPACE+'}'+tag,uom='dega' if key in ('inclination','azimuth') else 'm')
   unit=child.get('uom','m').lower()
   if key in ('inclination','azimuth'):
    if unit=='rad':value=math.radians(value)
    elif unit not in ('deg','dega','degree','degrees'):raise ValueError('无法恢复原角度单位：'+unit)
   elif unit in ('ft','feet'):value/=.3048
   elif unit=='ftus':value/=1200/3937
   elif unit not in ('m','meter','meters'):raise ValueError('无法恢复原深度单位：'+unit)
   child.text=format(value,'.15g')
  report.insert(at+i,node)
 output=XML.tostring(root,encoding='UTF-8',xml_declaration=data.lstrip().startswith(b'<?xml'))
 restored=inspect_report(output)
 if restored is None or not any(t['locator']==locator and len(t['rows'])==len(stations) for t in restored[1]):raise ValueError('恢复后的日报结构或测点行数校验失败')
 return output
