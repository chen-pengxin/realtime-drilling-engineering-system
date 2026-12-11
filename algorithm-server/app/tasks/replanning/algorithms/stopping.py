"""Engineering stopping precision, independent of trajectory acceptance limits."""
from collections import deque
from copy import deepcopy
import math

OPTIMIZATION_TOLERANCE = 0.01
LENGTH_WINDOW_UPDATES = 3
LENGTH_IMPROVEMENT_M = 1.0
LENGTH_TERMINATION = 'feasible_length_tolerance'


def engineering_solver_options(configuration):
    """Relax optimization termination only; retain each solver's feasibility tests."""
    cfg = deepcopy(configuration or {})
    options = cfg.setdefault('algorithm_options', {})
    for method, keys in {
        'SLSQP': ('ftol',),
        'trust-constr': ('gtol', 'xtol', 'barrier_tol'),
        'COBYLA': ('tol',),
        'COBYQA': ('final_tr_radius',),
    }.items():
        row = options.setdefault(method, {})
        for key in keys:
            value = float(row.get(key, OPTIMIZATION_TOLERANCE))
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f'{method} {key} must be finite and positive')
            row[key] = max(value, OPTIMIZATION_TOLERANCE)
    return cfg


class FeasibleLengthWindow:
    """Track the best length over three consecutive accepted feasible updates.

    The initial feasible state is the baseline, not an update. Rejected trials
    and repeated evaluations never advance the window. An accepted infeasible
    state resets it. Count improvement in metres, regardless of solver scale.
    """
    def __init__(self):
        self.lengths = deque(maxlen=LENGTH_WINDOW_UPDATES + 1)

    def observe(self, length_m, *, feasible, accepted_update):
        if not feasible or not math.isfinite(length_m):
            self.lengths.clear()
            return False
        if not self.lengths:
            self.lengths.append(float(length_m))
        elif accepted_update:
            self.lengths.append(min(self.lengths[-1], float(length_m)))
        return bool(accepted_update and len(self.lengths) == LENGTH_WINDOW_UPDATES + 1
                    and self.lengths[0] - self.lengths[-1] < LENGTH_IMPROVEMENT_M)

    def audit(self):
        return dict(window_updates=LENGTH_WINDOW_UPDATES, improvement_tolerance_m=LENGTH_IMPROVEMENT_M,
                    consecutive_feasible_updates=max(0, len(self.lengths) - 1),
                    cumulative_improvement_m=(self.lengths[0] - self.lengths[-1]
                                              if len(self.lengths) == LENGTH_WINDOW_UPDATES + 1 else None))
