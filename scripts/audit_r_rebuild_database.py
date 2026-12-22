"""Read-only acceptance of imported R inputs and their latest system plans."""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'algorithm-server')]
from verify_ae_obstacle_paper import (
    FIELDS, SurveyStation, _prepare, axis_distances, connect, policy_from,
    prepare_neighbor_geometry, q, scan_policy, tangents,
)
from app.tasks.prediction.attitude_v1.runtime import Runtime

OUT = ROOT / 'outputs/r-rebuild-20261213'


def main():
    db, _, _ = connect()
    plans, accepted = [], []
    runtime = Runtime()
    try:
        with db.cursor() as cursor:
            cursor.execute('SET TRANSACTION READ ONLY')
            cursor.execute('START TRANSACTION WITH CONSISTENT SNAPSHOT')
        config = q(db, 'SELECT config_version,algorithm_defaults_json FROM drilling_engineering_config ORDER BY config_version DESC LIMIT 1')[0]
        defaults = json.loads(config['algorithm_defaults_json'])
        model = policy_from(defaults)
        automation = defaults['automation']
        threshold = float(automation['replanningSfThreshold'])
        assert threshold == 1.9
        assert automation['replanningTriggerMode'] == 'FIRST_CROSSING'
        assert automation['replanningCollisionPosition'] == 'NP'
        prediction = defaults['prediction']
        window = prediction['trajectoryAssessment']
        windows = dict(zero_length_m=prediction['sensorOffsetM'],
                       rod_length_m=window['rodLengthM'], control_rods=window['controlRods'],
                       trend_rods=window['trendRods'], enabled_windows=window['enabledWindows'],
                       display_windows=window['displayWindows'])
        cache = {}

        def load(vid):
            if vid not in cache:
                version = q(db, 'SELECT reference_json FROM drilling_trajectory_version WHERE survey_version_id=%s', [vid])[0]
                stations = q(db, 'SELECT ' + ','.join(FIELDS) + ' FROM drilling_trajectory_station WHERE survey_version_id=%s ORDER BY md', [vid])
                stations = [{k: float(row[k]) for k in FIELDS} for row in stations]
                profile = json.loads(version['reference_json']).get('uncertainty')
                cache[vid] = stations, model.for_survey(profile)
            return cache[vid]

        for n in range(1, 11):
            source = json.loads((OUT / f'R{n:02d}-final.json').read_text())
            identity = source['identity']
            well, bore = identity['well_id'], identity['wellbore_id']
            plan_id = q(db, 'SELECT MAX(plan_id) id FROM trajectory_plan WHERE well_id=%s', [well])[0]['id']
            plan = q(db, 'SELECT * FROM trajectory_plan WHERE plan_id=%s', [plan_id])[0]
            result, request = json.loads(plan['result_json']), json.loads(plan['constraint_json'])
            heads = {r['trajectory_kind']: r['survey_version_id'] for r in q(db, 'SELECT trajectory_kind,survey_version_id FROM drilling_trajectory_head WHERE wellbore_id=%s', [bore])}
            assert plan['current_survey_version_id'] == heads['ACTUAL']
            actual, own_model = load(heads['ACTUAL'])
            design, _ = load(heads['DESIGN'])
            a = np.array([[r[k] for k in FIELDS] for r in actual])
            d = np.array([[r[k] for k in FIELDS] for r in design])
            assert len(d) > len(a) and np.max(np.abs(a - d[:len(a)])) < 2e-5
            target = json.loads(q(db, 'SELECT geometry_json FROM drilling_target WHERE target_id=%s AND status=\'ACTIVE\'', [plan['target_id']])[0]['geometry_json'])
            target_pos = np.array([target[k] for k in ('north', 'east', 'tvd')])
            depth_gap = float(target_pos[2] - a[-1, 5])
            gap = float(np.linalg.norm(target_pos - a[-1, 3:6]))
            assert depth_gap > 60 and gap > 200

            inputs = request['input_versions']
            neighbors = []
            for item in inputs:
                if item['role'] != 'NEIGHBOR':
                    continue
                stations, neighbor_model = load(item['survey_version_id'])
                nm, points, _, _, nu = _prepare([SurveyStation(**s) for s in stations], float(defaults['scanStep']), neighbor_model)
                neighbors.append((nm, points, nu, prepare_neighbor_geometry(points)))
            assert neighbors
            records = []
            for end in range(4, len(actual) + 1):
                history = actual[:end]
                pred = runtime.infer(dict(wellbore_id=bore, stations=history, design_stations=design,
                                          sensor_offset_m=prediction['sensorOffsetM'], prediction_windows=windows,
                                          model_version=prediction['activeRuntimeVersion'], auto_incremental_training=False))
                full = [SurveyStation(**r) for r in history] + [SurveyStation(**{k: r[k] for k in FIELDS}) for r in pred['predicted_stations']]
                md, points, inc, azi, uncertainty = _prepare(full, float(defaults['scanStep']), own_model)
                forecast_end = max(r['md'] for r in pred['predicted_stations'])
                keep = (md >= pred['bit_md'] - 1e-6) & (md <= forecast_end + 1e-6)
                sliced = {k: v[keep] if isinstance(v, np.ndarray) and v.shape[0] == len(md) else v for k, v in uncertainty.items()}
                sf = min(float(np.min(scan_policy(md[keep], points[keep], inc[keep], azi[keep], sliced,
                    (nm, np_, nu), model, neighbor_geometry=geometry, metrics_only=True)['sf']))
                    for nm, np_, nu, geometry in neighbors)
                records.append(dict(md=history[-1]['md'], np_sf=sf))
            crossed = [row for row in records if row['np_sf'] < threshold]
            assert len(crossed) == 1 and crossed[0] == records[-1], (n, crossed, records[-2:])
            assert min(row['np_sf'] for row in records[:-1]) >= threshold
            layout = result['scene_audit']['bypass_layout']
            # The complete audit lives under solver_metadata; the top-level
            # constraint_audit contains target-region checks only.
            audit = result['solver_metadata']['constraint_audit']
            rates = result['rate_audit']
            lengths = [s['length_m'] for s in result['segments']]
            assert result['feasible_solution'] and not result['constraint_violations']
            assert audit['feasible'] and audit.get('verification_complete', True)
            assert audit['minimum_sf'] > 1.5 and audit['minimum_centerline_distance_m'] > 5
            assert audit['maximum_dls_deg_per_30m'] < 10
            assert rates['maximum_inclination_rate_deg_per_30m'] < 8
            assert rates['maximum_azimuth_rate_deg_per_30m'] < 8
            assert len(lengths) == 3 and min(lengths) >= 10 and max(lengths) <= 1800
            assert layout['method'] == 'D2' and layout['d1_m'] < 20
            assert layout['layout'] == ('ALA' if layout['d2_m'] >= 20 else 'AAA')
            assert layout['case_type'] == source['case_type'].upper()
            assert request['minimum_sf'] == 1.5 and request['centerline_min_distance_m'] == 5
            assert request['min_segment_length'] == 10 and request['max_segment_length'] == 1800
            row = dict(case=f'R{n:02d}', plan_id=plan_id, status=result['status'], feasible=True,
                       actual_version=heads['ACTUAL'], design_version=heads['DESIGN'],
                       target_id=plan['target_id'], case_type=layout['case_type'], layout=layout['layout'],
                       latest_np_sf=records[-1]['np_sf'], previous_np_sf=records[-2]['np_sf'],
                       minimum_earlier_np_sf=min(r['np_sf'] for r in records[:-1]), latest_is_first_np_crossing=True,
                       d1_m=layout['d1_m'], d2_m=layout['d2_m'], target_depth_delta_m=depth_gap, target_gap_m=gap,
                       minimum_sf=audit['minimum_sf'], minimum_centerline_m=audit['minimum_centerline_distance_m'],
                       maximum_dls=audit['maximum_dls_deg_per_30m'],
                       maximum_inc_rate=rates['maximum_inclination_rate_deg_per_30m'],
                       maximum_azi_rate=rates['maximum_azimuth_rate_deg_per_30m'], segment_lengths_m=lengths,
                       actual_design_prefix_equal=True, replay=records)
            accepted.append(row)
            plans.append(dict(plan_id=plan_id, well_id=well, status=result['status'], feasible=True,
                              violations=result['constraint_violations'], layout=layout, constraint_audit=audit,
                              rate_audit=rates, execution=result['execution']))
            print(row['case'], row['status'], 'NP', row['previous_np_sf'], '->', row['latest_np_sf'], 'SF', row['minimum_sf'], flush=True)
        assert {r['case_type'] for r in accepted} == set('ABCD')
        report = dict(project=ROOT.name, config_version=config['config_version'], threshold=threshold,
                      evaluation_position='NP', trigger_mode='FIRST_CROSSING', cases=accepted, passed=True)
        (OUT / 'database-acceptance.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
        (OUT / 'system-plans.json').write_text(json.dumps(plans, ensure_ascii=False, indent=2) + '\n')
    finally:
        db.rollback()
        db.close()


if __name__ == '__main__':
    main()
