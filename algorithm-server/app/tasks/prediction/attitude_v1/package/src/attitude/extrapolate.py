"""③ 测量零长段曲率延拓：从最后已知测站出发，延拓到钻头（h=0）和前方 h 米，输出 (inc, azi, sd_inc, sd_azi)。

方法（全部批量计算；路径一律用最小曲率圆弧逐小段推进）
  hold      保持最后测站
  rate      上一区间曲率全额延续            damped  上一区间曲率 × α
  adaptive  近 win 米加权平均曲率（向 0 收缩），对应原 propagation.py 无模式时的"自适应恒曲率趋势"
  prop      原 propagation.py（按模式在线标定、无卡尔曼），超参数固定为原报告选定值，作对照
  kf        卡尔曼滤波：曲率 = μ + δ。μ 随作业模式立即跳变，δ 是缓变偏差（OU 过程，相关长度 ell、波动 s）；每个平面状态 (角度, δ)，给出不确定度
            μ=0 时是纯延拓；接入④①后 μ = p·k_s + (1-p)·k_r（k_s、k_r 由机理先验经在线标定得到，有工具面时 k_s 按工具面分解）
超参数只在训练井上按命中率网格选取（fit）。
"""
import numpy as np
from . import geom as G
from .mode_id import SIG_INC, SIG_AZI

N_SUB = 12

GRIDS = {
    'hold': [dict()],
    'rate': [dict(alpha=1.0)],
    'damped': [dict(alpha=a) for a in (0.2, 0.35, 0.5, 0.65, 0.8)],
    'adaptive': [dict(win=w, tau=t, lam=l) for w in (100., 200.) for t in (50., 150.) for l in (0.5, 2., 8.)],
    'prop': [dict(win=200., tau=150., lam_s=0.5, lam_r=8.0)],
    'kf': [dict(ell=e, s=s, sig_i=n) for e in (15., 40., 100., 300.) for s in (0.3, 0.7, 1.5, 3.0) for n in (0.05, 0.2)],
}
CAL_GRID = [dict(win=w, tau=150., lam_s=a, lam_r=b) for w in (200., 400.) for a, b in ((0.5, 1.0), (0.5, 8.0), (2.0, 8.0), (4.0, 30.0))]      # 在线标定：窗口；滑动弱收缩、复合强收缩（向机理先验）


def ou(d, ell):
    """OU 过程走 d 米：衰减 e、均值回归积分 f=ell(1-e)/30（°/(°/30m)）。"""
    e = np.exp(-d / ell)
    return e, ell * (1 - e) / 30.0


def ou_q(d, ell, s):
    e = np.exp(-d / ell); x = d / ell
    return s * s * ell * ell * np.maximum(2 * x - 3 + 4 * e - e * e, 0) / 900.0, s * s * ell * (1 - e) ** 2 / 30.0, s * s * (1 - e * e)


def online_cal(w, mode, prior, cfg):
    """每个测站 l 处、用近 win 米已知区间，把机理先验 (k_s,k_r) 在线标定。返回 [n,5]：ks_b, kr_b, ks_t, kr_t, ks_tf（有工具面时的滑动造斜能力，否则 nan）。"""
    key = ('cal', mode.key(), prior.uid, tuple(sorted(cfg.items())))
    if key in w.cache:
        return w.cache[key]
    p, c, s, lab = mode.intervals(w)
    n = len(w.md); out = np.full((n, 5), np.nan)
    ok = np.isfinite(w.kb) & (w.gap <= 60)
    for l in range(n):
        ks0, kr0, gb, gt, _, _ = prior.at(w, l)
        out[l, :4] = ks0, kr0, gt, gt
        i = np.arange(max(1, np.searchsorted(w.md, w.md[l] - cfg['win'])), l + 1); i = i[ok[i]] if len(i) else i
        if len(i) == 0:
            continue
        wt = np.exp(-(w.md[l] - w.md[i]) / cfg['tau']); g = w.gap[i] / 30.0
        X = np.c_[p[i] * g, (1 - p[i]) * g]
        Lm = np.array([cfg['lam_s'], cfg['lam_r']]); A = X.T @ (wt[:, None] * X) + np.diag(Lm)
        planes = [(0, w.kb[i] * g, np.array([ks0, kr0]))]
        if lab[i].mean() >= 0.5:                                  # 没有模式标签时滑动朝哪边未知，方位面不按模式标定，只用地层先验
            planes.append((2, w.kt[i] * g, np.array([gt, gt])))
        for col, y, k0 in planes:
            out[l, col:col + 2] = np.linalg.solve(A, X.T @ (wt * y) + Lm * k0)
        t = (p[i] > 0.05) & np.isfinite(c[i])
        if t.sum() >= 1 and t.sum() >= 0.8 * (p[i] > 0.05).sum():            # 有工具面：滑动造斜能力是标量，两个平面联立
            pc, ps = np.where(p[i] > .05, p[i] * np.nan_to_num(c[i]), 0) * g, np.where(p[i] > .05, p[i] * np.nan_to_num(s[i]), 0) * g
            rr = (1 - p[i]) * g; z = np.zeros_like(rr)
            X3 = np.r_[np.c_[pc, rr, z], np.c_[ps, z, rr]]; w3 = np.r_[wt, wt]; y3 = np.r_[w.kb[i] * g, w.kt[i] * g]
            k0 = np.array([max(ks0, 0.0), kr0, gt])
            L3 = np.array([cfg['lam_s'], cfg['lam_r'], cfg['lam_r']])
            b = np.linalg.solve(X3.T @ (w3[:, None] * X3) + np.diag(L3), X3.T @ (w3 * y3) + L3 * k0)
            out[l, 4], out[l, 1], out[l, 3] = b
    out[:, [0, 2, 4]] = np.clip(out[:, [0, 2, 4]], -25, 25); out[:, [1, 3]] = np.clip(out[:, [1, 3]], -8, 8)
    w.cache[key] = out
    return out


def kf_filter(w, mu_b, mu_t, ell, s, sig_i):
    """逐测站滤波。mu_*: 每个区间的模式均值曲率。返回 [n, 2, 5]：角度偏差(滤波-实测)、δ、P00、P01、P11。方位面用 u=∫sinI·dA 作角度。"""
    n = len(w.md); out = np.zeros((n, 2, 5))
    sn = np.maximum(np.sin(np.radians(w.inc)), G.SIN3)
    du = np.nan_to_num(w.kt * w.gap / 30.0)
    z = (w.inc, np.cumsum(du))
    R = (np.full(n, sig_i ** 2), (SIG_AZI / SIG_INC * sig_i * sn) ** 2)
    d = np.nan_to_num(w.gap, nan=30.0); e, f = ou(d, ell); q00, q01, q11 = ou_q(d, ell, s)
    for pl, mu in ((0, mu_b), (1, mu_t)):
        x0, x1 = z[pl][0], 0.0; P00, P01, P11 = R[pl][0], 0.0, s * s
        out[0, pl] = 0.0, 0.0, P00, P01, P11
        for i in range(1, n):
            m = mu[i]
            x0 = x0 + m * d[i] / 30.0 + x1 * f[i]
            x1 = x1 * e[i]
            p00 = P00 + 2 * f[i] * P01 + f[i] * f[i] * P11 + q00[i]
            p01 = e[i] * (P01 + f[i] * P11) + q01[i]
            p11 = e[i] * e[i] * P11 + q11[i]
            S = p00 + R[pl][i]; k0, k1 = p00 / S, p01 / S; r = z[pl][i] - x0
            if r * r > 25 * S:                                    # 新息超过 5σ：按离群测点处理，放大量测噪声（不丢弃）
                S = r * r / 25.0; k0, k1 = p00 / S, p01 / S
            x0 += k0 * r; x1 += k1 * r
            P00, P01, P11 = (1 - k0) * p00, (1 - k0) * p01, p11 - k1 * p01
            out[i, pl] = x0 - z[pl][i], x1, P00, P01, P11
    return out


class Extrapolator:
    def __init__(self, name='kf', mode=None, prior=None):
        self.name, self.mode, self.prior = name, mode, prior       # mode/prior 为 None 时是纯延拓
        self.cfg, self.cal = dict(GRIDS[name][0]), dict(CAL_GRID[0])
        self.tried = []

    # ---------- 预测 ----------
    def predict(self, cs, scenario='continue', cfg=None, cal=None, full=False, prof=None):
        cfg, cal = cfg or self.cfg, cal or self.cal
        n = len(cs); L = cs.delta
        inc, azi = cs.inc_l.copy(), cs.azi_l.copy()
        sd = np.full((n, 2), np.nan); k0 = np.zeros((n, 2)); mu = np.zeros((n, N_SUB, 2)); calv = np.full((n, 5), np.nan)
        pick = lambda fn: np.array([fn(cs.wells[w])[l] for w, l in zip(cs.well, cs.l)]) if n else np.zeros((0,))
        if self.name in ('rate', 'damped') and n:
            k0 = cfg['alpha'] * np.nan_to_num(np.c_[pick(lambda w: w.kb), pick(lambda w: w.kt)])
        elif self.name == 'adaptive' and n:
            k0 = pick(lambda w: self._adaptive(w, cfg))
        if self.name in ('hold', 'rate', 'damped', 'adaptive'):
            for _ in range(N_SUB if self.name != 'hold' else 0):
                inc, azi = G.arc_step(inc, azi, k0[:, 0], k0[:, 1], L / N_SUB)
            return (inc, azi, sd[:, 0], sd[:, 1]) if not full else dict(inc=inc, azi=azi, sd=sd, k0=k0, mu=mu, cal=calv)
        if self.name == 'prop':
            return self._prop(cs, cfg, scenario, full)
        # ---- kf ----
        prof = prof if prof is not None else (self.mode.profile(cs, N_SUB, scenario) if self.mode is not None else None)
        if self.mode is not None and n:
            calv = pick(lambda w: online_cal(w, self.mode, self.prior, cal))
            P, C, Sn = prof
            tf = np.isfinite(calv[:, 4])[:, None] & np.isfinite(C)
            sb = np.where(tf, np.nan_to_num(calv[:, [4]] * C), calv[:, [0]]); st = np.where(tf, np.nan_to_num(calv[:, [4]] * Sn), calv[:, [2]])
            mu[:, :, 0] = P * sb + (1 - P) * calv[:, [1]]
            mu[:, :, 1] = P * st + (1 - P) * calv[:, [3]]
        F = pick(lambda w: self._filt(w, cfg, cal)) if n else np.zeros((0, 2, 5))
        sn = np.maximum(np.sin(np.radians(inc)), G.SIN3)
        inc = np.maximum(inc + F[:, 0, 0], 0.0); azi = azi + F[:, 1, 0] / sn
        k = F[:, :, 1].copy(); k0 = k + mu[:, 0]                     # k=δ；k0=起点处总曲率（残差特征用）
        d = L / N_SUB; e, f = ou(d, cfg['ell']); fr = np.where(d > 1e-9, f * 30.0 / np.maximum(d, 1e-9), 1.0)
        for j in range(N_SUB):
            inc, azi = G.arc_step(inc, azi, mu[:, j, 0] + k[:, 0] * fr, mu[:, j, 1] + k[:, 1] * fr, d)
            k = k * e[:, None]
        _, ft = ou(L, cfg['ell']); q00, _, _ = ou_q(L, cfg['ell'], cfg['s'])
        sd = np.sqrt(np.maximum(F[:, :, 2] + 2 * ft[:, None] * F[:, :, 3] + ft[:, None] ** 2 * F[:, :, 4] + q00[:, None], 0))
        sd[:, 1] /= np.maximum(np.sin(np.radians(inc)), G.SIN3)
        return (inc, azi % 360, sd[:, 0], sd[:, 1]) if not full else dict(inc=inc, azi=azi % 360, sd=sd, k0=k0, mu=mu, cal=calv)

    def _prop(self, cs, cfg, scenario, full):
        import propagation as PR
        n = len(cs); inc, azi = np.empty(n), np.empty(n); c = dict(PR.DEFAULT, **cfg, **getattr(self, 'prop_prior', {}))
        for q in range(n):
            w = cs.wells[cs.well[q]]; l = cs.l[q]; kn = list(range(l + 1))
            if 'pg' not in w.cache:
                w.cache['pg'] = (list(zip(w.md, w.inc, w.azi)), PR.ModeGrid([x[:3] for x in w.segs], w.md[-1]) if w.segs else None)
            sts, g = w.cache['pg']
            gg = g if self.use_labels and any(x[0] < cs.D[q] for x in w.segs) else None      # 签发时尚无任何标签则走无标签路径
            if gg is not None and scenario != 'plan':              # 原实现 mode_at(D) 会读到 D 所在的 1 m 格（可能含 D 之后的作业）；这里把 floor(D) 之后清空
                k = int(np.floor(cs.D[q] + 1e-9)); keep = gg.g[k:].copy(); gg.g[k:] = 0
            inc[q], azi[q], _, _ = PR.predict(sts, kn, cs.D[q], cs.h[q], gg, c, scenario)
            if gg is not None and scenario != 'plan':
                gg.g[k:] = keep
        nan = np.full((n, 2), np.nan)
        return (inc, azi, nan[:, 0], nan[:, 1]) if not full else dict(inc=inc, azi=azi, sd=nan, k0=np.zeros((n, 2)), mu=np.zeros((n, N_SUB, 2)), cal=np.full((n, 5), np.nan))

    def fit_prop(self, wells, use_labels):
        """prop 的滑动/复合先验：训练井整井最小二乘的中位数（与 run_propagation.well_rates 同规则）。"""
        import propagation as PR
        from run_propagation import well_rates
        self.use_labels = use_labels; v = []
        for w in wells:
            if w.segs and use_labels:
                r = well_rates(list(zip(w.md, w.inc, w.azi)), PR.ModeGrid([x[:3] for x in w.segs], w.md[-1]))
                if r is not None:
                    v.append(r)
        self.prop_prior = dict(ks0_i=float(np.median([x[0] for x in v])), kr0_i=float(np.median([x[1] for x in v]))) if v else {}
        return self

    def _adaptive(self, w, cfg):
        key = ('ad', tuple(sorted(cfg.items())))
        if key not in w.cache:
            out = np.zeros((len(w.md), 2)); ok = np.isfinite(w.kb) & (w.gap <= 60)
            for l in range(1, len(w.md)):
                i = np.arange(max(1, np.searchsorted(w.md, w.md[l] - cfg['win'])), l + 1); i = i[ok[i]]
                if len(i):
                    g = w.gap[i] / 30.0; wt = np.exp(-(w.md[l] - w.md[i]) / cfg['tau']) * g * g; z = wt.sum() + cfg['lam']
                    out[l] = (wt @ w.kb[i]) / z, (wt @ w.kt[i]) / z
            w.cache[key] = out
        return w.cache[key]

    def _filt(self, w, cfg, cal):
        mk = None if self.mode is None else (self.mode.key(), self.prior.uid, tuple(sorted(cal.items())))
        key = ('kf', tuple(sorted(cfg.items())), mk)
        if key not in w.cache:
            n = len(w.md); mb = mt = np.zeros(n)
            if self.mode is not None:
                c = online_cal(w, self.mode, self.prior, cal); p, co, si, _ = self.mode.intervals(w)
                c = np.vstack([c[:1], c[:-1]])                    # 区间 i 的目标用 i-1 站的标定值（该站到达时已知）
                tf = np.isfinite(c[:, 4]) & np.isfinite(co)
                mb = p * np.where(tf, np.nan_to_num(c[:, 4] * co), c[:, 0]) + (1 - p) * c[:, 1]
                mt = p * np.where(tf, np.nan_to_num(c[:, 4] * si), c[:, 2]) + (1 - p) * c[:, 3]
            w.cache[key] = kf_filter(w, mb, mt, **cfg)
        return w.cache[key]

    @staticmethod
    def _drop(cs, *kinds):
        for w in set(cs.well):
            for kk in [x for x in cs.wells[w].cache if x[0] in kinds]:
                del cs.wells[w].cache[kk]

    # ---------- 选超参数 ----------
    def fit(self, cs, max_cases=4000, seed=0, quick=False):
        """网格选取：目标=两角同时命中率，有 h=9 时只看 h=9；并列时取井斜 MAE 小的。"""
        m = np.isclose(cs.h, 9.0)
        idx = np.where(m)[0] if m.sum() > 50 else np.arange(len(cs))
        if len(idx) > max_cases:
            idx = np.sort(np.random.RandomState(seed).choice(idx, max_cases, replace=False))
        c = cs.take(idx)
        grid, cals = GRIDS[self.name], (CAL_GRID if self.mode is not None and self.name == 'kf' else [self.cal])
        if quick:
            grid, cals = grid[len(grid) // 2::7][:2], cals[1:2] or cals[:1]      # 冒烟：取网格中部的两组
        if len(c) == 0 or len(grid) * len(cals) == 1:
            return self
        prof = self.mode.profile(c, N_SUB) if self.mode is not None and self.name == 'kf' else None
        def ev(g, k):
            o = self.predict(c, cfg=g, cal=k, prof=prof)
            hit, mae = float(hits(c, o[0], o[1])[0].mean()), float(np.abs(o[0] - c.inc_t).mean())
            self.tried.append(dict(**g, cal=k, hit=hit, mae=mae)); self._drop(c, 'kf', 'ad')
            return round(hit, 4), -mae
        # 两阶段坐标搜索：先固定在线标定选滤波参数，再固定滤波参数选在线标定（代替全组合，拟合次数 256 -> 40）
        k = cals[len(cals) // 4]
        g = max(grid, key=lambda x: ev(x, k))
        if len(cals) > 1:
            k = max(cals, key=lambda x: (self._drop(c, 'cal'), ev(g, x))[1])
        best = (None, g, k)
        self._drop(c, 'cal')
        self.cfg, self.cal = dict(best[1]), dict(best[2])
        return self


def hits(cs, inc, azi):
    """(两角同时命中, 井斜命中, 方位命中)。目标井斜<3° 时方位不参与；NaN 计失败。"""
    i = np.abs(inc - cs.inc_t) <= cs.tol_i
    a = (np.abs(G.wrap(azi - cs.azi_t)) <= cs.tol_a) | (cs.inc_t < 3)
    return i & a, i, a
