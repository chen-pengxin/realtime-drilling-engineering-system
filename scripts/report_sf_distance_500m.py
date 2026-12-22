"""Read-only 500 m SF-distance report using the current A-E snapshot and engine."""
import csv
import argparse
import json
from pathlib import Path
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'algorithm-server')]
from verify_ae_obstacle_paper import policy_from, _prepare, SurveyStation, scan_policy, prepare_neighbor_geometry
from wellpath.geometry.minimum_curvature import interpolate_minimum_curvature
from wellpath.anticollision.uncertainty import interpolate_cov

SNAPSHOT=ROOT/'.local-runtime/obstacle-paper-review-20261212'
OUT=ROOT/'docs/verification/sf-distance-500m-20261212'


def critical(row,model,sf,center):
    margin=(model.reference_diameter_m+model.neighbor_diameter_m)/2+model.radii_margin_m
    return max(center,margin+sf*row['error_envelope_radius'])


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--snapshot',type=Path,default=SNAPSHOT)
    parser.add_argument('--output',type=Path,default=OUT)
    args=parser.parse_args()
    snapshot=args.snapshot.resolve();output=args.output.resolve()
    assert snapshot.is_relative_to(ROOT) and output.is_relative_to(ROOT)
    meta=json.loads((snapshot/'snapshot.json').read_text())
    arrays=np.load(snapshot/'snapshot.npz')
    actual=[r for r in meta['versions'] if r['trajectory_kind']=='ACTUAL']
    defaults=meta['config']['algorithm_defaults_json'];model=policy_from(defaults)
    assert model.sf_method=='major_axis_sum' and model.radius_method=='auto'
    thresholds=defaults['thresholds'];collision=defaults['planning']['scenarios']['COLLISION']
    prepared={};geometry={}
    for row in actual:
        vid=row['survey_version_id'];a=arrays[str(vid)]
        prepared[vid]=_prepare([SurveyStation(*p) for p in a],float(defaults['scanStep']),model.for_survey(row['reference_json']['uncertainty']))
        geometry[vid]=prepare_neighbor_geometry(prepared[vid][1])
    results=[]
    for index,row in enumerate(actual,1):
        vid=row['survey_version_id'];md,points,inc,azi,u=prepared[vid]
        checkpoints=[]
        for level in np.arange(500,md[-1]+1e-7,500):checkpoints.append(('MD',float(level),float(level)))
        for level in np.arange(500,np.max(points[:,2])+1e-7,500):
            ids=np.flatnonzero((points[:-1,2]<level)&(points[1:,2]>=level))
            if not len(ids):continue
            i=ids[0];fraction=(level-points[i,2])/(points[i+1,2]-points[i,2])
            query=md[i]+fraction*(md[i+1]-md[i]);checkpoints.append(('TVD',float(level),float(query)))
        if not checkpoints:continue
        query=np.array(sorted({v[2] for v in checkpoints}))
        qp,qi,qa=interpolate_minimum_curvature(md,inc,azi,points,query)
        qu={**u,'radius_m':np.interp(query,md,u['radius_m']),
            'covariance_nev_m2':None if u['covariance_nev_m2'] is None else interpolate_cov(md,u['covariance_nev_m2'],query)}
        controlling={}
        for neighbor in actual:
            if neighbor['block_name']!=row['block_name'] or neighbor['well_id']==row['well_id']:continue
            nv=neighbor['survey_version_id'];nm,np_,_,_,nu=prepared[nv]
            scans=scan_policy(query,qp,qi,qa,qu,(nm,np_,nu),model,neighbor_geometry=geometry[nv])
            for scan in scans:
                if not np.isfinite(scan['sf']):continue
                old=controlling.get(scan['md'])
                if old is None or scan['sf']<old['sf']:
                    controlling[scan['md']]={**scan,'neighbor':neighbor['well_name'],'neighbor_survey_version_id':nv}
        for basis,level,query_md in checkpoints:
            scan=controlling[query_md]
            results.append({'basis':basis,'level_m':level,'well':row['well_name'],'survey_version_id':vid,
                'md_m':query_md,'tvd_m':float(scan['reference_point'][2]),'neighbor':scan['neighbor'],
                'neighbor_md_m':scan['neighbor_md'],'distance_method':scan['distance_method'],
                'center_distance_m':scan['center_distance'],'sf':scan['sf'],
                'reference_radius_m':scan['reference_radius'],'neighbor_radius_m':scan['neighbor_radius'],
                'error_envelope_radius_m':scan['error_envelope_radius'],
                'orange_critical_distance_m':critical(scan,model,thresholds['orangeSf'],thresholds['redDistance']),
                'yellow_critical_distance_m':critical(scan,model,thresholds['yellowSf'],thresholds['redDistance']),
                'collision_profile_critical_distance_m':critical(scan,model,collision['minimumSf'],collision['nativeOptions']['centerline_min_distance_m'])})
        if index%25==0:print('wells',index,'/300','checkpoints',len(results),flush=True)
    groups=[]
    for basis in ['MD','TVD']:
        for level in sorted({r['level_m'] for r in results if r['basis']==basis}):
            rows=[r for r in results if r['basis']==basis and r['level_m']==level]
            values=np.array([r['orange_critical_distance_m'] for r in rows])
            groups.append({'basis':basis,'depth_m':level,'well_count':len(rows),
                'orange_min_m':float(values.min()),'orange_median_m':float(np.median(values)),'orange_max_m':float(values.max()),
                'yellow_median_m':float(np.median([r['yellow_critical_distance_m'] for r in rows])),
                'collision_profile_median_m':float(np.median([r['collision_profile_critical_distance_m'] for r in rows]))})
    # Explicit reference case; not a universal depth-to-distance conversion.
    raw=np.column_stack([np.arange(0.,8001.),np.zeros((8001,4)),np.arange(0.,8001.)])
    _,_,_,_,unc=_prepare([SurveyStation(*p) for p in raw],1,model)
    radius=np.sqrt(np.maximum(np.linalg.eigvalsh(unc['covariance_nev_m2'])[:,-1],0))
    vertical=[{'md_equals_tvd_m':i,'single_well_radius_m':float(radius[i]),
               'orange_critical_distance_m':max(5.,3*float(radius[i])),
               'yellow_critical_distance_m':max(5.,5*float(radius[i])),
               'collision_profile_critical_distance_m':max(3.5,2.6*float(radius[i]))} for i in range(500,8001,500)]
    report={'status':'COMPLETED','project':'realtime-drilling-engineering-system','captured_at':meta['captured_at'],
        'config_version':meta['config']['config_version'],'thresholds':thresholds,
        'error_model':defaults['errorModel'],'formula':'Dcrit=max(center_limit, physical_margin + sf_limit*K*(r1+r2)); safe requires D>Dcrit',
        'scope':'Each 500m MD and first increasing TVD crossing of each current A-E ACTUAL; controlling minimum SF across 59 complete block neighbors and all three distance methods',
        'caveat':'Values are path/pair-specific checkpoint statistics, not a universal distance by depth nor an interval-wide guarantee',
        'tvd_interpolation':'First bracketing stored segment; linear MD crossing within <=1m sampling, then MC geometry and covariance interpolation',
        'summary':groups,'vertical_identical_pair_reference':vertical,'checkpoints':results}
    output.parent.mkdir(parents=True,exist_ok=True)
    output.with_suffix('.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    for suffix,rows in [('-summary',groups),('-checkpoints',results),('-vertical-reference',vertical)]:
        with output.with_name(output.name+suffix).with_suffix('.csv').open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');writer.writeheader();writer.writerows(rows)
    print(json.dumps(groups,ensure_ascii=False,indent=2),flush=True)


if __name__=='__main__':main()
