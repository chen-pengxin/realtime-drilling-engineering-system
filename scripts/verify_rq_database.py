"""Read back confirmed R/Q inputs without modifying any database record."""
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'algorithm-server')]
from verify_ae_obstacle_paper import connect, q, axis_distances, tangents, _prepare, SurveyStation, policy_from, scan_policy, prepare_neighbor_geometry

OUT = ROOT / 'outputs/rq-simulated-20261212'


def main():
    meta = json.loads((OUT / 'manifest.json').read_text())
    source = np.load(OUT / 'trajectories.npz')
    expected = {w['name']: w for w in meta['wells']}
    db, _, _ = connect()
    arrays, wells, records = {}, {}, []
    try:
        rows = q(db, "SELECT w.well_id,w.well_name,w.well_group_id,b.wellbore_id,b.engineering_status,b.catalog_status "
                     "FROM drilling_well w JOIN drilling_wellbore b ON b.well_id=w.well_id "
                     "WHERE w.well_name REGEXP '^模拟区块[RQ]-' ORDER BY w.well_name")
        assert len(rows) == 37 and {r['well_name'] for r in rows} == set(expected)
        for r in rows:
            name, w = r['well_name'], expected[r['well_name']]
            assert r['engineering_status'] == ('DRILLING' if w['status'] == '正钻井' else 'COMPLETED')
            assert r['catalog_status'] == 'ACTIVE'
            versions = q(db, 'SELECT h.trajectory_kind,v.survey_version_id,v.source_file_id,f.sha256,f.file_status '
                            'FROM drilling_trajectory_head h JOIN drilling_trajectory_version v ON v.survey_version_id=h.survey_version_id '
                            'JOIN data_file f ON f.file_id=v.source_file_id WHERE h.wellbore_id=%s ORDER BY h.trajectory_kind', [r['wellbore_id']])
            assert {v['trajectory_kind'] for v in versions} == {'ACTUAL', 'DESIGN'}
            item = dict(r, versions=versions)
            for v in versions:
                points = q(db, 'SELECT md,inclination,azimuth,north,east,tvd FROM drilling_trajectory_station '
                               'WHERE survey_version_id=%s ORDER BY md', [v['survey_version_id']])
                a = np.array([list(p.values()) for p in points], float)
                key = name + ':' + v['trajectory_kind'].lower()
                original = source[key]
                assert a.shape == original.shape, (key, a.shape, original.shape)
                error = float(np.max(abs(a - original)))
                assert error < .0001, (key, error)
                item[v['trajectory_kind'].lower() + '_max_roundtrip_error_m'] = error
                assert a[0, 0] == a[0, 1] == a[0, 2] == a[0, 5] == 0
                arrays[key] = a
            d, a = arrays[name + ':design'], arrays[name + ':actual']
            assert np.max(abs(d[:len(a)] - a)) < .0001
            if w['status'] == '已钻井':
                assert d.shape == a.shape
            item['targets'] = q(db, 'SELECT target_id,target_name,target_type,geometry_json FROM drilling_target WHERE well_id=%s ORDER BY target_name', [r['well_id']])
            for t in item['targets']:
                geometry = json.loads(t['geometry_json'])
                pos = np.array([geometry[k] for k in ('north', 'east', 'tvd')], float)
                assert np.min(np.linalg.norm(d[:, 3:6] - pos, axis=1)) < .0001
            wells[name] = r
            records.append(item)
    finally:
        db.rollback()
        db.close()
    cases, prepared = [], {}
    model = policy_from(meta['algorithm_defaults'])
    def prep(name, kind):
        key = name + ':' + kind
        if key not in prepared:
            prepared[key] = _prepare([SurveyStation(*p) for p in arrays[key]], 1., model)
        return prepared[key]
    for w in meta['wells']:
        if w['role'] not in ('BYPASS', 'SEVERE_SF'):
            continue
        name = w['name']
        a, d = arrays[name + ':actual'], arrays[name + ':design']
        obstacle = w['case']['obstacle']
        nm, np_, _, _, nu = prep(obstacle, 'actual')
        am, ap, ai, aa, au = prep(name, 'actual')
        if w['role'] == 'BYPASS':
            pairs = []
            for n in meta['wells']:
                if n['block'] != w['block'] or n['name'] == name:
                    continue
                values = axis_distances(a[:, 3:6], tangents(a), arrays[n['name'] + ':actual'][:, 3:6])[0]
                pairs.append((n['name'], values))
            all_values = np.min([v for _, v in pairs], axis=0)
            risky = [n for n, v in pairs if v[-1] < 20]
            assert risky == [obstacle]
            assert np.all(all_values[:-1] >= 20) and all_values[-1] < 20
            target_index = np.argmin(abs(d[:, 0] - w['first_target_md']))
            target = d[target_index:target_index + 1]
            d2 = float(axis_distances(target[:, 3:6], tangents(target), np_)[0][0])
            assert (10 < d2 < 20) if w['case_type'] in ('b', 'd') else d2 >= 20
            gap = float(np.linalg.norm(target[0, 3:6] - a[-1, 3:6]))
            assert gap > 200
            reference = source[name + ':bypass_reference']
            reference_target = np.argmin(abs(reference[:,0]-w['bypass_reference_target_md']))
            curve = reference[len(a)-1:reference_target + 1, 3:5] - w['obstacle_cross_point'][:2]
            closed = np.vstack([curve, curve[0]])
            winding = np.arctan2(np.linalg.det(np.stack([closed[:-1], closed[1:]], axis=1)), np.einsum('ij,ij->i', closed[:-1], closed[1:])).sum()/(2*np.pi)
            assert abs(winding) > .99
            dm, dp, di, da, du = prep(name, 'design')
            scan = scan_policy(dm, dp, di, da, du, (nm, np_, nu), model, neighbor_geometry=prepare_neighbor_geometry(np_), metrics_only=True)
            sf = float(np.min(scan['sf']))
            assert sf <= 1.5
            center=float(axis_distances(dp,None,np_)[0].min())
            assert center <=5.
            cases.append({'well': name, 'type': w['case_type'], 'previous_min_d1_m': float(all_values[-2]),
                          'latest_min_d1_m': float(all_values[-1]), 'd2_dense_neighbor_m': d2, 'target_gap_m': gap,
                          'unique_risk_neighbor': risky[0], 'all_block_neighbors': len(pairs),
                          'reference_envelope_winding': float(winding), 'min_original_design_sf_to_obstacle': sf,
                          'min_original_design_center_m':center,'actual_stops_at_first_d1_event':True})
        else:
            scan = scan_policy(am, ap, ai, aa, au, (nm, np_, nu), model, neighbor_geometry=prepare_neighbor_geometry(np_), metrics_only=True)
            sf = np.array(scan['sf'])[np.minimum(np.searchsorted(am, a[:, 0]), len(am)-1)]
            assert np.all(sf[:-1] > .5) and sf[-1] <= .5
            dense_sf=np.array(scan['sf']);ds=np.diff(am);left,right=dense_sf[:-1],dense_sf[1:]
            bands={'sf_gt2_5_m':float(ds[(left>2.5)&(right>2.5)].sum()),
                   'sf_1_5_to2_5_m':float(ds[(left>1.5)&(right>1.5)&(left<=2.5)&(right<=2.5)].sum()),
                   'sf_1_to1_5_m':float(ds[(left>1)&(right>1)&(left<=1.5)&(right<=1.5)].sum()),
                   'sf_lt1_m':float(ds[(left<1)&(right<1)].sum())}
            assert bands['sf_lt1_m']>=100 and min(v for k,v in bands.items() if k!='sf_lt1_m')>=200
            cases.append({'well': name, 'latest_sf': float(sf[-1]), 'previous_stored_sf': float(sf[-2]),
                          'continuous_sf_band_lengths_m':bands})
    np.savez_compressed(OUT / 'database-trajectories.npz', **arrays)
    report = {'passed': True, 'project': ROOT.name, 'wells': records, 'cases': cases,
              'roundtrip_tolerance_m': .0001, 'neighbor_dense_step_m': 1., 'surface_tvd_m': 0.}
    (OUT / 'database-acceptance.json').write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str) + '\n')
    print(json.dumps({'passed': True, 'wells': len(records), 'cases': cases}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
