"""Resolve engineering units from labelled source declarations, never UI defaults."""
import re
from functools import lru_cache
from app.shared.engineering_units import header_unit, normalized_unit, convert_between

# Engineering appendix units are the shared engineeringTableSchema contract.
FIELDS={
 'wob':('force','kN',('钻压',)), 'rpm':('rotation','r/min',('转速','转盘转速','转数')),
 'flow_rate':('flow','L/s',('排量','流量')), 'standpipe_pressure':('pressure','MPa',('立管压力','立压','泵压')),
 'mud_density':('density','g/cm3',('泥浆密度','钻井液密度','密度')),
 'funnel_viscosity_s':('time','s',('漏斗粘度','漏斗黏度')),
 'rop':('speed','m/h',('机械钻速','钻速')), 'torque':('torque','N.m',('扭矩',)),
 'hook_load':('force','kN',('大钩负荷','大勾负荷')),
 'drilling_time':('durationPerLength','min/m',('钻时',)),
 'md':('length','m',('标准井深','测深','井深')),
 'tvd':('length','m',('垂直井深','垂直深度','垂深')),
 'lag_md':('length','m',('迟到井深',)),
 'bit_diameter_mm':('length','mm',('钻头直径',)),
}

def compact(value):return re.sub(r'\s+','',str(value or ''))

def convert(value,field,unit):
 dim,target,_=FIELDS[field]
 if dim=='durationPerLength':
  scales={'min/m':1.,'s/m':1/60,'秒/m':1/60,'min/ft':1/.3048,'s/ft':1/60/.3048}
  return float(value)*scales[normalized_unit(unit)]
 return convert_between(value,dim,unit,target)

@lru_cache(maxsize=8192)
def declaration(label,field):
 """Accept a known field followed by an explicit unit, including split headers."""
 text=compact(label)
 for alias in sorted(FIELDS[field][2],key=len,reverse=True):
  if not text.startswith(alias):continue
  suffix=text[len(alias):].strip('（）()[]:：')
  unit=header_unit(text) or suffix
  if unit and re.search(r'[a-zA-Z°³²秒分米牛吨]',unit):return unit
 return ''

def declarations(document):
 from .document_structure import expanded_table_rows
 evidence=[]
 for block in document.get('blocks',[]):
  if block.get('type')!='TABLE' or block.get('template'):continue
  rows=expanded_table_rows(block,horizontal=True)
  for ri,row in enumerate(rows):
   for ci,cell in enumerate(row):
    if not cell or isinstance(cell,(int,float)) or len(str(cell))>100 or re.fullmatch(r'[\d.\s+—～~－-]+',str(cell)):continue
    for field in FIELDS:
     unit=declaration(str(cell),field)
     if not unit and compact(cell) in FIELDS[field][2] and ri+1<len(rows) and ci<len(rows[ri+1]):
      next_value=compact(rows[ri+1][ci])
      # The row below a parent heading may be another field (liner diameter,
      # pump strokes), not its unit. Only a unit-only cell can supplement it.
      candidate=next_value.strip('（）()[]')
      try:convert(1,field,candidate)
      except (ValueError,KeyError):candidate=''
      if candidate:unit=candidate
     if unit:
      item={'field':field,'unit':unit,'locator':block.get('locator'),'source_row':ri+1,'source_column':ci+1,'label':str(cell)}
      if item not in evidence:evidence.append(item)
 return evidence

def resolve(evidence,field,locator=None,column=None):
 candidates=[e for e in evidence if e.get('field')==field]
 local=[e for e in candidates if not e.get('file_id') and e.get('locator')==locator]
 direct=[e for e in local if column is not None and e.get('source_column')==column+1]
 if direct:local=direct
 for choices in (local,[e for e in candidates if not e.get('file_id')],candidates):
  valid=[]
  for e in choices:
   try:factor=convert(1,field,e['unit'])
   except (ValueError,KeyError):continue
   valid.append((factor,e))
  if valid:
   if len({round(f,10) for f,e in valid})!=1:return None
   return valid[0][1]
 return None

def apply_units(tables,document,external=()):
 evidence=declarations(document)+list(external or [])
 for group in ('drilling_time','drilling_logs','mud_performance'):
  for row in tables.get(group,[]):
   locator=row.get('source_locator')
   for field in FIELDS:
    if field not in row and field not in row.get('source_values',{}):continue
    column=row.get('_source_columns',{}).get(field)
    chosen=resolve(evidence,field,locator,column)
    if chosen is None:continue
    invalid=[]
    for e in evidence:
     if e.get('field')!=field or e.get('file_id') or e.get('locator')!=locator or (column is not None and e.get('source_column')!=column+1):continue
     try:convert(1,field,e['unit'])
     except (ValueError,KeyError):invalid.append(e['unit'])
    # Existing quarantines carry the raw scalar; resolve it only with evidence.
    raw=row.get(field)
    if raw is None:
     text=str(row.get('source_values',{}).get(field,''))
     match=re.fullmatch(r'([+-]?\d+(?:\.\d+)?)\s*(?:\[[^]]*\])?',text)
     if not match:continue
     raw=float(match[1])
    try:value=convert(raw,field,chosen['unit'])
    except (ValueError,KeyError):continue
    row[field]=value
    row.setdefault('_source_units',{})[field]=chosen['unit']
    row.setdefault('_units',{})[field]=FIELDS[field][1]
    # Locator and original declaration are enough; do not duplicate parsed values.
    row.setdefault('_unit_evidence',{})[field]={k:v for k,v in chosen.items() if k!='field'}
    old=[i for i in row.get('_unit_issues',[]) if i.get('field')==field]
    old.extend({'field':field,'unit':u} for u in set(invalid) if not any(normalized_unit(i.get('unit',''))==normalized_unit(u) for i in old))
    if old:
     row['_unit_issues']=[i for i in row.get('_unit_issues',[]) if i.get('field')!=field]
     row.setdefault('_unit_corrections',[]).extend({**i,'resolved_unit':chosen['unit']} for i in old)
     row.get('source_values',{}).pop(field,None)
 return evidence
