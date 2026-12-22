"""Read-only acceptance of R01/R02 spatial revisions and R10 forecast trigger."""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'algorithm-server')]
from verify_ae_obstacle_paper import connect, q, policy_from, _prepare, scan_policy, prepare_neighbor_geometry
from protect_rq_existing_inputs import digest
from app.shared.trajectory.min_curvature import SurveyStation

OUT = ROOT / 'outputs/r01-r02-spatial-20261212'
FIELDS = ('md', 'inclination', 'azimuth', 'north', 'east', 'tvd')


def load(name):
    return json.loads((OUT / name).read_text())


def array(rows):
    return np.array([[float(r[k]) for k in FIELDS] for r in rows])


def protected_inputs(db):
    result = {}
    for table, where in [
        ('drilling_well', 'well_id NOT IN(1118,1120,1149)'),
        ('drilling_wellbore', 'wellbore_id NOT IN(1328,1330,1359)'),
        ('drilling_trajectory_version', 'wellbore_id NOT IN(1328,1330,1359)'),
        ('drilling_trajectory_head', 'wellbore_id NOT IN(1328,1330,1359)'),
        ('drilling_target', 'well_id NOT IN(1118,1120,1149)'),
        ('drilling_neighbor_selection', '1=1'), ('drilling_well_group_wellbore', '1=1'),
        ('drilling_engineering_config', '1=1')]:
        keys = [r['Column_name'] for r in q(db, f"SHOW KEYS FROM {table} WHERE Key_name='PRIMARY'")]
        rows = q(db, f'SELECT * FROM {table} WHERE {where} ORDER BY ' + ','.join(keys))
        result[table] = {'count': len(rows), 'sha256': digest(rows)}
    with db.cursor() as c:
        c.execute('SET SESSION group_concat_max_len=16777216')
    fields = [r['Field'] for r in q(db, 'SHOW COLUMNS FROM drilling_trajectory_station')]
    expr = "CONCAT_WS(','," + ','.join("COALESCE(CAST(`" + f + "` AS CHAR),'NULL')" for f in fields) + ')'
    rows = q(db, f"SELECT survey_version_id,COUNT(*) n,SHA2(GROUP_CONCAT({expr} ORDER BY md SEPARATOR '|'),256) sha256 "
             'FROM drilling_trajectory_station WHERE survey_version_id IN(SELECT survey_version_id FROM '
             'drilling_trajectory_version WHERE wellbore_id NOT IN(1328,1330,1359)) GROUP BY survey_version_id ORDER BY survey_version_id')
    result['drilling_trajectory_station'] = {'count': sum(r['n'] for r in rows), 'sha256': digest(rows)}
    return result


def main():
    db, _, _ = connect()
    cases, trajectories = [], {}
    try:
        config = q(db, 'SELECT algorithm_defaults_json FROM drilling_engineering_config ORDER BY config_version DESC LIMIT 1')[0]
        defaults = json.loads(config['algorithm_defaults_json'])
        for number, bore, well, neighbor in [(1,1328,1118,1329), (2,1330,1120,1329), (10,1359,1149,1358)]:
            rows = q(db, 'SELECT h.trajectory_kind,v.survey_version_id,v.reference_json FROM drilling_trajectory_head h '
                     'JOIN drilling_trajectory_version v USING(survey_version_id) WHERE h.wellbore_id=%s', [bore])
            item = dict(case=f'R{number:02d}', wellbore_id=bore, versions={}, reference_status={})
            for r in rows:
                kind = r['trajectory_kind']
                item['versions'][kind] = r['survey_version_id']
                ref = json.loads(r['reference_json'])
                item['reference_status'][kind] = ref['reference_status']
                assert ref['reference_status'] == 'READY'
                points = q(db, 'SELECT md,inclination,azimuth,north,east,tvd FROM drilling_trajectory_station '
                           'WHERE survey_version_id=%s ORDER BY md', [r['survey_version_id']])
                trajectories[(number,kind)] = points
                a = array(points)
                assert np.all(np.diff(a[:,0])>0)
                assert np.all(a[a[:,1]==0,2]==0)
                inc, az = np.deg2rad(a[:,1]), np.deg2rad(a[:,2])
                u = np.column_stack([np.sin(inc)*np.cos(az),np.sin(inc)*np.sin(az),np.cos(inc)])
                dls = np.rad2deg(np.arctan2(np.linalg.norm(np.cross(u[:-1],u[1:]),axis=1),
                                           np.einsum('ij,ij->i',u[:-1],u[1:]))) * 30/np.diff(a[:,0])
                item[kind.lower()+'_max_dls_deg_per_30m'] = float(dls.max())
                assert dls.max() <= 6.0001
            actual, design = [array(trajectories[(number,k)]) for k in ('ACTUAL','DESIGN')]
            # R10 has extra 1 m measurements interpolated between original design stations.
            if number != 10:
                item['design_actual_prefix_max_error'] = float(abs(actual-design[:len(actual)]).max())
                assert item['design_actual_prefix_max_error'] < .0001
                candidate = load(f'R{number:02d}-revision.json')
                item['candidate_roundtrip_max_error'] = float(abs(actual-array(candidate['actual'])).max())
                assert item['candidate_roundtrip_max_error'] < .001
            else:
                old = json.loads((ROOT/'outputs/r10-np-first-20261212/before-database.json').read_text())
                original = array(old['trajectories']['ACTUAL'])
                item['preserved_points'] = len(original)
                item['added_points'] = len(actual)-len(original)
                item['original_points_max_roundtrip_error'] = float(abs(actual[:len(original)]-original).max())
                assert len(actual)-len(original) == 12
                assert item['original_points_max_roundtrip_error'] < .001
            targets = q(db, "SELECT target_id,target_name,target_type,geometry_json,tolerance_json FROM drilling_target WHERE well_id=%s AND status='ACTIVE' ORDER BY target_name", [well])
            item['targets'] = targets
            for target in targets:
                geo = json.loads(target['geometry_json'])
                nearest = np.linalg.norm(design[:,3:6]-[geo[k] for k in ('north','east','tvd')],axis=1).min()
                assert nearest < .001
                if target['target_name']=='T1':
                    item['target_depth_gap_m'] = float(geo['tvd']-actual[-1,5])
                    item['target_distance_m'] = float(np.linalg.norm(np.array([geo[k] for k in ('north','east','tvd')])-actual[-1,3:6]))
                    assert item['target_distance_m'] > 200
                if target['target_name']=='T2':
                    assert '无约束' in geo['shape']
            nh=q(db,"SELECT survey_version_id FROM drilling_trajectory_head WHERE wellbore_id=%s AND trajectory_kind='ACTUAL'",[neighbor])[0]
            trajectories[(number,'NEIGHBOR')] = q(db,'SELECT md,inclination,azimuth,north,east,tvd FROM drilling_trajectory_station WHERE survey_version_id=%s ORDER BY md',[nh['survey_version_id']])
            item['latest'] = trajectories[(number,'ACTUAL')][-1]
            cases.append(item)
        protected = protected_inputs(db)
        before = load('protected-inputs-before.json')
        protection = dict(passed=protected==before,tables=protected,
                          changed_tables=[k for k in before if before[k]!=protected[k]])
        (OUT/'protected-inputs-after.json').write_text(json.dumps(protection,indent=2)+'\n')
        (OUT/'database-after.json').write_text(json.dumps(cases,ensure_ascii=False,indent=2,default=str)+'\n')
    finally:
        db.rollback(); db.close()
    model=policy_from(defaults)
    for item in cases:
        number=int(item['case'][1:])
        am,ap,ai,aa,au=_prepare([SurveyStation(**{k:float(r[k]) for k in FIELDS}) for r in trajectories[(number,'ACTUAL')]],1.,model)
        nm,np_,_,_,nu=_prepare([SurveyStation(**{k:float(r[k]) for k in FIELDS}) for r in trajectories[(number,'NEIGHBOR')]],1.,model)
        scan=scan_policy(am,ap,ai,aa,au,(nm,np_,nu),model,neighbor_geometry=prepare_neighbor_geometry(np_),metrics_only=True)
        item['measured_min_sf_to_obstacle']=float(np.min(scan['sf']))
        assert item['measured_min_sf_to_obstacle']>1.5
        print(item['case'],item['latest'],item['measured_min_sf_to_obstacle'],flush=True)
    result=dict(project=ROOT.name,cases=cases,protected_inputs=protection)
    (OUT/'database-acceptance.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str)+'\n')
    assert protection['passed'], protection['changed_tables']


if __name__=='__main__':
    main()
