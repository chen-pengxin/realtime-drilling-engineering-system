"""Accept actual UI solve responses independently of the generator witness."""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/rq-simulated-20261212'


def main():
    manifest = json.loads((OUT / 'manifest.json').read_text())
    database = json.loads((OUT / 'database-acceptance.json').read_text())
    arrays = np.load(OUT / 'database-trajectories.npz')
    records = []
    for own in manifest['wells']:
        if own['role'] != 'BYPASS':
            continue
        prefix = 'R' + own['group'][-2:]
        path = OUT / (prefix + '-system-replanning.json')
        if not path.exists():
            continue
        result = json.loads(path.read_text())
        request = json.loads((OUT / (prefix + '-system-request.json')).read_text())
        identity = next(w for w in database['wells'] if w['well_name'] == own['name'])
        actual = arrays[own['name'] + ':actual']
        design = arrays[own['name'] + ':design']
        stations = np.array([[row[k] for k in ('md', 'inclination', 'azimuth', 'north', 'east', 'tvd')]
                             for row in result['trajectory']], float)
        assert identity['well_id'] == request['well_id']
        assert identity['well_group_id'] == request['well_group_id']
        assert result['feasible_solution'] and not result['constraint_violations'], prefix
        assert np.max(abs(stations[0] - actual[-1])) < 1e-5
        configuration = result['solver_metadata']['configuration']
        expected = 'arc' if own['case_type'] in ('b', 'd') else 'arc-straight'
        assert request['native_options']['trajectory_mode'] == configuration['trajectory_mode'] == expected
        assert len(result['segments']) == 3
        assert (result['segments'][1]['dogleg'] == 0) if expected == 'arc-straight' else all(s['dogleg'] > 0 for s in result['segments'])
        assert max(s['dogleg'] for s in result['segments']) <= 6.00001
        target = design[np.argmin(abs(design[:, 0] - own['first_target_md']))]
        error = float(np.linalg.norm(stations[-1, 3:6]-target[3:6]))
        assert error <= request['target_tolerance_m']
        sf = float(result['solver_metadata']['minimum_sf'])
        distance = float(result['solver_metadata']['minimum_centerline_distance_m'])
        assert sf > 1.5 and distance > 20
        collision = result['collision_evaluation']
        assert collision['status'] == 'COMPLETED' and not collision.get('failed_pairs')
        scan_sf = float(collision['minimum_sf'])
        scan_distance = float(collision['min_distance'])
        assert scan_sf > 1.5 and scan_distance > 20, (prefix, scan_sf, scan_distance)
        assert configuration['minimum_sf'] >= 1.5 and configuration['centerline_min_distance_m'] >= 20
        closed = stations[:, 3:5]-own['obstacle_cross_point'][:2]
        closed = np.vstack([closed, closed[0]])
        winding = float(np.arctan2(np.linalg.det(np.stack([closed[:-1], closed[1:]], axis=1)),
                                  np.einsum('ij,ij->i', closed[:-1], closed[1:])).sum()/(2*np.pi))
        records.append(dict(case=prefix, well=own['name'], case_type=own['case_type'],
                            combination=expected, status=result['status'],
                            converged=result['solver_converged'], target_error_m=error,
                            minimum_sf=min(sf, scan_sf), minimum_centerline_m=min(distance, scan_distance),
                            native_minimum_sf=sf, configured_scan_minimum_sf=scan_sf,
                            configured_scan_minimum_centerline_m=scan_distance,
                            enclosure_winding=winding, enclosure_required_for_result=False,
                            actual_system_result=True,
                            plan_id=result.get('plan_id'), history_record_key=result.get('history_record_key')))
    report = dict(project=ROOT.name, passed=len(records) == 10, saved_results_passed=True, cases=records,
                  expected_cases=10, verified_cases=len(records),
                  unverified_cases=[f'R{i:02d}' for i in range(1, 11)
                                    if f'R{i:02d}' not in {r['case'] for r in records}],
                  covered_types=sorted({r['case_type'] for r in records}),
                  reference_witness_used_as_result=False)
    (OUT / 'system-planning-acceptance.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(report, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
