"""① 机理项：导向工具几何造斜能力 + 地层趋势项。

造斜能力：mech/bha_mech.py（有限元梁柱 + 零侧向钻速极限曲率）按 (井, BHA, 钻压箱, 井斜箱) 计算滑动、复合两种模式的极限曲率 K_s、K_r。
          井眼直径按训练井井径统计放大（扩径）；弯角取该井设计值，缺失取 1.25°。
先验曲率：k_s = λ_s·K_s + c_s，k_r = λ_r·K_r + c_r + 地层项；λ 即 Chen 等(2025)的现场换算系数，限制在 [0, 1.5]，用训练井拟合。
地层趋势：按设计分层（垂深）分组的残余曲率均值，经验贝叶斯向 0 收缩（n/(n+n0)）。
因果性：井径、实钻分层是钻后数据，只在训练井上统计；对被预测井只用设计分层、已到达测站、<=md_l 的钻压。
已知局限：此前特征与实测增斜率的秩相关在 -0.04~0.05，设计弯角几乎全是 1.25°，所以 λ 可能被拟合为 0，此时本项只剩常数和地层项。
"""
import collections, csv, hashlib, json, os
import numpy as np
from ..common import p_data, p_out

# 力学模型第 2 版（2026-11-25）的文献参数：I_r=1、I_b=0.2（王舸等 2022）、弯点 1.5 m、弯角取实际值。ver 进入缓存键，避免复用第 1 版缓存。
# 本项自己在训练井上拟合 λ_s、λ_r，所以这里用未乘 λ 的极限曲率 K_inc_max。第 1 版值为 Ib=0.5, Ir=0.9, b2b=0.8, beff=0.5。可被 --mech-params 覆盖。
PRM = dict(Ib=0.2, Ir=1.0, b2b=1.5, beff=1.0, rho=1.2, ver=2)
WOB_BIN, INC_BIN, WOB_DEF = 10.0, 5.0, 80.0


def overgauge_stats(train_names):
    """训练井的扩径率中位数，按钻头直径；没有数据的尺寸取 0。"""
    d = collections.defaultdict(list)
    if os.path.exists(p_data('caliper.csv')):
        tr = set(train_names)
        for r in csv.DictReader(open(p_data('caliper.csv'), encoding='utf-8-sig')):
            if r['well'] in tr:
                d[round(float(r['hole_mm']), 1)].append(float(r['overgauge']))
    return {k: float(np.clip(np.median(v), 0.0, 0.15)) for k, v in d.items() if len(v) >= 30}


class MechTable:
    """极限曲率表，磁盘缓存 outputs/attitude/mech_cache.json（键含全部参数，可跨折复用）。"""

    def __init__(self, prm=None, cache=True):
        self.prm = dict(PRM, **(prm or {}))
        self.path = p_out('attitude', 'mech_cache.json') if cache else None
        self.mem = json.load(open(self.path)) if self.path and os.path.exists(self.path) else {}
        self.bha, self.dirty = {}, 0

    @staticmethod
    def bha_hash(w, run):
        """BHA 内容指纹（组件、井眼、弯角），不用井名：在线接口里井名可能相同而 BHA 不同。"""
        k = ('bh', run['id'], run['a'])
        if k not in w.cache:
            rows = [(x.get('name'), x.get('od'), x.get('id'), x.get('length')) for x in w.comps.get(run['id'], [])]
            w.cache[k] = hashlib.sha1(repr((rows, run['hole'], w.bend or 1.25)).encode()).hexdigest()[:16]
        return w.cache[k]

    def _bha(self, w, run, og):
        k = (self.bha_hash(w, run), og)
        if k not in self.bha:
            from ..mech import bha_mech as m
            try:
                rows = [dict(x, od=float(x['od']), id=float(x['id'] or 0), length=float(x['length'])) for x in w.comps[run['id']]]
                b = m.bha_from_rows(rows, run['hole'] * (1 + og), bend_deg=(w.bend or 1.25) * self.prm['beff'], bend_to_bit=self.prm['b2b'])
                self.bha[k] = b if any(c.kind == 'motor' for c in b.comps) else None
            except Exception:  # noqa  组件缺失或无法解析
                self.bha[k] = None
        return self.bha[k]

    def get(self, w, md, inc, wob, og):
        """返回 (K_s, K_r)（井斜面极限曲率，°/30 m）；没有可用 BHA 时 (nan, nan)。"""
        run = w.run_at(md)
        if run is None or not np.isfinite(run['hole']):
            return np.nan, np.nan
        g = round(og.get(round(run['hole'], 1), 0.0), 3)
        wb = max(round((wob if np.isfinite(wob) else WOB_DEF) / WOB_BIN) * WOB_BIN, 10.0)
        ib = max(round(inc / INC_BIN) * INC_BIN, 2.0)
        key = '|'.join(map(str, (self.bha_hash(w, run), wb, ib, g) + tuple(self.prm[k] for k in sorted(self.prm))))
        if key not in self.mem:
            b = self._bha(w, run, g)
            if b is None:
                self.mem[key] = [None, None]
            else:
                from ..mech import bha_mech as m
                try:
                    v = [m.features(b, wb, self.prm['rho'], ib, md_, 0.0, self.prm['Ib'], self.prm['Ir'])['K_inc_max'] for md_ in ('slide', 'rotary')]
                    self.mem[key] = [round(float(x), 4) if np.isfinite(x) and abs(x) < 33 else None for x in v]      # ±34°/30m 是求根区间边界，视为无解
                except Exception:  # noqa
                    self.mem[key] = [None, None]
            self.dirty += 1
        v = self.mem[key]
        return tuple(np.nan if x is None else x for x in v)

    def save(self):
        """多进程安全：加文件锁，先读入别的进程写的条目合并，再原子替换。"""
        if not (self.path and self.dirty):
            return
        import fcntl
        with open(self.path + '.lock', 'w') as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            if os.path.exists(self.path):
                self.mem = {**json.load(open(self.path)), **self.mem}
            tmp = f'{self.path}.{os.getpid()}.tmp'
            with open(tmp, 'w') as f:
                json.dump(self.mem, f)
            os.replace(tmp, self.path)
        self.dirty = 0


class MechPrior:
    """训练井上拟合 λ、常数和地层项；给出任意 (井, 测站下标) 的先验 (ks_b, kr_b, ks_t, kr_t) 和地层项。"""

    def __init__(self, use_mech=True, use_form=True, table=None, n0=80.0, ridge=2.0):
        self.use_mech, self.use_form = use_mech, use_form
        self.table = table
        self.n0, self.ridge = n0, ridge
        self.coef = np.zeros(4)                        # λ_s, λ_r, c_s, c_r（井斜面）
        self.form = {}                                 # 层名 -> (gb, gt)
        self.og, self.uid = {}, 0

    def K(self, w, i):
        """测站 i 处（用该站井斜和 <=md_i 的钻压）的 (K_s, K_r)。"""
        if not self.use_mech or self.table is None or not w.comps:
            return np.nan, np.nan
        k = ('K', id(self.table), tuple(sorted(self.og.items())), i)
        if k not in w.cache:
            w.cache[k] = self.table.get(w, w.md[i], w.inc[i], w.ops[i, 0], self.og)
        return w.cache[k]

    def fit(self, wells, prov):
        names = [w.name for w in wells]
        self.og = overgauge_stats(names)
        X, y, yt, F, tfq = [], [], [], [], []      # tfq: 该行是方位面方程（不参与地层项统计）
        for w in wells:
            p, co, si, lab = prov.intervals(w)
            only_lab = lab.sum() >= 5                          # 有标签的井只用有标签的区间，避免无标签区间污染复合段常数
            if only_lab:                                       # 可辨识性：有标签的滑动、复合米数都要 >=60 m，否则复合(或滑动)常数不受约束
                g = np.nan_to_num(w.gap) * lab
                if (p * g).sum() < 60 or ((1 - p) * g).sum() < 60:
                    continue
            elif w.src == 'old' and prov.use_labels:
                continue                                       # 旧批次里没有标签的井不参与有标签口径的先验拟合
            for i in range(2, len(w.md)):
                if only_lab and not lab[i]:
                    continue
                if not (5 <= w.gap[i] <= 60) or abs(w.kb[i]) > 15 or abs(w.kt[i]) > 15 or w.inc[i] < 1:
                    continue
                Ks, Kr = self.K(w, i - 1)              # 用区间起点的状态，和预测时一致
                tf = np.isfinite(co[i])                # 有工具面：滑动造斜能力按工具面分解，并加入方位面方程；没有工具面：默认高边
                pc, f = p[i] * (co[i] if tf else 1.0), w.form_at(0.5 * (w.tvd[i] + w.tvd[i - 1]))
                X.append([pc * np.nan_to_num(Ks), (1 - p[i]) * np.nan_to_num(Kr), pc, 1 - p[i]])
                y.append(w.kb[i]); F.append(f); yt.append(w.kt[i]); tfq.append(False)
                if tf and p[i] > 0.05:
                    ps = p[i] * si[i]
                    X.append([ps * np.nan_to_num(Ks), 0.0, ps, 0.0]); y.append(w.kt[i]); F.append(f); yt.append(np.nan); tfq.append(True)
        if len(y) < 20:
            return self._done()
        X, y, yt, tfq = np.array(X), np.array(y), np.array(yt), np.array(tfq)
        act = [j for j in range(4) if X[:, j].std() > 1e-9 or j >= 2]
        for _ in range(3):                              # λ 限制在 [0,1.5]：越界的固定在边界后重解
            R = self.ridge * np.eye(len(act))
            b = np.linalg.solve(X[:, act].T @ X[:, act] + R, X[:, act].T @ y)
            c = np.zeros(4); c[act] = b
            bad = [j for j in (0, 1) if j in act and not 0 <= c[j] <= 1.5]
            if not bad:
                break
            act = [j for j in act if j not in [k for k in bad if c[k] < 0]]
            c[0:2] = np.clip(c[0:2], 0, 1.5)
        self.coef = np.r_[np.clip(c[:2], 0, 1.5), c[2:]]
        if self.use_form:
            r = (y - X @ self.coef)[~tfq]; F = np.array(F)[~tfq]; yt = yt[~tfq]
            for f in set(F) - {''}:
                m = F == f; n = m.sum()
                self.form[f] = (float(np.clip(np.median(r[m]), -3, 3) * n / (n + self.n0)), float(np.clip(np.median(yt[m]), -3, 3) * n / (n + self.n0)))
        return self._done()

    def _done(self):
        if self.table is not None:
            self.table.save()
        self.uid = hash((tuple(self.coef.round(8)), tuple(sorted(self.form.items())), tuple(sorted(self.og.items())), self.use_mech, self.use_form))
        return self

    def form_term(self, w, z):
        return self.form.get(w.form_at(z), (0.0, 0.0)) if self.use_form and w.tops else (0.0, 0.0)

    def at(self, w, i):
        """测站 i 的先验：(ks_b, kr_b, gb, gt, K_s, K_r)。"""
        key = ('prior', self.uid, i)
        if key not in w.cache:
            Ks, Kr = self.K(w, i)
            gb, gt = self.form_term(w, w.tvd[i] + 10 * np.cos(np.radians(w.inc[i])))      # 站后约 10 m 处的设计层位
            c = self.coef
            w.cache[key] = (c[0] * np.nan_to_num(Ks) + c[2] + gb, c[1] * np.nan_to_num(Kr) + c[3] + gb, gb, gt, Ks, Kr)
        return w.cache[key]

    def describe(self):
        return dict(lambda_s=float(self.coef[0]), lambda_r=float(self.coef[1]), c_s=float(self.coef[2]), c_r=float(self.coef[3]), overgauge=self.og,
                    formation={k: [round(v[0], 3), round(v[1], 3)] for k, v in sorted(self.form.items())})
