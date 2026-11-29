"""修复后重跑21份原件；保留此前核查证据，不连接业务数据库。"""
import hashlib
import json
import sys
import time
import tempfile
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'algorithm-server'))
from app.adapters.source_documents import inspect_document,clean_rows

DOCS=Path(__file__).resolve().parent
BASE=DOCS/'逐文件核查证据'
OUT=DOCS/'修复回归证据'


def run():
    OUT.mkdir(exist_ok=True);records=[];errors=[]
    for item in json.loads((BASE/'输入清单.json').read_text()):
        n=item['number'];path=Path(item['source']);print(f'{n:02d} 开始 {path.name}',flush=True)
        sha=hashlib.sha256(path.read_bytes()).hexdigest();started=time.perf_counter()
        result=inspect_document(path);elapsed=time.perf_counter()-started
        basic=result['metadata']['engineering_tables']['basic'];tables=result['metadata']['engineering_tables'];eng=result['engineering']
        checks=[]
        def check(name,value):
            checks.append({'检查':name,'通过':bool(value)})
            if not value:errors.append(f'{n:02d} '+name)
        check('原件字节未改变',sha==hashlib.sha256(path.read_bytes()).hexdigest())
        check('解析未抛异常',not any(x['code']=='PARSE_ERROR' for x in result['diagnostics']))
        check('采用新版业务读取器',result['metadata'].get('business_parser_version')=='source-business-2026.11.29.3')
        check('没有保留套管业务表',not any(b.get('semantic_type')=='CASING' for b in result['document']['blocks']))
        check('井实体基础资料有实际候选',bool(result['metadata']['entity_basic']['values'].get('WELL')))
        if n in (2,3,4,5,6,7,8,9,13,14):
            ref=result['trajectories'][0]['reference']
            check('原Surface井口和偏移原点分别保存',all(key in ref for key in ('source_offset_origin_north','source_offset_origin_east','wellhead_north','wellhead_east')) and basic.get('north')==ref.get('wellhead_north'))
            check('井底坐标和井深已映射',all(key in basic for key in ('well_bottom_north','well_bottom_east','actual_depth_m' if n==14 else 'design_depth_m')))
            check('测斜工具和记录已拆开',any(b.get('semantic_type')=='TOOL_PROGRAM' and all(r.get('tool_name') and r.get('survey') for r in b.get('records',[])) for b in result['document']['blocks']))
            if n!=14:check('设计数据不写实际井深或实际测量','actual_depth_m' not in basic and not result['metadata']['business_measurements']['records'])
            if n in (2,3,4,5,6,7,8,9):check('参考点没有成为父井眼',not eng.get('parent_wellbore'))
        if n in (1,11,12):check('地磁候选映射磁偏角',basic.get('magnetic_declination') is not None)
        if n in (1,11):check('正式靶区候选保留原靶面和地理字段',all(all(k in target for k in ('dip_angle','dip_direction','geographic_coordinates')) for target in tables['targets']))
        if n==14:check('工具说明未覆盖地图投影','Zone 31N' in result['metadata'].get('projection_zone',''))
        if n==15:
            trajectories=result['trajectories'];bores={t['reference'].get('wellbore_name') for t in trajectories}
            check('三个井眼独立解析',bores=={'F-1','F-1 A','F-1 B'} and len(trajectories)==6)
            check('封面复合井名未创建工程井',eng.get('well')=='F-1' and eng.get('wellbore')=='')
            check('每个井眼保存2.45sigma来源误差',all(t['reference'].get('source_position_uncertainty') and t['reference']['source_position_uncertainty'][0]['sigma_level']==2.45 for t in trajectories))
            point=next((p for t in trajectories if t['reference'].get('wellbore_name')=='F-1 B' for p in t['rows'] if p.get('source_page')==150 and p['md']==198.5),{})
            check('小数逗号和千位空格正确',point.get('north')==6478566.69 and point.get('east')==435046.49)
        if n in (16,19):
            check('提前完钻变更设计3379m只作计划深度',basic.get('design_depth_m')==3379 and 'actual_depth_m' not in basic)
            check('变更设计依据同时保留申请和建设部署依据','提前完钻' in basic.get('design_basis','') and '部署方案' in basic.get('design_basis',''))
        if n==17:
            check('不把二维设计曲线混入实测',len(result['metadata']['business_measurements']['records'])==386 and not any(r['locator']=='sheet:Sheet1' for r in result['metadata']['business_measurements']['records']))
        if n==18:
            check('设计六组与实际三靶分开',len(tables['targets'])==6 and len(tables['target_points'])==3)
            check('提前完钻几何值归入井底资料',basic.get('actual_tvd_m')==2434.9 and basic.get('well_bottom_north')==4183170.135 and basic.get('well_bottom_east')==19443791.87)
            check('原文两次E靶名保留待人工确认',[p['name'] for p in tables['targets']][-2:]==['靶点E','靶点E'])
            check('横纵上下偏差及方向完整',all(all(key in p for key in ('lateral_offset','longitudinal_offset','vertical_offset','lateral_direction','longitudinal_direction','vertical_direction')) for p in tables['target_points']))
            with tempfile.TemporaryDirectory(prefix='source-upload-') as temporary:
                uploaded=Path(temporary)/'random-source.doc';uploaded.write_bytes(path.read_bytes())
                upload_result=inspect_document(uploaded,original_name=path.name)
                check('HTTP临时路径不参与工程身份',upload_result['engineering']['directory_well']=='')
                check('HTTP上传井组与井各自正确',upload_result['engineering']['well']=='米41-37YH3' and upload_result['engineering']['field']=='米41-37')
                upload_folder=OUT/'18';upload_folder.mkdir(exist_ok=True)
                (upload_folder/'HTTP上传上下文解析输出.json').write_text(json.dumps(upload_result,ensure_ascii=False,indent=2,default=str))
        if n in (20,21):
            check('设计深度未作实际深度',basic.get('design_depth_m')==4241 and 'actual_depth_m' not in result['metadata']['entity_basic']['values']['WELL'])
            check('三种高程值各自正确',basic.get('elevation')==1135.927 and basic.get('kelly_bushing_elevation_m')==1145.527 and basic.get('kelly_height')==9.6)
            check('磁偏角保留角分',abs(basic.get('magnetic_declination',0)+3+41/60)<1e-8)
            check('目的层及钻井目的有明确表格值',basic.get('formation')=='8#煤' and basic.get('drilling_purpose','').startswith('探索深层'))
            check('井型两条路径统一',basic.get('well_type')==result['metadata']['entity_basic']['values']['WELL'].get('well_type')=='定向井')
        folder=OUT/f'{n:02d}';folder.mkdir(exist_ok=True)
        (folder/'修复后解析输出.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str))
        cleaned=[]
        for t in result['trajectories']:
            rows,issues=clean_rows(t['rows']);cleaned.append({'locator':t['locator'],'before':len(t['rows']),'after':len(rows),'issues':issues})
        old=json.loads((BASE/f'{n:02d}/当前解析器完整输出.json').read_text())
        record={'number':n,'source':str(path),'sha256':sha,'seconds':elapsed,'status':result['status'],'checks':checks,
                'before':{k:len(old['metadata']['engineering_tables'].get(k,[])) for k in ('targets','design_nodes','design_details','survey','target_points')},
                'after':{k:len(tables.get(k,[])) for k in ('targets','design_nodes','design_details','survey','target_points')},
                'trajectory_extractions':[{'locator':t['locator'],'count':len(t['rows']),'wellbore':t['reference'].get('wellbore_name')} for t in result['trajectories']],
                'cleaning':cleaned}
        records.append(record);print(f'{n:02d} 完成 {elapsed:.3f}s 检查{len(checks)}项',flush=True)
    summary={'executed_at':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),'scope':'21份原件离线重解析，未写业务数据库',
             'errors':errors,'files':records,'checks':sum(len(r['checks']) for r in records),'result':'PASS' if not errors else 'FAIL'}
    (OUT/'21份原件回归结果.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    print(json.dumps({k:v for k,v in summary.items() if k!='files'},ensure_ascii=False,indent=2))
    if errors:raise SystemExit(1)


if __name__=='__main__':run()
