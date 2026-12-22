"""Read-only replay of forecasts at every eligible retained R measurement.

No trajectory versions, heads, model training cursors or business data are changed.
The saved UI response supplies the exact model and engineering configuration.
"""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'algorithm-server')]
from verify_ae_obstacle_paper import connect, q, policy_from, _prepare, scan_policy, prepare_neighbor_geometry
from app.shared.trajectory.min_curvature import SurveyStation
from app.tasks.prediction.attitude_v1.runtime import Runtime

OUT = ROOT / 'outputs/r01-r02-spatial-20261212'
FIELDS = ('md', 'inclination', 'azimuth', 'north', 'east', 'tvd')


def main():
    db, _, _ = connect()
    cases = []
    try:
        with db.cursor() as c:
            c.execute('SET TRANSACTION READ ONLY')
            c.execute('START TRANSACTION WITH CONSISTENT SNAPSHOT')
        for number, bore, neighbor in [(1, 1328, 1329), (2, 1330, 1329), (10, 1359, 1358)]:
            live = json.loads((OUT / f'R{number:02d}-system-current.json').read_text())
            defaults = json.loads(q(db, 'SELECT algorithm_defaults_json FROM drilling_engineering_config WHERE config_version=%s',
                                   [live['predicted_network']['engineering_config_version']])[0]['algorithm_defaults_json'])
            def rows(bid, kind):
                version = q(db, 'SELECT survey_version_id FROM drilling_trajectory_head WHERE wellbore_id=%s AND trajectory_kind=%s', [bid, kind])[0]['survey_version_id']
                values = q(db, 'SELECT ' + ','.join(FIELDS) + ' FROM drilling_trajectory_station WHERE survey_version_id=%s ORDER BY md', [version])
                return version, [{k: float(r[k]) for k in FIELDS} for r in values]
            version, actual = rows(bore, 'ACTUAL')
            _, design = rows(bore, 'DESIGN')
            _, offset = rows(neighbor, 'ACTUAL')
            assert version == live['survey_version_id']
            cases.append((number, bore, actual, design, offset, defaults, live))
    finally:
        db.rollback()
        db.close()

    runtime = Runtime()
    report = []
    for number, bore, actual, design, offset, defaults, live in cases:
        model = policy_from(defaults)
        nm, points, _, _, nu = _prepare([SurveyStation(**r) for r in offset], 1., model)
        geometry = prepare_neighbor_geometry(points)
        windows = live['prediction']['result']['prediction_window']
        window_config = dict(zero_length_m=windows['zero_length_m'], rod_length_m=windows['rod_length_m'],
                             control_rods=windows['control_rods'], trend_rods=windows['trend_rods'],
                             enabled_windows=['ZERO', 'NC', 'NP'], display_windows=['NP'])
        records = []
        for end in range(4, len(actual) + 1):
            history = actual[:end]
            predicted = runtime.infer(dict(wellbore_id=bore, stations=history, design_stations=design,
                sensor_offset_m=windows['zero_length_m'], prediction_windows=window_config,
                model_version=live['prediction']['model_version'], auto_incremental_training=False))
            full = [SurveyStation(**r) for r in history]
            full += [SurveyStation(**{k: r[k] for k in FIELDS}) for r in predicted['predicted_stations']]
            md, p, inc, az, u = _prepare(full, 1., model)
            keep = md >= history[-1]['md'] - 1e-6
            sliced = {k: (v[keep] if isinstance(v, np.ndarray) and v.shape[0] == len(md) else v) for k, v in u.items()}
            scan = scan_policy(md[keep], p[keep], inc[keep], az[keep], sliced, (nm, points, nu), model,
                               neighbor_geometry=geometry, metrics_only=True)
            records.append(dict(md=history[-1]['md'], forecast_min_sf=float(np.min(scan['sf']))))
        crossings = [r for r in records if r['forecast_min_sf'] < 1.5]
        item = dict(case=f'R{number:02d}', basis='LOCAL_MODEL_REPLAY_OF_CURRENT_DATABASE',
                    model_version=live['prediction']['model_version'], eligible_measurements=len(records),
                    insufficient_history_measurements=3, records=records,
                    latest_is_first_below_1_5=len(crossings) == 1 and crossings[0] == records[-1],
                    system_latest_sf=live['predicted_network']['minimum_sf'])
        report.append(item)
        (OUT / 'forecast-history-replay.json').write_text(json.dumps(report, indent=2) + '\n')
        print(item['case'], 'first_at_latest=', item['latest_is_first_below_1_5'], 'last_two=', records[-2:], flush=True)
        assert item['latest_is_first_below_1_5']
        assert abs(records[-1]['forecast_min_sf'] - item['system_latest_sf']) < 1e-5


if __name__ == '__main__':
    main()
