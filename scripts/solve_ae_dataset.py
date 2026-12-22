#!/usr/bin/env python3
"""对当前A–G正钻井调用本系统再规划接口，保存逐井请求及实际返回结果。"""
from pathlib import Path
import argparse,base64,hashlib,json,sys,time,zlib,urllib.request,urllib.error
import numpy as np
from purge_simulated_datasets import connect

ROOT=Path(__file__).resolve().parents[1]
FIELDS=('md','inclination','azimuth','north','east','tvd')
def rows(a):return [dict(zip(FIELDS,map(float,r[:6]))) for r in a]
def packed(a):return base64.b64encode(zlib.compress(np.asarray(a[:,:6],dtype='<f8').tobytes(),6)).decode()
def save(p,data):
    p.parent.mkdir(parents=True,exist_ok=True)
    temporary=p.with_name(p.name+'.tmp');temporary.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+'\n');temporary.replace(p)
def run(args):
    db,env,services=connect();db.close();endpoint=services['algorithm']['url']+'/api/algorithm/trajectory-plan/solve'
    assert endpoint.startswith('http://127.0.0.1:')
    for letter in args.letters:
        source=args.numeric_root/('模拟区块'+letter)
        wells=json.loads((source/'井数据清单.json').read_text())
        wells=[json.loads((source/(w['name']+'.json')).read_text()) for w in wells]
        data={}
        for w in wells:
            with np.load(source/(w['name']+'.npz')) as record:
                actual=record['actual']
                data[w['name']]=actual.copy() if len(actual) else record['design'].copy()
        for w in wells:
            if w['status']!='正钻井':continue
            if args.well and w['name'] not in args.well:continue
            name=w['name'];target=w['plan']['targets'][0];shape=target['shape'];a=data[name];last=rows(a[-1:])[0]
            region={k:float(target[k]) for k in ('north','east','tvd')}
            if shape['type'] in ('矩形靶','盒体','长方体'):
                axes=('longitudinal_tolerance_m','lateral_tolerance_m','vertical_tolerance_m')
                legacy=shape.get('tolerances_m',{})
                half={key:(shape[key] if key in shape else legacy[axis] if axis in legacy else float(shape[full])/2)
                      for key,axis,full in zip(axes,('north','east','tvd'),('length_m','width_m','height_m'))}
                region.update(kind='RECTANGLE',**half,target_plane_inclination_deg=target['inclination'],target_plane_azimuth_deg=target['azimuth'])
            else:
                normal=np.array(shape['plane_normal']);normal=normal if normal[2]>=0 else -normal
                dip=float(np.degrees(np.arccos(np.clip(normal[2],-1,1))))
                direction=float(np.degrees(np.arctan2(-normal[1],-normal[0]))%360)
                region.update(kind='CIRCLE',radius_m=shape['radius_m'],dip_angle=dip,dip_direction=direction,plane_tolerance_m=.001)
            case=(w.get('request') or {}).get('category','设计调整');scene='COLLISION' if case=='绕障' else 'DEVIATION'
            payload={**{'start_'+k:v for k,v in last.items()},'target':region,'target_inclination':target['inclination'],
                'target_azimuth':target['azimuth'],'solver':args.solver,'history':{'canonical_coordinates':True,'stations':rows(a)},
                'obstacles':[dict(canonical_coordinates=True,well_id=900000+j+1,survey_version_id=900000+j+1,geometry_f64le_zlib=packed(data[o['name']])) for j,o in enumerate(wells) if o['name']!=name],
                'max_dogleg_deg_per_30m':6.,'max_inclination_rate_deg_per_30m':6.,'max_azimuth_rate_deg_per_30m':None,
                'min_segment_length':3.,'max_segment_length':3000.,'minimum_sf':1.5,'centerline_min_distance_m':5.2159,
                'error_model':{'model_version':'iscwsa_rev0','radius_method':'major_axis','sf_method':'major_axis_sum','reference_diameter_m':.2159,'neighbor_diameter_m':.2159,'k':1.},
                'target_tolerance_m':float(region['radius_m'] if region['kind']=='CIRCLE' else min(region['lateral_tolerance_m'],region['vertical_tolerance_m'])),
                'max_iterations':500,'execution_timeout_seconds':args.timeout,'scan_step':1.,'random_seed':17,
                'native_options':{'trajectory_mode':'arc-straight','n_segments':args.segments,'arc_segment_model':'minimum_curvature',
                    'realtime_mode':True,'realtime_max_wait_seconds':args.timeout,'planned_survey_max_step_m':30.,
                    'target_inclination_tolerance_deg':.5,'target_azimuth_tolerance_deg':.5,
                    'trigger_scene_audit':{'scene':scene,'requires_adjustment':True,'assessment_basis':'VERIFIED_CURRENT_MEASUREMENT',
                        'reason':'当前实钻首次风险测点已通过独立核验','source_segment':(w.get('request') or {}).get('source_segment'),'current_md':last['md']}}}
            if not w.get('request'):
                payload['native_options'].pop('trigger_scene_audit')
                payload['native_options']['design_adjustment']=True
            raw=json.dumps(payload,separators=(',',':'),allow_nan=False).encode();digest=hashlib.sha256(raw).hexdigest();dest=args.output/name
            result_path=dest/'求解结果.json'
            try:prior=json.loads(result_path.read_text()) if result_path.exists() else {}
            except json.JSONDecodeError:prior={}
            if prior.get('request_sha256')==digest:
                print('已复用相同输入求解',name,flush=True);continue
            save(dest/'求解输入.json',payload);started=time.perf_counter();status=None
            request=urllib.request.Request(endpoint,data=raw,headers={'Content-Type':'application/json','X-Algorithm-Token':env.get('DRILLING_SERVICE_TOKEN','')},method='POST')
            try:
                with urllib.request.urlopen(request,timeout=args.timeout+120) as response:status=response.status;result=json.load(response)
            except urllib.error.HTTPError as error:
                status=error.code;result=json.loads(error.read())
            except (urllib.error.URLError,TimeoutError) as error:result={'status':'TRANSPORT_ERROR','detail':str(error)}
            elapsed=time.perf_counter()-started
            entry=dict(well=name,block=w['block'],category=case,request_sha256=digest,http_status=status,wall_seconds=elapsed,
                endpoint='/api/algorithm/trajectory-plan/solve',solver=args.solver,result=result)
            save(result_path,entry);print('系统再规划求解',name,result.get('status',status),'可行',result.get('feasible_solution'),'耗时',round(elapsed,3),flush=True)
            if args.limit:
                args.limit-=1
                if args.limit==0:return
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('letters',nargs='*',default=list('ABCDE'));p.add_argument('--numeric-root',type=Path,required=True);p.add_argument('--output',type=Path,default=ROOT/'outputs/ae-replanning-20261211');p.add_argument('--timeout',type=int,default=30);p.add_argument('--limit',type=int,default=0);p.add_argument('--solver',default='ALL');p.add_argument('--segments',type=int,choices=range(1,6),default=3);p.add_argument('--well',action='append',default=[]);run(p.parse_args())
