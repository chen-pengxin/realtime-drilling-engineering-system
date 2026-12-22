"""纯 NumPy 最小曲率法（Minimum Curvature Method）轨迹归算与测深插值模块。

坐标系约定：北向（North）、东向（East）、垂深向下为正（TVD），方位角自网格北顺时针度量（0°~360°）。
仅依赖 Python 标准库与 NumPy，无任何外部私有包依赖。
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math
import numpy as np


def tangent(inclination_deg: float, azimuth_deg: float) -> np.ndarray:
    """由井斜角（°）与方位角（°）计算单位切向量 [N, E, TVD]。"""
    inc_rad, azi_rad = np.deg2rad([inclination_deg, azimuth_deg])
    return np.array([
        np.sin(inc_rad) * np.cos(azi_rad),
        np.sin(inc_rad) * np.sin(azi_rad),
        np.cos(inc_rad),
    ], dtype=float)


def _local_basis(t: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    inc_rad = np.arctan2(np.hypot(t[0], t[1]), t[2])
    azi_rad = np.arctan2(t[1], t[0])
    return (
        np.array([np.cos(inc_rad) * np.cos(azi_rad), np.cos(inc_rad) * np.sin(azi_rad), -np.sin(inc_rad)], dtype=float),
        np.array([-np.sin(azi_rad), np.cos(azi_rad), 0.0], dtype=float),
    )


def _minimum_curvature_state(
    p0: np.ndarray,
    t0: np.ndarray,
    n0: np.ndarray,
    curvature_1_per_m: float,
    distance_m: np.ndarray | float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    s = np.asarray(distance_m, dtype=float)
    theta = curvature_1_per_m * s
    sinc = np.sinc(theta / np.pi)
    cosc = 0.5 * theta * np.sinc(theta / (2.0 * np.pi)) ** 2
    p = np.asarray(p0, dtype=float) + (s * sinc)[..., None] * t0 + (s * cosc)[..., None] * n0
    t = np.cos(theta)[..., None] * t0 + np.sin(theta)[..., None] * n0
    n = -np.sin(theta)[..., None] * t0 + np.cos(theta)[..., None] * n0
    return p, t, n


def _minimum_curvature_between(
    p0: np.ndarray,
    t0: np.ndarray,
    t1: np.ndarray,
    length_m: float,
    distance_m: np.ndarray | float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    beta = float(np.arctan2(np.linalg.norm(np.cross(t0, t1)), np.dot(t0, t1)))
    if beta >= np.pi - 1e-8:
        raise ValueError("最小曲率圆弧在接近 180° 狗腿角时存在几何歧义")
    if not np.isfinite(length_m) or length_m <= 0:
        raise ValueError("测斜段长必须为正有限数")
    if beta < 1e-12:
        n0 = _local_basis(t0)[0]
        return _minimum_curvature_state(p0, t0, n0, 0.0, distance_m)
    axis = np.cross(t0, t1)
    n0 = np.cross(axis / np.linalg.norm(axis), t0)
    return _minimum_curvature_state(p0, t0, n0, beta / length_m, distance_m)


def _mc_vector_increment(t0: np.ndarray, t1: np.ndarray, length_m: float) -> np.ndarray:
    beta = float(np.arctan2(np.linalg.norm(np.cross(t0, t1)), np.dot(t0, t1)))
    if beta >= np.pi - 1e-8:
        raise ValueError("最小曲率圆弧在接近 180° 狗腿角时存在几何歧义")
    rf = (
        1.0 + beta**2 / 12.0 + beta**4 / 120.0
        if beta < 1e-5
        else (2.0 * np.tan(beta / 2.0) / beta)
    )
    return 0.5 * length_m * rf * (t0 + t1)


def interpolate_minimum_curvature(md, inc, azi, positions, query):
    """基于最小曲率法在离散测斜站点间连续插值三维坐标（N/E/TVD）与井斜/方位角。"""
    md = np.asarray(md, dtype=np.float64)
    inc = np.asarray(inc, dtype=np.float64)
    azi = np.asarray(azi, dtype=np.float64)
    positions = np.asarray(positions, dtype=np.float64)
    query = np.asarray(query, dtype=np.float64)
    if md.ndim != 1 or len(md) < 2 or np.any(np.diff(md) <= 0):
        raise ValueError("最小曲率插值要求至少 2 个测深严格递增的测斜站点")
    if (
        not np.isfinite(md).all()
        or not np.isfinite(inc).all()
        or not np.isfinite(azi).all()
        or not np.isfinite(positions).all()
    ):
        raise ValueError("测斜站点 MD、姿态角与三维坐标必须为有限数")
    if inc.shape != md.shape or azi.shape != md.shape or positions.shape != (len(md), 3):
        raise ValueError("测斜站点 MD、姿态角与 N/E/TVD 数组维度不一致")
    if np.any(query < md[0] - 1e-9) or np.any(query > md[-1] + 1e-9):
        raise ValueError("插值测深超出参考轨道起止测深范围")

    idx = np.searchsorted(md, query, side="right").clip(1, len(md) - 1) - 1
    out = np.empty((len(query), 3), dtype=float)
    out_inc = np.empty(len(query), dtype=float)
    out_azi = np.empty(len(query), dtype=float)
    for i in np.unique(idx):
        rows = np.flatnonzero(idx == i)
        t0 = tangent(inc[i], azi[i])
        t1 = tangent(inc[i + 1], azi[i + 1])
        length = float(md[i + 1] - md[i])
        s = np.clip(query[rows] - md[i], 0.0, length)
        out[rows], direction, _ = _minimum_curvature_between(positions[i], t0, t1, length, s)
        out_inc[rows] = np.rad2deg(
            np.arctan2(np.hypot(direction[:, 0], direction[:, 1]), direction[:, 2])
        )
        out_azi[rows] = np.rad2deg(np.arctan2(direction[:, 1], direction[:, 0])) % 360.0

    exact = np.searchsorted(md, query).clip(0, len(md) - 1)
    mask = md[exact] == query
    out[mask] = positions[exact[mask]]
    out_inc[mask] = inc[exact[mask]]
    out_azi[mask] = azi[exact[mask]] % 360.0
    return out, out_inc, out_azi


@dataclass(frozen=True)
class SurveyStation:
    md: float
    inclination: float
    azimuth: float
    north: float = 0.0
    east: float = 0.0
    tvd: float = 0.0
    dogleg_angle: float | None = None
    curvature: float = 0.0

    def to_dict(self) -> dict[str, float]:
        row = asdict(self)
        if self.dogleg_angle is None:
            row.pop("dogleg_angle")
        row["dogleg"] = math.degrees(self.curvature) * 30.0
        return row


def minimum_curvature_increment(
    md_delta: float,
    inclination_1: float,
    azimuth_1: float,
    inclination_2: float,
    azimuth_2: float,
) -> tuple[np.ndarray, float, float]:
    if not math.isfinite(md_delta) or md_delta < 0:
        raise ValueError("段长必须是非负有限数")
    a, b = tangent(inclination_1, azimuth_1), tangent(inclination_2, azimuth_2)
    angle = float(np.arctan2(np.linalg.norm(np.cross(a, b)), np.dot(a, b)))
    return _mc_vector_increment(a, b, md_delta), math.degrees(angle), (angle / md_delta if md_delta else 0.0)


def compute_minimum_curvature(rows, origin: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> list[SurveyStation]:
    """将离散测斜序列（MD, Inclination, Azimuth）按最小曲率法归算为含 N/E/TVD 坐标的测点列表。"""
    records = []
    for row in rows:
        if isinstance(row, dict):
            md = float(row["md"])
            inc = float(row.get("inclination", row.get("inc")))
            azi = float(row.get("azimuth", row.get("azi")))
        else:
            md, inc, azi = map(float, row[:3])
        if not all(map(math.isfinite, (md, inc, azi))) or md < 0 or not (0.0 <= inc <= 180.0):
            raise ValueError("测点必须为有限数，MD≥0、井斜 0~180°")
        if records and md <= records[-1][0]:
            raise ValueError("测斜序列 MD 必须严格递增")
        records.append((md, inc, azi % 360.0))
    if not records:
        return []
    p = np.asarray(origin, dtype=float)
    if p.shape != (3,) or not np.isfinite(p).all():
        raise ValueError("井口或首测点 N/E/TVD 坐标必须为有限数")
    out = [SurveyStation(*records[0], *p, 0.0, 0.0)]
    for a, b in zip(records, records[1:]):
        delta, dogleg, k = minimum_curvature_increment(b[0] - a[0], a[1], a[2], b[1], b[2])
        p = p + delta
        out.append(SurveyStation(*b, *p, dogleg, k))
    return out
