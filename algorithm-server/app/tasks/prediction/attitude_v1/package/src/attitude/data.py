"""井数据视图与三个测试台。

测试台
  T1  近钻头口径代理：起点=实测站（L0=0），目标=下一个实测站，站距 7.5–11 m；标签是纯实测值。约 2/3 以上样本来自 5 口水平井。
  T1P 合并口径：64 口开发井的 T1 + 第二区块（旧批次煤岩气水平井，站距约 9.6 m）开发井的 T1，结果按区块分列
  T2  常规 MWD 口径：与 sampling.py 完全同规则（测站 MD+L0<=D 才已知；目标点由两侧测站最小曲率插值；站距>35 m 丢弃），h=0/9/28。
  T3  旧批次煤岩气井，有班报表滑动/复合标签（strict 口径）；L0 为假设值（默认 15 m），只统计模式覆盖>=80% 的样本。
  NB  （数据到位后）近钻头连续测量：data/nearbit_surveys.csv，列 well,md,inc,azi[,L0]；标签=目标点处的近钻头测量值（线性内插）。

因果规则：每口井的数值按"到达顺序"组织；样本只携带最后已知测站下标 l 和钻头深度 D，各模块只能读下标<=l 的测站、测深<=md_l 的参数、测深<=D 的作业模式。
"""
import collections, csv, json, os
import numpy as np
from ..common import p_data, p_out
from .. import sampling as S
from . import geom as G

TOL = {0: (0.5, 2.0), 9: (0.5, 2.0), 28: (1.0, 3.0)}
MIN_KNOWN = 4                       # 至少 4 个已知测站（与 sampling.W+1 一致）


def _f(x, d=float('nan')):
    try:
        return float(x)
    except (TypeError, ValueError):
        return d


class Well:
    def __init__(self, name, md, inc, azi, runs=(), comps=None, segs=(), logs=None, daily=None, tops=(), bend=None, src='64', plan=None):
        o = np.argsort(md, kind='stable')
        self.name, self.src = name, src
        self.plan = plan                              # 设计轨道（plan.Plan，钻前资料），缺失 None
        self.md, self.inc, self.azi = np.asarray(md, float)[o], np.asarray(inc, float)[o], np.asarray(azi, float)[o]
        self.runs, self.comps = list(runs), comps or {}
        self.segs = sorted(segs)                      # [(md_from, md_to, 'slide'|'rotary', toolface 或 nan)]
        self.logs = logs if logs is not None else np.zeros((0, 4))     # md, wob, rpm, flow（按测深升序）
        self.daily = daily if daily is not None else np.zeros((0, 4))
        self.tops = list(tops)                        # [(设计底界垂深, 层名)]，升序
        self.bend = bend                              # 设计弯角（°），缺失 None
        self.cache = {}
        self.kb, self.kt = G.interval_curv(self.md, self.inc, self.azi)
        self.gap = np.r_[np.nan, np.diff(self.md)]
        self.tvd = G.tvd(self.md, self.inc, self.azi)
        self.ops = np.array([self._ops(m) for m in self.md]) if len(self.md) else np.zeros((0, 3))
        self._grid()

    # ---- 钻井参数：只用测深<=md 的记录（逐米录井取最近 30 m 中位数，否则取最近一个已结束的日报） ----
    def _ops(self, md):
        out = np.full(3, np.nan)
        if len(self.logs):
            m = (self.logs[:, 0] <= md) & (self.logs[:, 0] > md - 30)
            for c in range(3):
                v = self.logs[m, c + 1]; v = v[np.isfinite(v) & (v > 0)]
                if len(v):
                    out[c] = np.median(v)
        if len(self.daily):
            k = np.where(self.daily[:, 0] <= md)[0]
            for c in range(3):
                if not np.isfinite(out[c]):
                    for j in k[::-1][:5]:
                        if np.isfinite(self.daily[j, c + 1]) and self.daily[j, c + 1] > 0:
                            out[c] = self.daily[j, c + 1]; break
        return out

    # ---- 作业模式 1 m 网格：-1 未知，0 复合，1 滑动；cos/sin 工具面（未知 nan） ----
    def _grid(self):
        n = int(max([self.md[-1] if len(self.md) else 0] + [s[1] for s in self.segs])) + 400
        self.mode = np.full(n, -1, dtype=np.int8)
        self.tf = np.full(n, np.nan)
        for a, b, m, tf in sorted(self.segs, key=lambda s: s[2] == 'slide'):      # 滑动最后写入，冲突时滑动优先
            i0, i1 = max(0, int(np.floor(a))), min(n, int(np.ceil(b)))
            self.mode[i0:i1] = 1 if m == 'slide' else 0
            if m == 'slide' and np.isfinite(tf):
                self.tf[i0:i1] = tf

    def seg_stats(self, a, b):
        """[a,b] 的 (滑动占已知米数比例, 已知覆盖率, 滑动段平均 cosTF, sinTF)。"""
        i0, i1 = int(round(a)), int(np.floor(b + 1e-9))          # 只读完全落在 b 之前的 1 m 格，避免格内窥见 b 之后的作业
        g = self.mode[i0:max(i0, i1)]
        if len(g) == 0:
            return np.nan, 0.0, np.nan, np.nan
        kn = g >= 0
        sl = g == 1
        t = np.radians(self.tf[i0:i1][sl])
        ok = np.isfinite(t)
        c, s = (np.cos(t[ok]).mean(), np.sin(t[ok]).mean()) if sl.any() and ok.mean() >= 0.8 else (np.nan, np.nan)
        return (sl.sum() / kn.sum() if kn.any() else np.nan), kn.mean(), c, s

    def mode_at(self, md, lookback=30):
        """测深<=md 的最近已知模式（-1 表示 lookback 内都未知）及其工具面。只读完全落在 md 之前的 1 m 格。"""
        i = int(np.floor(md + 1e-9)) - 1
        for k in range(i, max(-1, i - lookback), -1):
            if 0 <= k < len(self.mode) and self.mode[k] >= 0:
                return int(self.mode[k]), self.tf[k]
        return -1, np.nan

    def run_at(self, md):
        for r in self.runs:
            if r['a'] <= md <= r['b'] + 0.01:
                return r
        return None

    def L0_at(self, md):
        r = self.run_at(md)
        return r['L0'] if r is not None and np.isfinite(r['L0']) else 10.0

    def form_at(self, z):
        for b, n in self.tops:
            if z <= b:
                return n
        return self.tops[-1][1] if self.tops else ''

    def last_known(self, D, L0):
        return int((self.md + L0 <= D).sum() - 1)          # 与 sampling.py 同一判据

    def truncated(self, l, D, rng, keep=3):
        """因果性自检用：测站 l 之后的测斜、md_l 之后的参数、D 之后的作业模式全部替换成随机值。
        只保留 keep 个随机化的未来测站，其余删除（删除同样是对未来的破坏；全部保留会对每个未来测站触发一次约 40 ms 的有限元，极慢）。"""
        k = min(len(self.md), l + 1 + keep)
        md, inc, azi = self.md[:k].copy(), self.inc[:k].copy(), self.azi[:k].copy()
        n = len(md) - l - 1
        inc[l + 1:], azi[l + 1:] = rng.uniform(0, 90, n), rng.uniform(0, 360, n)

        def scramble(T):
            T = T.copy(); m = T[:, 0] > self.md[l]
            T[m, 1:] = rng.uniform(1, 300, (int(m.sum()), 3))
            return T
        segs = [(a, min(b, D), m, t) for a, b, m, t in self.segs if a < D]
        x = D
        while x < self.md[-1] + 60:
            segs.append((x, x + 12, 'slide' if rng.random() < .5 else 'rotary', float(rng.uniform(0, 360)))); x += 12
        return Well(self.name, md, inc, azi, self.runs, self.comps, segs, scramble(self.logs), scramble(self.daily), self.tops, self.bend, self.src, self.plan)


def _run_row(r):
    L0 = float('nan')
    if r.get('mwd_hangsub_from_bit'):
        try:
            L0 = min(30.0, max(3.0, float(r['mwd_hangsub_from_bit'].split('-')[0])))
        except ValueError:
            pass
    return dict(a=float(r['md_from']), b=float(r['md_to']), id=r['bha_id'], hole=_f(r['hole']), motor_od=_f(r['motor_od']), n_stab=_f(r['n_stab'], 0.0),
                stab_od=_f(r['stab_od']), stab_pos=_f(r['stab_center_from_bit']), L0=L0)


def _table(fn, cols):
    d = collections.defaultdict(list)
    if os.path.exists(p_data(fn)):
        for r in csv.DictReader(open(p_data(fn), encoding='utf-8-sig')):
            if np.isfinite(_f(r['md'])):
                d[r['well']].append([_f(r[c]) for c in cols])
    return {w: np.array(sorted(v)) for w, v in d.items()}


def _read_modes(fn, policy=None):
    segs = collections.defaultdict(list)
    if os.path.exists(p_data(fn)):
        for r in csv.DictReader(open(p_data(fn), encoding='utf-8-sig')):
            if policy is None or r.get('policy') in policy:
                segs[r['well']].append((float(r['md_from']), float(r['md_to']), r['mode'], _f(r.get('toolface'))))
    return segs


def load_wells64():
    """当前 64 口井。data/modes.csv（well,md_from,md_to,mode[,toolface]）存在时自动接入作业模式与工具面；data/design_plan.csv 存在时接入设计轨道。"""
    ctx = S.Ctx()
    comps = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in csv.DictReader(open(p_data('bha_components.csv'), encoding='utf-8-sig')):
        comps[r['well']][r['bha_id']].append(r)
    logs, daily = _table('history_logs.csv', ('md', 'wob', 'rpm', 'flow')), _table('history_daily.csv', ('md', 'wob', 'rpm', 'flow'))
    tops, bends = collections.defaultdict(list), collections.defaultdict(list)
    if os.path.exists(p_data('formation_tops.csv')):
        for r in csv.DictReader(open(p_data('formation_tops.csv'), encoding='utf-8-sig')):
            tops[r['well']].append((float(r['design_bottom_tvd']), r['formation']))
    for r in csv.DictReader(open(p_data('design_bend_angles.csv'), encoding='utf-8-sig')):
        if np.isfinite(_f(r['bend_deg'])):
            bends[r['well']].append(_f(r['bend_deg']))
    segs = _read_modes('modes.csv')
    from .plan import load_plans
    plans = load_plans()
    W = {}
    for w in ctx.wells():
        st = ctx.st[w]
        W[w] = Well(w, [s[0] for s in st], [s[1] for s in st], [s[2] for s in st], [_run_row(r) for r in ctx.runs[w]], comps[w], segs.get(w, []),
                    logs.get(w), daily.get(w), sorted(tops.get(w, [])), float(np.median(bends[w])) if bends.get(w) else None, plan=plans.get(w))
    return W


def _rng(x):
    """班报表里的数值可能是 "60-70"、"60+L"、"70/70"：取开头的数（区间取均值）。"""
    import re
    m = re.match(r'\s*(\d+(?:\.\d+)?)(?:\s*[-~]\s*(\d+(?:\.\d+)?))?', str(x))
    return float('nan') if not m else (float(m.group(1)) + float(m.group(2) or m.group(1))) / 2


def load_oldbatch(policy=('strict',)):
    """第二区块候选：旧批次 11 口煤岩气井。标签优先用第二版解析 oldbatch_modes_v2.csv；钻井参数取班报表（记在该行止深，止深<=md 才可见）。"""
    st = collections.defaultdict(list)
    for r in csv.DictReader(open(p_data('oldbatch_surveys.csv'), encoding='utf-8')):
        st[r['well']].append((float(r['md']), float(r['inc']), float(r['azi'])))
    segs = _read_modes('oldbatch_modes_v2.csv' if os.path.exists(p_data('oldbatch_modes_v2.csv')) else 'oldbatch_modes.csv', set(policy))
    ops = collections.defaultdict(list)
    if os.path.exists(p_data('shift_activities_v2.csv')):
        for r in csv.DictReader(open(p_data('shift_activities_v2.csv'), encoding='utf-8-sig')):
            if r['mode'] and np.isfinite(_f(r['d_to'])) and r['well'] != '麒35H':       # 麒35H 先导眼/水平眼深度重叠，不取参数
                ops[r['well']].append([_f(r['d_to']), _rng(r['wob']), _rng(r['rpm']), _rng(r['flow'])])
    return {w: Well(w, *zip(*sorted(v)), segs=segs.get(w, []), logs=np.array(sorted(ops[w])) if ops.get(w) else None, src='old') for w, v in st.items() if len(v) > MIN_KNOWN}


def split_block2(wells, n=3, seed=2026):
    """第二区块按井封存 n 口（只在没有模式标签的井里按井名哈希抽，有标签的井全留作开发），写入 outputs/split_block2.json，之后不再改。"""
    import hashlib
    fn = p_out('split_block2.json')
    if not os.path.exists(fn):
        cand = sorted((w for w in wells if sum(b - a for a, b, _, _ in wells[w].segs) < 50 and np.nanmedian(wells[w].gap) < 12), key=lambda w: hashlib.sha256(f'{seed}-{w}'.encode()).hexdigest())
        json.dump(dict(seed=seed, test_wells=sorted(cand[:n]), dev_wells=sorted(set(wells) - set(cand[:n])), note='封存前各井的保持/变化率基线已被统计过；未用于调参'), open(fn, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return json.load(open(fn, encoding='utf-8'))


class Cases:
    """样本列表（按列存储）。wells: name->Well。"""
    COLS = ('D', 'h', 'L0', 'l', 'inc_t', 'azi_t', 'tol_i', 'tol_a')

    def __init__(self, wells, well, **cols):
        self.wells, self.well, self.kind = wells, np.asarray(well), 'T2'      # kind: 取样规则，模拟井按同一规则取样
        for c in self.COLS:
            setattr(self, c, np.asarray(cols[c], int if c == 'l' else float))
        self.extra = {k: np.asarray(v) for k, v in cols.items() if k not in self.COLS}
        n = len(self.well)
        get = lambda attr: np.array([getattr(wells[w], attr)[l] for w, l in zip(self.well, self.l)]) if n else np.zeros(0)
        self.md_l, self.inc_l, self.azi_l = get('md'), get('inc'), get('azi')
        self.delta = self.D + self.h - self.md_l

    def __len__(self):
        return len(self.well)

    def take(self, idx):
        idx = np.where(idx)[0] if np.asarray(idx).dtype == bool else np.asarray(idx)
        r = Cases(self.wells, self.well[idx], **{c: getattr(self, c)[idx] for c in self.COLS}, **{k: v[idx] for k, v in self.extra.items()})
        r.kind = self.kind
        return r

    def in_wells(self, names):
        return np.isin(self.well, list(names))


def _mk(wells, rows):
    cols = ['well'] + list(Cases.COLS) + sorted({k for r in rows[:1] for k in r} - set(Cases.COLS) - {'well'})
    if not rows:
        return Cases(wells, [], **{c: [] for c in Cases.COLS})
    d = {c: [r[c] for r in rows] for c in cols}
    return Cases(wells, d.pop('well'), **d)


def _label(w, mt):
    """目标点标签：两侧真实测站之间最小曲率插值；站距>GAPMAX 返回 None（与 sampling.sample_at 一致）。"""
    j = int(np.searchsorted(w.md, mt, side='right') - 1)
    if j < 0 or j + 1 >= len(w.md) or w.md[j + 1] - w.md[j] > S.GAPMAX:
        return None
    t = (mt - w.md[j]) / (w.md[j + 1] - w.md[j])
    return S.unvec(S.slerp(S.vec(w.inc[j], w.azi[j]), S.vec(w.inc[j + 1], w.azi[j + 1]), t))


def build_T1(wells, lo=7.5, hi=11.0):
    rows = []
    for n, w in wells.items():
        for j in range(MIN_KNOWN, len(w.md)):
            g = w.md[j] - w.md[j - 1]
            if lo <= g <= hi:
                rows.append(dict(well=n, D=w.md[j - 1], h=g, L0=0.0, l=j - 1, inc_t=w.inc[j], azi_t=w.azi[j], tol_i=.5, tol_a=2.))
    c = _mk(wells, rows); c.kind = 'T1'
    return c


def concat(a, b):
    """合并两个区块的样本。"""
    ws = dict(a.wells); ws.update(b.wells)
    r = Cases(ws, np.r_[a.well, b.well], **{c: np.r_[getattr(a, c), getattr(b, c)] for c in Cases.COLS}); r.kind = a.kind
    return r


def build_T2(wells, step=12.0, horizons=(0, 9, 28)):
    rows = []
    for n, w in wells.items():
        D = w.md[3] + 10
        while D + max(horizons) <= w.md[-1]:
            L0 = w.L0_at(D); l = w.last_known(D, L0)
            if l >= MIN_KNOWN - 1:
                for h in horizons:
                    lab = _label(w, D + h)
                    if lab:
                        rows.append(dict(well=n, D=D, h=h, L0=L0, l=l, inc_t=lab[0], azi_t=lab[1], tol_i=TOL[h][0], tol_a=TOL[h][1]))
            D += step
    return _mk(wells, rows)


def build_T3(wells, L0=15.0, step=3.0, horizons=(0, 9, 28), min_cov=0.8):
    rows = []
    for n, w in wells.items():
        D = w.md[3] + 10
        while D + 28 <= w.md[-1]:
            l = w.last_known(D, L0)
            if l >= MIN_KNOWN - 1 and w.seg_stats(w.md[l], D)[1] >= min_cov:
                for h in horizons:
                    lab = _label(w, D + h)
                    if lab and (h == 0 or w.seg_stats(D, D + h)[1] >= min_cov):
                        rows.append(dict(well=n, D=D, h=h, L0=L0, l=l, inc_t=lab[0], azi_t=lab[1], tol_i=TOL[h][0], tol_a=TOL[h][1]))
            D += step
    return _mk(wells, rows)


def build_NB(base_wells, step=3.0, horizons=(0, 9, 28), fn='nearbit_surveys.csv'):
    """近钻头连续测量测试台。测点密（建议<=1 m）；先抽稀到 >=3 m 作为已知测站序列，标签取原始密测点线性内插。"""
    if not os.path.exists(p_data(fn)):
        return None
    raw = collections.defaultdict(list)
    for r in csv.DictReader(open(p_data(fn), encoding='utf-8-sig')):
        raw[r['well']].append((float(r['md']), float(r['inc']), float(r['azi']), _f(r.get('L0'), 2.0)))
    wells, rows = {}, []
    for n, v in raw.items():
        v = np.array(sorted(v)); keep = [0]
        for i in range(1, len(v)):
            if v[i, 0] - v[keep[-1], 0] >= 3.0:
                keep.append(i)
        k = v[keep]; b = base_wells.get(n)
        w = Well(n, k[:, 0], k[:, 1], k[:, 2], *( (b.runs, b.comps, b.segs, b.logs, b.daily, b.tops, b.bend) if b else ()), src='nb', plan=b.plan if b else None)
        wells[n] = w; L0 = float(np.median(v[:, 3])); az = np.unwrap(v[:, 2], period=360)
        D = w.md[MIN_KNOWN - 1] + L0 + 1
        while D + max(horizons) <= v[-1, 0]:
            l = w.last_known(D, L0)
            for h in horizons:
                j = int(np.searchsorted(v[:, 0], D + h))
                if l >= MIN_KNOWN - 1 and 0 < j < len(v) and v[j, 0] - v[j - 1, 0] <= 3.0:
                    rows.append(dict(well=n, D=D, h=h, L0=L0, l=l, inc_t=np.interp(D + h, v[:, 0], v[:, 1]), azi_t=np.interp(D + h, v[:, 0], az) % 360,
                                     tol_i=TOL[h][0], tol_a=TOL[h][1]))
            D += step
    return _mk(wells, rows)


def split():
    return json.load(open(p_out('split.json'), encoding='utf-8'))
