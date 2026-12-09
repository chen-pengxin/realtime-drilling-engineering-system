"""单井输入目录的读写，以及与模型之间的转换（predict.py / update.py / export_well.py / selfcheck.py 共用）。

单井输入目录（UTF-8 CSV，带表头；只有 surveys.csv 必需）：
  surveys.csv          md, inc, azi                                   实测测斜站（测深 m、井斜 °、方位 °）
  ops.csv              md, wob, rpm, flow                             逐米录井（钻压 kN、转速 r/min、排量 L/s）
  daily.csv            md, wob, rpm, flow                             日报（md = 日末井深）
  bha_runs.csv         md_from, md_to, bha_id, hole, motor_od, n_stab, stab_od, stab_center_from_bit, L0
                                                                      钻具组合井段；L0 = 测斜传感器到钻头距离 m
  formation_tops.csv   design_bottom_tvd, formation                   设计分层（底界垂深 m、层名）
  design_plan.csv      md, inc, azi_grid, tvd, north, east, dls30, label
                                                                      钻前设计轨道；label 含"靶"的第一行为靶点
"""
import csv, os
import numpy as np
from .attitude import data as D
from .attitude.plan import Plan

FILES = ('surveys', 'ops', 'daily', 'bha_runs', 'formation_tops', 'design_plan')
RUN_COLS = ('md_from', 'md_to', 'bha_id', 'hole', 'motor_od', 'n_stab', 'stab_od', 'stab_center_from_bit', 'L0')
PLAN_COLS = ('md', 'inc', 'azi_grid', 'tvd', 'north', 'east', 'dls30')
TOL = D.TOL                                  # {h: (井斜容差, 方位容差)}：0/9 m 为 0.5°/2.0°，28 m 为 1.0°/3.0°


def _f(x, d=float('nan')):
    try:
        return float(x)
    except (TypeError, ValueError):
        return d


def _rows(path):
    if not os.path.exists(path):
        return []
    return list(csv.DictReader(open(path, encoding='utf-8-sig')))


def _num_table(path, cols):
    a = [[_f(r.get(c)) for c in cols] for r in _rows(path)]
    a = np.array(sorted(x for x in a if np.isfinite(x[0])), float).reshape(-1, len(cols))
    return a


def read_dir(path):
    """读单井输入目录 → dict。"""
    name = os.path.basename(os.path.normpath(path))
    sv = _num_table(os.path.join(path, 'surveys.csv'), ('md', 'inc', 'azi'))
    if len(sv) == 0:
        raise ValueError(f'{path}/surveys.csv 不存在或没有有效行（列 md, inc, azi）')
    if not (np.isfinite(sv).all() and np.all(np.diff(sv[:, 0]) > 0)):
        raise ValueError(f'{path}/surveys.csv：井斜/方位有空值，或测深不是严格递增')
    runs = []
    for r in _rows(os.path.join(path, 'bha_runs.csv')):
        L0 = _f(r.get('L0'))
        runs.append(dict(a=_f(r['md_from']), b=_f(r['md_to']), id=str(r.get('bha_id') or len(runs) + 1), hole=_f(r.get('hole')), motor_od=_f(r.get('motor_od')),
                         n_stab=_f(r.get('n_stab'), 0.0), stab_od=_f(r.get('stab_od')), stab_pos=_f(r.get('stab_center_from_bit')),
                         L0=min(30.0, max(3.0, L0)) if np.isfinite(L0) else float('nan')))        # 与训练一致：限制在 3–30 m
    tops = sorted((_f(r['design_bottom_tvd']), r['formation']) for r in _rows(os.path.join(path, 'formation_tops.csv')) if np.isfinite(_f(r.get('design_bottom_tvd'))))
    plan, tgt = [], None
    for r in _rows(os.path.join(path, 'design_plan.csv')):
        v = [_f(r.get(c)) for c in PLAN_COLS]
        if np.isfinite(v).all():
            plan.append(v)
            if tgt is None and '靶' in (r.get('label') or ''):
                tgt = v[0]
    return dict(name=name, surveys=sv, ops=_num_table(os.path.join(path, 'ops.csv'), ('md', 'wob', 'rpm', 'flow')),
                daily=_num_table(os.path.join(path, 'daily.csv'), ('md', 'wob', 'rpm', 'flow')), runs=runs, tops=tops,
                plan=plan if len(plan) >= 3 else None, plan_tgt_md=tgt)


def plan_obj(d):
    return Plan(d['plan'], d['plan_tgt_md']) if d['plan'] else None


def to_well(d, upto=None):
    """完整井（训练/回放用）。upto：只保留测深 <= upto 的测站和参数（影子评估用）。"""
    sv, ops, daily = d['surveys'], d['ops'], d['daily']
    if upto is not None:
        sv, ops, daily = sv[sv[:, 0] <= upto], ops[ops[:, 0] <= upto], daily[daily[:, 0] <= upto]
    return D.Well(d['name'], sv[:, 0], sv[:, 1], sv[:, 2], runs=d['runs'], logs=ops, daily=daily, tops=d['tops'], plan=plan_obj(d))


def L0_at(d, D_bit, default=10.0):
    for r in d['runs']:
        if r['a'] <= D_bit <= r['b'] + 0.01:
            return r['L0'] if np.isfinite(r['L0']) else default
    return default


def online_args(d, D_bit, L0, plan=None):
    """签发时刻（钻头测深 D_bit）可见的输入 → Online.predict 的参数。只取 md+L0<=D 的测站、测深<=D 的参数。"""
    sv = d['surveys']; sv = sv[sv[:, 0] + L0 <= D_bit + 1e-6]
    return dict(stations=[tuple(x) for x in sv.tolist()], D_bit=D_bit, L0=L0, ops=d['ops'][d['ops'][:, 0] <= D_bit].tolist(),
                daily=d['daily'][d['daily'][:, 0] <= D_bit].tolist(), runs=d['runs'], tops=d['tops'], plan=plan if plan is not None else plan_obj(d))


def truth(well, md_t):
    """测深 md_t 处的实测参考（两侧实测站最小曲率插值；站距>35 m 或超出最后测站返回 None），与训练标签同一规则。"""
    return D._label(well, md_t)


def write_dir(path, name, sv, ops, daily, runs, tops, plan_rows=None, plan_tgt=None):
    os.makedirs(path, exist_ok=True)

    def w(fn, cols, rows):
        with open(os.path.join(path, fn), 'w', newline='', encoding='utf-8-sig') as f:
            c = csv.writer(f); c.writerow(cols); c.writerows(rows)
    fmt = lambda x: '' if x is None or (isinstance(x, float) and not np.isfinite(x)) else repr(float(x)) if isinstance(x, (float, np.floating)) else x
    w('surveys.csv', ('md', 'inc', 'azi'), [[fmt(float(v)) for v in r] for r in sv])
    w('ops.csv', ('md', 'wob', 'rpm', 'flow'), [[fmt(float(v)) for v in r] for r in ops])
    w('daily.csv', ('md', 'wob', 'rpm', 'flow'), [[fmt(float(v)) for v in r] for r in daily])
    w('bha_runs.csv', RUN_COLS, [[fmt(r['a']), fmt(r['b']), r['id'], fmt(r['hole']), fmt(r['motor_od']), fmt(r['n_stab']), fmt(r['stab_od']), fmt(r['stab_pos']), fmt(r['L0'])] for r in runs])
    w('formation_tops.csv', ('design_bottom_tvd', 'formation'), [[fmt(float(z)), n] for z, n in tops])
    if plan_rows is not None and len(plan_rows):
        j = int(np.argmin(np.abs(np.asarray(plan_rows)[:, 0] - plan_tgt))) if plan_tgt is not None else -1
        w('design_plan.csv', PLAN_COLS + ('label',), [[fmt(float(v)) for v in r] + ['靶点' if k == j else ''] for k, r in enumerate(plan_rows)])
