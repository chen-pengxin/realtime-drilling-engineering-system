"""Construct spatial R01/R02 revisions and locate the first forecast SF event.

Business inputs are only read here. Revised files are imported in the visible UI.
"""
import json
import sys
import csv
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'algorithm-server')]
from verify_ae_obstacle_paper import policy_from, _prepare, scan_policy, prepare_neighbor_geometry, axis_distances, tangents
from app.shared.trajectory.min_curvature import SurveyStation, minimum_curvature_increment, compute_minimum_curvature, interpolate_segment
from app.tasks.prediction.attitude_v1.runtime import Runtime

OUT = ROOT / 'outputs/r01-r02-spatial-20261212'
FIELDS = ('md', 'inclination', 'azimuth', 'north', 'east', 'tvd')


def revised_design(rows, risk_md, hold_inc):
    old = np.array([[float(r[k]) for k in FIELDS] for r in rows])
    end_vertical = int(np.flatnonzero(old[:, 1] == 0)[-1])
    inc = old[:, 1] * hold_inc / 90.
    after = old[:, 0] > risk_md
    inc[after] = hold_inc + (90.-hold_inc)*np.clip((old[after, 0]-risk_md)/650., 0., 1.)
    risk_index = int(np.argmin(abs(old[:, 0]-risk_md)))
    lengths = np.diff(old[:, 0])
    for i in range(end_vertical, len(old)-1):
        unit, _, _ = minimum_curvature_increment(1., inc[i], old[i, 2], inc[i+1], old[i+1, 2])
        lengths[i] = np.linalg.norm(old[i+1, 3:5]-old[i, 3:5])/np.linalg.norm(unit[:2])
    md = np.r_[0., np.cumsum(lengths)]
    trial = compute_minimum_curvature(np.column_stack([md, inc, old[:, 2]]), old[0, 3:6])
    extra = trial[risk_index].tvd-old[risk_index, 5]
    assert old[end_vertical, 0]-extra > 300
    lengths[:end_vertical] *= (old[end_vertical, 0]-extra)/old[end_vertical, 0]
    md = np.r_[0., np.cumsum(lengths)]
    result = [r.to_dict() for r in compute_minimum_curvature(np.column_stack([md, inc, old[:, 2]]), old[0, 3:6])]
    assert np.linalg.norm(np.array([result[risk_index][k] for k in FIELDS[3:]])-old[risk_index, 3:6]) < .0001
    return [{k:r[k] for k in FIELDS} for r in result], risk_index


def main():
    source = json.loads((OUT / 'before-database.json').read_text())
    manifest = json.loads((ROOT / 'outputs/rq-simulated-20261212/manifest.json').read_text())
    model = policy_from(source['defaults'])
    numeric = lambda rows: [{k:float(r[k]) for k in FIELDS} for r in rows]
    obstacle = source['wells'][2]
    neighbor = numeric(next(v for v in obstacle['versions'] if v['trajectory_kind']=='ACTUAL')['stations'])
    nm, points, _, _, nu = _prepare([SurveyStation(**r) for r in neighbor], 1., model)
    geometry = prepare_neighbor_geometry(points)
    runtime = Runtime()
    settings = source['defaults']['prediction']
    windows = dict(zero_length_m=settings['sensorOffsetM'], rod_length_m=9, control_rods=1, trend_rods=3,
                   enabled_windows=['ZERO','NC','NP'], display_windows=['NP'])
    report=[]
    for number, hold_inc in [(1, 75.), (2, 68.)]:
        original = source['wells'][number-1]
        version = next(v for v in original['versions'] if v['trajectory_kind']=='DESIGN')
        actual = next(v for v in original['versions'] if v['trajectory_kind']=='ACTUAL')
        meta = next(w for w in manifest['wells'] if w['bore'] == original['bore']['wellbore_name'])
        rows, risk_index = revised_design(version['stations'], meta['risk_intersection_md'], hold_inc)
        previous_path=OUT/f'R{number:02d}-revision.json'
        if previous_path.exists():
            previous=json.loads(previous_path.read_text())
            bounds=previous['evaluations'][-2:]
            if len(bounds)==2:
                lo,hi=[b['md'] for b in bounds]
                lower=next(r for r in rows if abs(r['md']-lo)<1e-6)
                upper=next(r for r in rows if abs(r['md']-hi)<1e-6)
                inserted=[{k:getattr(interpolate_segment(SurveyStation(**lower),SurveyStation(**upper),float(md)),k) for k in FIELDS}
                          for md in np.arange(lo+1.,hi,1.)]
                rows=sorted(rows+inserted,key=lambda r:r['md'])
                risk_index=next(i for i,r in enumerate(rows) if abs(r['md']-previous['design'][risk_index]['md'])<1e-6)
        evaluations=[]
        # Every retained new measurement before the risk crossing is assessed.
        first_eligible = next(i for i,r in enumerate(version['stations']) if float(r['md']) >= float(actual['stations'][-1]['md'])-1e-6)
        for last in range(first_eligible, risk_index):
            history = rows[:last+1]
            predicted = runtime.infer(dict(wellbore_id=original['bore']['wellbore_id'], stations=history,
                design_stations=rows, sensor_offset_m=settings['sensorOffsetM'], prediction_windows=windows,
                model_version=settings['activeRuntimeVersion'], auto_incremental_training=False))
            full = [SurveyStation(**r) for r in history]
            full += [SurveyStation(**{k:r[k] for k in FIELDS}) for r in predicted['predicted_stations']]
            md,p,inc,az,u=_prepare(full,1.,model)
            keep=md>=history[-1]['md']-1e-6
            sliced={k:(v[keep] if isinstance(v,np.ndarray) and v.shape[0]==len(md) else v) for k,v in u.items()}
            scan=scan_policy(md[keep],p[keep],inc[keep],az[keep],sliced,(nm,points,nu),model,neighbor_geometry=geometry,metrics_only=True)
            sf=float(np.min(scan['sf']))
            evaluations.append(dict(md=history[-1]['md'],forecast_min_sf=sf))
            print(number,evaluations[-1],flush=True)
            if sf < 1.5:
                old_target_index=int(np.argmin(abs(np.array([float(r['md']) for r in version['stations']])-meta['first_target_md'])))
                target_index=len(rows)-(len(version['stations'])-old_target_index)
                target=rows[target_index]
                d1=float(axis_distances(np.array([[history[-1][k] for k in FIELDS[3:]]]),tangents(np.array([[history[-1][k] for k in FIELDS]])),points)[0][0])
                target_gap=float(np.linalg.norm([target[k]-history[-1][k] for k in FIELDS[3:]]))
                assert target_gap>200 and target['tvd']-history[-1]['tvd']>50
                result=dict(case=f'R{number:02d}',wellbore_id=original['bore']['wellbore_id'],well_group_id=125+number,
                    well_name=meta['name'],wellbore_name=meta['bore'],design=rows,actual=history,
                    first_target=target,first_target_index=target_index,end_target=rows[-1],
                    latest_d1_m=d1,target_gap_m=target_gap,depth_gap_m=target['tvd']-history[-1]['tvd'],
                    evaluations=evaluations,prediction=predicted,forecast_min_sf=sf,original_design_version=version['survey_version_id'],original_actual_version=actual['survey_version_id'])
                (OUT/f'R{number:02d}-revision.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
                for kind,values in [('设计',rows),('实钻',history)]:
                    with (OUT/f'R{number:02d}-{kind}.csv').open('w',newline='',encoding='utf-8-sig') as f:
                        w=csv.writer(f);w.writerow(['MD(m)','Inclination(deg)','Azimuth(deg)','North(m)','East(m)','TVD(m)']);w.writerows([[f'{r[k]:.6f}' for k in FIELDS] for r in values])
                report.append({k:v for k,v in result.items() if k not in ('design','actual','prediction')})
                break
        else:
            raise RuntimeError(f'R{number:02d}没有预测SF事件')
    (OUT/'candidate-summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    main()
