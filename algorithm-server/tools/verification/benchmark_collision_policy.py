"""Read-only replay of one saved simulated planning candidate; no DB writes.

Run from the repository root with the algorithm-server Python interpreter.
The baseline is loaded from the supplied Git revision in its own namespace.
"""
import argparse
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import types

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / 'algorithm-server'), str(ROOT / 'scripts')]
from purge_simulated_datasets import connect
from app.tasks.replanning import trajectory_planning as tp, planning_policy
from app.tasks.anticollision import collision_policy as current
from app.tasks.anticollision.evaluation import ErrorModelConfig, _prepare
from wellpath.planning.replanning_problem import path_at
from wellpath.anticollision.uncertainty import interpolate_cov


def load_candidate(plan_id):
    db, *_ = connect()
    try:
        with db.cursor() as cursor:
            cursor.execute('START TRANSACTION READ ONLY')
            cursor.execute('SELECT constraint_json,result_json FROM trajectory_plan WHERE plan_id=%s', (plan_id,))
            row = cursor.fetchone()
            inp, old = json.loads(row['constraint_json']), json.loads(row['result_json'])
            surveys = []
            for version in inp['input_versions']:
                cursor.execute('SELECT md,inclination,azimuth,north,east,tvd FROM drilling_trajectory_station WHERE survey_version_id=%s ORDER BY md', (version['survey_version_id'],))
                stations = [tp.SurveyStation.from_record(r) for r in cursor.fetchall()]
                if not stations:
                    raise ValueError('Referenced trajectory version is unavailable')
                surveys.append(stations)
    finally:
        db.rollback()
        db.close()
    return inp, old, surveys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan-id', type=int, default=2063)
    parser.add_argument('--baseline', default='7257cfd81e48ace75f2f3aff4a179f55e6379b7a')
    parser.add_argument('--repeats', type=int, default=2)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(ROOT):
        raise ValueError('Output must be inside this project')
    source = subprocess.check_output(['git', 'show', args.baseline + ':algorithm-server/app/tasks/anticollision/collision_policy.py'], cwd=ROOT, text=True)
    baseline = types.ModuleType('collision_policy_baseline')
    exec(compile(source, '<baseline collision_policy>', 'exec'), baseline.__dict__)
    inp, old, surveys = load_candidate(args.plan_id)
    policy = ErrorModelConfig(**inp['error_model'])
    constraints = tp.PlanningConstraints(**{k: inp[k] for k in tp.PlanningConstraints.__dataclass_fields__ if k in inp and k != 'error_model'}, error_model=policy)
    start = tp.SteeringState(**{k: inp['start_' + k] for k in tp.SteeringState.__dataclass_fields__})
    profiles = [v.get('uncertainty') for v in inp['input_versions']]
    captured = {}

    class Captured(Exception):
        pass

    def capture(problem, *unused):
        captured['problem'] = problem
        raise Captured()

    original_initial = tp.direction_closure_initial
    tp.direction_closure_initial = capture
    history = [s for s in surveys[0] if s.md <= start.md + 1e-7]
    began = time.perf_counter()
    try:
        tp.plan_trajectory(start, tp.Target(**inp['target']), constraints, solver=inp['solver'], obstacles=surveys[1:],
            max_iterations=inp['max_iterations'], random_seed=old['random_seed'], history=history,
            segment_bounds=inp['segment_bounds'], native_options=inp['native_options'],
            target_inclination=inp.get('target_inclination'), target_azimuth=inp.get('target_azimuth'),
            reference_uncertainty=profiles[0], obstacle_uncertainties=profiles[1:])
    except Captured:
        pass
    finally:
        tp.direction_closure_initial = original_initial
    setup_seconds = time.perf_counter() - began
    problem = captured['problem']
    z = problem.pack(np.array([[s['dogleg'], s['start_toolface_deg'], s['length']] for s in old['segments']]))
    e = problem.evaluate(z)
    ends = np.cumsum(e['physical'][:, 2])
    rel = np.unique(np.r_[np.arange(0., ends[-1], problem.settings['final_scan_step_m']), ends, 0., ends[-1]])
    points, inc, azi = path_at(problem, e, rel)
    md = rel + start.md
    cov = interpolate_cov(e['uncertainty']['md'], e['uncertainty']['cov'], md)
    u = dict(model='iscwsa_rev0', covariance_nev_m2=cov, radius_m=np.sqrt(np.maximum(np.linalg.eigvalsh(cov)[:, -1], 0.)))
    u['_major_axis_radius'] = u['radius_m']
    neighbors = [(v[0], v[1], v[4]) for v in (_prepare(s, constraints.scan_step, policy.for_survey(p)) for s, p in zip(surveys[1:], profiles[1:]))]
    revision=subprocess.check_output(['git','rev-parse',args.baseline],cwd=ROOT,text=True).strip()
    report = dict(plan_id=args.plan_id, baseline_revision=revision, baseline_sha256=hashlib.sha256(source.encode()).hexdigest(),
        reference_stations=len(md), neighbor_count=len(neighbors), neighbor_segments=[len(n[0])-1 for n in neighbors],
        setup_seconds=setup_seconds, scan_step_m=constraints.scan_step, runs={})
    results = {}
    for name, module in [('baseline', baseline), ('optimized', current)]:
        prepared_at = time.perf_counter()
        geometry = [module.prepare_neighbor_geometry(n[1]) for n in neighbors]
        geometry_seconds = time.perf_counter() - prepared_at
        runs = []
        for repeat in range(args.repeats):
            started = time.perf_counter()
            pair_times, sf = [], []
            for neighbor, geom in zip(neighbors, geometry):
                pair_started = time.perf_counter()
                rows = module.scan_policy(md, points, inc, azi, u, neighbor, policy, neighbor_geometry=geom, metrics_only=True)
                pair_times.append(time.perf_counter() - pair_started)
                sf.append(rows['sf'])
            runs.append(dict(total_seconds=time.perf_counter()-started, pair_seconds=pair_times))
            results[name] = np.array(sf)
            print(name, repeat, runs[-1]['total_seconds'], flush=True)
        # Includes dense scan, unchanged continuous centerline, all feasibility checks.
        original_scan = current.scan_policy
        try:
            if name=='baseline':
                adapter=types.ModuleType('app.tasks.replanning.baseline_policy')
                adapter.__package__='app.tasks.replanning'
                current.scan_policy=module.scan_policy
                adapter_source=subprocess.check_output(['git','show',args.baseline+':algorithm-server/app/tasks/replanning/planning_policy.py'],cwd=ROOT,text=True)
                exec(compile(adapter_source,'<baseline planning adapter>','exec'),adapter.__dict__)
                adapter.install_native_policy(problem,constraints,start,surveys[1:],profiles[1:])
            else:
                planning_policy.install_native_policy(problem, constraints, start, surveys[1:], profiles[1:])
            started = time.perf_counter()
            verified = problem.final_verify(z)
            verify_seconds = time.perf_counter() - started
        finally:
            current.scan_policy = original_scan
            if name=='optimized':problem._collision_session.close()
        report['runs'][name] = dict(geometry_seconds=geometry_seconds, scans=runs,
            final_verify_seconds=verify_seconds, check=verified['check'])
    finite = np.isfinite(results['baseline']) & np.isfinite(results['optimized'])
    np.testing.assert_array_equal(np.isfinite(results['baseline']), np.isfinite(results['optimized']))
    np.testing.assert_allclose(results['baseline'], results['optimized'], rtol=2e-12, atol=2e-10)
    report['max_sf_absolute_difference'] = float(np.max(np.abs(results['baseline'][finite] - results['optimized'][finite])))
    report['minimum_sf'] = {k: float(np.min(v)) for k, v in results.items()}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=lambda v: v.tolist() if isinstance(v, np.ndarray) else v.item()), encoding='utf-8')
    print(output, flush=True)


if __name__ == '__main__':
    main()
