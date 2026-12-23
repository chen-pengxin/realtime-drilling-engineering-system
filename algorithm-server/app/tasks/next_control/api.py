import json
import math
import time
from dataclasses import fields
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.shared import collision_client
from app.shared.trajectory.min_curvature import SurveyStation
from app.tasks.anticollision.evaluation import ErrorModelConfig
from app.tasks.anticollision.collision_policy import sf_order
from .steering_backend import SteeringMpcConfig, compute_minimum_curvature, predict_steering_mode, slide_sheet_to_csv
from .steering_backend.limits import NoFeasibleSteering, SteeringLimits
from .steering_backend.schemas import SteeringModeInput, SurveyInput
from .run_demo import single_instructions_to_csv

router = APIRouter()


class EngineeringLimits(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, extra='forbid')
    max_dls: float = Field(gt=0, le=30)
    min_build: float = Field(ge=-30, le=30)
    max_build: float = Field(ge=-30, le=30)
    minimum_sf: float = Field(gt=0)
    minimum_distance_m: float = Field(gt=0)
    max_offset: float | None = Field(default=None, gt=0, le=100)

    @model_validator(mode='after')
    def check_bounds(self):
        if self.min_build > self.max_build:
            raise ValueError('造斜率下限不得高于上限')
        return self


class CollisionSurvey(SurveyInput):
    uncertainty: dict | None = None
    branch_topology: dict | None = None


class Neighbor(CollisionSurvey):
    well_id: int = Field(gt=0)
    survey_version_id: int = Field(gt=0)


class NextControlInput(SteeringModeInput):
    forecast_length_m: Annotated[float | None, Field(gt=0, le=180)] = None
    engineering_limits: EngineeringLimits | None = None
    history: CollisionSurvey | None = None
    neighbors: list[Neighbor] = Field(default_factory=list)
    error_model: dict = Field(default_factory=dict)
    screening: dict = Field(default_factory=dict)
    scan_step: float = Field(default=1, gt=0, le=30)
    scan_method: Literal["all", "closest", "normal_plane", "horizontal_plane"] | None = None
    collision_scene_method: Literal["PREDICTED_INTERVAL_RISK", "SYT_5435_9_3_4"] | None = None


def _survey_rows(survey):
    rows = [s.model_dump() for s in survey.stations]
    if not survey.canonical_coordinates or any(None in (s['north'], s['east'], s['tvd']) for s in rows):
        raise ValueError('下步规划要求使用统一坐标基准下的完整轨迹')
    if any(a['md'] >= b['md'] for a, b in zip(rows, rows[1:])):
        raise ValueError('轨迹测深必须严格递增')
    return rows


class CollisionUnavailable(RuntimeError):
    pass


class SolveTimeout(RuntimeError):
    pass


def _collision_summary(scan, versions, limits):
    pairs = scan.get('results', [])
    screened = scan.get('screened_pairs', [])
    seen = {p.get('neighbor_survey_version_id') for p in [*pairs, *screened]}
    if (scan.get('status') != 'COMPLETED' or scan.get('failed_pairs') or not pairs
            or seen != versions or len(seen) != len(pairs) + len(screened)):
        raise CollisionUnavailable('邻井防碰评价未完成')
    def valid(value):
        return isinstance(value, (int, float)) and math.isfinite(value) and value >= 0

    passed = True
    for pair in pairs:
        sf, status, distance = (pair.get(key) for key in ('sf', 'sf_status', 'min_distance'))
        if not valid(distance):
            raise CollisionUnavailable('邻井中心距缺失')
        if status == 'VALID' and valid(sf):
            passed &= sf >= limits.minimum_sf
        elif status in {'ELLIPSOIDS_OVERLAP', 'ELLIPSOIDS_TOUCH'}:
            passed = False
        elif status != 'UNBOUNDED':
            raise CollisionUnavailable('邻井分离系数缺失')
        passed &= distance >= limits.minimum_distance_m
    def rank(pair):
        status = pair['sf_status']
        if status == 'ELLIPSOIDS_OVERLAP':
            return -2, sf_order(pair)[1] or 0
        if status == 'ELLIPSOIDS_TOUCH':
            return -1, 0
        return 0, pair['sf'] if status == 'VALID' else math.inf

    minimum = min(pairs, key=rank)
    distance = min(p['min_distance'] for p in pairs)
    for pair in screened:
        bound, sf_bound = pair.get('lower_bound_distance'), pair.get('lower_bound_sf')
        # Accept screening only when the checked minima are representative and
        # the bound itself proves safety, or a detailed pair already fails.
        if (not valid(bound) or bound < distance or not valid(sf_bound)
                or (minimum.get('sf_status') == 'VALID' and sf_bound < minimum['sf'])
                or (passed and (bound < limits.minimum_distance_m or sf_bound < limits.minimum_sf))):
            raise CollisionUnavailable('邻井筛查下界不足以完成防碰评价')
    if minimum.get('sf_status') == 'UNBOUNDED' and screened:
        raise CollisionUnavailable('筛查邻井的分离系数未确定')
    return dict(status='PASSED' if passed else 'FAILED', minimum_sf=minimum.get('sf'),
                sf_status=minimum['sf_status'], min_distance=distance, neighbor_count=len(versions))

def _standard_obstacle_audit(start, planned, neighbors, radius):
    """沿起算点到规划终点的水平投影，判定邻井轨迹是否进入绕障区。"""
    if not neighbors:
        return dict(method="SYT_5435_9_3_4", status="NO_NEIGHBORS", requires_avoidance=False, obstacle_count=0)
    if not planned:
        return dict(method="SYT_5435_9_3_4", status="NO_PLANNED_INTERVAL", requires_avoidance=False, obstacle_count=0)
    dn = float(planned[-1]["north"]) - float(start["north"])
    de = float(planned[-1]["east"]) - float(start["east"])
    span = math.hypot(dn, de)
    if span <= 1e-9:
        return dict(method="SYT_5435_9_3_4", status="ZERO_HORIZONTAL_DISPLACEMENT",
                    requires_avoidance=False, obstacle_count=0)
    c, s = dn / span, de / span
    count = 0
    for neighbor in neighbors:
        stations = _survey_rows(neighbor)
        for a, b in zip(stations, stations[1:]):
            x0 = (a["north"] - start["north"]) * c + (a["east"] - start["east"]) * s
            y0 = -(a["north"] - start["north"]) * s + (a["east"] - start["east"]) * c
            x1 = (b["north"] - start["north"]) * c + (b["east"] - start["east"]) * s
            y1 = -(b["north"] - start["north"]) * s + (b["east"] - start["east"]) * c
            eligible = max(x0, x1) > 0 and min(x0, x1) < span
            lo, hi = 0.0, 1.0
            if eligible and abs(x1 - x0) > 1e-12:
                clipped = sorted((-x0 / (x1 - x0), (span - x0) / (x1 - x0)))
                lo, hi = max(lo, clipped[0]), min(hi, clipped[1])
                eligible = lo <= hi
            t = min(hi, max(lo, -y0 / (y1 - y0))) if eligible and abs(y1 - y0) > 1e-12 else lo
            if eligible and abs(y0 + t * (y1 - y0)) < radius:
                count += 1
    return dict(method="SYT_5435_9_3_4", status="COMPLETED", requires_avoidance=count > 0,
                obstacle_count=count, projected_length_m=span)


def _solve(payload):
    deadline = time.monotonic() + 45
    scan_result = None
    config = payload.engineering_limits

    def checkpoint():
        if time.monotonic() >= deadline:
            raise SolveTimeout('下步规划求解超时')

    try:
        rows = _survey_rows(payload.design_trajectory)
        current = payload.current_station.model_dump()
        limits = None
        if payload.neighbors and (config is None or payload.history is None):
            raise ValueError('防碰约束需要实钻轨迹和工程约束')
        if config is not None:
            audit = None
            if payload.neighbors:
                history = _survey_rows(payload.history)
                if any(abs(current[k] - history[-1][k]) > 1e-8 for k in ('md','north','east','tvd','inclination','azimuth')):
                    raise ValueError('起算测点与实钻轨迹不一致')
                prefix = [SurveyStation.from_record(row) for row in history[:-1]]
                neighbors = [(n.well_id, n.survey_version_id, [SurveyStation.from_record(row) for row in _survey_rows(n)])
                             for n in payload.neighbors]
                versions = {n[1] for n in neighbors}
                if len(versions) != len(neighbors):
                    raise ValueError('邻井轨迹版本重复')
                error_model = dict(payload.error_model)
                if payload.scan_method is not None:
                    error_model["distance_method"] = payload.scan_method
                policy = ErrorModelConfig(**error_model)

                def audit(planned):
                    nonlocal scan_result
                    checkpoint()
                    try:
                        scan = collision_client.review(
                            prefix + [SurveyStation.from_record(row) for row in planned],
                            neighbors, payload.scan_step, policy, current['md'],
                            reference_uncertainty=payload.history.uncertainty,
                            neighbor_uncertainties=[n.uncertainty for n in payload.neighbors],
                            reference_topology=payload.history.branch_topology,
                            neighbor_topologies=[n.branch_topology for n in payload.neighbors],
                            screening=payload.screening, scoped_pair_minima=True,
                            timeout_seconds=deadline-time.monotonic())
                    except RuntimeError as error:
                        checkpoint()
                        raise CollisionUnavailable('防碰服务不可用') from error
                    checkpoint()
                    scan_result = _collision_summary(scan, versions, config)
                    return scan_result['status'] == 'PASSED'

            limits = SteeringLimits(config.max_dls, config.min_build, config.max_build, config.max_offset,
                                    accept_candidate=audit, checkpoint=checkpoint)
        cfg = SteeringMpcConfig(**{f.name: getattr(payload, f.name) for f in fields(SteeringMpcConfig)})
        result = predict_steering_mode(current, rows, cfg, limits=limits)
        checkpoint()
        if config is not None:
            result['collision_check'] = scan_result or dict(status='NO_NEIGHBORS', neighbor_count=0)
            result['engineering_limits'] = config.model_dump()
        scene_method = payload.collision_scene_method or 'PREDICTED_INTERVAL_RISK'
        scene_audit = None
        if scene_method == 'SYT_5435_9_3_4':
            scene_audit = _standard_obstacle_audit(current, result.get('simulated_trajectory', []),
                                                   payload.neighbors, config.minimum_distance_m if config else 5.0)
        result['collision_settings'] = dict(
            scan_method=payload.scan_method or payload.error_model.get('distance_method', 'all'),
            collision_scene_method=scene_method,
            constraint='SEPARATION_FACTOR_AND_CENTER_DISTANCE',
        )
        if scene_audit is not None:
            result['collision_settings']['scene_audit'] = scene_audit
        result['exports'] = dict(singles=single_instructions_to_csv(result['single_instructions']),
                                 intervals=slide_sheet_to_csv(result['slide_sheet'], include_details=True))
        return result
    except NoFeasibleSteering as error:
        return dict(status='NO_FEASIBLE_PLAN', message=str(error), collision_check=scan_result)
    except CollisionUnavailable as error:
        return dict(status='COLLISION_UNAVAILABLE', message=str(error))
    except SolveTimeout as error:
        return dict(status='TIMED_OUT', message=str(error))
    except (ValueError, RuntimeError) as error:
        raise HTTPException(422, str(error)) from error


@router.post('/internal/trajectory-plan/next-control')
def next_control(payload: NextControlInput):
    return _solve(payload)

class SampleRun(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    engineering_limits: EngineeringLimits
    forecast_length_m: float | None = Field(default=None, gt=0, le=180)
    max_dogleg_deg_per_30m: float | None = Field(default=None, gt=0, le=30)
    rotary_dogleg_deg_per_30m: float | None = Field(default=None, ge=0, le=10)
    rotary_toolface_deg: float | None = Field(default=None, ge=0, lt=360)
    max_continuous_slide_m: float | None = Field(default=None, ge=0, le=500)
    scan_method: Literal["all", "closest", "normal_plane", "horizontal_plane"] | None = None
    collision_scene_method: Literal["PREDICTED_INTERVAL_RISK", "SYT_5435_9_3_4"] | None = None
    objective_weights: dict[str, float] = Field(default_factory=dict)
    with_neighbor: bool = False

@router.post('/internal/trajectory-plan/next-control/sample')
def run_sample(options: SampleRun):
    # The original sample is unchanged. The optional offset well is a
    # separate, reproducible collision test case.
    sample = json.loads(Path(__file__).with_name('sample_data').joinpath('request.json').read_text(encoding='utf-8'))
    design = sample['design_trajectory']
    origin = tuple(design[f'origin_{axis}'] for axis in ('north', 'east', 'tvd'))
    rows = [station.to_dict() for station in compute_minimum_curvature(design['stations'], origin)]
    design.update(stations=rows, canonical_coordinates=True)
    history = [row for row in rows if row['md'] < sample['current_station']['md']] + [sample['current_station']]
    sample['history'] = dict(stations=history, canonical_coordinates=True)
    sample.update(options.model_dump(exclude_none=True, exclude={'with_neighbor'}))
    if options.with_neighbor:
        sample['neighbors'] = [dict(well_id=1, survey_version_id=1, canonical_coordinates=True,
                                    stations=[{**row, 'north': row['north'] + 100} for row in rows])]
    result = _solve(NextControlInput.model_validate(sample))
    result['sample_trajectories'] = dict(actual=history, design=rows,
                                        neighbor=sample['neighbors'][0]['stations'] if options.with_neighbor else [])
    result['sources'] = dict(sample='STEERING_MODE_ORIGINAL', sample_neighbor=options.with_neighbor)
    return result
