"""② 残差校正：目标是曲率残差（°/30 m），r_b=(实测井斜-机理井斜)/Δ·30，r_t=(实测方位-机理方位)·sinI/Δ·30。

候选：none / ridge / xgb（梯度提升树）/ lstm。同一特征、同一折、同一收缩门，比较后选型（技术要求 3.5(2)）。
收缩门：训练井里再留出 20% 的井（只用真实井），井斜、方位**各自**选 α∈{0,…,1}；须同时满足：命中率提升 ≥0.3 个百分点、变差的井不多于变好的井，否则该平面 α=0。
        训练井少于 MIN_WELLS 口时残差整体关闭（T3 只有 3–5 口训练井，单井判断会放行有害的残差）。输出限幅 ±CLIP。
~tf：加入由已到达测站反算的等效工具面特征（toolface.py）；~sim：训练样本中加入模拟井（simulate.py，只进训练）；
~des：加入设计轨道（钻前资料）特征（plan.py）：相对设计的偏差、设计前方的井斜/方位变化、距造斜点/增斜完/靶点、指向靶点所需井斜方位等，无设计的井为 NaN。
机理预测用训练井内部的折外结果（见 pipeline.py），残差模型看到的机理误差与新井上的一致。
"""
import numpy as np
from . import geom as G
from . import toolface as TF
from . import plan as PL
from .extrapolate import hits

W, CLIP, ALPHAS, MIN_GAIN, MIN_WELLS = 6, 3.0, (0.0, 0.25, 0.5, 0.75, 1.0), 0.003, 10
SEQ = ['kb', 'kt', 'gap', 'inc', 'p', 'wob', 'rpm', 'flow']


def tf_features(w, l):
    """测站 l 可见的等效工具面特征：最近两个区间的 cos/sin、造斜率、方向变化、近 4 区间方向一致性、相对本井已见最大造斜能力的比例。"""
    if 'tf_eff' not in w.cache:
        w.cache['tf_eff'] = TF.effective_tf(w)
    t, K = w.cache['tf_eff']
    i = np.arange(max(1, l - 3), l + 1); ok = np.isfinite(K[i]) & (K[i] >= 0.5) & (w.inc[i] >= 3)
    r = np.radians(t[i]); c, sn = np.cos(r), np.sin(r); nan = np.nan
    last = [c[-1], sn[-1]] if len(i) and ok[-1] else [nan, nan]
    prev = [c[-2], sn[-2]] if len(i) > 1 and ok[-2] else [nan, nan]
    dt = float(np.abs(G.wrap(t[i[-1]] - t[i[-2]]))) if len(i) > 1 and ok[-1] and ok[-2] else nan
    R = float(np.hypot(c[ok].mean(), sn[ok].mean())) if ok.any() else nan
    past = K[1:l + 1]; past = past[np.isfinite(past) & (past < 15)]; ks = np.percentile(past, 90) if len(past) >= 5 else nan
    return last + prev + [K[l] if l >= 1 and np.isfinite(K[l]) else nan, dt, R, (K[l] / ks if np.isfinite(ks) and ks > 0.3 and l >= 1 else nan)]


def features(cs, mech, stack, forms, tf=False, des=False):
    """返回 (X[n,W,F] 测站序列, Z[n,G] 全局)。只读 <=l 的测站和 <=md_l 的参数（des 另读钻前设计轨道）。forms: 训练井出现过的层名表。"""
    n = len(cs); X = np.full((n, W, len(SEQ)), np.nan, np.float32); Z = []
    for q in range(n):
        w = cs.wells[cs.well[q]]; l = cs.l[q]; i = np.arange(max(1, l - W + 1), l + 1)
        p = stack.mode.intervals(w)[0]
        X[q, W - len(i):] = np.c_[w.kb[i], w.kt[i], w.gap[i], w.inc[i], p[i], w.ops[i]]
        pr = stack.prior.at(w, l); r = w.run_at(cs.D[q])
        f = w.form_at(w.tvd[l] + (cs.delta[q]) * np.cos(np.radians(w.inc[l])))
        st = [r['hole'], r['motor_od'], r['n_stab'], r['stab_od'], r['stab_pos']] if r else [np.nan] * 5
        Z.append([cs.delta[q], cs.h[q], cs.L0[q], cs.inc_l[q], pr[4], pr[5], *st, *[float(f == x) for x in forms], *(tf_features(w, l) if tf else []),
                  *(PL.features(w, l, cs.D[q] + cs.h[q], cs.delta[q]) if des else [])])
    Z = np.array(Z, np.float32).reshape(n, 11 + len(forms) + (8 if tf else 0) + (PL.N_FEAT if des else 0))
    sn = np.sin(np.radians(0.5 * (cs.inc_l + mech['inc'])))
    d = np.maximum(cs.delta, 1.0)
    M = np.c_[(mech['inc'] - cs.inc_l) / d * 30, G.wrap(mech['azi'] - cs.azi_l) * sn / d * 30, mech['k0'], mech['mu'].mean(1), np.nan_to_num(mech['sd'])]
    return X, np.concatenate([Z, M.astype(np.float32)], 1)


def sin_ref(cs, mech):
    return np.maximum(np.sin(np.radians(0.5 * (cs.inc_l + mech['inc']))), G.SIN3)


def targets(cs, mech):
    d = np.maximum(cs.delta, 1.0)
    rb = (cs.inc_t - mech['inc']) / d * 30
    rt = G.wrap(cs.azi_t - mech['azi']) * sin_ref(cs, mech) / d * 30
    return np.c_[rb, rt], cs.inc_t >= 3


def apply_res(cs, mech, r, alpha):
    """alpha: 标量或 (α_井斜, α_方位)。"""
    r = np.broadcast_to(np.asarray(alpha, float), (2,)) * np.clip(np.nan_to_num(r), -CLIP, CLIP); d = cs.delta / 30.0
    return np.maximum(mech['inc'] + r[:, 0] * d, 0.0), (mech['azi'] + r[:, 1] * d / sin_ref(cs, mech)) % 360


class _Scale:
    def fit(self, A):
        A = np.where(np.isfinite(A).any(0), A, 0.0)                    # 整列缺失按 0 处理
        self.m, self.s = np.nanmean(A, 0), np.nanstd(A, 0) + 1e-6
        return self

    def __call__(self, A):
        return np.clip(np.nan_to_num((A - self.m) / self.s), -6, 6).astype(np.float32)


class Ridge:
    def __init__(self, lam=100.0, **_):
        self.lam = lam

    def fit(self, X, Z, Y, okt, wt, va=None):
        F = np.c_[X.reshape(len(X), -1), Z]; self.sc = _Scale().fit(F); A = np.c_[self.sc(F), np.ones(len(F))]; self.B = []
        for k, m in ((0, np.ones(len(Y), bool)), (1, okt)):
            R = self.lam * np.eye(A.shape[1]); R[-1, -1] = 1e-6
            y = np.clip(Y[m, k], -8, 8)
            self.B.append(np.linalg.solve(A[m].T @ (wt[m, None] * A[m]) + R, A[m].T @ (wt[m] * y)))
        return self

    def predict(self, X, Z):
        A = np.c_[self.sc(np.c_[X.reshape(len(X), -1), Z]), np.ones(len(X))]
        return np.c_[A @ self.B[0], A @ self.B[1]]


class XGB:
    def __init__(self, rounds=400, depth=4, eta=0.03, device='cpu', nthread=0, **_):
        self.rounds, self.prm = rounds, dict(max_depth=depth, learning_rate=eta, objective='reg:absoluteerror', tree_method='hist', device=device,
                                              subsample=0.8, colsample_bytree=0.6, min_child_weight=20, reg_lambda=5.0, seed=0, **(dict(nthread=nthread) if nthread else {}))

    def fit(self, X, Z, Y, okt, wt, va=None):
        import xgboost as xgb
        F = np.c_[X.reshape(len(X), -1), Z]; self.m = []
        for k, m in ((0, np.ones(len(Y), bool)), (1, okt)):
            ev = [] if va is None else [(xgb.DMatrix(np.c_[va[0].reshape(len(va[0]), -1), va[1]], va[2][:, k], weight=va[4] * (1.0 if k == 0 else va[3])), 'va')]
            b = xgb.train(self.prm, xgb.DMatrix(F[m], Y[m, k], weight=wt[m]), self.rounds, evals=ev, early_stopping_rounds=40 if ev else None, verbose_eval=False)
            it = (b.best_iteration + 1) if ev else self.rounds
            self.m.append((bytes(b.save_raw('ubj')), it))
        return self

    def predict(self, X, Z):
        import xgboost as xgb
        if not hasattr(self, '_b'):
            self._b = []
            for raw, it in self.m:
                b = xgb.Booster(); b.load_model(bytearray(raw)); self._b.append((b, it))
        d = xgb.DMatrix(np.c_[X.reshape(len(X), -1), Z])
        return np.c_[tuple(b.predict(d, iteration_range=(0, it)) for b, it in self._b)]

    def __getstate__(self):
        return {k: v for k, v in self.__dict__.items() if k != '_b'}


class LSTM:
    def __init__(self, hidden=32, epochs=60, lr=2e-3, batch=512, patience=8, seeds=1, device='cpu', **_):
        self.hp = dict(hidden=hidden, epochs=epochs, lr=lr, batch=batch, patience=patience, seeds=seeds, device=device)

    def _net(self, nf, ng):
        import torch, torch.nn as nn
        h = self.hp['hidden']

        class Net(nn.Module):
            def __init__(self):
                super().__init__()
                self.lstm = nn.LSTM(nf, h, batch_first=True)
                self.head = nn.Sequential(nn.Linear(h + ng, h), nn.ReLU(), nn.Dropout(0.2), nn.Linear(h, 2))
                nn.init.zeros_(self.head[-1].weight); nn.init.zeros_(self.head[-1].bias)       # 起点=不修正

            def forward(self, x, z):
                return self.head(torch.cat([self.lstm(x)[0][:, -1], z], 1))
        return Net()

    def fit(self, X, Z, Y, okt, wt, va=None):
        import torch
        dv = self.hp['device']; nf = X.shape[2]
        self.sx, self.sz = _Scale().fit(X.reshape(-1, nf)), _Scale().fit(Z)
        T = lambda x: torch.tensor(np.asarray(x, np.float32), device=dv)
        pack = lambda X, Z, Y, okt, wt: (T(self.sx(X)), T(self.sz(Z)), T(np.clip(Y, -8, 8)), T(np.c_[np.ones(len(okt)), okt]), T(wt))
        tr = pack(X, Z, Y, okt, wt); v = pack(*va) if va is not None else None
        loss = lambda o, y, m, w: (torch.nn.functional.smooth_l1_loss(o, y, reduction='none', beta=0.3) * m * w[:, None]).sum() / (m * w[:, None]).sum().clamp_min(1e-6)
        self.states = []
        for sd in range(self.hp['seeds']):
            torch.manual_seed(sd); net = self._net(nf, Z.shape[1]).to(dv)
            opt = torch.optim.AdamW(net.parameters(), self.hp['lr'], weight_decay=1e-3); best, bad = None, 0
            for ep in range(self.hp['epochs']):
                net.train(); pm = torch.randperm(len(X), device=dv)
                for k in range(0, len(X), self.hp['batch']):
                    i = pm[k:k + self.hp['batch']]
                    opt.zero_grad(); L = loss(net(tr[0][i], tr[1][i]), tr[2][i], tr[3][i], tr[4][i]); L.backward()
                    torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0); opt.step()
                if v is not None:
                    net.eval()
                    with torch.no_grad():
                        lv = float(loss(net(v[0], v[1]), v[2], v[3], v[4]))
                    if best is None or lv < best[0] - 1e-5:
                        best, bad = (lv, {k: x.detach().cpu().clone() for k, x in net.state_dict().items()}), 0
                    else:
                        bad += 1
                        if bad >= self.hp['patience']:
                            break
            self.states.append({k: x.numpy() for k, x in (best[1] if best else {k: x.detach().cpu() for k, x in net.state_dict().items()}).items()})
        self.shape = (nf, Z.shape[1])
        return self

    def predict(self, X, Z):
        import torch
        out = 0
        if not hasattr(self, '_n'):
            self._n = []
            for s in self.states:
                net = self._net(*self.shape); net.load_state_dict({k: torch.tensor(x) for k, x in s.items()}); self._n.append(net.eval())
        with torch.no_grad():
            x, z = torch.tensor(self.sx(X)), torch.tensor(self.sz(Z))
            for net in self._n:
                out = out + net(x, z).numpy()
        return np.asarray(out, float) / len(self._n)

    def __getstate__(self):
        return {k: v for k, v in self.__dict__.items() if k != '_n'}


MODELS = dict(ridge=Ridge, xgb=XGB, lstm=LSTM)


class Residual:
    def __init__(self, kind='none', hp=None, seed=0):
        self.kind, self.hp, self.seed, self.alpha, self.model, self.gate = kind, hp or {}, seed, np.zeros(2), None, []

    def fit(self, cs, mech, X, Z, extra=None):
        """extra: 模拟样本 (cs, mech, X, Z, 权重)，只参与训练，不参与早停和收缩门。"""
        self.alpha = np.zeros(2)
        ws = sorted(set(cs.well))
        if self.kind == 'none' or len(cs) < 50 or len(ws) < MIN_WELLS:
            return self
        Y, okt = targets(cs, mech); wt = np.minimum(cs.delta / 30.0, 2.0)
        np.random.RandomState(self.seed).shuffle(ws)
        va = cs.in_wells(set(ws[:max(1, round(0.2 * len(ws)))])); tr = ~va
        Xt, Zt, Yt, ot, wtt = X[tr], Z[tr], Y[tr], okt[tr], wt[tr]
        if extra is not None and len(extra[0]):
            ce, me, Xe, Ze, we = extra; Ye, oe = targets(ce, me)
            ok = np.isfinite(Ye).all(1) & (np.abs(Ye[:, 0]) < 20) & ((np.abs(Ye[:, 1]) < 20) | ~oe)
            Xt, Zt, Yt, ot = np.concatenate([Xt, Xe[ok]]), np.concatenate([Zt, Ze[ok]]), np.concatenate([Yt, Ye[ok]]), np.concatenate([ot, oe[ok]])
            wtt = np.concatenate([wtt, we * np.minimum(ce.delta[ok] / 30.0, 2.0)])
        self.model = MODELS[self.kind](**self.hp).fit(Xt, Zt, Yt, ot, wtt, (X[va], Z[va], Y[va], okt[va], wt[va]))
        r = self.model.predict(X[va], Z[va]); cv = cs.take(va); mv = {k: v[va] for k, v in mech.items()}
        u, inv = np.unique(cv.well, return_inverse=True); self.gate = []

        def ev(al):
            i, az = apply_res(cv, mv, r, al); H = hits(cv, i, az)
            return H
        for pl in (0, 1):                                              # 井斜、方位分别设门；方位只看参与方位统计的样本
            use = np.ones(len(cv), bool) if pl == 0 else cv.inc_t >= 3
            if use.sum() < 30:
                continue
            base = ev((0., 0.))[1 + pl][use].astype(float); best = (0.0, 0.0)
            for al in ALPHAS[1:]:
                h = ev((al, 0.) if pl == 0 else (0., al))[1 + pl][use].astype(float); d = h - base
                pw = np.bincount(inv[use], d, minlength=len(u)); good, bad_ = int((pw > 0).sum()), int((pw < 0).sum())
                self.gate.append((pl, al, float(d.mean()), good, bad_))
                if d.mean() >= MIN_GAIN and bad_ <= good and d.mean() > best[1] + 1e-9:
                    best = (al, float(d.mean()))
            self.alpha[pl] = best[0]
        return self

    def predict(self, cs, mech, X, Z):
        if self.model is None or not np.any(self.alpha) or len(cs) == 0:
            return mech['inc'], mech['azi']
        return apply_res(cs, mech, self.model.predict(X, Z), self.alpha)
