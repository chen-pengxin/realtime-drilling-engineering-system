#!/usr/bin/env python3
"""Compare initializers on immutable, fully bound planning request snapshots.

Calls the production calculation in isolated processes without a gateway or
business database. Both methods retain all configured engineering constraints.
The closure arm includes its production fallback and reports whether it ran.
"""
import argparse
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False))


def calculate(args):
    sys.path.insert(0, str(ROOT / 'algorithm-server'))
    import numpy as np
    from app.schemas import PlanningInput
    from app.tasks.replanning import trajectory_planning as planning
    from app.tasks.replanning.initialization import install_seed, verify
    from app.tasks.replanning.worker import calculate as production_calculate

    raw = json.loads(args.input.read_text())
    raw = {k: v for k, v in raw.items() if k in PlanningInput.model_fields}
    raw['random_seed'] = args.seed
    raw['solver'] = args.solver
    options = raw.setdefault('native_options', {})
    # Keep scene resolution, while holding the compared downstream solver fixed.
    for profile in options.get('scenario_profiles', {}).values():
        profile['solver'] = args.solver
    original = planning.direction_closure_initial
    audit = dict(method=args.method, random_seed=args.seed, downstream_solver=args.solver)

    def measured(problem, physical):
        install_seed(problem)
        began = time.perf_counter()
        starts, log = (physical(problem) if args.method == 'physical'
                       else original(problem, physical))
        audit.update(initialization_seconds=time.perf_counter()-began,
                     initialization_log=copy.deepcopy(log), initial_points=[])
        for x in starts:
            e = problem.evaluate(x)
            audit['initial_points'].append(dict(
                controls_dls_toolface_length=problem.unpack(x).tolist(),
                normalized_controls=np.asarray(x).tolist(),
                total_length_m=float(problem.unpack(x)[:, 2].sum()),
                endpoint_nev_m=np.asarray(e['p']).tolist(),
                position_error_m=float(np.linalg.norm(e['position_error'])),
                angle_errors_deg=np.asarray(e['angle_errors']).tolist(),
                dense_check=verify(problem, x)))
        write(args.output, planning.clean_json(audit))
        return starts, log

    planning.direction_closure_initial = measured
    began = time.perf_counter()
    result = production_calculate(raw)
    audit.update(calculation_seconds=time.perf_counter()-began, result=result)
    write(args.output, planning.clean_json(audit))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--seed', type=int, default=17)
    parser.add_argument('--solver', default='SLSQP_ECI', choices=['SLSQP_ECI', 'SLSQP_D2ECI'])
    parser.add_argument('--seconds', type=float, default=30.)
    parser.add_argument('--method', choices=['physical', 'direction_closure'])
    parser.add_argument('--child', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    args.input, args.output = args.input.resolve(), args.output.resolve()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.child:
        calculate(args)
        return
    for method in ['physical', 'direction_closure']:
        output = args.output.with_name(args.output.stem+'-'+method+'.json')
        command = [sys.executable, str(Path(__file__).resolve()), '--child',
                   '--input', str(args.input), '--output', str(output),
                   '--seed', str(args.seed), '--solver', args.solver, '--method', method]
        # Single-thread numerical policy matches the production worker.
        env = {**os.environ, **{k: '1' for k in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS',
               'MKL_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS', 'BLIS_NUM_THREADS')}}
        with output.with_suffix('.log').open('w') as stream:
            try:
                result = subprocess.run(command, cwd=ROOT, env=env, stdout=stream,
                                        stderr=subprocess.STDOUT, timeout=args.seconds)
                if result.returncode:
                    raise RuntimeError(f'{method} failed: {output.with_suffix(".log")}')
            except subprocess.TimeoutExpired:
                partial = json.loads(output.read_text()) if output.exists() else {}
                partial.update(method=method, random_seed=args.seed,
                               overall_deadline_seconds=args.seconds, timed_out=True)
                write(output, partial)
        row = json.loads(output.read_text())
        final = row.get('result', {})
        print(json.dumps(dict(method=method, seed=args.seed,
              initialization_seconds=row.get('initialization_seconds'),
              initial_lengths=[p['total_length_m'] for p in row.get('initial_points', [])],
              fallback=row.get('initialization_log', {}).get('fallback_initializer_used', False),
              status=final.get('status'), length_m=final.get('total_length'),
              error_m=final.get('target_error'), timed_out=row.get('timed_out', False)),
              ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
