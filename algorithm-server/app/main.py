from __future__ import annotations

import asyncio
import base64
import binascii
import csv
import hashlib
import math
import logging
import json
import orjson
import os
import subprocess
import sys
import time
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from collections import deque
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException, UploadFile, File, WebSocket, WebSocketDisconnect, Form, Query, Request
from fastapi.responses import StreamingResponse, FileResponse, Response
from starlette.background import BackgroundTask

from .adapters.realtime import RealtimeIngestService
from .adapters.survey_io import (inspect_survey_rows, merge_incremental_survey, parse_file, parse_witsml,
                                  export_field_mapping, stations_to_csv, stations_to_json, stations_to_witsml)
from .tasks.anticollision.evaluation import CollisionThresholds, ErrorModelConfig, scan_pair, scan_network
from .shared.trajectory.min_curvature import compute_minimum_curvature
from .tasks.replanning.trajectory_planning import PlanningConstraints, SteeringState, Target, plan_trajectory
from .domain.inference import run_inference
from .domain.report_worker import initialize_report_worker, render_report
from .tasks.prediction.prediction import manager as prediction_manager
from .domain.training import manager as training_manager, resource_status
from .schemas import (CollisionInput, CollisionNetworkInput, IncrementalSurveyInput, InferenceInput, PlanningInput,
                      PredictionStartInput, ReportInput, SurveyExportInput, SurveyInput,
                      SurveyQualityInput, TrainingStartInput, RealtimeIngestInput)

app = FastAPI(title="Drilling Trajectory Algorithm Service", version="0.1.0")
from .shared.service_security import AlgorithmServiceSecurity
from .shared.concurrency import AlgorithmWorkAdmission, admission
app.add_middleware(AlgorithmWorkAdmission)
app.add_middleware(AlgorithmServiceSecurity)
realtime_ingest = RealtimeIngestService()
_service_started_monotonic = time.monotonic()
_memory_samples = deque(maxlen=2_000)
_memory_sampler_task = None
_scan_cache_maintenance_task = None
_report_executor = None
_report_executor_lock = Lock()
_report_export_slots = asyncio.Semaphore(1)


def _process_rss() -> tuple[int | None, str]:
    try:
        with open("/proc/self/status", encoding="ascii") as status:
            for line in status:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) * 1024, "PROCESS_RSS_PROC"
    except (OSError, ValueError):
        pass
    # psutil reads native counters directly. Launching `ps` here could crash
    # a fork child of the threaded PROJ service on every health sample.
    try:
        import psutil
    except ImportError:
        pass
    else:
        try:
            return int(psutil.Process().memory_info().rss), "PROCESS_RSS_PSUTIL"
        except (OSError, ValueError, psutil.Error):
            pass
    try:
        import resource
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return int(rss * (1 if sys.platform == "darwin" else 1024)), "PROCESS_RSS_HIGH_WATER_FALLBACK"
    except (ImportError, OSError, ValueError):
        return None, "UNAVAILABLE"


def _sample_memory(now: float | None = None) -> tuple[int | None, str, float | None]:
    sampled_at = time.monotonic() if now is None else now
    rss, source = _process_rss()
    if rss is not None and (not _memory_samples or sampled_at - _memory_samples[-1][0] >= 60):
        _memory_samples.append((sampled_at, rss))
    cutoff = sampled_at - 24 * 60 * 60
    while len(_memory_samples) > 1 and _memory_samples[1][0] <= cutoff:
        _memory_samples.popleft()
    baseline = next((sample for sample in reversed(_memory_samples) if sample[0] <= cutoff), None)
    growth = None
    if baseline and rss is not None and baseline[1] > 0:
        age = sampled_at - baseline[0]
        if age > 0:
            growth = ((rss - baseline[1]) / baseline[1]) * (24 * 60 * 60 / age)
    return rss, source, growth


async def _memory_sampler() -> None:
    while True:
        _sample_memory()
        await asyncio.sleep(60)


async def _maintain_scan_cache() -> None:
    from .tasks.anticollision.scan_cache import maintain
    while True:
        await asyncio.to_thread(maintain)
        await asyncio.sleep(30)


@app.on_event("startup")
def warm_replanning_workers():
    # Process imports and native numerical modules are paid during service
    # startup, so the 30-second online wait measures the numerical task.
    import anyio.to_thread
    anyio.to_thread.current_default_thread_limiter().total_tokens = admission.thread_tokens
    from .tasks.replanning.execution import warm_planning_workers
    from .service_roles import role
    if role() in {'all','planning'}:warm_planning_workers()
    global _memory_sampler_task, _scan_cache_maintenance_task
    _memory_sampler_task = asyncio.create_task(_memory_sampler())
    _scan_cache_maintenance_task = asyncio.create_task(_maintain_scan_cache())


@app.on_event("shutdown")
def close_replanning_workers():
    global _memory_sampler_task, _scan_cache_maintenance_task, _report_executor
    if _memory_sampler_task is not None:
        _memory_sampler_task.cancel()
        _memory_sampler_task = None
    if _scan_cache_maintenance_task is not None:
        _scan_cache_maintenance_task.cancel()
        _scan_cache_maintenance_task = None
    from .adapters.connector_stream import close_all
    close_all()
    training_manager.close()
    from .tasks.replanning.execution import close_planning_workers
    close_planning_workers()
    from .adapters.source_inspection import close_inspection_workers
    close_inspection_workers()
    with _report_executor_lock:
        executor, _report_executor = _report_executor, None
    if executor is not None:
        executor.shutdown(wait=False, cancel_futures=True)
def _stations(value: SurveyInput):
    if value.canonical_coordinates:
        from .shared.trajectory.min_curvature import canonical_stations
        if any(s.north is None or s.east is None or s.tvd is None for s in value.stations):raise ValueError('归算坐标不完整')
        return canonical_stations([s.model_dump() for s in value.stations])
    return compute_minimum_curvature([s.model_dump() for s in value.stations], (value.origin_north, value.origin_east, value.origin_tvd))


@app.get("/health")
def health():
    uptime_seconds = max(0.0, time.monotonic() - _service_started_monotonic)
    rss_bytes, metric_source, growth = _sample_memory()
    sample_count = len(_memory_samples)
    baseline_available = growth is not None
    return {
        "status": "UP",
        "concurrency": admission.snapshot(),
        "service": "algorithm-server",
        "role": __import__('app.service_roles',fromlist=['role']).role(),
        "uptime_seconds": round(uptime_seconds, 3),
        "continuous_72h_observed": uptime_seconds >= 72 * 60 * 60,
        "process_rss_bytes": rss_bytes,
        "memory_metric_source": metric_source,
        "memory_growth_24h_ratio": growth,
        "memory_growth_24h_pct": None if growth is None else growth * 100.0,
        "memory_growth_limit_pct_per_24h": 5.0,
        "memory_observation_sufficient_for_24h": baseline_available,
        "memory_within_limit_at_observed_baseline": None if growth is None else growth <= 0.05,
        "memory_sample_count_24h": sample_count,
    }


@app.get('/internal/runtime-config')
async def runtime_configuration_status():
    from .shared.runtime_configuration import snapshot
    return snapshot()


@app.post('/internal/runtime-config')
async def configure_runtime(request: Request):
    from .shared.runtime_configuration import apply
    try:
        body = await request.json()
        if not isinstance(body, dict):
            raise ValueError('运行配置请求必须是对象')
        result = apply(body.get('revision'), body.get('values'))
        import anyio.to_thread
        anyio.to_thread.current_default_thread_limiter().total_tokens = admission.thread_tokens
        return result
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except RuntimeError as error:
        raise HTTPException(409, str(error)) from error


def authorize_connector_worker(request: Request):
    import os
    import secrets
    token = os.getenv("DRILLING_CONNECTOR_TOKEN", "")
    if token:
        if not secrets.compare_digest(request.headers.get("X-Connector-Token", ""), token):
            raise HTTPException(403, "internal worker authentication required")
    elif request.client is None or request.client.host not in {"127.0.0.1", "::1", "testclient"}:
        raise HTTPException(403, "configure DRILLING_CONNECTOR_TOKEN for remote workers")


@app.post("/internal/connectors/read")
def connector_read(payload: dict, request: Request):
    from .adapters.connector_pull import read_connector
    authorize_connector_worker(request)
    try:
        result = read_connector(payload)
        if payload.get('includeArrivalMetadata'):
            arrived_at = __import__('time').time_ns() // 1_000_000
            for row in result.get('records', []):
                row.setdefault('_connector_received_at_epoch_ms', arrived_at)
        return result
    except Exception as exc:
        # Driver/network exceptions can contain credentials; never send their text to clients.
        raise HTTPException(422, f"connector read failed ({type(exc).__name__})") from exc


@app.post("/internal/connectors/write")
def connector_write(payload: dict, request: Request):
    from .adapters.connector_push import write_connector
    authorize_connector_worker(request)
    try:
        return write_connector(payload)
    except Exception as exc:
        raise HTTPException(422, f"connector write failed ({type(exc).__name__})") from exc


@app.post("/internal/connectors/stop")
def connector_stop(payload: dict, request: Request):
    authorize_connector_worker(request)
    from .adapters.connector_stream import stop_stream
    stop_stream(str(payload.get('sessionKey') or ''))
    return {'stopped': True}


@app.post("/internal/connectors/reset")
def connector_reset(payload: dict, request: Request):
    authorize_connector_worker(request)
    from .adapters.connector_stream import reset_stream
    key = str(payload.get('sessionKey') or '')
    result = reset_stream(key)
    result['realtime'] = realtime_ingest.reset_connector(int(key.split(':')[1]))
    return result


@app.post("/internal/experiments/reset-runtime")
def experiment_reset_runtime(payload: dict, request: Request):
    authorize_connector_worker(request)
    from .tasks.experiment_cleanup import reset_runtime
    try:
        return reset_runtime(int(payload['wellbore_id']),payload.get('block_keys',[]),preview=payload.get('preview') is True,clear_actual_history=payload.get('clear_actual_history') is True)
    except (ValueError,KeyError) as error:
        raise HTTPException(409,detail=str(error)) from error


@app.post("/api/algorithm/survey/calculate")
def calculate_survey(payload: SurveyInput):
    return {"stations": [s.to_dict() for s in _stations(payload)]}


@app.post('/api/algorithm/survey/sample')
def sample_survey(payload: dict):
    """Native MC view geometry; measured rows remain separate immutable data."""
    import numpy as np
    from wellpath.geometry.minimum_curvature import interpolate_minimum_curvature
    try:
        step=float(payload.pop('step',10));key_mds=payload.pop('key_mds',[])
        start_md=payload.pop('start_md',None);start_tvd=payload.pop('start_tvd',None)
        wellhead=payload.pop('wellhead_station',None)
        if wellhead and payload.get('canonical_coordinates'):
            source_stations=payload.get('stations') or []
            if source_stations and float(wellhead.get('md',0))<float(source_stations[0]['md'])-1e-8:
                seed={key:float(wellhead[key]) for key in ('md','inclination','azimuth','north','east','tvd')}
                payload['stations']=[{'md':seed['md'],'inclination':seed['inclination'],'azimuth':seed['azimuth']},
                                     *[{'md':float(row['md']),'inclination':float(row['inclination']),'azimuth':float(row['azimuth'])} for row in source_stations]]
                payload.update(canonical_coordinates=False,origin_north=seed['north'],origin_east=seed['east'],origin_tvd=seed['tvd'])
                wellhead_md=round(seed['md'],6)
            else:wellhead_md=None
        else:wellhead_md=None
        survey=SurveyInput.model_validate(payload)
        rows=_stations(survey)
        if not math.isfinite(step) or step<0.001 or step>100:raise ValueError('插值间距必须为0.001～100 m')
        if rows and (rows[-1].md-rows[0].md)/step>100000:raise ValueError('绘图采样点过多，请增加采样间距')
        measured={round(s.md,6) for s in rows}
        if wellhead_md is not None:measured.discard(wellhead_md)
        if len(rows)<2:
            sampled=[s.to_dict() for s in rows]
        else:
            # View sampling is independent of the immutable measurement table.
            # Dense 1 m input must not defeat a requested 10 m plot interval.
            if start_md is not None and start_tvd is not None:raise ValueError('插值起点只能选择 MD 或 TVD')
            if start_tvd is not None:
                start_tvd=float(start_tvd)
                if not math.isfinite(start_tvd) or not rows[0].tvd-1e-8<=start_tvd<=rows[-1].tvd+1e-8:
                    raise ValueError('起始 TVD 必须位于轨迹垂深范围内')
                if any(b.tvd<=a.tvd for a,b in zip(rows,rows[1:])):
                    raise ValueError('TVD 起点采样要求测点垂深严格递增')
                md_values=np.asarray([s.md for s in rows],dtype=float)
                tvd_values=np.asarray([s.tvd for s in rows],dtype=float)
                def md_at_tvd(target):
                    index=int(np.searchsorted(tvd_values,target,side='right')-1)
                    index=max(0,min(index,len(rows)-2))
                    lo,hi=float(rows[index].md),float(rows[index+1].md)
                    check_md=np.linspace(lo,hi,17)
                    check,_,_=interpolate_minimum_curvature(md_values,
                        [s.inclination for s in rows],[s.azimuth for s in rows],
                        [[s.north,s.east,s.tvd] for s in rows],check_md)
                    if np.any(np.diff(check[:,2])<=-1e-9):
                        raise ValueError('该井段内 TVD 非单调，不能唯一确定插值起点 MD')
                    # Invert the actual minimum-curvature arc, rather than a
                    # straight interpolation between the endpoint TVDs.
                    for _ in range(48):
                        mid=(lo+hi)/2
                        position,_,_=interpolate_minimum_curvature(md_values,
                            [s.inclination for s in rows],[s.azimuth for s in rows],
                            [[s.north,s.east,s.tvd] for s in rows],[mid])
                        if position[0,2]<target:lo=mid
                        else:hi=mid
                    return (lo+hi)/2
                start=md_at_tvd(start_tvd)
            else:
                start=rows[0].md if start_md is None else float(start_md)
                if not math.isfinite(start) or start<rows[0].md-1e-8 or start>rows[-1].md+1e-8:
                    raise ValueError('起始 MD 必须位于轨迹测深范围内')
            count=int(math.floor(max(0.,rows[-1].md-start)/step+1e-10))
            if count>100000:raise ValueError('插值点过多，请增大步长')
            md=np.asarray([start+i*step for i in range(count+1)]+[rows[-1].md])
            keys=[float(value) for value in key_mds if rows[0].md<=float(value)<=rows[-1].md and math.isfinite(float(value))]
            md=np.unique(np.r_[md,keys])
            p,inc,azi=interpolate_minimum_curvature([s.md for s in rows],[s.inclination for s in rows],
                [s.azimuth for s in rows],[[s.north,s.east,s.tvd] for s in rows],md)
            sampled=[{'md':float(m),'inclination':float(i),'azimuth':float(a),'north':float(v[0]),'east':float(v[1]),'tvd':float(v[2])} for m,i,a,v in zip(md,inc,azi,p)]
        return {'stations':[{**s,'measured':round(s['md'],6) in measured,
                             'wellhead_station':wellhead_md is not None and round(s['md'],6)==wellhead_md} for s in sampled],
                'measured_count':len(rows),'geometry_method':'minimum-curvature',
                'start_md':float(sampled[0]['md']) if sampled else None,'step_md':step}
    except (ValueError,TypeError) as exc:raise HTTPException(422,str(exc)) from exc


@app.post("/api/algorithm/survey/quality-check")
def survey_quality_check(payload: SurveyQualityInput):
    issues = inspect_survey_rows([station.model_dump() for station in payload.stations],
                                 payload.frozen_tolerance, payload.jump_threshold_deg)
    return {"issues": issues, "has_error": any(issue["severity"] == "ERROR" for issue in issues),
            "can_calculate": not any(issue["severity"] == "ERROR" for issue in issues)}


@app.post("/api/algorithm/survey/import/incremental")
def import_incremental_survey(payload: IncrementalSurveyInput):
    existing = _stations(payload.existing)
    merged, issues = merge_incremental_survey(
        existing, [station.model_dump() for station in payload.incoming], payload.md_tolerance
    )
    has_error = any(issue["severity"] == "ERROR" for issue in issues)
    return {
        "stations": [station.to_dict() for station in merged],
        "issues": issues,
        "has_error": has_error,
        "import_mode": "INCREMENTAL",
        "can_commit_new_version": not has_error,
    }


@app.post("/api/algorithm/realtime/ingest")
def ingest_realtime(payload: RealtimeIngestInput):
    """标准化并整理一批实时站点。

    返回的 ``accepted``/``flushed`` 事件应由 Java 业务层在井场事务中写入
    ``drilling_trajectory_version``；算法服务本身不绕过井场数据权限直接写业务库。
    """
    try:
        result = realtime_ingest.ingest(
            payload.source,
            payload.events,
            default_well_id=str(payload.well_id),
            reorder_window=payload.reorder_window,
            flush=payload.flush,
            replay=payload.replay,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    response = result.to_dict()
    response["source"] = payload.source
    response["well_group_id"] = payload.well_group_id
    response["commit_required"] = bool(response["accepted"] or response["flushed"])
    return response


@app.post("/api/algorithm/survey/export")
def export_survey(payload: SurveyExportInput):
    from .adapters.standard_exchange import export_data
    stations = _stations(payload)
    raw, extension, mime = export_data(stations, payload.format, payload.export_schema, payload.metadata, payload.field_mapping)
    return Response(raw, media_type=mime, headers={"Content-Disposition": f"attachment; filename=trajectory.{extension}"})


@app.post("/api/algorithm/survey/exchange-preview")
def exchange_preview(payload: dict):
    from .adapters.standard_exchange import import_data
    try:
        raw = base64.b64decode(payload.get("content_base64", ""), validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("文件编码无效") from exc
    if len(raw) > 32 * 1024 * 1024:
        raise ValueError("交换文件不能超过 32 MiB")
    stations = import_data(raw, str(payload.get("suffix", "csv")))
    return {"stations": [s.to_dict() for s in stations], "count": len(stations)}


@app.post("/api/algorithm/survey/log/read")
def read_las_log(payload: dict):
    from .adapters.las_exchange import read_log
    try:
        raw = base64.b64decode(payload.get("content_base64", ""), validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("LAS 文件编码无效") from exc
    return read_log(raw)


@app.post("/api/algorithm/survey/log/write")
def write_las_log(payload: dict):
    from .adapters.las_exchange import write_log
    return Response(write_log(payload), media_type="text/plain", headers={"Content-Disposition": "attachment; filename=log.las"})


@app.post("/api/algorithm/survey/import")
async def import_survey(file: UploadFile = File(...), coordinate_system: str = Form(...),
                        length_unit: str = Form(...), angle_unit: str = Form(...),
                        north_reference: str = Form(...), tvd_positive: str = Form(...),
                        magnetic_declination: float = Form(...), meridian_convergence: float = Form(...),
                        origin_north: float = Form(0), origin_east: float = Form(0), origin_tvd: float = Form(0)):
    import tempfile
    suffix = "." + file.filename.rsplit(".", 1)[-1] if file.filename and "." in file.filename else ".csv"
    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=True) as handle:
            handle.write(await file.read())
            handle.flush()
            if not coordinate_system.strip():
                raise ValueError("coordinate_system is required on first import")
            stations = parse_file(
                handle.name,
                (origin_north, origin_east, origin_tvd),
                length_unit=length_unit,
                angle_unit=angle_unit,
                north_reference=north_reference,
                tvd_positive=tvd_positive,
                magnetic_declination=magnetic_declination,
                meridian_convergence=meridian_convergence,
            )
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    source_reference={"coordinate_system":coordinate_system,"length_unit":length_unit,"angle_unit":angle_unit,
        "north_reference":north_reference,"tvd_positive":tvd_positive,"magnetic_declination":magnetic_declination,
        "meridian_convergence":meridian_convergence,"origin_north":origin_north,"origin_east":origin_east,"origin_tvd":origin_tvd}
    angular_scale=180/math.pi if angle_unit.lower() in ('rad','radian','radians') else 1.
    first=stations[0] if stations else None
    return {"stations":[s.to_dict() for s in stations],"count":len(stations),"reference":{
        "coordinate_system":coordinate_system,"internal_coordinate_system":"GRID_NE_TVD",
        "length_unit":"m","angle_unit":"deg","north_reference":"GRID_NORTH","tvd_positive":"D",
        "magnetic_declination":magnetic_declination*angular_scale,"meridian_convergence":meridian_convergence*angular_scale,
        "origin_north":first.north if first else 0,"origin_east":first.east if first else 0,"origin_tvd":first.tvd if first else 0,
        "source_reference":source_reference}}




def _collision_method_selection(model, reference):
    configured=ErrorModelConfig(**model.model_dump()).for_survey(reference.uncertainty.model_dump() if reference.uncertainty else None)
    effective=configured.calculation_policy()
    return {key: getattr(effective, key) for key in ('sf_calculation_method', 'sf_formula_model', 'distance_method')}


@app.post("/api/algorithm/anti-collision/scan")
def anti_collision(payload: CollisionInput):
    result = scan_pair(
        _stations(payload.reference), _stations(payload.neighbor), payload.step,
        ErrorModelConfig(**payload.error_model.model_dump()),
        CollisionThresholds(**payload.thresholds.model_dump()), payload.mode,
        reference_uncertainty=payload.reference.uncertainty.model_dump() if payload.reference.uncertainty else None,
        neighbor_uncertainty=payload.neighbor.uncertainty.model_dump() if payload.neighbor.uncertainty else None,
    )
    return {**result.to_dict(), **_collision_method_selection(payload.error_model,payload.reference)}


# Multiple open workbenches can request the same immutable well network.
# Share only in-flight work. Completed multi-megabyte profiles must not become
# an unbounded response cache as new real-time versions arrive.
from concurrent.futures import Future
from threading import Lock
from copy import deepcopy
_collision_flights = {}
_collision_flights_lock = Lock()

@app.post("/api/algorithm/anti-collision/network-scan")
def anti_collision_network(payload: CollisionNetworkInput, request: Request = None):
    from .shared.collision_priority import is_live
    # Keep sharing within each class. A live caller must not wait for an
    # identical background flight that is currently yielding to live work.
    key=('live:' if is_live() else 'background:')+hashlib.sha256(orjson.dumps(payload.model_dump(),option=orjson.OPT_SORT_KEYS)).hexdigest()
    with _collision_flights_lock:
        if key in _collision_flights:
            future=_collision_flights[key];owner=False
        else:
            future=Future();_collision_flights[key]=future;owner=True
    if owner:
        started=time.perf_counter()
        logging.getLogger('uvicorn.error').info('防碰扫描开始 %s',key[:12])
        try:
            result=_compute_collision_network(payload)
            # Internal numerical callers retain the pairs alias. The HTTP
            # contract uses results once, and nearest_pair is a summary rather
            # than a third copy of its full per-metre profile.
            wire={k:v for k,v in result.items() if k!='pairs'}
            if wire.get('nearest_pair'):
                wire['nearest_pair']={k:v for k,v in wire['nearest_pair'].items() if k!='profile'}
            # Encode immutable profiles once with the fast serializer, then
            # transfer the MySQL COMPRESS-compatible bytes. The gateway can
            # commit them without rebuilding millions of JSON map entries.
            if wire.get('profile_block_data'):
                from .tasks.anticollision.profile_codec import mysql_profile_block
                wire['profile_block_data'] = [
                    {'key': block['key'], 'compressed_payload': mysql_profile_block(block['payload'])}
                    for block in wire['profile_block_data']
                ]
            encoded=orjson.dumps(wire)
            future.set_result((result,encoded))
            logging.getLogger('uvicorn.error').info('防碰扫描完成 %s %.3fs',key[:12],time.perf_counter()-started)
        except BaseException as error:
            future.set_exception(error)
            raise
        finally:
            with _collision_flights_lock:_collision_flights.pop(key,None)
    result,encoded=future.result()
    return Response(content=encoded,media_type='application/json') if request is not None else deepcopy(result)

def _compute_collision_network(payload: CollisionNetworkInput,evaluation_from_md=None):
    from .tasks.anticollision.geometry_cache import resolve
    from .tasks.anticollision import network_cache
    started=time.perf_counter()
    neighbors=[(item.well_id,item.survey_version_id,resolve(item,_stations)) for item in payload.neighbors]
    cache_key=network_cache.key(payload,neighbors) if payload.profile_mode=='blocks' and evaluation_from_md is None else None
    cached=network_cache.read(cache_key,frozenset(payload.known_profile_blocks)) if cache_key else None
    if cached is not None:
        cached.update(pairs=cached['results'],profile_block_data=[],elapsed_seconds=time.perf_counter()-started,reused_network=True,
                      **_collision_method_selection(payload.error_model,payload.reference))
        return cached
    result = scan_network(
        _stations(payload.reference),
        neighbors,
        payload.step,
        ErrorModelConfig(**payload.error_model.model_dump()),
        CollisionThresholds(**payload.thresholds.model_dump()),
        payload.incremental_from_md,
        payload.incremental_to_md,
        reference_uncertainty=payload.reference.uncertainty.model_dump() if payload.reference.uncertainty else None,
        neighbor_uncertainties=[item.uncertainty.model_dump() if item.uncertainty else None for item in payload.neighbors],
        reference_topology=payload.reference.branch_topology.model_dump() if payload.reference.branch_topology else None,
        neighbor_topologies=[item.branch_topology.model_dump() if item.branch_topology else None for item in payload.neighbors],
        evaluation_from_md=evaluation_from_md if evaluation_from_md is not None else payload.evaluation_from_md,
        evaluation_checkpoints_md=payload.evaluation_checkpoints_md,
        screening=payload.screening.model_dump(),
        profile_mode=payload.profile_mode,
        known_profile_blocks=payload.known_profile_blocks,
        profile_from_md=max((s.md for s in payload.reference.stations if not s.predicted),default=0),
    )
    result.update(_collision_method_selection(payload.error_model,payload.reference))
    if cache_key:network_cache.put(cache_key,result)
    return result


from .schemas import PlanningCollisionReviewInput
from .tasks.anticollision.planning_api import router as collision_planning_router
app.router.routes.extend(collision_planning_router.routes)

from .tasks.next_control.api import router as next_control_router
app.router.routes.extend(next_control_router.routes)

@app.post("/api/algorithm/trajectory-plan/collision-review")
def planning_collision_review(payload: PlanningCollisionReviewInput):
    from .shared.collision_client import _request as collision_request,CollisionServiceError
    try:return collision_request('planning/review-network',payload.model_dump())
    except CollisionServiceError as error:raise HTTPException(error.status_code,error.detail) from error


@app.post('/api/algorithm/anti-collision/planning/review-network')
def collision_planning_network_review(payload: PlanningCollisionReviewInput):
    from .tasks.anticollision.collision_policy import planned_interval
    return planned_interval(_compute_collision_network(payload,payload.start_md),payload.start_md)


@app.post("/api/algorithm/trajectory-plan/deviation-assess")
def prediction_deviation_assess(payload: dict):
    from app.tasks.replanning.prediction_assessment import evaluate
    try:
        return evaluate(payload.get('context') or {},float(payload['start_md']))
    except (ValueError,KeyError,TypeError) as exc:raise HTTPException(status_code=422,detail=str(exc)) from exc


@app.post("/api/algorithm/target/evaluate")
def target_evaluate(payload: dict):
    from app.tasks.target_evaluation import evaluate_target
    try:
        return evaluate_target(payload)
    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/algorithm/trajectory-plan/assess")
def trajectory_plan_assess(payload: PlanningInput):
    from app.tasks.replanning.scenarios import resolve,no_adjustment_result
    try:
        data=payload.model_dump();data['native_options'].pop('scene_resolution',None)
        _,audit=resolve(data)
        if not audit['requires_adjustment']:return no_adjustment_result(audit)
        return {'status':'ADJUSTMENT_REQUIRED','replanning_required':True,'scene_audit':audit}
    except ValueError as exc:raise HTTPException(status_code=422,detail=str(exc)) from exc


@app.post("/api/algorithm/trajectory-plan/solve")
def trajectory_plan(payload: PlanningInput):
    return _solve_trajectory(payload)


def _solve_trajectory(payload, *, fixed_solver=None):
    from app.tasks.replanning.execution import execute_planning, PlanningBusy, PlanningDeadline, PlanningWorkerFailed
    try:
        # Scene recognition and the solver now share one deadline in
        # execute_planning. Resolving here as well used to run the expensive
        # trend/collision assessment twice and allowed the request to exceed
        # the configured maximum wait before the worker even started.
        return execute_planning(payload, fixed_solver=fixed_solver)
    except PlanningDeadline as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except PlanningBusy as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except PlanningWorkerFailed as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


from .algorithm_methods import register_method_routes
register_method_routes(app, anti_collision_network, _solve_trajectory)


@app.get("/api/algorithm/resources")
def algorithm_resources():
    return resource_status()


@app.get("/api/algorithm/files")
def files():
    return {"files": training_manager.list_files()}


@app.post("/api/algorithm/files", status_code=201)
async def upload_file(file: UploadFile = File(...), category: str = Form("DATASET")):
    try:
        metadata = training_manager.store_file(file.filename or "upload.bin", await file.read(), category)
        return metadata
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/algorithm/files/{file_path:path}")
def download_file(file_path: str):
    try:
        path = training_manager.resolve_file(file_path)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="file not found") from exc
    return FileResponse(path, filename=path.name)


@app.get("/api/algorithm/train/tasks")
def training_tasks():
    return {"tasks": training_manager.list()}


@app.post("/api/algorithm/train/start", status_code=202)
def start_training(payload: TrainingStartInput):
    try:
        task = training_manager.start(payload.template, payload.dataset, payload.device, payload.hyperparameters,
                                      payload.well_group_id, payload.base_model_path,payload.idempotency_key)
        return task.public()
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/algorithm/train/status/{task_id}")
def training_status(task_id: str):
    try:
        return training_manager.get(task_id).public()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="training task not found") from exc


@app.post("/api/algorithm/train/stop/{task_id}")
def stop_training(task_id: str):
    try:
        return training_manager.stop(task_id).public()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="training task not found") from exc


@app.get("/api/algorithm/train/logs/{task_id}")
async def training_logs(task_id: str, offset: int = 0):
    try:
        training_manager.get(task_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="training task not found") from exc

    async def events():
        cursor = max(0, offset)
        while True:
            try:
                lines, next_cursor, status = training_manager.logs_after(task_id, cursor)
            except KeyError:
                break
            for line in lines:
                yield f"data: {json.dumps({'message': line}, ensure_ascii=False)}\n\n"
            cursor = next_cursor
            if status in {"SUCCEEDED", "FAILED", "STOPPED"} and not lines:
                yield f"event: complete\ndata: {json.dumps({'status': status})}\n\n"
                break
            await asyncio.sleep(0.5)

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.websocket("/api/algorithm/train/ws/{task_id}")
async def training_websocket(websocket: WebSocket, task_id: str):
    await websocket.accept()
    cursor = 0
    try:
        training_manager.get(task_id)
        while True:
            lines, cursor, status = training_manager.logs_after(task_id, cursor)
            task = training_manager.get(task_id)
            for line in lines:
                await websocket.send_json({"type": "log", "message": line})
            await websocket.send_json({"type": "status", "status": status, "metrics": task.public()["metrics"]})
            if status in {"SUCCEEDED", "FAILED", "STOPPED"}:
                break
            await asyncio.sleep(1)
    except (KeyError, WebSocketDisconnect):
        pass
    finally:
        try:
            await websocket.close()
        except RuntimeError:
            pass


@app.get("/api/algorithm/models")
def models(well_group_id: int = Query(..., ge=1)):
    root = Path(training_manager.model_root)
    items = [{"name": item.name, "path": item.name, "size_bytes": item.stat().st_size,
              "sha256": hashlib.sha256(item.read_bytes()).hexdigest(),
              "updated_at": item.stat().st_mtime}
             for item in sorted(root.glob("*.zip"), key=lambda path: path.stat().st_mtime, reverse=True)]
    return {"models": [item for item in items if training_manager.model_visible_to_well_group(item["path"], well_group_id)]}


@app.post("/api/algorithm/models/import")
def import_model(payload: dict):
    import shutil
    from uuid import uuid4
    well_group_id = int(payload.get("well_group_id", 0))
    source = str(payload.get("source_path", ""))
    if well_group_id <= 0 or not source.startswith(f"drilling-files/{well_group_id}/"):
        raise HTTPException(status_code=422, detail="model source must belong to this well group")
    try:
        path = training_manager.resolve_file(source)
    except KeyError as exc:
        raise HTTPException(status_code=422, detail="model source file is unavailable") from exc
    if path.suffix.lower() not in {".zip", ".pt", ".pth", ".onnx", ".json"}:
        raise HTTPException(status_code=422, detail="unsupported model package")
    name = f"import-{uuid4().hex}{path.suffix.lower()}"
    destination = training_manager.model_root / name
    shutil.copyfile(path, destination)
    (training_manager.model_root / f"{name}.owner.json").write_text(json.dumps({"well_group_id": well_group_id}), encoding="utf-8")
    return {"uri": name, "sha256": hashlib.sha256(destination.read_bytes()).hexdigest(), "size_bytes": destination.stat().st_size}


@app.get("/api/algorithm/models/{model_path:path}")
def download_model(model_path: str, well_group_id: int = Query(..., ge=1)):
    try:
        path = training_manager.resolve_model(model_path)
    except KeyError:
        path = None
    if path is not None:
        if not training_manager.model_visible_to_well_group(path.name, well_group_id):
            raise HTTPException(status_code=404, detail="model not found")
        return FileResponse(path, filename=path.name, media_type="application/zip")

    remote = training_manager.remote_model_for_well_group(model_path, well_group_id)
    if remote is None:
        raise HTTPException(status_code=404, detail="model not found")
    client, bucket, object_name = remote
    try:
        response = client.get_object(bucket, object_name)
    except Exception as exc:
        raise HTTPException(status_code=404, detail="model not found") from exc

    def stream_remote():
        try:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                yield chunk
        finally:
            response.close()
            response.release_conn()

    return StreamingResponse(stream_remote(), media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="{Path(model_path).name}"'})


@app.post('/api/algorithm/prediction/attitude/infer')
def supplied_attitude_inference(payload: dict):
    from .tasks.prediction.attitude_v1.runtime import runtime
    try:return runtime().infer(payload)
    except (ValueError,TypeError,KeyError) as exc:raise HTTPException(status_code=422,detail=str(exc)) from exc

@app.get('/api/algorithm/prediction/attitude/models')
def supplied_attitude_versions():
    from .tasks.prediction.attitude_v1.runtime import runtime
    return runtime().status()

@app.post('/api/algorithm/prediction/attitude/models/activate')
def activate_supplied_attitude(payload:dict):
    from .tasks.prediction.attitude_v1.runtime import runtime
    try:return runtime().activate(str(payload.get('version','')))
    except ValueError as exc:raise HTTPException(status_code=422,detail=str(exc)) from exc


@app.post("/api/algorithm/infer")
def infer(payload: InferenceInput):
    try:
        return run_inference(payload.model_path, payload.script, payload.input, payload.device, payload.timeout_seconds)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(status_code=504, detail="推理超时，工作进程已结束") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/algorithm/prediction/start", status_code=202)
def start_prediction(payload: PredictionStartInput):
    return prediction_manager.start(payload.prediction_step, payload.device,
                                    payload.model_version, payload.input_summary,
                                    payload.well_group_id, payload.well_id,
                                    payload.survey_version_id, payload.input_file_id).public()


@app.get("/api/algorithm/prediction/tasks")
def prediction_tasks():
    return {"tasks": prediction_manager.list()}


@app.get("/api/algorithm/prediction/status/{task_id}")
def prediction_status(task_id: str):
    try:
        return prediction_manager.get(task_id).public()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="prediction task not found") from exc


@app.post("/api/algorithm/prediction/cancel/{task_id}")
def cancel_prediction(task_id: str):
    try:
        return prediction_manager.cancel(task_id).public()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="prediction task not found") from exc


@app.post("/api/algorithm/report/export")
async def report_export(payload: ReportInput):
    file_format = payload.format.strip().lower()
    try:
        report_payload = dict(payload.payload)
        if payload.well_group_id is not None:
            report_payload.setdefault("well_group_id", payload.well_group_id)
        async with _report_export_slots:
            global _report_executor
            with _report_executor_lock:
                if _report_executor is None:
                    _report_executor = ProcessPoolExecutor(
                        max_workers=1,
                        mp_context=multiprocessing.get_context("spawn"),
                        initializer=initialize_report_worker,
                    )
                executor = _report_executor
            loop = asyncio.get_running_loop()
            rendered = await loop.run_in_executor(
                executor,
                render_report,
                payload.title,
                report_payload,
                file_format,
            )
        path = Path(rendered)
    except (ImportError, ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logging.getLogger("uvicorn.error").exception("报表后台生成失败")
        raise HTTPException(status_code=503, detail="报表生成失败，请稍后重试") from exc
    media_types = {"bundle": "application/zip", "all": "application/zip",
                   "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                   "excel": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                   "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                   "pdf": "application/pdf", "json": "application/json", "txt": "text/plain; charset=utf-8"}
    filename = "drilling-report.zip" if file_format in {"bundle", "all"} else f"drilling-report.{path.suffix[1:]}"
    return FileResponse(path, media_type=media_types[file_format], filename=filename,
                        background=BackgroundTask(path.unlink, missing_ok=True))

@app.exception_handler(ValueError)
async def input_value_error(request: Request, exc: ValueError):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=422,content={'detail':str(exc)})

@app.get('/api/algorithm/engine/catalog')
def engine_catalog():
    from wellpath.anticollision.error_models.registry import MODEL_NAMES,load_model_settings
    from wellpath.optimization.runner import ALGORITHMS
    from .shared.trajectory.uncertainty_policy import SF_DEFAULTS
    from .tasks.replanning.native_profiles import ensure_native_profiles
    return {'engine':'wellpath-engine','version':'1.0.0','default_model':'iscwsa_rev0','default_solver':'ALL','sf_defaults':SF_DEFAULTS,'models':[{'name':n,'settings':load_model_settings(n)} for n in MODEL_NAMES],'algorithms':list(ALGORITHMS),'trajectory_modes':list(ensure_native_profiles()),'segment_counts':[1,2,3,4,5],
      'arc_segment_models':['minimum_curvature','constant_toolface'],'default_arc_segment_model':'minimum_curvature','sf_methods':[
      # ``name`` is an engine contract used by the request payload.  The
      # catalog deliberately exposes only the engineering formula and symbol
      # definitions; internal branch names are not user-facing labels.
      {'name':'major_axis_sum','formula':'SF = max(Dc − (d₁+d₂)/2 − Sm, 0) / [K × (r₁ + r₂)]','definition':'Dc 为所选距离关系下的两井中心距；d₁、d₂ 为井眼直径；Sm 为井间安全裕度；r₁、r₂ 为按所选半径规则计算的位置不确定半径。'},
      {'name':'directional_sum','formula':'SF = max(Dc − (d₁+d₂)/2 − Sm, 0) / [K × (r₁ + r₂)]','definition':'Dc 为所选距离关系下的两井中心距；d₁、d₂ 为井眼直径；Sm 为井间安全裕度；协方差椭球半径沿井间方向投影后线性相加。'},
      {'name':'project_rss','formula':'SF = max(Dc − (d₁+d₂)/2 − Sm, 0) / [K × √(r₁² + r₂² + σpa²)]','definition':'Dc 为所选距离关系下的两井中心距；d₁、d₂ 为井眼直径；Sm 为井间安全裕度；r₁、r₂ 为按所选半径规则计算的位置不确定半径；σpa 为独立附加位置误差标准差。'}],
      'visualization':{'renderer':'plotly','axes':['N (m)','E (m)','TVD (m)'],'tvd_reversed':True,'aspectmode':'data','marker':'circle','source':'wellpath.reports.planning.plot_run / ellipsoid'}}

@app.get('/api/algorithm/engine/tool-parameters')
def engine_tool_parameters(name: str = 'ISCWSA MWD Rev5.11'):
    from .tasks.anticollision.tool_parameters import tool_terms,tool_model_parameters
    import welleng as we
    return {'models': we.error.get_error_models(), 'name': name, 'terms': tool_terms(name),'tool_parameters':tool_model_parameters(name)}


@app.post('/api/algorithm/survey/geomagnetic')
def survey_geomagnetic(payload: dict):
    from .adapters.welleng_reference import geomagnetic
    try:
        return geomagnetic(payload)
    except (KeyError, TypeError) as exc:
        raise ValueError("请填写有效的经纬度和参考日期") from exc

@app.post('/api/algorithm/survey/uncertainty')
def survey_uncertainty(payload:dict):
    from .adapters.uncertainty_view import uncertainty_view
    return uncertainty_view(payload)

@app.post('/api/algorithm/engine/validate')
def validate_engine(payload: dict):
    from .tasks.anticollision.evaluation import ErrorModelConfig
    from wellpath.api import calculate_uncertainty
    from wellpath.optimization.runner import ALGORITHMS
    model=ErrorModelConfig(**payload.get('error_model',{}));settings=model.resolved()
    if payload.get('solver','ALL') not in (*ALGORITHMS, 'ALL'):raise ValueError('不支持的求解器')
    if 'native_options' in payload:
      options=payload['native_options']
      from .tasks.replanning.native_profiles import ensure_native_profiles
      if options.get('trajectory_mode') not in ensure_native_profiles():raise ValueError('不支持的原生轨迹模型')
      if options.get('arc_segment_model','minimum_curvature') not in ('minimum_curvature','constant_toolface'):raise ValueError('不支持的圆弧段模型')
      if not isinstance(options.get('n_segments'),int) or isinstance(options.get('n_segments'),bool) or options['n_segments'] not in range(1,6):raise ValueError('原生轨迹段数必须为1至5段')
    from .tasks.anticollision.parameter_validation import validate_settings
    kind=validate_settings(settings)
    policy=model.calculation_policy(kind)
    if payload.get('geomagnetic_reference') is not None:
        from .adapters.welleng_reference import service_config
        service_config(payload['geomagnetic_reference'])
    return {'valid':True,'model':kind,'engine':'wellpath-engine-1.0.0',
            'sf_calculation_method':policy.sf_calculation_method,'sf_formula_model':policy.sf_formula_model}

@app.post('/api/algorithm/units/convert')
def convert_engineering_units(payload: dict):
    from .shared.engineering_units import convert_between
    try:
        return {'value':convert_between(payload['value'],payload['dimension'],payload['from_unit'],payload['to_unit'],payload.get('configuration') or {}),'unit':payload['to_unit']}
    except (ValueError,KeyError,TypeError) as error:raise HTTPException(status_code=422,detail=str(error)) from error


@app.post('/internal/sources/inspect')
def inspect_source(file: UploadFile = File(...),well_filter:str='',wellbore_filter:str='',unit_configuration:str=Form('{}'),source_unit_evidence:str=Form('[]')):
    import tempfile
    from .adapters.source_inspection import inspect_in_worker, InspectionWorkerUnavailable
    # Extension is metadata only; the adapter additionally detects the magic.
    suffix=Path(file.filename or '').suffix
    with tempfile.NamedTemporaryFile(suffix=suffix) as f:
        # FastAPI runs this synchronous endpoint in its worker pool. Office
        # parsing must not block the event loop that accepts concurrent uploads,
        # serves health probes and reads live calculation results.
        content=file.file.read(256*1024*1024+1)
        if len(content)>256*1024*1024:raise ValueError('单文件上限256MiB')
        f.write(content);f.flush()
        del content
        try:
            evidence=json.loads(source_unit_evidence)
            if not isinstance(evidence,list) or len(evidence)>10000:raise ValueError('来源单位声明必须为列表且不超过10000项')
            args=(f.name,file.filename,{'well':well_filter,'wellbore':wellbore_filter},json.loads(unit_configuration))
            result=inspect_in_worker(*args,evidence) if evidence else inspect_in_worker(*args)
        except InspectionWorkerUnavailable as error:
            raise HTTPException(status_code=503,detail=str(error)) from error
        return Response(content=result,media_type='application/json')

@app.post('/api/algorithm/source/preview')
def source_preview(payload: dict):
    from .shared.trajectory.revisions import preview_revision
    return preview_revision(payload)

@app.post('/api/algorithm/source/asset')
def source_asset(payload: dict):
    from .adapters.document_structure import read_asset
    try:
        original=base64.b64decode(payload.get('original_base64',''),validate=True)
        if not original or len(original)>256*1024*1024:raise ValueError('来源文件为空或超过256MiB')
        content,mime=read_asset(original,str(payload.get('original_name','')),payload.get('asset') or {})
        return Response(content=content,media_type=mime)
    except (ValueError,TypeError,KeyError,binascii.Error) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc

@app.post('/api/algorithm/source/original-preview')
def original_preview(payload: dict):
    from .adapters.office_conversion import convert_office
    try:
        original=base64.b64decode(payload.get('original_base64',''),validate=True)
        suffix=Path(str(payload.get('original_name',''))).suffix.lower()
        if not original or len(original)>256*1024*1024:raise ValueError('原件为空或超过256MiB')
        if suffix=='.pdf':return Response(original,media_type='application/pdf')
        if suffix not in ('.doc','.docx','.xls','.xlsx','.wps','.rtf','.odt','.ods'):raise ValueError('此格式不需要Office原件阅读器')
        return Response(convert_office(original,suffix,'pdf'),media_type='application/pdf')
    except (ValueError,TypeError,binascii.Error) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc

@app.post('/api/algorithm/source/workbook-preview')
def workbook_preview(payload:dict):
    from .adapters.workbook_preview import workbook_view
    try:
        raw=base64.b64decode(payload.get('original_base64',''),validate=True)
        return workbook_view(raw,str(payload.get('original_name','')),payload.get('selection'))
    except (ValueError,TypeError,binascii.Error) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc

@app.post('/api/algorithm/source/map')
def source_map(payload: dict):
    from .adapters.source_documents import map_source_table
    try:
        original=base64.b64decode(payload.get('original_base64',''),validate=True)
        if not original or len(original)>256*1024*1024:raise ValueError('来源文件为空或超过256MiB')
        return map_source_table(original,str(payload.get('original_name','')),payload.get('selection'))
    except (ValueError,TypeError,binascii.Error) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc

@app.post('/api/algorithm/source/export')
def source_export(payload: dict):
    """Return an original or source-family-preserving trajectory export.

    The Java registry supplies the immutable source bytes and the explicitly
    selected extraction table.  The adapter never guesses a table on export;
    this prevents a multi-table Excel/Word document from being silently
    rewritten in the wrong place.
    """
    from .adapters.source_documents import export_source_document
    try:
        original = base64.b64decode(str(payload.get('original_base64', '')), validate=True)
        if not original:
            raise ValueError('original source bytes are required')
        rows = payload.get('stations') or []
        output, name, content_type = export_source_document(
            original, str(payload.get('original_name') or 'trajectory.dat'), rows,
            payload.get('extraction'), mode=str(payload.get('mode') or 'PATCHED'),
            source_reference=payload.get('source_reference'))
    except (ValueError, TypeError, binascii.Error) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return Response(output, media_type=content_type,
                    headers={'Content-Disposition': "attachment; filename=trajectory-export; filename*=UTF-8''" + __import__('urllib.parse', fromlist=['quote']).quote(Path(name).name)})

@app.post('/api/algorithm/survey/reduce')
def reduce_survey(payload: dict):
    from .shared.trajectory.reduction import reduce_trajectory,standard_table,export_standard_xlsx
    stations=reduce_trajectory(payload['rows'],payload['reference'],target_reference=payload.get('target_reference'),preserve_stored=payload.get('preserve_stored',False))
    design=reduce_trajectory(payload['design']['rows'],payload['design']['reference']) if payload.get('design') else None
    reference=payload.get('reference') or {};md_scale=.3048 if reference.get('length_unit')=='ft' else 1.
    source_rows=[{**row,'md':float(row['md'])*md_scale} for row in payload.get('rows',[]) if row.get('md') is not None]
    target_mds=[float(value)*md_scale for value in payload.get('target_mds',[]) if value is not None]
    if payload.get('format')=='xlsx':return Response(export_standard_xlsx(stations,payload.get('name','井眼'),payload.get('kind','ACTUAL'),design,target_mds=target_mds,source_rows=source_rows),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename=trajectory-reduction.xlsx'})
    return {'stations':[s.to_dict() for s in stations],'table':standard_table(stations,kind=payload.get('kind','ACTUAL'),design=design,target_mds=target_mds,source_rows=source_rows) if payload.get('include_table',True) else [],'reference':payload.get('target_reference') or payload['reference'],'method':'minimum_curvature','standard':'SY/T 5435-2012 §4, A.4/A.5'}

@app.post('/api/algorithm/survey/horizontal-bounds')
def survey_horizontal_bounds(payload: dict):
    from .shared.trajectory.reduction import reduce_trajectory
    from .shared.trajectory.horizontal_bounds import horizontal_bounds
    try:
        stations = reduce_trajectory(payload['rows'], payload['reference'],
            target_reference=payload.get('target_reference'), preserve_stored=True)
        return {'bounds': horizontal_bounds(stations), 'method': 'WHOLE_TRAJECTORY_MC_HORIZONTAL_AABB'}
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

from .schemas import ScreeningDescriptionInput, NeighborScreeningInput

@app.post('/api/algorithm/anti-collision/screening/describe')
def screening_describe(payload: ScreeningDescriptionInput):
    from .tasks.anticollision.neighbor_screening import describe_survey
    try:
        model = ErrorModelConfig(**payload.error_model.model_dump()).for_survey(
            payload.survey.uncertainty.model_dump() if payload.survey.uncertainty else None)
        return describe_survey(_stations(payload.survey), model, payload.screening.model_dump())
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post('/api/algorithm/anti-collision/screening/candidates')
def screening_candidates(payload: dict):
    from .tasks.anticollision.neighbor_screening import candidates
    from .schemas import ErrorModelInput, ThresholdInput
    try:
        config = NeighborScreeningInput(**payload.get('screening', {}))
        model = ErrorModelConfig(**ErrorModelInput(**payload.get('error_model', {})).model_dump())
        thresholds = CollisionThresholds(**ThresholdInput(**payload.get('thresholds', {})).model_dump())
        return candidates(payload['references'], payload['neighbors'], config.model_dump(), model, thresholds)
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


# Filter after route declaration so each process publishes only its own role.
from .service_roles import restrict as _restrict_service
_restrict_service(app)
