"""按技术要求 3.2 节口径构造"钻头处/前方 9 m/前方 28 m 的井斜、方位角"预测样本（盲测）。

规则（与测试大纲草案一致）
- 签发深度 D = 钻头深度；测站已知当且仅当 测站 MD + L0 <= D（L0=测斜传感器到钻头的距离）。
- 标签 = 目标点 MD=D+h 两侧真实测站之间的最小曲率（单位切向量球面）插值；站距>GAPMAX 的丢弃。
- 目标井斜<3° 的样本，方位不参与统计（azi_ok=0）。
- 特征只用已知测站（最近 W=3 个）和这些测站所在区间的钻井参数/力学特征；外加外推距离 Δ、h、L0。
- 可选滑动/复合信息（modes.csv: well,md_from,md_to,mode[,toolface]）：历史区间滑动比例、"已知计划"的目标段滑动比例。
  没有该文件或该井没有记录时，这些特征为 0 且 known 标志为 0。
"""
import csv, math, collections, os
import numpy as np
from .common import p_data

W, GAPMAX = 3, 35.0
FE = ['K_max', 'K_inc_max', 'K_azi_max', 'Lateral_force_P', 'Bitangle_P']
NAMES = dict(base=['inc', 'sin_azi', 'cos_azi', 'dinc30', 'dazi30', 'ds', 'K'], drill=['wob', 'rpm', 'flow'],
             mmech=['m_%s_%s' % (m, f) for m in ('slide', 'rotary') for f in FE],
             cmech=['c_%s_%s' % (m, f) for m in ('slide', 'rotary') for f in FE])
GNAMES = ['delta', 'h', 'L0', 'inc_l']
MODE_NAMES = ['mode_hist_slide', 'mode_hist_known', 'mode_plan_slide', 'mode_plan_known']


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return float('nan')


def wrap(d):
    return (d + 180) % 360 - 180


def vec(i, a):
    i, a = math.radians(i), math.radians(a)
    return np.array([math.sin(i) * math.cos(a), math.sin(i) * math.sin(a), math.cos(i)])


def unvec(v):
    v = v / np.linalg.norm(v)
    return math.degrees(math.acos(max(-1.0, min(1.0, v[2])))), math.degrees(math.atan2(v[1], v[0])) % 360


def slerp(v0, v1, t):
    c = float(np.clip(np.dot(v0, v1), -1, 1))
    th = math.acos(c)
    if th < 1e-9:
        return v0.copy()
    return (math.sin((1 - t) * th) * v0 + math.sin(t * th) * v1) / math.sin(th)


class Ctx:
    """所有表的内存视图。可对单口井做"未来数据破坏"以检验因果性。"""

    def __init__(self, modes_file=None):
        self.runs = collections.defaultdict(list)
        for r in csv.DictReader(open(p_data('bha_runs.csv'), encoding='utf-8-sig')):
            if r['md_from']:
                self.runs[r['well']].append(r)
        self.al = {(a['well'], a['md']): a for a in csv.DictReader(open(p_data('aligned_stations.csv'), encoding='utf-8-sig'))}
        self.mech = {}
        for tag, fn in (('m', 'mech_features_aligned.csv'), ('c', 'mech_features_aligned_calibrated.csv')):
            self.mech[tag] = {(r['well'], r['md'], r['mode']): r for r in csv.DictReader(open(p_data(fn), encoding='utf-8-sig'))}
        self.st = collections.defaultdict(list)
        for r in csv.DictReader(open(p_data('cleaned_surveys.csv'), encoding='utf-8-sig')):
            if r['use_as_label'] == '1' and 'md_reverse' not in r['flags']:
                self.st[r['well']].append((float(r['md']), float(r['inc']), float(r['azi']), r['md']))
        for w in self.st:
            self.st[w].sort()
        self.modes = collections.defaultdict(list)   # well -> [(md_from, md_to, 'slide'|'rotary')]
        mf = modes_file if modes_file is not None else (p_data('modes.csv') if os.path.exists(p_data('modes.csv')) else None)
        if mf:
            for r in csv.DictReader(open(mf, encoding='utf-8-sig')):
                self.modes[r['well']].append((float(r['md_from']), float(r['md_to']), r['mode']))
        self.cat_keys = ('hole', 'motor_od', 'n_stab', 'type')

    def wells(self):
        return sorted(w for w in self.st if len(self.st[w]) >= 6)

    def is_horizontal(self, w):
        return int(max(s[1] for s in self.st[w]) >= 80)

    def L0_at(self, well, md):
        for r in self.runs[well]:
            if float(r['md_from']) <= md <= float(r['md_to']) + 0.01 and r['mwd_hangsub_from_bit']:
                try:
                    return min(30.0, max(3.0, float(r['mwd_hangsub_from_bit'].split('-')[0]))), 1
                except ValueError:
                    pass
        return 10.0, 0

    def run_at(self, well, md):
        for r in self.runs[well]:
            if float(r['md_from']) <= md <= float(r['md_to']) + 0.01:
                return r
        return None

    def slide_frac(self, well, a, b):
        """[a,b] 内滑动米数/已知米数，及已知覆盖率。"""
        sl = rt = 0.0
        for d0, d1, m in self.modes.get(well, []):
            ov = max(0.0, min(b, d1) - max(a, d0))
            if m == 'slide':
                sl += ov
            else:
                rt += ov
        L = max(b - a, 1e-6)
        cov = (sl + rt) / L
        return (sl / (sl + rt) if sl + rt > 0 else 0.0), min(1.0, cov)

    def station_feats(self, well, st, prev):
        md, inc, azi, key = st
        ds = md - prev[0]
        dinc = (inc - prev[1]) / ds * 30
        da = wrap(azi - prev[2]) / ds * 30
        K = math.sqrt(dinc ** 2 + (da * math.sin(math.radians(0.5 * (inc + prev[1])))) ** 2)
        a = self.al.get((well, key))
        wob = rpm = flow = float('nan')
        if a:
            wob = num(a['wob_mean']) if a['log_n'] and int(a['log_n']) > 0 and a['wob_mean'] else num(a['daily_wob'])
            rpm = num(a['rpm_mean']) if a['rpm_mean'] else num(a['daily_rpm'])
            flow = num(a['flow_mean']) if a['flow_mean'] else num(a['daily_flow'])
        base = [inc, math.sin(math.radians(azi)), math.cos(math.radians(azi)), dinc, da, ds, K]
        mm = [num(self.mech['m'].get((well, key, mode), {}).get(f)) for mode in ('slide', 'rotary') for f in FE]
        cm = [num(self.mech['c'].get((well, key, mode), {}).get(f)) for mode in ('slide', 'rotary') for f in FE]
        return base + [wob, rpm, flow] + mm + cm

    def corrupted(self, well, D, L0, rng):
        """返回一个副本：该井中所有 MD+L0>D 的测站（及其区间参数）被替换为随机值。"""
        import copy
        c = copy.copy(self)
        c.al, c.mech, c.st = dict(self.al), {k: dict(v) for k, v in self.mech.items()}, copy.copy(self.st)
        new = []
        for md, inc, azi, key in self.st[well]:
            if md + L0 > D:
                inc2, azi2 = float(rng.uniform(0, 90)), float(rng.uniform(0, 360))
                new.append((md, inc2, azi2, key))
                a = self.al.get((well, key))
                if a:
                    b = dict(a)
                    for k in ('wob_mean', 'rpm_mean', 'flow_mean', 'daily_wob', 'daily_rpm', 'daily_flow'):
                        b[k] = str(float(rng.uniform(0, 300)))
                    b['log_n'] = '5'
                    c.al[(well, key)] = b
                for tag in ('m', 'c'):
                    for mode in ('slide', 'rotary'):
                        r = self.mech[tag].get((well, key, mode))
                        if r:
                            r2 = dict(r)
                            for f in FE:
                                r2[f] = str(float(rng.uniform(-20, 20)))
                            c.mech[tag][(well, key, mode)] = r2
            else:
                new.append((md, inc, azi, key))
        c.st = dict(self.st)
        c.st[well] = new
        return c


def sample_at(ctx, ref, well, D, h):
    """在签发深度 D 上构造一个样本。ctx 用于取特征（可被破坏过的副本），ref 用于取标签（真实数据）。
    返回 (x[W,F], g[GNAMES+MODE_NAMES], static[4], row) 或 None。"""
    sts = ctx.st[well]
    rsts = ref.st[well]
    mds = [s[0] for s in rsts]
    L0, l0src = ref.L0_at(well, D)
    known = [i for i, m in enumerate(mds) if m + L0 <= D]
    if len(known) < W + 1:
        return None
    l = known[-1]
    mt = D + h
    j = max((i for i, m in enumerate(mds) if m <= mt), default=None)
    if j is None or j + 1 >= len(rsts) or mds[j + 1] - mds[j] > GAPMAX:
        return None
    t = (mt - mds[j]) / (mds[j + 1] - mds[j])
    it, at = unvec(slerp(vec(rsts[j][1], rsts[j][2]), vec(rsts[j + 1][1], rsts[j + 1][2]), t))
    il, al_ = sts[l][1], sts[l][2]
    ir, ar = (il, al_)
    if l >= 1:
        tt = 1 + (mt - sts[l][0]) / (sts[l][0] - sts[l - 1][0])
        ir, ar = unvec(slerp(vec(sts[l - 1][1], sts[l - 1][2]), vec(il, al_), tt))
    x = [ctx.station_feats(well, sts[q], sts[q - 1]) for q in range(l - W + 1, l + 1)]
    hist_sf, hist_cov = ctx.slide_frac(well, sts[l - 1][0], sts[l][0])
    plan_sf, plan_cov = ctx.slide_frac(well, sts[l][0], mt)
    g = [mt - sts[l][0], float(h), L0, il, hist_sf, float(hist_cov >= 0.8), plan_sf, float(plan_cov >= 0.8)]
    run = ref.run_at(well, D)
    s = [run[k] if run else '' for k in ctx.cat_keys]
    row = dict(well=well, D=D, h=h, delta=mt - sts[l][0], L0=L0, l0src=l0src, inc_l=il, azi_l=al_, inc_t=it, azi_t=at,
               d_inc=it - il, d_azi=wrap(at - al_), rate_inc=ir, rate_azi=ar, horiz=ref.is_horizontal(well), md_l=sts[l][0])
    return np.array(x, dtype=np.float32), np.array(g, dtype=np.float32), s, row


def build_all(ctx, step=12.0, horizons=(0, 9, 28), wells=None):
    X, G, S, rows = [], [], [], []
    for w in (wells or ctx.wells()):
        mds = [s[0] for s in ctx.st[w]]
        D = mds[3] + 10
        while D + max(horizons) <= mds[-1]:
            for h in horizons:
                r = sample_at(ctx, ctx, w, D, h)
                if r:
                    X.append(r[0]); G.append(r[1]); S.append(r[2]); rows.append(r[3])
            D += step
    return np.array(X, dtype=np.float32), np.array(G, dtype=np.float32), S, rows


def save_samples(path_prefix, X, G, S, rows):
    import json
    np.savez_compressed(path_prefix + '.npz', X=X, G=G)
    json.dump(dict(names=NAMES, gnames=GNAMES + MODE_NAMES, static=S, W=W), open(path_prefix + '_meta.json', 'w', encoding='utf-8'), ensure_ascii=False)
    with open(path_prefix + '.csv', 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)


def load_samples(path_prefix):
    import json
    z = np.load(path_prefix + '.npz')
    meta = json.load(open(path_prefix + '_meta.json', encoding='utf-8'))
    rows = list(csv.DictReader(open(path_prefix + '.csv', encoding='utf-8-sig')))
    return z['X'], z['G'], meta, rows
