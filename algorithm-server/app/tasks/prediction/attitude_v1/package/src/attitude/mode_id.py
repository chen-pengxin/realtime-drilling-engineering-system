"""④ 导向模式（滑动/复合）识别：测站级。

来源按优先级（ModeProvider）
  1. 记录标签：modes.csv / 班报表（1 m 网格，可带工具面）。实时 1 Hz 数据经 mode_realtime.py 识别后也写成 modes.csv，走同一入口。
  2. 无标签：两状态隐马尔可夫模型（HMM）从测斜曲率推断滑动概率，只做前向滤波（因果），不做平滑。

HMM：状态 0=复合、1=滑动；观测=测站区间平均曲率 (kb, kt)，各状态二维对角高斯，方差另加测斜噪声项 2σ²(30/gap)²；
     状态转移为连续（测深）马尔可夫链，速率 a(0→1)、b(1→0)（1/m），间距越大越趋于平稳分布。用 EM 估计，不需要模式标签。
     局限：一个测站区间里可能滑动、复合都有，滤波概率应理解为"该区间偏滑动的程度"，不是逐米标签。
为什么不用班报表参数训练分类器：489 条滑动记录中 400 条转速为空、复合记录 274 条中 270 条有值，模型只会学到"空值=滑动"。
"""
import numpy as np
from . import geom as G
from . import toolface as TF

SIG_INC, SIG_AZI = 0.1, 0.5         # 测斜噪声假设（°）；仪器精度未知，数据方给出后改这里


def obs_noise(w):
    g = np.where(np.isfinite(w.gap), w.gap, 30.0)
    s = np.maximum(np.sin(np.radians(w.inc)), G.SIN3)
    f = 2 * (30.0 / np.maximum(g, 1.0)) ** 2
    return np.c_[f * SIG_INC ** 2, f * (SIG_AZI * s) ** 2]


class ModeHMM:
    def __init__(self):
        self.mu = np.array([[0.0, 0.0], [2.0, 0.0]])            # [状态, 平面]
        self.var = np.array([[0.25, 0.25], [4.0, 2.0]])
        self.a, self.b = 1 / 150.0, 1 / 60.0
        self.fitted = False

    def trans(self, d):
        r = self.a + self.b
        e, pi1 = np.exp(-r * d), self.a / r
        return np.array([[1 - pi1 * (1 - e), pi1 * (1 - e)], [(1 - pi1) * (1 - e), 1 - (1 - pi1) * (1 - e)]])

    def stationary(self):
        return self.a / (self.a + self.b)

    def emis(self, w):
        """每个区间两个状态的对数似然。长区间(>60 m)不参与。"""
        o = np.c_[w.kb, w.kt]; nz = obs_noise(w)
        ll = np.zeros((len(o), 2))
        for s in (0, 1):
            v = self.var[s] + nz
            ll[:, s] = -0.5 * (((o - self.mu[s]) ** 2) / v + np.log(v)).sum(1)
        bad = ~np.isfinite(o).all(1) | ~(w.gap <= 60)
        ll[bad] = 0.0
        # 测点抖动造成的离群值：限制单个区间的证据强度，避免一次误差把状态锁死
        d = np.clip(ll[:, 1] - ll[:, 0], -6, 6)
        return np.c_[np.zeros(len(d)), d], bad, ll

    def forward(self, w):
        """滤波概率 P(状态_i=滑动 | 观测<=i) 和对数似然。"""
        e, bad, ll = self.emis(w)
        p = np.empty((len(e), 2)); p[0] = [1 - self.stationary(), self.stationary()]; L = 0.0
        for i in range(1, len(e)):
            q = p[i - 1] @ self.trans(w.gap[i])
            x = q * np.exp(e[i]); c = x.sum(); p[i] = x / c
            L += np.log(c) + (0.0 if bad[i] else ll[i, 0])
        return p, L

    def smooth(self, w):
        p, _ = self.forward(w); e, _, _ = self.emis(w); n = len(p); beta = np.ones((n, 2))
        for i in range(n - 1, 0, -1):
            T = self.trans(w.gap[i]); v = np.exp(e[i]) * beta[i]
            beta[i - 1] = T @ v; beta[i - 1] /= beta[i - 1].sum()
        g = p * beta
        return g / g.sum(1, keepdims=True)

    def fit(self, wells, iters=15, verbose=False):
        """EM。平滑只用于训练井参数估计；预测时一律用 forward。"""
        wells = [w for w in wells if len(w.md) > 10]
        if not wells:
            return self
        for it in range(iters):
            N, M1, M2, NZ = np.zeros(2), np.zeros((2, 2)), np.zeros((2, 2)), np.zeros((2, 2))
            for w in wells:
                g = self.smooth(w); ok = np.isfinite(w.kb) & (w.gap <= 60) & (np.abs(w.kb) < 20) & (np.abs(w.kt) < 20)
                o = np.c_[w.kb, w.kt][ok]; nz = obs_noise(w)[ok]; g = g[ok]
                for s in (0, 1):
                    N[s] += g[:, s].sum(); M1[s] += g[:, s] @ o; M2[s] += g[:, s] @ o ** 2; NZ[s] += g[:, s] @ nz
            mu = M1 / N[:, None]
            self.var = np.maximum(M2 / N[:, None] - mu ** 2 - NZ / N[:, None], 0.02); self.mu = mu
            if (self.mu[0] ** 2 + self.var[0]).sum() > (self.mu[1] ** 2 + self.var[1]).sum():       # 曲率能量大的状态定义为滑动
                self.mu, self.var, self.a, self.b = self.mu[::-1].copy(), self.var[::-1].copy(), self.b, self.a
            for nm in ('a', 'b'):                                                                   # 转移速率：坐标搜索
                best = None
                for f in (0.7, 1.0, 1.4):
                    old = getattr(self, nm); setattr(self, nm, float(np.clip(old * f, 1 / 2000.0, 1 / 5.0)))
                    L = sum(self.forward(w)[1] for w in wells)
                    if best is None or L > best[0]:
                        best = (L, getattr(self, nm))
                    setattr(self, nm, old)
                setattr(self, nm, best[1])
            if verbose:
                print('  HMM iter', it, 'LL', round(best[0], 1), 'mu', self.mu.round(2).tolist(), 'var', self.var.round(2).tolist(), 'L_rot/L_sl', round(1 / self.a), round(1 / self.b))
        self.fitted = True
        return self

    def key(self):
        return tuple(np.round(np.r_[self.mu.ravel(), self.var.ravel(), self.a, self.b], 6))


class ModeProvider:
    """给出：每个已完成测站区间的滑动概率 p_i；样本 [md_l, D+h] 上各小段的滑动概率与工具面。"""

    def __init__(self, hmm=None, use_labels=True, enabled=True, tf_from_survey=False, tf_kmin=1.5, tf_hold=100.0):
        """tf_from_survey：滑动段没有实测工具面时，用已到达测站反算的等效工具面（toolface.py）补；向前沿用最近 tf_hold 米内滑动段的等效工具面。"""
        self.hmm, self.use_labels, self.enabled = hmm or ModeHMM(), use_labels, enabled
        self.tf_from_survey, self.tf_kmin, self.tf_hold = tf_from_survey, tf_kmin, tf_hold

    def key(self):
        return (self.hmm.key(), self.use_labels, self.enabled, self.tf_from_survey, self.tf_kmin)

    def last_tf(self, w, l):
        """测站 l 时最近一个滑动为主区间的等效工具面（cos, sin）；没有则 nan。"""
        p, c, s, lab = self.intervals(w)
        for i in range(l, 0, -1):
            if w.md[l] - w.md[i] > self.tf_hold:
                break
            if lab[i] and p[i] >= 0.5 and np.isfinite(c[i]):
                return c[i], s[i]
        return np.nan, np.nan

    def intervals(self, w):
        """返回 (p_i, cosTF_i, sinTF_i, labeled_i)。p_i 只依赖测站 <=i 及 md_i 之前的标签。"""
        key = ('mode',) + self.key()
        if key not in w.cache:
            n = len(w.md)
            c, s, lab = np.full(n, np.nan), np.full(n, np.nan), np.zeros(n, bool)
            if not self.enabled:
                w.cache[key] = (np.zeros(n), c, s, lab); return w.cache[key]
            p = self.hmm.forward(w)[0][:, 1].copy()
            if self.use_labels and w.segs:
                for i in range(1, n):
                    f, cov, ci, si = w.seg_stats(w.md[i - 1], w.md[i])
                    if cov >= 0.8:
                        p[i], lab[i], c[i], s[i] = f, True, ci, si
                if self.tf_from_survey:
                    t, K = TF.effective_tf(w)
                    m = lab & (p >= 0.5) & ~np.isfinite(c) & (K >= self.tf_kmin) & (w.inc >= 3)
                    c[m], s[m] = np.cos(np.radians(t[m])), np.sin(np.radians(t[m]))
            w.cache[key] = (p, c, s, lab)
        return w.cache[key]

    def profile(self, cs, N=12, scenario='continue'):
        """样本前向剖面：p[n,N]、cosTF、sinTF（未知 nan）。
        已钻未测段 [md_l, D] 用 D 之前的标签；前方段 'continue'=沿用 D 处模式和工具面，'plan'=用实际作业（理想输入，仅诊断）。无标签时由 HMM 末态按转移链外推。"""
        n = len(cs)
        P, C, Sn = np.zeros((n, N)), np.full((n, N), np.nan), np.full((n, N), np.nan)
        if not self.enabled:
            return P, C, Sn
        r, pinf = self.hmm.a + self.hmm.b, self.hmm.stationary()
        for q in range(n):
            w = cs.wells[cs.well[q]]; l, D = cs.l[q], cs.D[q]
            x = cs.md_l[q] + (np.arange(N) + 0.5) * cs.delta[q] / N
            p0 = self.intervals(w)[0][l]
            P[q] = pinf + (p0 - pinf) * np.exp(-r * (x - cs.md_l[q]))
            if self.use_labels and w.segs:
                m, tf = w.mode_at(D)
                lc, ls = self.last_tf(w, l) if self.tf_from_survey else (np.nan, np.nan)
                for j, xx in enumerate(x):
                    if int(xx) + 1 <= D or scenario == 'plan':
                        i = int(xx); mm, tt = (int(w.mode[i]), w.tf[i]) if i < len(w.mode) else (-1, np.nan)
                        if mm < 0 and xx > D:
                            mm, tt = m, tf
                    else:
                        mm, tt = m, tf
                    if mm >= 0:
                        P[q, j] = float(mm)
                        if mm == 1 and np.isfinite(tt):
                            C[q, j], Sn[q, j] = np.cos(np.radians(tt)), np.sin(np.radians(tt))
                        elif mm == 1:
                            C[q, j], Sn[q, j] = lc, ls
        return P, C, Sn


def _rank(x):
    u, inv, cnt = np.unique(x, return_inverse=True, return_counts=True)
    return (np.cumsum(cnt) - (cnt - 1) / 2.0)[inv]


def spearman(x, y):
    return float(np.corrcoef(_rank(x), _rank(y))[0, 1]) if len(x) > 3 and np.ptp(x) > 0 and np.ptp(y) > 0 else float('nan')


def auc(score, y):
    y = np.asarray(y, bool); n1, n0 = y.sum(), (~y).sum()
    return float((_rank(np.asarray(score))[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)) if n1 and n0 else float('nan')


def evaluate_hmm(hmm, wells, min_inc=3.0):
    """在有标签的井上检验滤波概率（HMM 不看标签）。返回逐井 {n, spearman(p, 滑动比例), auc(滑动比例>=0.5 对 <0.1)}。"""
    out = {}
    for n, w in wells.items():
        p = hmm.forward(w)[0][:, 1]; f = np.full(len(p), np.nan)
        for i in range(1, len(p)):
            ff, cov, _, _ = w.seg_stats(w.md[i - 1], w.md[i])
            if cov >= 0.8 and w.inc[i] >= min_inc and w.gap[i] <= 60:
                f[i] = ff
        ok = np.isfinite(f)
        if ok.sum() >= 10:
            sel = ok & ((f >= 0.5) | (f < 0.1))
            out[n] = dict(n=int(ok.sum()), n_slide=int((f[ok] >= 0.5).sum()), n_rotary=int((f[ok] < 0.1).sum()), spearman=spearman(p[ok], f[ok]), auc=auc(p[sel], f[sel] >= 0.5))
    return out
