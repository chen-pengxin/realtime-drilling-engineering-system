"""Read-only model/geometry search for the first R10 forecast SF below 1.5."""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'algorithm-server'), str(ROOT / 'scripts')]
from verify_ae_obstacle_paper import policy_from, _prepare, scan_policy, prepare_neighbor_geometry
from app.shared.trajectory.min_curvature import SurveyStation, interpolate_segment
from app.tasks.prediction.attitude_v1.runtime import Runtime

OUT = ROOT / 'outputs/r10-np-first-20261212'
FIELDS = ('md', 'inclination', 'azimuth', 'north', 'east', 'tvd')


def main():
    data = json.loads((OUT / 'before-database.json').read_text())
    numeric = lambda rows: [{k: float(r[k]) for k in FIELDS} for r in rows]
    actual = numeric(data['trajectories']['ACTUAL'])
    design = numeric(data['trajectories']['DESIGN'])
    neighbor = numeric(data['neighbor'])
    settings = data['defaults']['prediction']
    windows = dict(zero_length_m=settings['sensorOffsetM'], rod_length_m=9,
                   control_rods=1, trend_rods=3, enabled_windows=['ZERO', 'NC', 'NP'], display_windows=['NP'])
    model = policy_from(data['defaults'])
    nm, np_, _, _, nu = _prepare([SurveyStation(**r) for r in neighbor], 1., model)
    geometry = prepare_neighbor_geometry(np_)
    runtime = Runtime()
    records = []
    appended = []
    coarse = [r for r in design if actual[-1]['md'] < r['md'] < 2165.94]
    previous_search = OUT / 'candidate-assessments.json'
    if previous_search.exists():
        previous_records = json.loads(previous_search.read_text())
        failed = next((i for i, r in enumerate(previous_records) if r['forecast_min_sf'] < 1.5), None)
        if failed is not None and failed > 0:
            lo, hi = previous_records[failed-1]['md'], previous_records[failed]['md']
            a, b = [SurveyStation(**next(r for r in design if abs(r['md']-value) < 1e-6)) for value in (lo, hi)]
            refined = [{k: getattr(interpolate_segment(a, b, float(md)), k) for k in FIELDS}
                       for md in np.arange(lo+1., hi, 1.)]
            coarse = [r for r in coarse if r['md'] <= lo] + refined + [r for r in coarse if r['md'] >= hi]
    for row in [None] + coarse:
        if row is not None:
            appended.append(row)
        history = actual + appended
        prediction = runtime.infer(dict(wellbore_id=1359, stations=history, design_stations=design,
            sensor_offset_m=settings['sensorOffsetM'], prediction_windows=windows,
            model_version=settings['activeRuntimeVersion'], auto_incremental_training=False))
        full = [SurveyStation(**r) for r in history]
        full += [SurveyStation(**{k: r[k] for k in FIELDS}) for r in prediction['predicted_stations']]
        md, points, inc, azi, uncertainty = _prepare(full, 1., model)
        keep = md >= history[-1]['md'] - 1e-6
        u = {k: (v[keep] if isinstance(v, np.ndarray) and v.shape[0] == len(md) else v)
             for k, v in uncertainty.items()}
        scan = scan_policy(md[keep], points[keep], inc[keep], azi[keep], u, (nm, np_, nu), model,
                           neighbor_geometry=geometry, metrics_only=True)
        sf = float(np.min(scan['sf']))
        record = dict(md=history[-1]['md'], forecast_min_sf=sf,
                      end_md=prediction['predicted_pose']['md'], end_inclination=prediction['predicted_pose']['inclination'])
        records.append(record)
        print(json.dumps(record), flush=True)
        (OUT / 'candidate-assessments.json').write_text(json.dumps(records, indent=2)+'\n')
        if sf < 1.5:
            (OUT / 'candidate-prediction.json').write_text(json.dumps(prediction, indent=2)+'\n')
            (OUT / 'append-stations.json').write_text(json.dumps(appended, indent=2)+'\n')
            import csv
            with (OUT / 'R10-实钻续测.csv').open('w', newline='', encoding='utf-8-sig') as stream:
                writer = csv.writer(stream)
                writer.writerow(['MD(m)', 'Inclination(deg)', 'Azimuth(deg)', 'North(m)', 'East(m)', 'TVD(m)'])
                writer.writerows([[f'{r[k]:.6f}' for k in FIELDS] for r in appended])
            return
    raise RuntimeError('原设计风险段内未找到预测SF首次小于1.5的位置')


if __name__ == '__main__':
    main()
