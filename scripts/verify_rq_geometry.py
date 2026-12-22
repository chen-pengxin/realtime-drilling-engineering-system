"""Independent dense geometry/SF acceptance before and after R/Q import."""
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'algorithm-server')]
from verify_ae_obstacle_paper import _prepare, SurveyStation, axis_distances, tangents, policy_from, scan_policy, prepare_neighbor_geometry, sanity

OUT = ROOT / 'outputs/rq-simulated-20261212'


def main():
    sanity()
    meta = json.loads((OUT / 'manifest.json').read_text())
    arrays = np.load(OUT / 'trajectories.npz')
    model = policy_from(meta['algorithm_defaults'])
    prepared = {}
    def prep(name, kind):
        key = name + ':' + kind
        if key not in prepared:
            a = arrays[key]
            prepared[key] = _prepare([SurveyStation(*p) for p in a], 1., model)
        return prepared[key]
    result = []
    for own in meta['wells']:
        d, a = arrays[own['name'] + ':design'], arrays[own['name'] + ':actual']
        assert np.allclose(d[0, [0, 1, 2, 5]], 0.), own['name']
        assert np.all(np.diff(d[:, 5]) >= -1e-8), own['name']
        assert own['segments'][0]['inclination_to'] == 0., own['name']
        assert np.array_equal(d[:len(a)], a)
        u = tangents(d)
        angle = np.arctan2(np.linalg.norm(np.cross(u[:-1], u[1:]), axis=1), np.einsum('ij,ij->i', u[:-1], u[1:]))
        dls = float(np.max(np.rad2deg(angle) * 30 / np.diff(d[:, 0])))
        assert dls <= 6.00001
        assert np.all(d[d[:, 1] == 0, 2] == 0)
        if own['role'] not in ('BYPASS', 'SEVERE_SF'):
            assert np.array_equal(d, a)
            continue
        obstacle = next(n for n in meta['wells'] if n['name'] == own['case']['obstacle'])
        if own['role'] == 'BYPASS' and own['case_type'] in ('a', 'b'):
            hold = next(s for s in obstacle['segments'] if s['label'] == '障碍稳斜段')
            assert 0 < hold['inclination_from'] == hold['inclination_to'] < 90
            assert hold['azimuth_from'] == hold['azimuth_to']
            oa = arrays[obstacle['name'] + ':actual']
            crossing_md = np.interp(own['obstacle_cross_point'][2], oa[:, 5], oa[:, 0])
            assert hold['start_md'] < crossing_md < hold['end_md']
        nd, np_, _, _, nu = prep(obstacle['name'], 'actual')
        dense_design = prep(own['name'], 'design')
        md, points, inc, azi, unc = dense_design
        nearest = axis_distances(points, None, np_)[0]
        scanned = scan_policy(md, points, inc, azi, unc, (nd, np_, nu), model,
                              neighbor_geometry=prepare_neighbor_geometry(np_), metrics_only=True)
        item = {'well': own['name'], 'max_dls_deg_per30m': dls,
                'design_actual_prefix_identical': True,
                'dense_design_min_center_m': float(nearest.min()),
                'dense_design_min_sf': float(np.min(scanned['sf']))}
        am, ap, ai, aa, au = prep(own['name'], 'actual')
        if own['role'] == 'BYPASS':
            assert nearest.min() <= 5. and np.min(scanned['sf']) <= 1.5
            values = axis_distances(a[:, 3:6], tangents(a), np_)[0]
            assert np.all(values[:-1] >= 20.) and values[-1] < 20.
            reference = arrays[own['name'] + ':bypass_reference']
            rm,rp,ri,ra,ru = _prepare([SurveyStation(*p) for p in reference],1.,model)
            reference_scan=scan_policy(rm,rp,ri,ra,ru,(nd,np_,nu),model,neighbor_geometry=prepare_neighbor_geometry(np_),metrics_only=True)
            assert np.min(reference_scan['sf']) > 1.5
            item['reference_bypass_min_sf']=float(np.min(reference_scan['sf']))
            item['reference_bypass_not_imported']=True
            item.update(own['case'])
            item['dense_neighbor_previous_d1_m'] = float(values[-2])
            item['dense_neighbor_latest_d1_m'] = float(values[-1])
        else:
            scanned_actual = scan_policy(am, ap, ai, aa, au, (nd, np_, nu), model,
                neighbor_geometry=prepare_neighbor_geometry(np_), metrics_only=True)
            assert scanned_actual['sf'][-1] <= .5
            query = np.searchsorted(am, a[:, 0])
            sf = np.array(scanned_actual['sf'])[query]
            assert np.all(sf[:-1] > .5) and sf[-1] <= .5
            item.update(latest_sf=float(sf[-1]), previous_stored_sf=float(sf[-2]),
                        actual_latest_center_m=float(axis_distances(a[-1:, 3:6], None, np_)[0][0]))
            dense_sf=np.array(scanned_actual['sf']);ds=np.diff(am);left,right=dense_sf[:-1],dense_sf[1:]
            bands={'sf_gt2_5_m':float(ds[(left>2.5)&(right>2.5)].sum()),
                   'sf_1_5_to2_5_m':float(ds[(left>1.5)&(right>1.5)&(left<=2.5)&(right<=2.5)].sum()),
                   'sf_1_to1_5_m':float(ds[(left>1)&(right>1)&(left<=1.5)&(right<=1.5)].sum()),
                   'sf_lt1_m':float(ds[(left<1)&(right<1)].sum())}
            assert bands['sf_lt1_m']>=100 and min(v for k,v in bands.items() if k!='sf_lt1_m')>=200
            item['continuous_sf_band_lengths_m']=bands
        result.append(item)
        print(json.dumps(item, ensure_ascii=False), flush=True)
    report = {'passed': True, 'project': ROOT.name, 'well_count': len(meta['wells']),
              'r_wells': 35, 'r_groups': 10, 'r_bypass_cases': 10, 'q_wells': 2,
              'dense_step_m': 1., 'independent_geometry_cases': 80, 'cases': result}
    (OUT / 'geometry-acceptance.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    main()
