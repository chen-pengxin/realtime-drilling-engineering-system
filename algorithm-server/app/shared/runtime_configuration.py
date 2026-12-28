"""Database-managed runtime values. The local file is a restart/bootstrap mirror only."""
from pathlib import Path
import json
import math
import os
import threading

SCHEMA = json.loads(Path(__file__).with_name('runtime_parameters.json').read_text(encoding='utf-8'))
SPECS = {item['key']: item for item in SCHEMA}
_lock = threading.RLock()
_mirror = Path(__file__).resolve().parents[2] / 'data' / 'runtime-configuration.json'
_revision = 0
_source = '启动默认值'


def validate(raw):
    if not isinstance(raw, dict) or set(raw) != set(SPECS):
        raise ValueError('运行配置必须包含全部已登记参数，且不能包含未登记参数')
    result = {}
    for key, spec in SPECS.items():
        value = raw[key]
        if spec['type'] == 'boolean':
            if not isinstance(value, bool):
                raise ValueError(spec['label'] + '必须是开关值')
        else:
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(spec['label'] + '必须是有限数值')
            if spec['type'] == 'integer' and value != int(value):
                raise ValueError(spec['label'] + '必须是整数')
            if not spec['min'] <= value <= spec['max']:
                raise ValueError(f"{spec['label']}应在{spec['min']}～{spec['max']}之间")
            value = int(value) if spec['type'] == 'integer' else float(value)
        result[key] = value
    if result['parsing.outstanding'] < result['parsing.workers']:
        raise ValueError('解析在途任务上限不能小于解析进程数')
    if result['training.callbackMaxDelaySeconds'] < result['training.callbackDelaySeconds']:
        raise ValueError('训练回调最大重试间隔不能小于初始重试间隔')
    if result['connector.filesPerPoll'] > result['connector.maxSources']:
        raise ValueError('每轮读取文件数不能大于最大源文件数')
    for group in ('automation', 'connector'):
        if result[group + '.leaseSeconds'] * 1000 < result[group + '.heartbeatMs'] * 3:
            raise ValueError('任务租约有效期不能小于续期间隔的三倍')
    if result['connector.etpChunkKiB'] > result['connector.maxMessageMiB'] * 1024:
        raise ValueError('ETP发送分块不能大于单消息大小上限')
    return result


def _bootstrap():
    global _revision, _source
    values = {}
    for key, spec in SPECS.items():
        raw = os.getenv(spec['env']) if spec.get('env') else None
        values[key] = spec['default'] if raw is None else (
            raw.lower() not in {'0', 'false', 'no'} if spec['type'] == 'boolean' else
            int(raw) if spec['type'] == 'integer' else float(raw))
    if _mirror.is_file():
        saved = json.loads(_mirror.read_text(encoding='utf-8'))
        values = validate({**values, **{k: v for k, v in saved['values'].items() if k in SPECS}})
        _revision = int(saved['revision'])
        _source = '数据库配置启动镜像'
    return validate(values)


_values = _bootstrap()
_desired = dict(_values)


def get(key):
    with _lock:
        return _values[key]


def snapshot():
    with _lock:
        from .deployment_settings import settings
        from app.tasks.anticollision.scan_cache import status as scan_cache_status
        return dict(revision=_revision, source=_source, deployment=settings(),
                    values={k: v for k, v in _values.items() if SPECS[k]['target'] == 'algorithm'},
                    scanCache=scan_cache_status(),
                    restartKeys=[k for k, v in _desired.items() if SPECS[k]['target'] == 'algorithm' and v != _values[k]])


def apply(revision, raw):
    """Called on the ASGI event-loop: no await between idle check and pool reset.

    Existing requests finish under their original pools. Busy services return 409;
    Java keeps the desired revision and retries, instead of cancelling work.
    """
    global _values, _desired, _revision, _source
    values = validate(raw)
    if type(revision) is not int or revision < 1:
        raise ValueError('运行配置修订号必须为正整数')
    from .concurrency import admission
    effective = dict(values)
    with _lock:
        if revision < _revision:
            raise ValueError('运行配置修订号已过期，请重新同步当前数据库配置')
        if revision == _revision and values == _desired:
            return snapshot()
        for key, spec in SPECS.items():
            if spec['target'] == 'algorithm' and spec['effect'] == 'restart':
                effective[key] = _values[key]
        changed = {k for k in SPECS if SPECS[k]['target'] == 'algorithm' and effective[k] != _values[k]}
        # Check all affected pools together before making any change.
        affected_lanes = {k.split('.')[0] for k in changed if SPECS[k]['effect'] == 'idle'}
        lanes = admission.snapshot()
        if any(lanes[name]['active'] for name in affected_lanes):
            raise RuntimeError('计算任务尚未结束，运行配置将在空闲后自动应用')
        _mirror.parent.mkdir(parents=True, exist_ok=True)
        temporary = _mirror.with_suffix('.tmp')
        temporary.write_text(
            json.dumps(dict(revision=revision, values=values), ensure_ascii=False),
            encoding='utf-8',
        )
        temporary.replace(_mirror)
        if changed & {'planning.workers', 'planning.raceWorkers', 'planning.numericThreads'}:
            from app.tasks.replanning.execution import configure_planning_workers
            configure_planning_workers(effective['planning.workers'], effective['planning.raceWorkers'])
        if any(k.startswith('parsing.') and SPECS[k]['effect'] == 'idle' for k in changed):
            from app.adapters.source_inspection import configure_inspection_workers
            configure_inspection_workers(effective['parsing.outstanding'])
        if changed & {'prediction.workers', 'prediction.cacheVersions'}:
            from app.tasks.prediction.attitude_v1 import runtime
            if runtime._runtime is not None:
                with runtime._runtime.lock:
                    runtime._runtime.inference_pools.clear()
                    runtime._runtime.cache.clear()
        _values, _desired, _revision, _source = effective, values, revision, '数据库统一配置'
        admission.configure(effective)
    return snapshot()


def worker_values():
    with _lock:
        return dict(_values)


def adopt_worker_values(values):
    global _values
    # Private process protocol only; no pool reset or database/mirror writes.
    checked = validate({**_values, **values})
    with _lock:
        _values = checked
