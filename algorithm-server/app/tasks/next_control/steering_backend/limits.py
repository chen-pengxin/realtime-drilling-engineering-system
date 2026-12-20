from dataclasses import dataclass
from typing import Callable

import numpy as np


class NoFeasibleSteering(ValueError):
    pass


@dataclass(frozen=True)
class SteeringLimits:
    max_dls: float
    min_build: float
    max_build: float
    end_md: float
    inc_tolerance: float
    azi_tolerance: float
    max_offset: float | None = None
    accept_candidate: Callable | None = None
    checkpoint: Callable = lambda: None

    def rates(self, inc0, azi0, inc, azi, dl):
        a = np.sin((inc - inc0) / 2) ** 2
        a += np.sin(inc0) * np.sin(inc) * np.sin((azi - azi0) / 2) ** 2
        dogleg = np.degrees(2 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))) * 30 / dl
        build = np.degrees(inc - inc0) * 30 / dl
        return dogleg, build

    def violation(self, inc0, azi0, inc, azi, dl, md, pos, ref_pos, ref_inc, ref_azi):
        dogleg, build = self.rates(inc0, azi0, inc, azi, dl)
        v = np.maximum(0, dogleg - self.max_dls)
        v += np.maximum(0, self.min_build - build) + np.maximum(0, build - self.max_build)
        if self.max_offset is not None:
            v += np.maximum(0, np.linalg.norm(pos - ref_pos, axis=-1) - self.max_offset)
        end = np.abs(md - self.end_md) <= 1e-6
        v += end * np.maximum(0, np.abs(np.degrees(inc - ref_inc)) - self.inc_tolerance)
        azi_diff = (np.degrees(azi - ref_azi) + 180) % 360 - 180
        v += end * np.maximum(0, np.abs(azi_diff) - self.azi_tolerance)
        return v
