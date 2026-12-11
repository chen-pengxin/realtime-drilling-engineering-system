"""从当前A–G数据和本系统正式再规划响应整理原模板的27列。"""
from pathlib import Path
from collections import Counter
import json,sys,math,hashlib,base64,zlib
import numpy as np
import openpyxl
from scipy.spatial import cKDTree

SYSTEM=Path(__file__).resolve().parents[3]
DATASET=SYSTEM.parent/'构造模拟数据集'
ROOT=SYSTEM/'outputs/ag-design-report-20261211'
AE=DATASET/'代码/区块AE重构/定稿数值'
FG=ROOT/'current-fg'
SOLVES=SYSTEM/'outputs/ae-replanning-final-20261211'
TEMPLATE=Path('/Users/ermoon/Documents/临时文件/报告设计数据情况.xlsx')
sys.path.insert(0,str(DATASET/'代码/区块AE重构'))
from 轨道构造 import arc_rates,arc_geometry
from wellpath.anticollision.methods.center_distance import centerline_minimum_distance

REASONS={'增斜不足':'增斜段造斜不足','增斜超限':'增斜段造斜超限','降斜超限':'降斜段降斜超限','降斜不足':'降斜段降斜不足',
 '扭方位降斜':'扭方位段发生降斜','扭方位增斜':'扭方位段发生增斜','扭增不足':'扭增段造斜不足','扭增超限':'扭增段造斜超限','扭降超限':'扭降段降斜超限','扭降不足':'扭降段降斜不足'}

def save(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

def load(letter):
    folder=(AE if letter in 'ABCDE' else FG)/('模拟区块'+letter)
    listing=json.loads((folder/'井数据清单.json').read_text());wells=[];data={}
    for item in listing:
        w=json.loads((folder/(item['name']+'.json')).read_text());wells.append(w)
        with np.load(folder/(w['name']+'.npz')) as arrays:data[w['name']]={k:arrays[k].copy() for k in ('design','actual')}
    return wells,data

def rates(nodes):
    maxima=np.zeros(3);build=0.
    for p,q in zip(nodes,nodes[1:]):
        length=q[0]-p[0]
        maxima=np.maximum(maxima,arc_rates(p[1:3],q[1:3])*30/length)
        u,n,beta=arc_geometry(*p[1:3],*q[1:3])
        if beta<1e-10:continue
        phase=math.atan2(n[2],u[2]);angles=[0.,beta]
        angles += [phase+k*math.pi/2 for k in range(-4,5) if 0<phase+k*math.pi/2<beta]
        for angle in angles:
            t=np.cos(angle)*u+np.sin(angle)*n;dt=beta*(-np.sin(angle)*u+np.cos(angle)*n)
            si=np.linalg.norm(t[:2])
            value=math.degrees(-dt[2]/si)*30/length if si>1e-8 else math.degrees(beta)*30/length
            build=max(build,value)
    return maxima.tolist(),float(build)

def solve_columns(w,data):
    path=SOLVES/w['name']/'求解结果.json';request_path=path.with_name('求解输入.json')
    e=json.loads(path.read_text());p=json.loads(request_path.read_text());r=e['result']
    digest=hashlib.sha256(json.dumps(p,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    assert digest==e['request_sha256'],w['name']+'请求摘要'
    target=w['plan']['targets'][0];shape=target['shape'];region=p['target']
    for key in ('north','east','tvd'):
        assert math.isclose(region[key],target[key],rel_tol=0,abs_tol=1e-8),w['name']+'靶点过期'
    for key in ('inclination','azimuth'):
        assert math.isclose(p['target_'+key],target[key],rel_tol=0,abs_tol=1e-8),w['name']+'靶点姿态过期'
    if shape['type']=='盒体':
        assert region['kind']=='BOX'
        for key,value in shape['tolerances_m'].items():
            assert region['tolerance_'+key]==value,w['name']+'盒体约束过期'
    else:
        assert region['kind']=='CIRCLE' and region['radius_m']==shape['radius_m'],w['name']+'圆靶约束过期'
        dip,direction=map(math.radians,(region['dip_angle'],region['dip_direction']))
        normal=np.array([-math.sin(dip)*math.cos(direction),-math.sin(dip)*math.sin(direction),math.cos(dip)])
        source_normal=np.array(shape['plane_normal']);source_normal*=1 if source_normal[2]>=0 else -1
        assert np.allclose(normal,source_normal,rtol=0,atol=1e-8),w['name']+'圆靶平面过期'
    assert all(p[key]==6 for key in ('max_dogleg_deg_per_30m','max_inclination_rate_deg_per_30m','max_azimuth_rate_deg_per_30m'))
    assert p['minimum_sf']==1.5 and math.isclose(p['centerline_min_distance_m'],5.2159,abs_tol=1e-8)
    a=data[w['name']]['actual'];last=a[-1]
    for i,key in enumerate(('md','inclination','azimuth','north','east','tvd')):assert math.isclose(p['start_'+key],last[i],abs_tol=1e-8),w['name']+'起点过期'
    history=p['history']['stations'];assert len(history)==len(a)
    assert all(np.allclose([s[k] for k in ('md','inclination','azimuth','north','east','tvd')],a[i,:6],rtol=0,atol=1e-8) for i,s in enumerate(history))
    obstacles=p['obstacles'];assert len(obstacles)==len(data)-1
    expected=[d['actual'] if len(d['actual']) else d['design'] for n,d in data.items() if n!=w['name']]
    for obstacle,source in zip(obstacles,expected):
        decoded=np.frombuffer(zlib.decompress(base64.b64decode(obstacle['geometry_f64le_zlib'])),dtype='<f8').reshape(-1,6)
        assert np.array_equal(decoded,source[:,:6]),w['name']+'邻井输入过期'
    status=r.get('status','UNKNOWN');elapsed=float(r.get('execution',{}).get('execution_total_seconds',e['wall_seconds']))
    if r.get('feasible_solution') is True:assert not r.get('constraint_violations'),w['name']+'求解器可行标记与约束诊断矛盾'
    if r.get('feasible_solution') is True:verdict='可行' if r.get('solver_converged') else '可行（未收敛）'
    elif status=='TIMEOUT' or r.get('time_limit_reached'):verdict='超时，未判定'
    elif e.get('http_status')!=200 or status in ('TRANSPORT_ERROR','ERROR','FAILED'):verdict='调用失败，未判定'
    else:verdict='未找到可行解'
    if verdict.startswith('可行'):reason='—'
    elif verdict=='超时，未判定':reason=f'达到{p["execution_timeout_seconds"]}秒求解等待上限，未返回可行方案，约束可行性未判定。'
    else:reason='；'.join(str(x) for x in r.get('constraint_violations',[])) or str(r.get('failure_reason') or r.get('detail') or r.get('stop_reason') or '求解器未返回约束诊断')
    return [verdict,elapsed,reason],dict(well=w['name'],status=status,feasible=r.get('feasible_solution'),verdict=verdict,execution_seconds=elapsed,wall_seconds=e['wall_seconds'],solver=e['solver'],result_file=str(path),request_sha256=digest,source_input_current=True)

def main():
    book=openpyxl.load_workbook(TEMPLATE,read_only=True);headers=list(next(book['Sheet1'].values))[:27];book.close()
    assert len(headers)==27 and headers[23] is None
    rows=[];evidence=[];solutions=[]
    for letter in 'ABCDEFG':
        wells,data=load(letter);geometries={n:(d['actual'] if len(d['actual']) else d['design']) for n,d in data.items()}
        trees={n:cKDTree(a[:,3:6]) for n,a in geometries.items()}
        for w in wells:
            name=w['name'];design=data[name]['design'];actual=data[name]['actual'];new=letter in 'ABCDE';plan=w['plan']
            nodes=[[n[k] for k in ('md','inclination','azimuth','north','east','tvd')] for n in plan['nodes']] if new else w['nodes']
            maxima,build=rates(np.array(nodes));first=plan['lengths'][0] if new else w['first_vertical_md']
            ref=design[design[:,0]>=first-1e-8];neighbors=[]
            for other,other_track in geometries.items():
                if other==name:continue
                upper=float(np.min(trees[other].query(ref[:,3:6])[0]))
                if upper<25 or upper<=26.01 and centerline_minimum_distance(ref[:,3:6],other_track[:,3:6])['distance_m']<25:neighbors.append(other)
            targets=plan['targets'] if new else w['targets'];target=targets[0];terminal=targets[-1]
            if new:
                shape=target['shape'];tolerance=('北偏±%.6fm，东偏±%.6fm，纵偏±%.6fm'%tuple(shape['tolerances_m'][k] for k in ('north','east','tvd'))) if shape['type']=='盒体' else '圆靶半径 %.6fm'%shape['radius_m']
                structure='—'.join(s['kind'] for s in plan['segment_details'][:plan['segments']])
                if len(targets)>1:structure+='；另接%.6fm水平切线段（不计设计段数）'%targets[-1]['extension_length_m']
                count=plan['segments']
            else:
                tolerance=target['shape_label']+' '+target['tolerance_label'];count=w['segment_count'];parts=[]
                for p,q in zip(nodes,nodes[1:count+1]):
                    delta=abs((q[2]-p[2]+180)%360-180) if p[1]>1e-7 else 0
                    parts.append('直井' if p[1]<1e-7 and q[1]<1e-7 else '稳斜' if abs(q[1]-p[1])<1e-6 and delta<1e-6 else '扭增' if q[1]>p[1] and delta>1e-6 else '扭降' if q[1]<p[1] and delta>1e-6 else '扭方位' if delta>1e-6 else '增斜' if q[1]>p[1] else '降斜')
                structure='—'.join(parts)
                if len(targets)>1:structure+='；另接%.6fm水平切线段（不计设计段数）'%(nodes[-1][0]-nodes[-2][0])
            category='已完钻，无待调整场景' if w['status']=='已钻井' else '尚未实钻' if w['status']=='设计井' else '当前为直井段，未出现偏离'
            segment='不适用';first_risk='不适用';reason='—';trigger='不适用';request=w.get('request')
            if request:
                category=request['category'];idx=request['source_segment'];segment=f'第{idx}段（{plan["segment_details"][idx-1]["kind"]}）';first_risk='是';scenario=w['scenario'];reason=REASONS.get(request['reason'],request['reason'])
                if category=='绕障':
                    event=scenario['event'];previous=event['previous'];reason=('分离系数首次≤1.5' if request['reason']=='SF' else '井筒净间距首次≤5m')+f'，有效邻井{scenario["effective_neighbor_count"]}口'
                    trigger='SF=%.6f，净间距=%.6fm；前测点SF=%.6f，净间距=%.6fm'%(event['sf'],event['clearance_m'],previous['sf'],previous['clearance_m'])
                else:
                    ds=scenario['distances'];prior=scenario['previous_distances'];trigger='；'.join(label+' %.6fm（前测点 %.6fm）'%(ds[key]['distance_m'],prior[key]['distance_m']) for key,label in [('normal','法平面'),('horizontal','水平面'),('vertical','垂直剖面')] if ds[key]['distance_m']>20)
            if len(actual):
                target_point=actual[np.argmin(np.abs(actual[:,0]-target['md']))]
                if abs(target_point[0]-target['md'])<1e-5:
                    delta=target_point[3:6]-np.array([target[k] for k in ('north','east','tvd')])
                    tolerance+='\n实钻首靶偏差 ΔN/E/TVD=%.6f/%.6f/%.6fm'%tuple(delta)
                else:tolerance+='\n实钻尚未到首靶'
            else:tolerance+='\n尚无实钻靶点'
            solve=['不适用',None,'已钻井不参与再规划求解' if w['status']=='已钻井' else '设计井尚无实钻起点']
            if w['status']=='正钻井':
                if '--defer-solves' in sys.argv:solve=['待汇总',None,'待逐井完成求解']
                else:solve,proof=solve_columns(w,data);solutions.append(proof)
            point_count=f'{len(actual)}（'+('是' if len(actual)>2000 else '否')+'）' if len(actual) else '无实钻数据'
            row=[w['block'],w['group'],name,name+'-井眼01',w['status'],count,structure,build,maxima[2],maxima[1],tolerance,w['subtype'],float(terminal['tvd']),float(terminal['md']),float(actual[-1,5]) if len(actual) else None,float(actual[-1,0]) if len(actual) else None,len(neighbors),category,segment,first_risk,reason,trigger,point_count,None,*solve]
            assert len(row)==27;rows.append(row);evidence.append(dict(well=name,neighbors_below_25m=neighbors,design_maximum_dogleg=maxima[0],design_maximum_azimuth_rate=maxima[1],design_maximum_inclination_rate=maxima[2],actual_points=len(actual)))
        print('当前报告数据',letter,len(rows),flush=True)
    assert len(rows)==457 and (len(solutions)==52 or '--defer-solves' in sys.argv)
    save(ROOT/('报告几何输入.json' if '--defer-solves' in sys.argv else '报告输入.json'),dict(template=str(TEMPLATE),template_sha256=hashlib.sha256(TEMPLATE.read_bytes()).hexdigest(),headers=headers,rows=rows,evidence=evidence,solves=solutions,
        output=str(ROOT/'A-G数据集设计情况.xlsx'),counts=dict(Counter(r[4] for r in rows)),solve_verdicts=dict(Counter(r[24] for r in rows)),constraint_maxima=[max(e[k] for e in evidence) for k in ('design_maximum_dogleg','design_maximum_azimuth_rate','design_maximum_inclination_rate')]))

if __name__=='__main__':main()
