"""整单根离散立根滚动优化。每根采用单一模式，逐立根更新姿态和连续滑动进尺。"""
from __future__ import annotations

import csv
import io
import itertools
import math
import time
from dataclasses import dataclass, field, replace
from .limits import NoFeasibleSteering, SteeringLimits
from numbers import Real
from typing import Any, Literal

import numpy as np

from .min_curvature import (
    SurveyStation,
    compute_minimum_curvature,
    interpolate_minimum_curvature,
)


@dataclass(frozen=True)
class SteeringMpcConfig:
    """无钻速深度域单根/立根导向模式与滑动/复合比例规划配置参数。"""
    max_dogleg_deg_per_30m: float = 6.0
    rotary_dogleg_deg_per_30m: float = 0.0
    rotary_toolface_deg: float = 0.0
    single_length_m: float = 9.0
    singles_per_stand: int = 3
    forecast_length_m: float | None = None
    max_continuous_slide_m: float = 27.0
    weight_inclination: float = 5.0
    weight_sliding: float = 0.2
    objective_weights: dict[str, float] = field(default_factory=dict)
    composite_display_toolface_deg: float = 270.0
    algorithm: Literal["discrete_single"] = "discrete_single"

    def __post_init__(self) -> None:
        # Python 和命令行调用不会经过 HTTP 校验。先限制窗口大小及步长，再分段、枚举。
        if self.algorithm != "discrete_single":
            raise ValueError("algorithm 只能是 discrete_single")
        if type(self.singles_per_stand) is not int or not 1 <= self.singles_per_stand <= 4:
            raise ValueError("singles_per_stand 必须是 1 到 4 之间的整数")
        for name, low, high in (
            ("single_length_m", 3, 20),
            ("max_dogleg_deg_per_30m", 0, 30),
            ("rotary_dogleg_deg_per_30m", 0, 10),
            ("max_continuous_slide_m", 0, 500),
            ("weight_inclination", 0, 1000),
            ("weight_sliding", 0, 100),
            ("rotary_toolface_deg", 0, 360),
            ("composite_display_toolface_deg", 0, 360),
            ("forecast_length_m", 0, 10000),
        ):
            value = getattr(self, name)
            if value is None and name == "forecast_length_m":
                continue
            if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value):
                raise ValueError(f"{name} 必须是有限数")
            if not low <= value <= high:
                raise ValueError(f"{name} 超出允许范围 [{low}, {high}]")
        if self.max_dogleg_deg_per_30m <= 0 or self.forecast_length_m == 0:
            raise ValueError("滑动造斜率和指定的规划进尺必须大于 0")
        if max(self.rotary_toolface_deg, self.composite_display_toolface_deg) >= 360:
            raise ValueError("工具面方位必须在 [0, 360) 度范围内")
        default_weights = {
            "path_position": 1.0,
            "terminal_position": 2.5,
            "path_inclination": float(self.weight_inclination),
            "path_direction": 1.5 * float(self.weight_inclination),
            "terminal_direction": 2.5 * float(self.weight_inclination),
            "sliding": float(self.weight_sliding),
            "toolface_smoothness": 1.0,
        }
        supplied = self.objective_weights or {}
        if not isinstance(supplied, dict):
            raise ValueError("objective_weights 必须是对象")
        unknown = set(supplied) - set(default_weights)
        if unknown:
            raise ValueError(f"objective_weights 包含未知目标: {', '.join(sorted(unknown))}")
        normalized = dict(default_weights)
        for name, value in supplied.items():
            if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value) or value < 0 or value > 1000:
                raise ValueError(f"objective_weights.{name} 必须是 0 到 1000 之间的有限数")
            normalized[name] = float(value)
        object.__setattr__(self, "objective_weights", normalized)


def tangent_highside_right(
    inc_rad: np.ndarray | float,
    azi_rad: np.ndarray | float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """返回北-东-垂深坐标系下的单位正交基 (t 切向, h 高边/0°增斜, r 右向/90°增方位)。"""
    inc = np.asarray(inc_rad, dtype=float)
    azi = np.asarray(azi_rad, dtype=float)
    si, ci = np.sin(inc), np.cos(inc)
    sa, ca = np.sin(azi), np.cos(azi)
    t = np.stack([si * ca, si * sa, ci], axis=-1)
    h = np.stack([ci * ca, ci * sa, -si], axis=-1)
    r = np.stack([-sa, ca, np.zeros_like(sa)], axis=-1)
    return t, h, r


def propagate_spatial_arc_batch(
    pos: np.ndarray,
    inc: np.ndarray,
    azi: np.ndarray,
    dl: np.ndarray | float,
    dls_rad_per_m: np.ndarray | float,
    tf_rad: np.ndarray | float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """无奇异性精确空间圆弧延伸（0°=高边增斜, 90°=右扭方位, 180°=低边降斜, 270°=左扭方位）。"""
    dl_arr = np.broadcast_to(np.asarray(dl, dtype=float), inc.shape)
    k_arr = np.broadcast_to(np.asarray(dls_rad_per_m, dtype=float), inc.shape)
    tf_arr = np.broadcast_to(np.asarray(tf_rad, dtype=float), inc.shape)

    t0, h0, r0 = tangent_highside_right(inc, azi)
    n_vec = np.cos(tf_arr)[..., None] * h0 + np.sin(tf_arr)[..., None] * r0

    theta = k_arr * dl_arr
    small = np.abs(theta) < 1e-6
    safe_th = np.where(small, 1.0, theta)

    c_t = np.where(small, 1.0 - (theta * theta) / 6.0, np.sin(safe_th) / safe_th)
    c_n = np.where(small, 0.5 * theta, (1.0 - np.cos(safe_th)) / safe_th)

    pos_next = pos + (dl_arr * c_t)[..., None] * t0 + (dl_arr * c_n)[..., None] * n_vec
    t_next = np.cos(theta)[..., None] * t0 + np.sin(theta)[..., None] * n_vec
    t_norm = np.linalg.norm(t_next, axis=-1, keepdims=True)
    t_next = t_next / np.maximum(t_norm, 1e-12)

    inc_next = np.arccos(np.clip(t_next[..., 2], -1.0, 1.0))
    horiz = np.hypot(t_next[..., 0], t_next[..., 1])
    azi_next = np.where(horiz < 1e-9, azi, np.mod(np.arctan2(t_next[..., 1], t_next[..., 0]), 2.0 * math.pi))
    return pos_next, inc_next, azi_next


def build_long_single_lengths(target_length_m: float, single_length_m: float) -> list[float]:
    """将指定规划井段总长度拆分为若干根单根长度（尾段不超过 0.3 m 时并入末根）。"""
    if not math.isfinite(single_length_m) or single_length_m <= 0 or not math.isfinite(target_length_m):
        raise ValueError("井段长度必须有限，单根长度必须为正有限数")
    if target_length_m <= 1e-3:
        return []
    lengths: list[float] = []
    left = float(target_length_m)
    while left > 1e-3:
        if left <= single_length_m + 0.3:
            lengths.append(round(left, 3))
            left = 0.0
            break
        lengths.append(round(single_length_m, 3))
        left -= single_length_m
    if left > 0.3 and lengths:
        lengths[-1] = round(lengths[-1] + left, 3)
    return lengths


def euler_to_quaternion(
    inclination_rad: np.ndarray | float,
    azimuth_rad: np.ndarray | float,
    toolface_rad: np.ndarray | float,
) -> np.ndarray:
    """由井斜角 α、方位角 φ、工具面角 tf 计算单位四元数 q = [q1, q2, q3, q4]。"""
    half_alpha = 0.5 * np.asarray(inclination_rad, dtype=float)
    half_sum = 0.5 * (np.asarray(azimuth_rad, dtype=float) + np.asarray(toolface_rad, dtype=float))
    half_diff = 0.5 * (np.asarray(azimuth_rad, dtype=float) - np.asarray(toolface_rad, dtype=float))
    ca, sa = np.cos(half_alpha), np.sin(half_alpha)
    q1 = ca * np.cos(half_sum)
    q2 = -sa * np.sin(half_diff)
    q3 = sa * np.cos(half_diff)
    q4 = ca * np.sin(half_sum)
    q = np.stack([q1, q2, q3, q4], axis=-1)
    norm = np.linalg.norm(q, axis=-1, keepdims=True)
    return q / np.maximum(norm, 1e-12)


def quaternion_to_rotation_matrix(q: np.ndarray) -> np.ndarray:
    """单位四元数转 3x3 旋转矩阵 Mr（支持批量 shape (..., 4) -> (..., 3, 3)）。"""
    q = np.asarray(q, dtype=float)
    q = q / np.maximum(np.linalg.norm(q, axis=-1, keepdims=True), 1e-12)
    q1, q2, q3, q4 = q[..., 0], q[..., 1], q[..., 2], q[..., 3]
    q1_2, q2_2, q3_2, q4_2 = q1 * q1, q2 * q2, q3 * q3, q4 * q4

    m11 = q1_2 + q2_2 - q3_2 - q4_2
    m12 = 2.0 * (q2 * q3 - q1 * q4)
    m13 = 2.0 * (q2 * q4 + q1 * q3)

    m21 = 2.0 * (q2 * q3 + q1 * q4)
    m22 = q1_2 - q2_2 + q3_2 - q4_2
    m23 = 2.0 * (q3 * q4 - q1 * q2)

    m31 = 2.0 * (q2 * q4 - q1 * q3)
    m32 = 2.0 * (q3 * q4 + q1 * q2)
    m33 = q1_2 - q2_2 - q3_2 + q4_2

    row1 = np.stack([m11, m12, m13], axis=-1)
    row2 = np.stack([m21, m22, m23], axis=-1)
    row3 = np.stack([m31, m32, m33], axis=-1)
    return np.stack([row1, row2, row3], axis=-2)


def quaternion_to_euler(q: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """由单位四元数反解井斜角 α、方位角 φ、工具面角 tf（弧度）。"""
    mr = quaternion_to_rotation_matrix(q)
    m13 = mr[..., 0, 2]
    m23 = mr[..., 1, 2]
    m31 = mr[..., 2, 0]
    m32 = mr[..., 2, 1]
    m33 = np.clip(mr[..., 2, 2], -1.0, 1.0)

    azimuth = np.mod(np.arctan2(m23, m13), 2.0 * math.pi)
    inclination = np.arctan2(np.sqrt(np.maximum(0.0, 1.0 - m33 * m33)), m33)
    toolface = np.mod(np.arctan2(m32, -m31), 2.0 * math.pi)
    return inclination, azimuth, toolface


def _tangent_from_angles(inc_rad: np.ndarray, azi_rad: np.ndarray) -> np.ndarray:
    sin_i = np.sin(inc_rad)
    return np.stack([sin_i * np.cos(azi_rad), sin_i * np.sin(azi_rad), np.cos(inc_rad)], axis=-1)


def _propagate_depth_step_batch(
    pos: np.ndarray,
    inc: np.ndarray,
    azi: np.ndarray,
    md: np.ndarray,
    dl: float | np.ndarray,
    b_mode: np.ndarray,
    tf_rad: np.ndarray,
    cfg: SteeringMpcConfig,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """纯深度域一步精确空间圆弧井眼延伸（0°=高边增斜, 90°=右扭方位, 180°=低边降斜, 270°=左扭方位）。"""
    dl_arr = np.broadcast_to(np.asarray(dl, dtype=float), md.shape)
    rot_tf_rad = math.radians(cfg.rotary_toolface_deg)
    effective_tf = np.where(b_mode > 0.5, tf_rad, rot_tf_rad)
    dls_slide_rad_per_m = math.radians(cfg.max_dogleg_deg_per_30m) / 30.0
    dls_rot_rad_per_m = math.radians(cfg.rotary_dogleg_deg_per_30m) / 30.0
    effective_dls = np.where(b_mode > 0.5, dls_slide_rad_per_m, dls_rot_rad_per_m)
    pos_next, inc_next, azi_next = propagate_spatial_arc_batch(
        pos, inc, azi, dl_arr, effective_dls, effective_tf
    )
    md_next = md + dl_arr
    return pos_next, inc_next, azi_next, md_next


class _ReferenceInterpolator:
    """对参考轨道（再规划方案或设计轨道）提供快速最小曲率同测深位置与姿态插值。"""

    def __init__(self, stations: list[SurveyStation], grid_step: float = 0.5) -> None:
        if len(stations) < 2:
            raise ValueError("参考轨道至少需要 2 个测斜站点")
        self.min_md = float(stations[0].md)
        self.max_md = float(stations[-1].md)
        if self.max_md <= self.min_md:
            raise ValueError("参考轨道 MD 范围无效")

        dense_md = np.unique(
            np.r_[
                self.min_md,
                np.arange(self.min_md, self.max_md, max(grid_step, 0.1)),
                self.max_md,
            ]
        )
        pos, inc_deg, azi_deg = interpolate_minimum_curvature(
            [s.md for s in stations],
            [s.inclination for s in stations],
            [s.azimuth for s in stations],
            [[s.north, s.east, s.tvd] for s in stations],
            dense_md,
        )
        self.md_grid = np.asarray(dense_md, dtype=float)
        self.north_grid = np.asarray(pos[:, 0], dtype=float)
        self.east_grid = np.asarray(pos[:, 1], dtype=float)
        self.tvd_grid = np.asarray(pos[:, 2], dtype=float)
        self.inc_rad_grid = np.radians(np.asarray(inc_deg, dtype=float))
        self.azi_rad_grid = np.unwrap(np.radians(np.asarray(azi_deg, dtype=float)))

    def query(self, md_values: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """返回给定 MD 处的参考位置 (..., 3)、井斜角 (rad) 与方位角 (rad)。"""
        clamped = np.clip(md_values, self.min_md, self.max_md)
        north = np.interp(clamped, self.md_grid, self.north_grid)
        east = np.interp(clamped, self.md_grid, self.east_grid)
        tvd = np.interp(clamped, self.md_grid, self.tvd_grid)
        inc_rad = np.interp(clamped, self.md_grid, self.inc_rad_grid)
        azi_rad = np.mod(np.interp(clamped, self.md_grid, self.azi_rad_grid), 2.0 * math.pi)
        return np.stack([north, east, tvd], axis=-1), inc_rad, azi_rad


def _build_stand_single_lengths(remaining_md: float, single_length_m: float, singles_per_stand: int) -> list[float]:
    """将前方 1 立根拆分为若干根单根长度（不足 1 立根时按实际剩余长度截断，不产生极小碎尾）。"""
    stand_cap = single_length_m * singles_per_stand
    target_len = min(remaining_md, stand_cap)
    if target_len <= 1e-3:
        return []

    lengths: list[float] = []
    left = target_len
    for _ in range(singles_per_stand):
        if left <= 1e-3:
            break
        if left <= single_length_m + 0.3:
            lengths.append(round(left, 3))
            left = 0.0
            break
        lengths.append(round(single_length_m, 3))
        left -= single_length_m
    if left > 0.3 and lengths:
        lengths[-1] = round(lengths[-1] + left, 3)
    return lengths


def _max_continuous_slide_length(
    b_seq: tuple[int, ...],
    single_lengths: list[float],
    trailing_slide_m: float = 0.0,
) -> float:
    max_run = float(trailing_slide_m)
    cur_run = float(trailing_slide_m)
    for b, dl in zip(b_seq, single_lengths):
        if b == 1:
            cur_run += dl
            if cur_run > max_run:
                max_run = cur_run
        else:
            cur_run = 0.0
    return max_run


def _heuristic_toolface_deg(
    pos: np.ndarray,
    inc_rad: float,
    azi_rad: float,
    md: float,
    ref: _ReferenceInterpolator,
    lookahead_m: float,
) -> float:
    """几何视线引导工具面初值。"""
    target_md = min(ref.max_md, md + max(lookahead_m, 9.0))
    ref_pos, ref_inc, ref_azi = ref.query(np.asarray([target_md]))
    delta = ref_pos[0] - pos
    dist = float(np.linalg.norm(delta))
    if dist < 1e-6:
        desired_inc = float(ref_inc[0])
        desired_azi = float(ref_azi[0])
    else:
        u = delta / dist
        desired_inc = math.acos(max(-1.0, min(1.0, float(u[2]))))
        desired_azi = math.atan2(float(u[1]), float(u[0])) % (2.0 * math.pi)

    d_inc = desired_inc - inc_rad
    d_azi = math.atan2(math.sin(desired_azi - azi_rad), math.cos(desired_azi - azi_rad))
    tf = math.degrees(math.atan2(math.sin(max(inc_rad, 0.05)) * d_azi, d_inc)) % 360.0
    return float(round(tf, 1) % 360.0)


def _evaluate_stand_candidates(
    start_pos: np.ndarray,
    start_inc_rad: float,
    start_azi_rad: float,
    start_md: float,
    single_lengths: list[float],
    b_seq: tuple[int, ...],
    tf_deg_batch: np.ndarray,
    ref: _ReferenceInterpolator,
    cfg: SteeringMpcConfig,
    substeps_per_single: int = 3,
    limits: SteeringLimits | None = None,
    return_components: bool = False,
) -> np.ndarray | dict[str, np.ndarray]:
    """批量评估立根内某固定模式组合 b_seq 下多组候选工具面的目标代价值。

    tf_deg_batch: shape (P, M)
    """
    pop_size, n_singles = tf_deg_batch.shape
    pos = np.broadcast_to(start_pos, (pop_size, 3)).copy()
    inc = np.full(pop_size, start_inc_rad, dtype=float)
    azi = np.full(pop_size, start_azi_rad, dtype=float)
    md = np.full(pop_size, start_md, dtype=float)
    if limits is not None:
        tf_deg_batch = np.round(tf_deg_batch, 1) % 360
    tf_rad_batch = np.radians(tf_deg_batch)
    violated = np.zeros(pop_size) if limits is not None else None

    obj_d = np.zeros(pop_size, dtype=float)
    obj_alpha = np.zeros(pop_size, dtype=float)
    obj_dir = np.zeros(pop_size, dtype=float)

    for j in range(n_singles):
        b_val = float(b_seq[j])
        b_arr = np.full(pop_size, b_val, dtype=float)
        sub_dl = single_lengths[j] / float(substeps_per_single)
        for _ in range(substeps_per_single):
            prev_inc, prev_azi = inc, azi
            pos, inc, azi, md = _propagate_depth_step_batch(
                pos, inc, azi, md, sub_dl, b_arr, tf_rad_batch[:, j], cfg
            )
            ref_pos, ref_inc, ref_azi = ref.query(md)
            if limits is not None:
                violated += limits.violation(prev_inc, prev_azi, inc, azi, sub_dl, md, pos, ref_pos, ref_inc, ref_azi)
            diff = pos - ref_pos
            obj_d += np.sum(diff * diff, axis=-1)
            obj_alpha += (inc - ref_inc) ** 2
            t_cur = _tangent_from_angles(inc, azi)
            t_ref = _tangent_from_angles(ref_inc, ref_azi)
            t_diff = t_cur - t_ref
            obj_dir += np.sum(t_diff * t_diff, axis=-1)

    # 窗口出口再次加权，降低与下一立根衔接时的位置和切向误差。
    ref_end_pos, ref_end_inc, ref_end_azi = ref.query(md)
    end_pos_err = np.sum((pos - ref_end_pos) ** 2, axis=-1)
    t_end = _tangent_from_angles(inc, azi)
    t_end_ref = _tangent_from_angles(ref_end_inc, ref_end_azi)
    end_dir_err = np.sum((t_end - t_end_ref) ** 2, axis=-1)

    # 控滑成本与工具面连续平滑项
    slide_units = sum(
        (dl / max(cfg.single_length_m, 1e-6)) for b, dl in zip(b_seq, single_lengths) if b == 1
    )
    smooth_cost = np.zeros(pop_size, dtype=float)
    for j in range(n_singles - 1):
        if b_seq[j] == 1 and b_seq[j + 1] == 1:
            d_tf = np.angle(np.exp(1j * (tf_rad_batch[:, j + 1] - tf_rad_batch[:, j])))
            smooth_cost += 0.02 * (d_tf ** 2)

    weights = cfg.objective_weights
    components = {
        "path_position": weights["path_position"] * obj_d,
        "terminal_position": weights["terminal_position"] * end_pos_err,
        "path_inclination": weights["path_inclination"] * obj_alpha,
        "path_direction": weights["path_direction"] * obj_dir,
        "terminal_direction": weights["terminal_direction"] * end_dir_err,
        "sliding": np.full(pop_size, weights["sliding"] * slide_units, dtype=float),
        "toolface_smoothness": weights["toolface_smoothness"] * smooth_cost,
    }
    objective = sum(components.values())
    if return_components:
        return components
    if limits is None:
        return objective
    # Feasible candidates retain the original objective ordering. The other
    # candidates guide local search toward the constraint boundary.
    return np.where(violated <= 1e-8, -1 / (1 + objective), violated)


def _optimize_stand_steering(
    start_pos: np.ndarray,
    start_inc_rad: float,
    start_azi_rad: float,
    start_md: float,
    single_lengths: list[float],
    ref: _ReferenceInterpolator,
    cfg: SteeringMpcConfig,
    trailing_slide_m: float = 0.0,
    limits: SteeringLimits | None = None,
    planned: list | None = None,
) -> tuple[tuple[int, ...], np.ndarray, float, int]:
    """穷举窗口内可行的模式组合，按多初值坐标搜索所得的最低代价选择工具面。"""
    n_singles = len(single_lengths)
    slide_cap = float(cfg.max_continuous_slide_m)
    stand_len = sum(single_lengths)
    eval_count = 0

    guide_tf = _heuristic_toolface_deg(
        start_pos, start_inc_rad, start_azi_rad, start_md, ref, lookahead_m=stand_len
    )
    # 同时计算按每根单根独立视线引导的初始工具面向量
    per_single_guide = np.full(n_singles, guide_tf, dtype=float)
    cum_md = start_md
    for idx, dl in enumerate(single_lengths):
        per_single_guide[idx] = _heuristic_toolface_deg(
            start_pos, start_inc_rad, start_azi_rad, cum_md, ref, lookahead_m=max(dl, 9.0)
        )
        cum_md += dl

    valid_modes: list[tuple[int, ...]] = []
    for combo in itertools.product((0, 1), repeat=n_singles):
        if slide_cap > 0.0 and _max_continuous_slide_length(combo, single_lengths, trailing_slide_m) > slide_cap + 1e-3:
            continue
        valid_modes.append(combo)
    if not valid_modes:
        valid_modes = [(0,) * n_singles]

    best_mode: tuple[int, ...] = (0,) * n_singles
    best_tfs = np.zeros(n_singles, dtype=float)
    best_cost = float("inf")

    feasible = []
    coarse_angles = np.arange(0.0, 360.0, 30.0)  # 12 个均匀方位初值

    for b_seq in valid_modes:
        if limits is not None:
            limits.checkpoint()
        slide_indices = [i for i, b in enumerate(b_seq) if b == 1]
        if not slide_indices:
            zero_batch = np.zeros((1, n_singles), dtype=float)
            cost = float(
                _evaluate_stand_candidates(
                    start_pos, start_inc_rad, start_azi_rad, start_md, single_lengths, b_seq, zero_batch, ref, cfg, limits=limits
                )[0]
            )
            eval_count += 1
            if limits is not None and cost < 0:
                feasible.append((cost, b_seq, zero_batch[0]))
            if cost < best_cost:
                best_cost = cost
                best_mode = b_seq
                best_tfs = np.zeros(n_singles, dtype=float)
            continue

        # 构造多初值种子：均匀 12 角度 + 视线引导 + 分段视线引导 + 偏移组合
        seeds = [
            np.full(n_singles, ang, dtype=float) for ang in coarse_angles
        ]
        seeds.append(np.full(n_singles, guide_tf, dtype=float))
        seeds.append(per_single_guide.copy())
        if len(slide_indices) >= 2:
            for delta in (-45.0, 45.0, -90.0, 90.0):
                s = per_single_guide.copy()
                s[slide_indices[-1]] = (s[slide_indices[-1]] + delta) % 360.0
                seeds.append(s)

        seed_batch = np.vstack(seeds)
        seed_costs = _evaluate_stand_candidates(
            start_pos, start_inc_rad, start_azi_rad, start_md, single_lengths, b_seq, seed_batch, ref, cfg, limits=limits
        )
        eval_count += int(seed_batch.shape[0])
        top_k = np.argsort(seed_costs)[: min(4, len(seeds))]

        combo_best_cost = float("inf")
        combo_best_tf = np.zeros(n_singles, dtype=float)

        for idx in top_k:
            cur_tf = seed_batch[int(idx)].copy()
            cur_cost = float(seed_costs[int(idx)])
            for step_deg in (30.0, 10.0, 3.0, 1.0, 0.5):
                improved = True
                while improved:
                    if limits is not None:
                        limits.checkpoint()
                    improved = False
                    for si in slide_indices:
                        offsets = np.array([-2.0, -1.0, 0.0, 1.0, 2.0]) * step_deg
                        cand_batch = np.repeat(cur_tf[None, :], len(offsets), axis=0)
                        cand_batch[:, si] = (cur_tf[si] + offsets) % 360.0
                        cand_costs = _evaluate_stand_candidates(
                            start_pos, start_inc_rad, start_azi_rad, start_md, single_lengths, b_seq, cand_batch, ref, cfg, limits=limits
                        )
                        eval_count += int(cand_batch.shape[0])
                        min_i = int(np.argmin(cand_costs))
                        if float(cand_costs[min_i]) < cur_cost - (1e-7 if limits is None else 1e-12):
                            cur_cost = float(cand_costs[min_i])
                            cur_tf = cand_batch[min_i].copy()
                            improved = True
            if limits is not None and cur_cost < 0:
                feasible.append((cur_cost, b_seq, cur_tf.copy()))
            if cur_cost < combo_best_cost:
                combo_best_cost = cur_cost
                combo_best_tf = cur_tf.copy()

        if combo_best_cost < best_cost:
            best_cost = combo_best_cost
            best_mode = b_seq
            best_tfs = combo_best_tf

    if limits is None:
        return best_mode, best_tfs, best_cost, eval_count
    tried = set()
    for score, modes, angles in sorted(feasible, key=lambda row: row[0]):
        limits.checkpoint()
        angles = np.round(angles, 1) % 360
        key = (modes, tuple(angles[i] for i, mode in enumerate(modes) if mode))
        if key in tried:
            continue
        tried.add(key)
        if limits.accept_candidate is not None:
            segment = _candidate_segment(start_pos, start_inc_rad, start_azi_rad, start_md, single_lengths, modes, angles, cfg)
            if not limits.accept_candidate(planned + segment):
                continue
        return modes, angles, -1 / score - 1, eval_count
    raise NoFeasibleSteering('当前求解未找到满足约束的下步规划')


def _exact_station(pos, inc, azi, md):
    return dict(md=float(md), inclination=math.degrees(inc), azimuth=math.degrees(azi) % 360,
                north=float(pos[0]), east=float(pos[1]), tvd=float(pos[2]))


def _candidate_segment(pos, inc, azi, md, lengths, modes, angles, cfg):
    rows = []
    pos, inc, azi, md = np.asarray([pos]), np.asarray([inc]), np.asarray([azi]), np.asarray([md])
    for dl, mode, angle in zip(lengths, modes, angles):
        for _ in range(3):
            pos, inc, azi, md = _propagate_depth_step_batch(
                pos, inc, azi, md, dl / 3, np.asarray([float(mode)]), np.radians([angle]), cfg
            )
            rows.append(_exact_station(pos[0], inc[0], azi[0], md[0]))
    return rows


def build_slide_sheet(single_instructions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """将逐单根控制指令合并为连续同模式的滑动/复合三线表。"""
    if not single_instructions:
        return []

    merged: list[dict[str, Any]] = []
    for item in single_instructions:
        mode_code = int(item["mode_code"])
        mode_label = "滑动" if mode_code == 1 else "复合"
        start_md = float(item["start_md"])
        end_md = float(item["end_md"])
        tf = item.get("toolface_deg")

        if merged and merged[-1]["mode_code"] == mode_code:
            last = merged[-1]
            last["end_md"] = end_md
            last["length_m"] = last["end_md"] - last["start_md"]
            last["single_count"] += 1
            if tf is not None and mode_code == 1:
                last["_tf_values"].append(float(tf))
        else:
            merged.append({
                "start_md": start_md,
                "end_md": end_md,
                "length_m": end_md - start_md,
                "mode_code": mode_code,
                "drilling_mode": mode_label,
                "single_count": 1,
                "_tf_values": [float(tf)] if (tf is not None and mode_code == 1) else [],
            })

    rows: list[dict[str, Any]] = []
    for idx, item in enumerate(merged, start=1):
        tf_vals = item.pop("_tf_values")
        if tf_vals:
            rad = np.radians(tf_vals)
            mean_tf = float(math.degrees(math.atan2(float(np.mean(np.sin(rad))), float(np.mean(np.cos(rad))))) % 360.0)
        else:
            mean_tf = None

        rows.append({
            "sequence": idx,
            "interval_label": f"{item['start_md']:.1f}-{item['end_md']:.1f}",
            "start_md": round(item["start_md"], 3),
            "end_md": round(item["end_md"], 3),
            "length_m": round(item["length_m"], 3),
            "drilling_mode": item["drilling_mode"],
            "mode_code": item["mode_code"],
            "single_count": item["single_count"],
            "mean_toolface_deg": round(mean_tf, 1) % 360.0 if mean_tf is not None else None,
        })
    return rows


def slide_sheet_to_csv(slide_sheet: list[dict[str, Any]], include_details: bool = False) -> str:
    """导出滑动钻进表单 CSV 文本（含 UTF-8 BOM 方便 Excel 直接打开）。"""
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf, lineterminator="\n")
    if include_details:
        writer.writerow(["序号", "井段/m", "钻井方式", "单根数", "段长/m", "平均工具面方位/°"])
        for row in slide_sheet:
            writer.writerow([
                row["sequence"],
                row["interval_label"],
                row["drilling_mode"],
                row.get("single_count", ""),
                f"{row['length_m']:.3f}",
                "—" if row["mean_toolface_deg"] is None else f"{row['mean_toolface_deg']:.1f}",
            ])
    else:
        writer.writerow(["井段/m", "钻井方式"])
        for row in slide_sheet:
            writer.writerow([row["interval_label"], row["drilling_mode"]])
    return buf.getvalue()


def _prepare_stations(raw_stations: list[dict[str, Any]], origin: tuple[float, float, float]) -> list[SurveyStation]:
    provided = [r.get(k) is not None for r in raw_stations for k in ("north", "east", "tvd")]
    if any(provided) and not all(provided):
        raise ValueError("参考测点的 north、east、tvd 必须全部提供或全部省略")
    computed = compute_minimum_curvature(raw_stations, origin)
    if all(provided):
        computed = [
            replace(c, north=float(r["north"]), east=float(r["east"]), tvd=float(r["tvd"]))
            for c, r in zip(computed, raw_stations)
        ]
    return computed


def _angle_diff_deg(a_deg: float, b_deg: float) -> float:
    return ((a_deg - b_deg + 180.0) % 360.0) - 180.0


def _build_reference_segment(
    ref: _ReferenceInterpolator,
    start_md: float,
    end_md: float,
) -> list[dict[str, Any]]:
    """截取同测深范围的参考轨道用于前端 2D/3D 对比绘图。"""
    span = max(0.0, end_md - start_md)
    step = 1.5 if span <= 300.0 else max(1.5, round(span / 250.0, 1))
    ref_sample_md = np.unique(
        np.r_[start_md, np.arange(start_md, end_md, step), end_md]
    )
    ref_sample_pos, ref_sample_inc, ref_sample_azi = ref.query(ref_sample_md)
    return [
        {
            "md": round(float(m), 3),
            "north": round(float(p[0]), 4),
            "east": round(float(p[1]), 4),
            "tvd": round(float(p[2]), 4),
            "inclination": round(math.degrees(float(i)), 3),
            "azimuth": round(math.degrees(float(a)) % 360.0, 3),
        }
        for m, p, i, a in zip(ref_sample_md, ref_sample_pos, ref_sample_inc, ref_sample_azi)
    ]


def _build_parameters_dict(cfg: SteeringMpcConfig) -> dict[str, Any]:
    return {
        "algorithm": cfg.algorithm,
        "forecast_length_m": cfg.forecast_length_m,
        "max_dogleg_deg_per_30m": cfg.max_dogleg_deg_per_30m,
        "rotary_dogleg_deg_per_30m": cfg.rotary_dogleg_deg_per_30m,
        "rotary_toolface_deg": cfg.rotary_toolface_deg,
        "single_length_m": cfg.single_length_m,
        "singles_per_stand": cfg.singles_per_stand,
        "max_continuous_slide_m": cfg.max_continuous_slide_m,
        "weight_inclination": cfg.weight_inclination,
        "weight_sliding": cfg.weight_sliding,
        "objective_weights": dict(cfg.objective_weights),
        "composite_display_toolface_deg": cfg.composite_display_toolface_deg,
    }


def _run_discrete_rollout(
    start_pos: np.ndarray,
    start_inc_rad: float,
    start_azi_rad: float,
    start_md: float,
    single_lengths: list[float],
    ref: _ReferenceInterpolator,
    cfg: SteeringMpcConfig,
    limits: SteeringLimits | None = None,
) -> dict[str, Any]:
    """按立根为单位逐立根滚动优化整单根离散导向模式（支持单立根与长井段滚动规划）。"""
    t0 = time.perf_counter()
    cur_pos = start_pos.copy()
    cur_inc_rad = float(start_inc_rad)
    cur_azi_rad = float(start_azi_rad)
    cur_md = float(start_md)

    ref_pos_0, ref_inc_0, ref_azi_0 = ref.query(np.asarray([cur_md]))
    init_dev = float(np.linalg.norm(cur_pos - ref_pos_0[0]))

    simulated_stations: list[dict[str, Any]] = [{
        "md": round(cur_md, 3),
        "inclination": round(math.degrees(cur_inc_rad), 3),
        "azimuth": round(math.degrees(cur_azi_rad) % 360.0, 3),
        "north": round(float(cur_pos[0]), 4),
        "east": round(float(cur_pos[1]), 4),
        "tvd": round(float(cur_pos[2]), 4),
        "ref_north": round(float(ref_pos_0[0, 0]), 4),
        "ref_east": round(float(ref_pos_0[0, 1]), 4),
        "ref_tvd": round(float(ref_pos_0[0, 2]), 4),
        "ref_inclination": round(math.degrees(float(ref_inc_0[0])), 3),
        "ref_azimuth": round(math.degrees(float(ref_azi_0[0])) % 360.0, 3),
        "deviation_3d_m": round(init_dev, 4),
        "drilling_mode": "起点",
    }]

    if limits is not None:
        simulated_stations[0].update(_exact_station(cur_pos, cur_inc_rad, cur_azi_rad, cur_md))
    max_actual_dls = 0.0
    min_actual_build, max_actual_build = math.inf, -math.inf
    single_instructions: list[dict[str, Any]] = []
    substeps_per_single = 3
    stand_size = max(1, int(cfg.singles_per_stand))
    trailing_slide_m = 0.0
    total_cost = 0.0
    objective_components = {
        "path_position": 0.0,
        "terminal_position": 0.0,
        "path_inclination": 0.0,
        "path_direction": 0.0,
        "terminal_direction": 0.0,
        "sliding": 0.0,
        "toolface_smoothness": 0.0,
    }
    total_evals = 0
    stand_count = 0
    global_idx = 0

    for offset in range(0, len(single_lengths), stand_size):
        stand_singles = single_lengths[offset : offset + stand_size]
        stand_count += 1
        best_mode, best_tfs, stand_cost, stand_evals = _optimize_stand_steering(
            cur_pos,
            cur_inc_rad,
            cur_azi_rad,
            cur_md,
            stand_singles,
            ref,
            cfg,
            trailing_slide_m=trailing_slide_m,
            limits=limits, planned=simulated_stations,
        )
        total_cost += float(stand_cost)
        stand_components = _evaluate_stand_candidates(
            cur_pos, cur_inc_rad, cur_azi_rad, cur_md, stand_singles,
            best_mode, np.asarray(best_tfs, dtype=float)[None, :], ref, cfg,
            limits=limits, return_components=True,
        )
        for name, values in stand_components.items():
            objective_components[name] += float(values[0])
        total_evals += int(stand_evals)

        for mode_code, tf_raw, single_dl in zip(best_mode, best_tfs, stand_singles):
            global_idx += 1
            mode_code_i = int(mode_code)
            mode_label = "滑动" if mode_code_i == 1 else "复合"
            tf_deg = round(float(tf_raw) % 360.0, 1) if mode_code_i == 1 else None
            s_start_md = cur_md
            sub_dl = single_dl / float(substeps_per_single)

            for _ in range(substeps_per_single):
                prev_inc, prev_azi = cur_inc_rad, cur_azi_rad
                next_pos, next_inc_rad, next_azi_rad, next_md = _propagate_depth_step_batch(
                    cur_pos[None, :],
                    np.asarray([cur_inc_rad]),
                    np.asarray([cur_azi_rad]),
                    np.asarray([cur_md]),
                    sub_dl,
                    np.asarray([float(mode_code_i)]),
                    np.asarray([math.radians(tf_deg or 0.0)]),
                    cfg,
                )
                cur_pos = next_pos[0]
                cur_inc_rad = float(next_inc_rad[0])
                cur_azi_rad = float(next_azi_rad[0])
                cur_md = float(next_md[0])

                r_pos, r_inc, r_azi = ref.query(np.asarray([cur_md]))
                dev = float(np.linalg.norm(cur_pos - r_pos[0]))
                simulated_stations.append({
                    "md": round(cur_md, 3),
                    "inclination": round(math.degrees(cur_inc_rad), 3),
                    "azimuth": round(math.degrees(cur_azi_rad) % 360.0, 3),
                    "north": round(float(cur_pos[0]), 4),
                    "east": round(float(cur_pos[1]), 4),
                    "tvd": round(float(cur_pos[2]), 4),
                    "ref_north": round(float(r_pos[0, 0]), 4),
                    "ref_east": round(float(r_pos[0, 1]), 4),
                    "ref_tvd": round(float(r_pos[0, 2]), 4),
                    "ref_inclination": round(math.degrees(float(r_inc[0])), 3),
                    "ref_azimuth": round(math.degrees(float(r_azi[0])) % 360.0, 3),
                    "deviation_3d_m": round(dev, 4),
                    "drilling_mode": mode_label,
                })

                if limits is not None:
                    simulated_stations[-1].update(_exact_station(cur_pos, cur_inc_rad, cur_azi_rad, cur_md))
                    dogleg, build = limits.rates(prev_inc, prev_azi, cur_inc_rad, cur_azi_rad, sub_dl)
                    max_actual_dls = max(max_actual_dls, float(dogleg))
                    min_actual_build = min(min_actual_build, float(build))
                    max_actual_build = max(max_actual_build, float(build))
                    if float(limits.violation(prev_inc, prev_azi, cur_inc_rad, cur_azi_rad, sub_dl, cur_md,
                                              cur_pos, r_pos[0], r_inc[0], r_azi[0])) > 1e-8:
                        raise NoFeasibleSteering('规划轨迹约束复核未通过')

            if mode_code_i == 1:
                trailing_slide_m += single_dl
            else:
                trailing_slide_m = 0.0

            end_st = simulated_stations[-1]
            drilled_len = single_dl
            single_instructions.append({
                "step": global_idx,
                "single_index": global_idx,
                "stand_index": stand_count,
                "single_label": f"第 {global_idx} 单根",
                "interval_label": f"{s_start_md:.1f}-{cur_md:.1f}",
                "start_md": round(s_start_md, 3),
                "end_md": round(cur_md, 3),
                "length_m": drilled_len,
                "composite_length_m": 0.0 if mode_code_i == 1 else drilled_len,
                "slide_length_m": drilled_len if mode_code_i == 1 else 0.0,
                "switch_md": None,
                "sliding_ratio": 1.0 if mode_code_i == 1 else 0.0,
                "mode_code": mode_code_i,
                "drilling_mode": mode_label,
                "toolface_deg": tf_deg,
                "display_toolface_deg": tf_deg if mode_code_i == 1 else cfg.composite_display_toolface_deg,
                "end_inclination": end_st["inclination"],
                "end_azimuth": end_st["azimuth"],
                "ref_end_inclination": end_st["ref_inclination"],
                "ref_end_azimuth": end_st["ref_azimuth"],
                "end_inc_error_deg": round(end_st["inclination"] - end_st["ref_inclination"], 3),
                "end_azi_error_deg": round(_angle_diff_deg(end_st["azimuth"], end_st["ref_azimuth"]), 3),
                "end_north": end_st["north"],
                "end_east": end_st["east"],
                "end_tvd": end_st["tvd"],
                "end_deviation_3d_m": end_st["deviation_3d_m"],
            })

    slide_sheet = build_slide_sheet(single_instructions)
    total_drilled = math.fsum(single_lengths)
    slide_singles = sum(1 for s in single_instructions if s["mode_code"] == 1)
    composite_singles = len(single_instructions) - slide_singles
    # 按实际进尺汇总，避免先把每根取整到厘米造成短尾比例偏差。
    slide_length = math.fsum(s["slide_length_m"] for s in single_instructions)
    composite_length = math.fsum(s["composite_length_m"] for s in single_instructions)
    deviations = [s["deviation_3d_m"] for s in simulated_stations]

    max_single_slide = max(
        (float(r["length_m"]) for r in slide_sheet if r["drilling_mode"] == "滑动"),
        default=0.0,
    )
    sliding_ratio_val = slide_length / total_drilled
    reported_slide_ratio = round(sliding_ratio_val, 4)
    effective_dls = sliding_ratio_val * cfg.max_dogleg_deg_per_30m
    slide_cap_ok = (cfg.max_continuous_slide_m <= 0.0) or (max_single_slide <= cfg.max_continuous_slide_m + 1e-2)
    elapsed = time.perf_counter() - t0
    end_station = simulated_stations[-1]
    end_inc_err = round(end_station["inclination"] - end_station["ref_inclination"], 3)
    end_azi_err = round(_angle_diff_deg(end_station["azimuth"], end_station["ref_azimuth"]), 3)

    return {
        "status": "SUCCEEDED",
        "algorithm": cfg.algorithm,
        "algorithm_label": "整单根离散立根滚动优化",
        "method": "DEPTH_DOMAIN_STAND_SINGLE",
        "table_title": "整单根滚动导向模式表" if stand_count > 1 else "单立根导向模式表",
        "table_subtitle": "",
        "single_instructions": single_instructions,
        "slide_sheet": slide_sheet,
        "step_instructions": single_instructions,
        "simulated_trajectory": simulated_stations,
        "next_stand_station": {
            "md": end_station["md"],
            "inclination": end_station["inclination"],
            "azimuth": end_station["azimuth"],
            "north": end_station["north"],
            "east": end_station["east"],
            "tvd": end_station["tvd"],
        },
        "summary": {
            "start_md": round(start_md, 3),
            "end_md": round(cur_md, 3),
            "total_length_m": round(total_drilled, 3),
            "single_length_m": round(cfg.single_length_m, 3),
            "singles_per_stand": int(cfg.singles_per_stand),
            "stand_count": stand_count,
            "total_singles": len(single_instructions),
            "slide_singles": slide_singles,
            "composite_singles": composite_singles,
            "slide_length_m": round(slide_length, 3),
            "composite_length_m": round(composite_length, 3),
            "sliding_ratio": reported_slide_ratio,
            "composite_ratio": round(1.0 - reported_slide_ratio, 4),
            "end_inclination": end_station["inclination"],
            "end_azimuth": end_station["azimuth"],
            "end_inc_error_deg": end_inc_err,
            "end_azi_error_deg": end_azi_err,
            "max_single_slide_m": round(max_single_slide, 3),
            "max_continuous_slide_limit_m": round(cfg.max_continuous_slide_m, 3),
            # 与系统汇总口径一致，仅折算滑动贡献，不叠加复合漂移。
            "effective_dogleg_deg_per_30m": round(effective_dls, 2),
            "constraints_satisfied": bool(slide_cap_ok and effective_dls <= cfg.max_dogleg_deg_per_30m + 1e-4),
            "interval_count": len(slide_sheet),
            "mode_switch_count": max(0, len(slide_sheet) - 1),
            "initial_deviation_3d_m": round(init_dev, 4),
            "max_deviation_3d_m": round(max(deviations) if deviations else 0.0, 4),
            "mean_deviation_3d_m": round(float(np.mean(deviations)) if deviations else 0.0, 4),
            "final_deviation_3d_m": round(deviations[-1] if deviations else 0.0, 4),
            **(dict(max_actual_dogleg_deg_per_30m=max_actual_dls,
                    min_actual_build_deg_per_30m=min_actual_build,
                    max_actual_build_deg_per_30m=max_actual_build) if limits is not None else {}),
            "objective_cost": round(total_cost, 4),
            "objective_components": {
                **{name: round(value, 4) for name, value in objective_components.items()},
                "total": round(total_cost, 4),
            },
            "evaluations": total_evals,
            "elapsed_seconds": round(elapsed, 4),
            "elapsed_ms": round(elapsed * 1000.0, 1),
            "remaining_after_stand_m": round(max(0.0, ref.max_md - cur_md), 1),
        },
    }


def predict_steering_mode(
    current_station: dict[str, Any],
    design_stations_raw: list[dict[str, Any]],
    config: SteeringMpcConfig | None = None,
    design_origin: tuple[float, float, float] = (0.0, 0.0, 0.0),
    *, limits: SteeringLimits | None = None,
) -> dict[str, Any]:
    """深度域单根/立根导向模式与滑动/复合钻进比例规划主入口。

    - 当 config.forecast_length_m 为 None 时：默认规划前方 1 立根（singles_per_stand 根单根）；
    - 当 config.forecast_length_m > 0 时：按立根为滚动窗口逐立根递推规划指定进尺长度，并跨立根严格满足连续滑动进尺上限。
    """
    cfg = config or SteeringMpcConfig()
    design_stations = _prepare_stations(design_stations_raw, design_origin)
    ref = _ReferenceInterpolator(design_stations)

    try:
        start_md, start_inc_deg, start_azi_deg, start_north, start_east, start_tvd = (
            float(current_station[k]) for k in ("md", "inclination", "azimuth", "north", "east", "tvd")
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("起算点必须给出 md、inclination、azimuth、north、east、tvd 六个数值") from exc
    if not np.isfinite([start_md, start_inc_deg, start_azi_deg, start_north, start_east, start_tvd]).all():
        raise ValueError("起算测点的坐标和姿态必须为有限数")
    if start_md < 0 or not 0 <= start_inc_deg <= 180:
        raise ValueError("起算测深不能为负，井斜角须在 0 到 180 度之间")
    start_azi_deg %= 360.0

    if start_md >= ref.max_md - 1e-3:
        raise ValueError(
            f"当前起算测深 ({start_md:.1f} m) 已达到或超过目标轨道终点 ({ref.max_md:.1f} m)，无法继续生成导向模式"
        )
    if start_md < ref.min_md:
        raise ValueError(
            f"当前起算测深 ({start_md:.1f} m) 小于目标轨道起点 ({ref.min_md:.1f} m)"
        )

    remaining_md = ref.max_md - start_md
    if cfg.forecast_length_m is not None:
        if float(cfg.forecast_length_m) <= 0.0:
            raise ValueError("规划进尺 forecast_length_m 必须大于 0 m")
        target_len = min(remaining_md, float(cfg.forecast_length_m))
        single_lengths = build_long_single_lengths(target_len, float(cfg.single_length_m))
    else:
        single_lengths = _build_stand_single_lengths(
            remaining_md, float(cfg.single_length_m), int(cfg.singles_per_stand)
        )

    if not single_lengths:
        raise ValueError("剩余可钻进尺过短，无法生成单根导向模式")

    planned_end_md = min(ref.max_md, start_md + float(sum(single_lengths)))
    reference_segment = _build_reference_segment(ref, start_md, planned_end_md)
    cur_pos = np.array([start_north, start_east, start_tvd], dtype=float)
    cur_inc_rad = math.radians(start_inc_deg)
    cur_azi_rad = math.radians(start_azi_deg)

    out = _run_discrete_rollout(
        cur_pos, cur_inc_rad, cur_azi_rad, start_md, single_lengths, ref, cfg,
        limits,
    )
    stand_count = out["summary"]["stand_count"]
    out["reference_segment"] = reference_segment
    out["table_subtitle"] = (
        f"起算井深 {start_md:.1f} m → {planned_end_md:.1f} m（共 {len(single_lengths)} 根单根 / {stand_count} 立根）"
    )
    out["parameters"] = _build_parameters_dict(cfg)
    return out
