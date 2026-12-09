"""设计轨道（钻前资料）：《钻井工程设计》里的定向井轨道设计表，按最小曲率插值，并为残差模型提供"相对设计"的特征（配置后缀 ~des）。

数据：data/design_plan.csv（well, source, label, md, inc, azi_grid, tvd, north, east, vsec, dls30），由 data_prep/parse_design_plans.py 从设计 PDF 解析。
只用原始《钻井工程设计》，不用变更/补充设计（下达时间不明，钻到中途才下达的版本不算钻前资料）。

因果：特征只读设计表、测站 <=l 的实钻测斜和目标测深 D+h（签发时已知）。设计方位为网格方位，测斜方位参考各井不一（真/网格/未注明），方位类特征里含这部分偏差。
"""
import collections, csv, os
import numpy as np
from ..common import p_data
from .. import sampling as S
from . import geom as G

NAMES = ['p_inc_l', 'p_dinc', 'p_dazi', 'dev_inc_md', 'dev_azi_md',
         'p_inc_z', 'p_dinc_z', 'p_dazi_z', 'dev_inc_z', 'dev_azi_z',
         'to_hold_inc', 'from_kop', 'from_eob', 'to_tgt_md',
         'req_inc', 'req_azi', 'tgt_hdist', 'tgt_dz', 'off_plan_h', 'p_dls']
N_FEAT = len(NAMES)


class Plan:
    def __init__(self, rows, tgt_md=None):
        """rows: [(md, inc, azi_grid, tvd, north, east, dls30), ...]；tgt_md: 靶点测深（缺省取最后一点）。"""
        r = np.array(sorted(map(tuple, rows)), float)
        keep = [0]
        for k in range(1, len(r)):
            if r[k, 0] > r[keep[-1], 0] + 0.05:
                keep.append(k)
        r = r[keep]
        self.rows = r
        self.md, self.inc, self.azi, self.tvd, self.n, self.e, self.dls = r.T[:7]
        self.tgt = float(tgt_md) if tgt_md is not None and np.isfinite(tgt_md) else float(self.md[-1])
        self.V = np.array([S.vec(i, a) for i, a in zip(self.inc, self.azi)])
        self.hold_inc = float(np.max(self.inc[self.md <= self.tgt + 1e-6]))
        b = np.where(self.inc > 0.5)[0]
        self.kop = float(self.md[b[0] - 1]) if len(b) and b[0] > 0 else np.nan
        e = np.where(self.inc >= 0.95 * self.hold_inc)[0]
        self.eob = float(self.md[e[0]]) if len(e) and self.hold_inc > 0.5 else np.nan
        self.tn, self.te, self.tz = (float(np.interp(self.tgt, self.md, c)) for c in (self.n, self.e, self.tvd))

    def at(self, md):
        """测深 -> (设计井斜, 设计网格方位)；表内最小曲率插值，表外保持端点。"""
        md = np.atleast_1d(np.asarray(md, float))
        j = np.clip(np.searchsorted(self.md, md, side='right') - 1, 0, len(self.md) - 2)
        t = np.clip((md - self.md[j]) / np.maximum(self.md[j + 1] - self.md[j], 1e-6), 0, 1)
        out = np.array([S.unvec(S.slerp(self.V[a], self.V[a + 1], x)) for a, x in zip(j, t)])
        past = md > self.md[-1]
        out[past] = [self.inc[-1], self.azi[-1]]
        return out[:, 0], out[:, 1]

    def md_at_tvd(self, z):
        return float(np.interp(z, self.tvd, self.md))

    def ne_at(self, md):
        return float(np.interp(md, self.md, self.n)), float(np.interp(md, self.md, self.e))


_CACHE = {}


def load_plans(fn='design_plan.csv'):
    """well -> Plan。文件不存在时返回空 dict（~des 特征全为 NaN）。"""
    path = p_data(fn)
    if path in _CACHE:
        return _CACHE[path]
    rows, tgt = collections.defaultdict(list), {}
    if os.path.exists(path):
        for r in csv.DictReader(open(path, encoding='utf-8-sig')):
            rows[r['well']].append([float(r[c]) for c in ('md', 'inc', 'azi_grid', 'tvd', 'north', 'east', 'dls30')])
            if '靶' in r['label'] and r['well'] not in tgt:
                tgt[r['well']] = float(r['md'])
    _CACHE[path] = {w: Plan(v, tgt.get(w)) for w, v in rows.items() if len(v) >= 3}
    return _CACHE[path]


def _pos(w):
    """实钻测站坐标（最小曲率，首站为原点、垂深 = 首站测深，与 geom.tvd 一致）；第 l 站只依赖 <=l 的测站。"""
    if 'pos_ne' not in w.cache:
        i, a = np.radians(w.inc), np.radians(w.azi)
        N, E = np.zeros(len(w.md)), np.zeros(len(w.md))
        if len(w.md) > 1:
            c = np.cos(np.diff(i)) - np.sin(i[:-1]) * np.sin(i[1:]) * (1 - np.cos(np.diff(a)))
            b = np.arccos(np.clip(c, -1, 1)); rf = np.where(b > 1e-7, 2 / np.where(b > 1e-7, b, 1) * np.tan(b / 2), 1.0)
            dm = np.diff(w.md) / 2 * rf
            N[1:] = np.cumsum(dm * (np.sin(i[:-1]) * np.cos(a[:-1]) + np.sin(i[1:]) * np.cos(a[1:])))
            E[1:] = np.cumsum(dm * (np.sin(i[:-1]) * np.sin(a[:-1]) + np.sin(i[1:]) * np.sin(a[1:])))
        w.cache['pos_ne'] = (N, E)
    return w.cache['pos_ne']


def features(w, l, T, delta):
    """测站 l 已知、目标测深 T=D+h、外推距离 delta 时的设计轨道特征（长度 N_FEAT）；无设计时全 NaN。"""
    p = getattr(w, 'plan', None)
    if p is None:
        return [np.nan] * N_FEAT
    key = ('des', l, round(float(T), 3), round(float(delta), 3))
    if key in w.cache:
        return w.cache[key]
    ml, il, al = w.md[l], w.inc[l], w.azi[l]
    az_ok = il >= 3
    (pil, pit), (pal, pat) = p.at([ml, T])
    mz = p.md_at_tvd(w.tvd[l])                                   # 按垂深对齐（造斜点现场可调，测深对齐会错位）
    (piz, piz2), (paz, paz2) = p.at([mz, mz + delta])
    N, E = _pos(w)
    dN, dE, dZ = p.tn - N[l], p.te - E[l], p.tz - w.tvd[l]
    req_i = np.degrees(np.arctan2(np.hypot(dN, dE), dZ)) if dZ > 1 else np.nan
    req_a = np.degrees(np.arctan2(dE, dN)) % 360
    pn, pe = p.ne_at(mz)
    f = [pil, pit - pil, float(G.wrap(pat - pal)), il - pil, float(G.wrap(al - pal)) if az_ok else np.nan,
         piz, piz2 - piz, float(G.wrap(paz2 - paz)), il - piz, float(G.wrap(al - paz)) if az_ok else np.nan,
         p.hold_inc - il, ml - p.kop, ml - p.eob, p.tgt - ml,
         req_i - il, float(G.wrap(req_a - al)) if az_ok else np.nan, float(np.hypot(dN, dE)), dZ, float(np.hypot(N[l] - pn, E[l] - pe)),
         float(np.interp(ml, p.md, p.dls))]
    w.cache[key] = f
    return f
