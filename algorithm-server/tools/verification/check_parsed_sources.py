"""Check engineering values against their source cells without importing business data."""
import argparse
import json
import math
from pathlib import Path

GROUPS=('formations','bha_runs','stabilizers','motors','bits','drilling_time','mud_performance','drilling_logs')


def number(value):
    try:
        value=float(str(value).strip())
        return value if math.isfinite(value) else None
    except (ValueError,TypeError):return None


def numeric_columns(group, rows):
    first=''.join(str(v) for v in rows[0]).replace(' ','').replace('\n','')
    if group=='drilling_time':
        return ({'md':0,'tvd':1,'lag_md':2,'wob':4,'rpm':5,'standpipe_pressure':6,'total_pump_speed':7,'pump_strokes':8,'flow_rate':9,'torque':10,'bit_diameter_mm':11,'hook_load':12,'rop':13}
                if '迟到井深' in first else {'md':0,'drilling_time':3,'wob':4,'rpm':5,'flow_rate':6,'standpipe_pressure':7,'mud_density':8,'funnel_viscosity_s':9,'rheology_3rpm':10,'rheology_300rpm':11,'rheology_600rpm':12})
    if group=='formations':
        if '设计底界' in first:return dict(design_base_md=7,design_thickness_m=8,base_md=9,thickness_m=10,completion_base_tvd=11,completion_vertical_thickness_m=12)
        if '设计分层' in first or len(rows[0])==9:return dict(design_base_tvd=4,design_vertical_thickness_m=5)
        if '设计地层' in first:return dict(design_base_md=4,design_thickness_m=5)
        if '层厚' in first:
            base=next(i for i,v in enumerate(rows[0]) if '底界' in str(v));thick=next(i for i,v in enumerate(rows[0]) if '层厚' in str(v))
            return dict(design_base_md=base,base_md=base+2 if thick-base>=4 else base+1,design_thickness_m=thick,thickness_m=thick+1)
    if group=='mud_performance':
        if '取样日期' in first and '取样地点' in first:return dict(sample_md=1,temperature_c=4,mud_density=5,funnel_viscosity_s=6,sand_content_pct=7,ph=8,rheology_3rpm=11,rheology_300rpm=15,rheology_600rpm=16,fluid_loss_ml=17,filter_cake_mm=18)
        if '取样日期' in first:return dict(sample_md=1,temperature_c=2,mud_density=3,funnel_viscosity_s=4,sand_content_pct=5,ph=6,rheology_3rpm=12,rheology_300rpm=13,rheology_600rpm=14,fluid_loss_ml=9,filter_cake_mm=10)
        if first.startswith('时间'):return dict(sample_md=1,mud_density=4,funnel_viscosity_s=6,ph=14)
    if group=='bits':
        if '钻头类别' in first:return dict(diameter_mm=1,from_md=5,to_md=6,footage_m=8,rop=9,total_hours=10,drilling_hours=11,trip_hours=12,reaming_hours=13,runs=14)
        if '喷嘴直径' in first:return dict(diameter_mm=1,from_md=11,to_md=12,footage_m=14,rop=15,total_hours=16,drilling_hours=17,trip_hours=18,reaming_hours=19)
        if '钻头序号' in first:return dict(diameter_mm=2,from_md=4,to_md=5,drilling_hours=6,footage_m=7,rop=8)
    return {}


def audit(parsed):
    blocks={b['locator']:b for b in parsed['document']['blocks']}
    tables=parsed['metadata']['engineering_tables'];issues=[];compared=0;located=0;row_coverage=[];trajectory_compared=0;basic_compared=0
    for group in GROUPS:
        for row in tables.get(group,[]):
            locator=row.get('source_locator');index=row.get('source_row')
            block=blocks.get(locator)
            if not block or not isinstance(index,int) or not 1<=index<=len(block.get('rows',[])):
                issues.append({'group':group,'locator':locator,'row':index,'reason':'来源定位缺失或越界'});continue
            located+=1;cells=block['rows'][index-1]
            for field,column in numeric_columns(group,block['rows']).items():
                if field not in row or not isinstance(row[field],(float,int)) or column>=len(cells):continue
                raw=number(cells[column])
                if raw is None:continue
                compared+=1
                if abs(raw-row[field])>1e-8:issues.append({'group':group,'locator':locator,'row':index,'field':field,'source':raw,'parsed':row[field]})
    for group in ('drilling_time','formations','bits'):
        locators={r.get('source_locator') for r in tables.get(group,[])}
        for locator in locators:
            block=blocks[locator];mapping=numeric_columns(group,block['rows'])
            identity=next((k for k in ('md','base_md','design_base_md','design_base_tvd','to_md') if k in mapping),None)
            if identity is None:continue
            col=mapping[identity]
            expected={i for i,row in enumerate(block['rows'],1) if col<len(row) and number(row[col]) is not None}
            actual={r['source_row'] for r in tables[group] if r.get('source_locator')==locator}
            missing=sorted(expected-actual)
            row_coverage.append({'group':group,'locator':locator,'numeric_source_rows':len(expected),'extracted_rows':len(actual),'missing_rows':missing})
            if missing:issues.append({'group':group,'locator':locator,'reason':'原表含有效身份值但未提取','rows':missing})
    # Compare trajectory cells independently of the business-table row counts.
    for trajectory in parsed.get('trajectories',[]):
        units=trajectory.get('reference',{}).get('source_units',{})
        for row in trajectory.get('rows',[]):
            cells=row.get('raw_cells',[])
            for field,column in trajectory.get('mapping',{}).items():
                unit=str(units.get(field,'')).strip().lower()
                if unit not in ('','m','米','deg','°','度','deg/30m','°/30m','度/30米'):continue
                if column>=len(cells) or not isinstance(row.get(field),(float,int)):continue
                raw=number(cells[column])
                if raw is None:continue
                trajectory_compared+=1
                difference=abs(raw-row[field])
                if field in ('azimuth','closure_azimuth'):difference=abs((raw-row[field]+180)%360-180)
                if difference>1e-8:issues.append({'group':'trajectory','locator':trajectory['locator'],'row':row.get('source_row'),'field':field,'source':raw,'parsed':row[field]})
    for evidence in parsed['metadata'].get('subject_basic_form',{}).get('evidence',[]):
        if evidence.get('field') not in tables['basic'] or '靶' in evidence.get('label',''):continue
        if evidence.get('coordinate_group') not in (None,'井口坐标'):continue
        raw=number(evidence.get('raw_value'));actual=tables['basic'][evidence['field']]
        if raw is None or not isinstance(actual,(float,int)):continue
        basic_compared+=1
        if abs(raw-actual)>1e-8:issues.append({'group':'basic','locator':evidence['locator'],'row':evidence['source_row'],'field':evidence['field'],'source':raw,'parsed':actual})
    return {'name':parsed['name'],'sha256':parsed['sha256'],'status':parsed['status'],
        'counts':{k:len(v) for k,v in tables.items() if isinstance(v,list)},
        'located_engineering_rows':located,'numeric_cells_compared':compared,'trajectory_numeric_cells_compared':trajectory_compared,'basic_numeric_cells_compared':basic_compared,'row_coverage':row_coverage,'comparison_issues':issues,
        'diagnostics':parsed.get('diagnostics',[]),
        'unit_issue_count':len(parsed['metadata'].get('engineering_unit_issues',[])),
        'unmapped_tables':[r for r in parsed['metadata'].get('engineering_table_coverage',[]) if r['status']=='REVIEW_REQUIRED']}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('parsed_directory',type=Path);parser.add_argument('output',type=Path);args=parser.parse_args()
    results=[audit(json.loads(path.read_text())) for path in sorted(args.parsed_directory.glob('*.parsed.json'))]
    output={'files':len(results),'numeric_cells_compared':sum(r['numeric_cells_compared'] for r in results),'trajectory_numeric_cells_compared':sum(r['trajectory_numeric_cells_compared'] for r in results),'basic_numeric_cells_compared':sum(r['basic_numeric_cells_compared'] for r in results),'located_engineering_rows':sum(r['located_engineering_rows'] for r in results),'comparison_issues':sum(len(r['comparison_issues']) for r in results),'results':results}
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(output,ensure_ascii=False,indent=2))
    print(json.dumps({k:v for k,v in output.items() if k!='results'},ensure_ascii=False))
    if output['comparison_issues']:raise SystemExit(1)


if __name__=='__main__':main()
