"""Direction-knot coordinates for the existing two segment geometries.

No reference trajectory is used. For fixed knot directions, displacements of
both supported geometries are linear in segment lengths. Three independent
lengths can therefore be eliminated from the target-position equations.
The production geometry remains the authoritative verification kernel.
"""

from itertools import combinations

import numpy as np
from numpy.polynomial.legendre import leggauss

from wellpath.geometry.arc import angles, local_basis, minimum_curvature_increment, tangent

_QX, _QW = leggauss(48)
_FRACTIONS = (_QX + 1) / 2


def direction_controls(t0, t1, model):
    """Return total bend (rad), toolface (deg), unit-length displacement."""
    if model == "minimum_curvature":
        beta = float(np.arctan2(np.linalg.norm(np.cross(t0, t1)), t0 @ t1))
        if beta < 1e-10:
            return 0.0, 0.0, t0.copy()
        if beta >= np.pi - 1e-8:
            raise ValueError("Antipodal directions have no unique minimum-curvature arc")
        normal = (t1 - np.cos(beta) * t0) / np.sin(beta)
        ei, ea = local_basis(t0)
        w = np.rad2deg(np.arctan2(normal @ ea, normal @ ei))
        return beta, float(w), minimum_curvature_increment(t0, t1, 1.0)
    if model != "constant_toolface":
        raise ValueError("Unknown geometry")
    i0, a0 = np.deg2rad(angles(t0))
    i1, a1 = np.deg2rad(angles(t1))
    di = i1 - i0
    da = np.arctan2(np.sin(a1 - a0), np.cos(a1 - a0))
    if abs(di) < 1e-9:
        horizontal_bend = da * np.sin((i0 + i1) / 2)
    else:
        h = np.log(np.tan(i1 / 2) / np.tan(i0 / 2))
        horizontal_bend = da * di / h
    bend = float(np.hypot(di, horizontal_bend))
    if bend < 1e-12:
        return 0.0, 0.0, t0.copy()
    w = float(np.rad2deg(np.arctan2(horizontal_bend, di)))
    inc = i0 + di * _FRACTIONS
    if abs(di) < 1e-9:
        azi = a0 + da * _FRACTIONS
    else:
        h = np.log(np.tan(inc / 2) / np.tan(i0 / 2))
        azi = a0 + horizontal_bend / di * h
    tv = np.column_stack([np.sin(inc) * np.cos(azi), np.sin(inc) * np.sin(azi), np.cos(inc)])
    return bend, w, _QW @ tv / 2


class DirectionClosure:
    """Fixed start/end directions; interior curved-section directions are free.

    Each dependency chart fixes three length columns, avoiding chart switches
    inside finite differences. One/two-segment layouts use the ordinary
    initializer because their three position equations cannot be eliminated.
    This chart is for continuous toolfaces; explicit fixed/discrete controls
    are checked on physical variables and use their existing dispatch.
    """

    def __init__(self, geometry, dependent=None):
        self.geometry = geometry
        self.kinds = geometry.segment_types
        if geometry.n < 3 or self.kinds.count("arc") < 2:
            raise ValueError("Closure requires >=3 sections and >=2 curved sections")
        self.arc_indices = [j for j, kind in enumerate(self.kinds) if kind == "arc"]
        self.interior_count = len(self.arc_indices) - 1
        self.dependent = tuple(dependent or tuple(range(geometry.n - 3, geometry.n)))
        if len(set(self.dependent)) != 3:
            raise ValueError("Three independent length columns required")
        self.free_lengths = [j for j in range(geometry.n) if j not in self.dependent]
        self.dim = 2 * self.interior_count + len(self.free_lengths)
        self.lower = np.r_[
            np.tile([np.rad2deg(geometry.amin), 0.0], self.interior_count),
            geometry.lower[self.free_lengths, 2],
        ]
        self.upper = np.r_[
            np.tile([np.rad2deg(geometry.amax), 360.0], self.interior_count),
            geometry.upper[self.free_lengths, 2],
        ]

    @staticmethod
    def charts(geometry):
        return [DirectionClosure(geometry, ids) for ids in combinations(range(geometry.n), 3)]

    def unpack(self, z):
        values = self.lower + np.asarray(z) * (self.upper - self.lower)
        knots = values[: 2 * self.interior_count].reshape(-1, 2)
        targets = [tangent(i, a) for i, a in knots] + [self.geometry.tt]
        incoming = self.geometry.t0.copy()
        shapes, directions, columns = [], [], []
        curve_index = 0
        for kind in self.kinds:
            directions.append(incoming.copy())
            if kind == "straight":
                shapes.append((0.0, 0.0))
                columns.append(incoming.copy())
            else:
                outgoing = targets[curve_index]
                bend, w, v = direction_controls(incoming, outgoing, self.geometry.arc_segment_model)
                shapes.append((bend, w))
                columns.append(v)
                incoming = outgoing
                curve_index += 1
        matrix = np.array(columns).T
        lengths = np.zeros(len(self.kinds))
        lengths[self.free_lengths] = values[2 * self.interior_count :]
        rhs = (
            self.geometry.pt
            - self.geometry.p0
            - matrix[:, self.free_lengths] @ lengths[self.free_lengths]
        )
        condition = float(np.linalg.cond(matrix[:, self.dependent]))
        if not np.isfinite(condition) or condition > 1e10:
            raise ValueError("Near-singular target closure")
        lengths[list(self.dependent)] = np.linalg.solve(matrix[:, self.dependent], rhs)
        physical = np.array(
            [[np.rad2deg(b) * 30 / max(L, 1e-8), w, L] for (b, w), L in zip(shapes, lengths)]
        )
        return physical, condition
