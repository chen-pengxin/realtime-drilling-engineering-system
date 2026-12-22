"""Bound the complete native planning job, including initialization and audit.

The native optimizer's per-run timer does not cover feasible-start search or
the final network evaluation. A disposable process gives the service a real
deadline without leaving a timed-out numerical thread consuming CPU.
"""
import json
from contextlib import contextmanager
import orjson
import logging
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import os
from pathlib import Path
import queue
import signal
from app.shared import subprocess_safe as subprocess
import sys
import threading
import time

from app.shared.runtime_configuration import get as runtime_value
_worker_count = runtime_value('planning.workers')
_slots = threading.BoundedSemaphore(_worker_count)
from .algorithms import ALGORITHMS as _ALL_SOLVERS
from .diagnostics import candidate_rank, finish_diagnostics


class _PersistentWorker:
    """One resident numerical worker with kill-and-replace timeout handling."""

    def __init__(self):
        self._lock = threading.Lock()
        self._process = None
        self._start()

    @staticmethod
    def _environment():
        return {**os.environ, 'OMP_NUM_THREADS': str(runtime_value('planning.numericThreads')), 'OPENBLAS_NUM_THREADS': str(runtime_value('planning.numericThreads')),
                'MKL_NUM_THREADS': str(runtime_value('planning.numericThreads')), 'VECLIB_MAXIMUM_THREADS':str(runtime_value('planning.numericThreads')), 'BLIS_NUM_THREADS':str(runtime_value('planning.numericThreads')), 'PYTHONFAULTHANDLER': '1'}

    def _start(self, deadline=None, cancelled=None):
        def check_budget():
            if cancelled is not None and cancelled.is_set():
                raise PlanningWorkerFailed('并行组已有结果，该算法已停止')
            if deadline is not None and time.monotonic() >= deadline:
                raise PlanningDeadline('再规划已达到最大等待时间，计算进程初始化已终止')
        check_budget()
        working_directory = str(Path(__file__).resolve().parents[3])
        command = [sys.executable, '-m', 'app.tasks.replanning.persistent_worker']
        if os.name == 'posix' and sys.platform != 'darwin':
            bootstrap = ('import os,sys; os.setsid(); os.chdir(sys.argv[1]); '
                         'os.execvpe(sys.argv[2],sys.argv[2:],os.environ)')
            command = [sys.executable, '-c', bootstrap, working_directory, *command]
        legacy_spawn = os.name == 'posix' and sys.platform != 'darwin'
        self._process = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, bufsize=1,
            cwd=None if legacy_spawn else working_directory,
            start_new_session=os.name == 'posix' and not legacy_spawn,
            env=self._environment(), close_fds=not legacy_spawn)
        ready=queue.Queue(maxsize=1)
        process=self._process
        threading.Thread(target=lambda:ready.put(process.stdout.readline()),daemon=True).start()
        try:
            startup_deadline = time.monotonic() + runtime_value('planning.startupSeconds')
            while True:
                check_budget()
                remaining = startup_deadline - time.monotonic()
                if remaining <= 0:
                    raise queue.Empty()
                try:
                    line = ready.get(timeout=min(0.05, remaining))
                    break
                except queue.Empty:
                    continue
            check_budget()
            if orjson.loads(line)!={'ready':True}:
                raise ValueError('invalid worker readiness')
        except (PlanningDeadline, PlanningWorkerFailed):
            self._stop()
            raise
        except (queue.Empty,ValueError) as error:
            self._stop()
            raise PlanningWorkerFailed('再规划计算进程初始化失败') from error

    def _stop(self):
        process = self._process
        self._process = None
        if process is None:
            return
        if process.poll() is None:
            try:
                if os.name == 'posix':
                    os.killpg(process.pid, signal.SIGKILL)
                else:
                    process.kill()
            except ProcessLookupError:
                process.kill()
        try:
            process.communicate(timeout=1)
        except Exception:
            pass

    def run(self, payload, seconds, cancelled=None, deadline=None):
        with self._lock:
            deadline = deadline if deadline is not None else time.monotonic() + seconds
            if time.monotonic() >= deadline:
                raise PlanningDeadline('再规划已达到最大等待时间，计算已终止')
            if cancelled is not None and cancelled.is_set():
                raise PlanningWorkerFailed('并行组已有结果，该算法已停止')
            if self._process is None or self._process.poll() is not None:
                self._stop()
                self._start(deadline, cancelled)
            # Checkpoints are throttled by the worker. An unbounded queue lets
            # its reader terminate even when the deadline stops consumption.
            response_queue = queue.Queue()

            process=self._process
            def read_response():
                try:
                    while True:
                        line = process.stdout.readline()
                        response_queue.put(line if line else None)
                        if not line or not line.startswith('{"checkpoint":'):
                            break
                except Exception:
                    response_queue.put(None)

            reader = threading.Thread(target=read_response, name='planning-worker-reader', daemon=True)
            reader.start()
            checkpoint = None
            def checkpoint_failure(message):
                if checkpoint is None:
                    return None
                checkpoint.update(status='FAILED', stop_reason='SOLVER_ERROR', time_limit_reached=False,
                                  solver=payload.get('solver'), failure_reason='SOLVER_ERROR')
                checkpoint['constraint_violations'] = [
                    row for row in checkpoint.get('constraint_violations', [])
                    if not row.startswith('达到最长等待时间')]
                checkpoint['constraint_violations'].append(message+'；返回异常前候选，最终约束及防碰核验未完成')
                checkpoint['solver_metadata']['actual_solver'] = payload.get('solver')
                checkpoint['solver_metadata']['report'].update(status='solver_error', runs=[{'message': message}])
                return finish_diagnostics(checkpoint)
            try:
                from app.shared.runtime_configuration import worker_values
                frame = {**payload, '_runtime_configuration': worker_values()}
                self._process.stdin.write(orjson.dumps(frame,option=orjson.OPT_SERIALIZE_NUMPY).decode('utf-8') + '\n')
                self._process.stdin.flush()
                while True:
                    if cancelled is not None and cancelled.is_set():
                        self._stop()
                        if checkpoint is not None and time.monotonic() >= deadline:
                            checkpoint['solver']=payload.get('solver')
                            checkpoint['solver_metadata']['actual_solver']=payload.get('solver')
                            return finish_diagnostics(checkpoint)
                        raise PlanningWorkerFailed('并行组已有结果，该算法已停止')
                    remaining=deadline-time.monotonic()
                    if remaining<=0:raise queue.Empty()
                    try:
                        line=response_queue.get(timeout=min(.05,remaining))
                        if line and line.startswith('{"checkpoint":'):
                            checkpoint=orjson.loads(line)['checkpoint']
                            continue
                        break
                    except queue.Empty:
                        if time.monotonic()>=deadline:raise
            except queue.Empty as exc:
                # Stop before returning; replacement startup belongs to the
                # next request's budget, not an already expired deadline.
                self._stop()
                if checkpoint is not None:
                    checkpoint['solver']=payload.get('solver')
                    checkpoint['solver_metadata']['actual_solver']=payload.get('solver')
                    return finish_diagnostics(checkpoint)
                raise PlanningDeadline(
                    f'再规划已达到 {seconds:g} 秒最大等待时间，计算已终止；算法未在等待时间内返回结果。') from exc
            except (BrokenPipeError, OSError) as exc:
                self._stop()
                if checkpoint is not None:
                    return checkpoint_failure('再规划计算进程异常退出：'+str(exc))
                raise PlanningWorkerFailed('再规划计算进程异常退出，任务已结束。请检查算法服务日志后重试。') from exc
            if not line:
                self._stop()
                if checkpoint is not None:
                    return checkpoint_failure('再规划计算进程异常退出')
                raise PlanningWorkerFailed('再规划计算进程异常退出，任务已结束。请检查算法服务日志后重试。')
            try:
                response = orjson.loads(line)
            except (ValueError, TypeError) as exc:
                self._stop()
                if checkpoint is not None:
                    return checkpoint_failure('再规划计算进程返回了无效结果')
                raise PlanningWorkerFailed('再规划计算进程返回了无效结果，任务已结束。') from exc
            if response.get('error'):
                if checkpoint is not None:
                    return checkpoint_failure(response['error'])
                raise ValueError(response['error'])
            result = response['result']
            result.setdefault('timing', {}).update(response.get('worker_timing') or {})
            return result


class _PersistentWorkerPool:
    def __init__(self, count):
        self._count = count
        self._lock = threading.Lock()
        self._workers = None
        self._available = queue.Queue()

    def warm(self):
        with self._lock:
            if self._workers is not None:
                return
            self._workers = [_PersistentWorker() for _ in range(self._count)]
            for worker in self._workers:
                self._available.put(worker)

    def run(self, payload, seconds, cancelled=None, deadline=None):
        if cancelled is not None and cancelled.is_set():raise PlanningWorkerFailed('并行任务已停止')
        self.warm()
        deadline = deadline if deadline is not None else time.monotonic() + seconds
        while True:
            if cancelled is not None and cancelled.is_set():
                raise PlanningWorkerFailed('并行组已有结果，该算法已停止')
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise PlanningDeadline(f'再规划已达到 {seconds:g} 秒最大等待时间，计算已终止；算法未在等待时间内返回结果。')
            try:
                worker = self._available.get(timeout=min(0.05, remaining))
                break
            except queue.Empty:
                continue
        try:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise PlanningDeadline(f'再规划已达到 {seconds:g} 秒最大等待时间，计算已终止；算法未在等待时间内返回结果。')
            return worker.run(payload, remaining, cancelled, deadline)
        finally:
            self._available.put(worker)

    def close(self):
        with self._lock:
            workers, self._workers = self._workers, None
        for worker in workers or []:
            with worker._lock:
                worker._stop()


_persistent_workers = _PersistentWorkerPool(_worker_count)
# Keep the comparison independent from single-algorithm requests. Bound
# numerical concurrency to avoid competing full-neighbor oracles starving
# the first valid result on a workstation.
_race_workers=min(len(_ALL_SOLVERS), runtime_value('planning.raceWorkers'))
class _PlanningRacePools:
    def __init__(self, jobs, solvers):
        self.pools = [_PersistentWorkerPool(solvers) for _ in range(jobs)]
        self.available = queue.Queue()
        for pool in self.pools:
            self.available.put(pool)

    @contextmanager
    def lease(self, deadline):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise PlanningDeadline('再规划等待计算资源超时')
        try:
            pool = self.available.get(timeout=remaining)
        except queue.Empty as error:
            raise PlanningDeadline('再规划等待计算资源超时') from error
        try:
            yield pool
        finally:
            self.available.put(pool)

    def warm(self):
        for pool in self.pools:
            pool.warm()

    def close(self):
        for pool in self.pools:
            pool.close()


_all_persistent_workers = _PlanningRacePools(_worker_count, _race_workers)


class PlanningBusy(RuntimeError):
    pass


class PlanningDeadline(RuntimeError):
    pass


class PlanningWorkerFailed(RuntimeError):
    pass


def _run_worker(payload, seconds, command=None, pool=None, deadline=None):
    # A worker runs one optimizer; public ALL requests are expanded above it.
    payload={**payload,'solver':payload.get('solver','SLSQP')}
    # Tests and explicit commands retain the disposable-process behavior. The
    # production path reuses a prewarmed process to remove import/startup cost.
    if command is None:
        return (pool or _persistent_workers).run(payload, seconds, deadline=deadline)
    env = {**os.environ, 'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1', 'VECLIB_MAXIMUM_THREADS':'1', 'BLIS_NUM_THREADS':'1',
           'PYTHONFAULTHANDLER': '1'}
    command=command or [sys.executable, '-m', 'app.tasks.replanning.worker']
    working_directory=str(Path(__file__).resolve().parents[3])
    legacy_spawn = os.name == 'posix' and sys.platform != 'darwin'
    if legacy_spawn:
        # Retain the established posix_spawn path on non-macOS POSIX hosts.
        bootstrap='import os,sys; os.setsid(); os.chdir(sys.argv[1]); os.execvpe(sys.argv[2],sys.argv[2:],os.environ)'
        command=[sys.executable,'-c',bootstrap,working_directory,*command]
    process = subprocess.Popen(command,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        cwd=None if legacy_spawn else working_directory, env=env,
        start_new_session=os.name=='posix' and not legacy_spawn, close_fds=not legacy_spawn)
    try:
        remaining = max(0.0, (deadline - time.monotonic()) if deadline is not None else seconds)
        output, diagnostic = process.communicate(json.dumps(payload, allow_nan=False), timeout=remaining)
    except BaseException as exc:
        if process.poll() is None:
            if os.name == 'posix':
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    # The deadline may expire before bootstrap calls setsid.
                    process.kill()
            else:
                process.kill()
        process.communicate()
        if isinstance(exc, subprocess.TimeoutExpired):
            raise PlanningDeadline(f'再规划已达到 {seconds:g} 秒最大等待时间，计算已终止；算法未在等待时间内返回结果。') from exc
        raise
    if process.returncode != 0:
        logging.getLogger(__name__).error('Planning worker exit %s: %s',process.returncode,diagnostic[-6000:])
        raise PlanningWorkerFailed('再规划计算进程异常退出，任务已结束。请检查算法服务日志后重试。')
    try:
        response = json.loads(output)
    except (ValueError, TypeError) as exc:
        raise PlanningWorkerFailed('再规划计算进程返回了无效结果，任务已结束。') from exc
    if response.get('error'):
        raise ValueError(response['error'])
    result = response['result']
    result.setdefault('timing', {}).update(response.get('worker_timing') or {})
    return result


def _run_all_algorithms(payload, seconds, deadline=None):
    deadline = deadline if deadline is not None else time.monotonic() + seconds
    with _all_persistent_workers.lease(deadline) as numerical_pool:
        return _run_all_algorithms_in_pool(payload, seconds, deadline, numerical_pool)


def _run_all_algorithms_in_pool(payload, seconds, deadline, numerical_pool):
    """Race all native optimizers and return the first valid plan.

    All registered algorithms receive identical input.  The first result that has a
    usable trajectory and passes the worker's terminal validation wins; later
    results are discarded.  This keeps the response latency equal to the
    fastest solver instead of waiting for the slowest or comparing objective
    values after all solvers finish.
    """
    started = time.monotonic()
    deadline = deadline if deadline is not None else started + seconds
    from .geometry_wire import compact_obstacles
    request = compact_obstacles(payload.model_dump() if hasattr(payload, 'model_dump') else dict(payload))
    cancelled=threading.Event()
    class RacePool:
        def run(self,payload,budget,deadline=None):
            return numerical_pool.run(payload,budget,cancelled,deadline)
    race_pool=RacePool()
    executor = ThreadPoolExecutor(max_workers=len(_ALL_SOLVERS), thread_name_prefix='planning-all')
    futures = {}
    # Schedule the endpoint chart first; all registered algorithms remain in
    # the race, within a bounded numerical pool and one shared deadline.
    for solver in sorted(_ALL_SOLVERS,key=lambda value:value!='SLSQP_ECI'):
        item = dict(request)
        item['solver'] = solver
        futures[executor.submit(_run_worker, item, seconds, None, race_pool, deadline)] = solver

    finished = []
    winner = None
    try:
        pending = set(futures)
        while pending:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            done, pending = wait(pending, timeout=remaining, return_when=FIRST_COMPLETED)
            if not done:
                break
            for future in done:
                solver = futures[future]
                try:
                    value = future.result()
                    finished.append((solver, value, None))
                    status = str(value.get('status') or '').upper() if isinstance(value, dict) else ''
                    valid = (status in {'SUCCESS', 'FEASIBLE_NOT_CONVERGED', 'BEST_EFFORT'}
                             and bool(value.get('trajectory')) and bool(value.get('feasible_solution')))
                    if valid and winner is None:
                        winner = (solver, value)
                        break
                except Exception as exc:  # a failed solver does not hide other answers
                    finished.append((solver, None, exc))
            if winner is not None:
                break
    finally:
        # Stop sibling numerical processes as soon as one verified result
        # wins; their pool slots must not stay busy until the full deadline.
        cancelled.set()
        for future in futures:
            if not future.done():
                future.cancel()
        executor.shutdown(wait=True, cancel_futures=True)

    # A worker interrupted at the deadline may have returned its last geometry
    # checkpoint while the race was stopping. Retain it as unverified output.
    observed = {solver for solver, _, _ in finished}
    for future, solver in futures.items():
        if solver in observed or future.cancelled():
            continue
        try:
            finished.append((solver, future.result(), None))
        except Exception as exc:
            finished.append((solver, None, exc))

    if winner is None:
        # An infeasible candidate still contains the final numerical result.
        # Keep it for diagnosis instead of replacing it with an empty failure.
        errors = [error for _, _, error in finished if error is not None]
        all_deadline = errors and all(isinstance(error, PlanningDeadline) for error in errors)
        candidates = [(solver, value) for solver, value, _ in finished
                      if isinstance(value, dict) and value.get('trajectory')]
        if candidates:
            selected_solver, best = min(candidates, key=lambda item: candidate_rank(item[1]))
            best = dict(best)
            best['candidate_selection'] = 'MINIMUM_SCALED_VIOLATION_THEN_TARGET_ERROR_THEN_LENGTH'
        else:
            returned = [(solver, value) for solver, value, _ in finished if isinstance(value, dict)]
            selected_solver, best = returned[0] if returned else (None, {})
            best = {**best, 'status': 'TIMEOUT' if all_deadline or time.monotonic() >= deadline else 'FAILED',
                'solver_converged': False, 'feasible_solution': False,
                'stop_reason': 'MAX_WAIT_SECONDS' if all_deadline or time.monotonic() >= deadline else 'NO_CANDIDATE',
                'time_limit_reached': bool(all_deadline or time.monotonic() >= deadline),
                'trajectory': [], 'segments': [],
                'constraint_violations': best.get('constraint_violations') or [str(errors[0]) if errors else '所有算法均未生成候选轨迹'],
                'solver_metadata': best.get('solver_metadata') or {'engine': 'well_control_iscwsa', 'actual_solver': selected_solver}}
    else:
        selected_solver, best = winner
        best = dict(best)

    finish_diagnostics(best)
    completed = {solver: (value, error) for solver, value, error in finished}
    diagnostics = []
    for solver in _ALL_SOLVERS:
        value, error = completed.get(solver, (None, None))
        if isinstance(value, dict):
            finish_diagnostics(value)
            row = {'solver': solver, 'status': value.get('status'), 'stop_reason': value.get('stop_reason'),
                   'candidate_available': bool(value.get('trajectory')), 'feasible_solution': bool(value.get('feasible_solution')),
                   'target_error': value.get('target_error'), 'total_length': value.get('total_length'),
                   'failure_reasons': value['diagnostics']['failure_reasons'],
                   'solver_messages': value['diagnostics']['solver_messages']}
        else:
            timeout = isinstance(error, PlanningDeadline) or (winner is None and time.monotonic() >= deadline)
            row = {'solver': solver, 'status': 'TIMEOUT' if timeout else ('FAILED' if error else 'CANCELLED'),
                   'stop_reason': 'MAX_WAIT_SECONDS' if timeout else ('SOLVER_ERROR' if error else 'PARALLEL_WINNER_SELECTED'),
                   'candidate_available': False, 'feasible_solution': False,
                   'failure_reasons': [str(error) if error else ('达到统一等待上限，未返回候选' if timeout else '已有通过核验的结果，停止该算法')]}
        diagnostics.append(row)
    best['diagnostics']['algorithms'] = diagnostics
    best['diagnostics']['parallel_deadline_reached'] = winner is None and time.monotonic() >= deadline

    best['solver'] = 'ALL'
    best['selected_solver'] = selected_solver
    best['solver_selection'] = 'ALL'
    best.setdefault('solver_metadata', {})['selected_solver'] = selected_solver
    best.setdefault('timing', {})['parallel_algorithms'] = True
    best['timing']['parallel_worker_limit']=_race_workers
    best['timing']['algorithm_parallel_total_seconds'] = time.monotonic() - started
    return best


def execute_planning(payload, *, fixed_solver=None):
    from .scenarios import resolve,no_adjustment_result
    from app.schemas import PlanningInput
    if not isinstance(payload, PlanningInput):
        payload = PlanningInput.model_validate(payload)
    started = time.monotonic()
    seconds = float(payload.execution_timeout_seconds)
    deadline = started + seconds
    audit = None
    if not _slots.acquire(blocking=False):
        raise PlanningBusy('再规划计算资源正忙，请稍后重试')
    try:
        try:
            payload,audit=resolve(payload.model_dump() if hasattr(payload,'model_dump') else payload)
            if fixed_solver is not None:
                payload = payload.model_copy(update={'solver': fixed_solver})
            if time.monotonic() >= deadline:
                raise PlanningDeadline(f'再规划已达到 {seconds:g} 秒最大等待时间，计算已终止；算法未在等待时间内返回结果。')
            if audit['selected_scene']=='NO_ADJUSTMENT':
                result = no_adjustment_result(audit)
                elapsed = time.monotonic() - started
                result['execution'] = {
                    'timeout_seconds': seconds,
                    'elapsed_seconds': elapsed,
                    'execution_total_seconds': elapsed,
                    'scope': '场景识别及结果返回',
                }
                result.setdefault('timing', {})['execution_total_seconds'] = elapsed
                return result
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise PlanningDeadline(f'再规划已达到 {seconds:g} 秒最大等待时间，计算已终止；算法未在等待时间内返回结果。')
            if str(payload.solver).upper() == 'ALL':
                result = _run_all_algorithms(payload, remaining, deadline)
            else:
                result = _run_worker(payload.model_dump(), remaining, deadline=deadline)
        except (PlanningDeadline, PlanningWorkerFailed) as exc:
            # The worker is intentionally killed at the configured outer
            # patience boundary.
            # Return a structured terminal state so the gateway and UI can
            # distinguish a patience timeout from a transport failure.
            elapsed = time.monotonic() - started
            timeout = isinstance(exc, PlanningDeadline)
            result = {
                'status': 'TIMEOUT' if timeout else 'FAILED',
                'solver': payload.solver,
                'solver_converged': False,
                'feasible_solution': False,
                'stop_reason': 'MAX_WAIT_SECONDS' if timeout else 'SOLVER_ERROR',
                'iteration_limit_reached': False,
                'function_evaluation_limit_reached': False,
                'time_limit_reached': timeout,
                'max_wait_seconds': seconds,
                'total_length': None,
                'terminal_error': None,
                'target_error': None,
                'iterations': 0,
                'constraint_violations': [str(exc)],
                'trajectory': [],
                'segments': [],
                'collision_evaluation': None,
                'solver_metadata': {
                    'actual_solver': payload.solver,
                    'engine': 'well_control_iscwsa',
                    'report': {'status': 'max_wait_seconds' if timeout else 'solver_error'},
                    'constraint_audit': {'feasible': False},
                },
                'failure_reason': 'MAX_WAIT_SECONDS' if timeout else 'SOLVER_ERROR',
                'timing': {
                    'algorithm_total_seconds': elapsed,
                    'total_seconds': elapsed,
                },
            }
        else:
            elapsed = time.monotonic() - started
        result['random_seed'] = payload.random_seed
        result['execution'] = {
            'timeout_seconds': seconds,
            'elapsed_seconds': elapsed,
            'execution_total_seconds': elapsed,
            'scope': '算法进程启动、可行解构造、优化、最终核算、防碰复核及结果返回',
        }
        result.setdefault('timing', {})['execution_total_seconds'] = elapsed
        if audit is not None:result.setdefault('scene_audit',audit)
        if payload.native_options.get('target_selection'):
            result['target_selection']={**payload.native_options['target_selection'],
                                        'target':payload.target.model_dump()}
        if 'diagnostics' not in result:finish_diagnostics(result)
        return result
    finally:
        _slots.release()


def warm_planning_workers():
    """Preload numerical modules during service startup, outside request time."""
    _persistent_workers.warm()
    _all_persistent_workers.warm()


def close_planning_workers():
    _persistent_workers.close()
    _all_persistent_workers.close()


def configure_planning_workers(jobs, solvers):
    # The internal configuration endpoint verifies all planning requests idle.
    global _slots, _worker_count, _race_workers, _persistent_workers, _all_persistent_workers
    close_planning_workers()
    _worker_count, _race_workers = jobs, min(len(_ALL_SOLVERS), solvers)
    _slots = threading.BoundedSemaphore(jobs)
    _persistent_workers = _PersistentWorkerPool(jobs)
    _all_persistent_workers = _PlanningRacePools(jobs, _race_workers)
