"""四模块组装。配置名 = 机理部分[+残差]，例如 kf、kf_mode、kf_mech、full、full+xgb。

机理部分        ③延拓   ④模式   ①机理  地层
  hold/rate/damped/adaptive   对照基线（不含①④）
  prop            原 propagation.py：按标签在线标定（无标签时等同自适应趋势）
  kf              kf      -       -      -
  kf_mode         kf      HMM/标签 -      -
  kf_mech         kf      HMM/标签 K_s,K_r -
  kf_form         kf      HMM/标签 -      设计分层
  full            kf      HMM/标签 K_s,K_r 设计分层
  kf_mode_tf / full_tf  同 kf_mode / full，另用测斜反算的等效工具面补滑动段（只对有模式标签的井起作用）
  kf_hmm / full_hmm   同上，但故意不看标签，只用 HMM（检验④在无标签井上的价值）
残差：+ridge / +xgb / +lstm（不写=不用）；后缀 ~tf 加等效工具面特征，~sim 加模拟井训练样本，~tfsim 两者都加，如 kf_hmm+xgb~tfsim；
      ~des 加设计轨道特征（钻前资料，plan.py），可与前两者组合，如 kf+xgb~des、kf+xgb~tfdes
"""
import pickle
import numpy as np
from .mode_id import ModeHMM, ModeProvider
from .mech_term import MechTable, MechPrior
from .extrapolate import Extrapolator, N_SUB
from .residual import Residual, features

CFG = {  # 名称: (延拓, 用模式, 用力学, 用地层, 用标签)
    'hold': ('hold', 0, 0, 0, 0), 'rate': ('rate', 0, 0, 0, 0), 'damped': ('damped', 0, 0, 0, 0), 'adaptive': ('adaptive', 0, 0, 0, 0), 'prop': ('prop', 0, 0, 0, 1),
    'kf': ('kf', 0, 0, 0, 0), 'kf_mode': ('kf', 1, 0, 0, 1), 'kf_mech': ('kf', 1, 1, 0, 1), 'kf_form': ('kf', 1, 0, 1, 1), 'full': ('kf', 1, 1, 1, 1),
    'kf_mode_tf': ('kf', 1, 0, 0, 1), 'full_tf': ('kf', 1, 1, 1, 1), 'kf_hmm': ('kf', 1, 0, 0, 0), 'full_hmm': ('kf', 1, 1, 1, 0),
}
ALL = ['hold', 'rate', 'damped', 'adaptive', 'prop', 'kf', 'kf_mode', 'kf_mech', 'kf_form', 'full', 'prop+ridge', 'prop+xgb', 'prop+lstm', 'kf+ridge', 'kf+xgb', 'kf+lstm', 'full+ridge', 'full+xgb', 'full+lstm']
_TABLE, _HMM, _STACK = {}, {}, {}          # 进程内缓存：同一训练井集合的 HMM / 机理部分在各配置间复用


def fit_hmm(wells, iters):
    k = (tuple(id(w) for w in wells), iters)
    if k not in _HMM:
        _HMM[k] = ModeHMM().fit(wells, iters=iters)
    return _HMM[k]


def fit_stack(name, cs, quick, prm, sel=None):
    k = (id(sel), name, quick, str(prm), tuple(id(cs.wells[w]) for w in sorted(set(cs.well))), len(cs), float(cs.D.sum()), float(cs.h.sum()))
    if k not in _STACK:
        _STACK[k] = MechStack(name, quick, prm).fit(cs, sel)
    return _STACK[k]


def table(prm=None):
    k = tuple(sorted((prm or {}).items()))
    if k not in _TABLE:
        _TABLE[k] = MechTable(prm)
    return _TABLE[k]


class MechStack:
    """③+④+①：在训练井上拟合 HMM、机理先验、延拓超参数。"""

    def __init__(self, name, quick=False, mech_prm=None):
        self.name, self.quick, self.mech_prm = name, quick, mech_prm
        self.ex_name, self.um, self.uk, self.uf, self.ul = CFG[name]

    def fit(self, cs, sel=None):
        """sel: 另一组样本（T3 用 64 口开发井的 T2 样本）。给出时 HMM 和延拓超参数在 sel 上选，机理先验仍在 cs 的井上拟合。"""
        get = lambda c: [c.wells[w] for w in sorted(set(c.well))]
        wells, src = get(cs), cs if sel is None else sel
        hmm = fit_hmm(get(src), 2 if self.quick else 15) if self.um else ModeHMM()
        self.mode = ModeProvider(hmm, use_labels=bool(self.ul), enabled=bool(self.um), tf_from_survey=self.name.endswith('_tf'))
        self.prior = MechPrior(bool(self.uk), bool(self.uf), table(self.mech_prm) if self.uk else None)
        if self.um:
            self.prior.fit(wells, self.mode)
        else:
            self.prior._done()
        self.ex = Extrapolator(self.ex_name, self.mode if self.um else None, self.prior if self.um else None).fit(src, quick=self.quick)
        if self.ex_name == 'prop':
            self.ex.fit_prop(wells, bool(self.ul))
        return self

    def predict(self, cs, scenario='continue'):
        return self.ex.predict(cs, scenario, full=True)


class AttitudeModel:
    def __init__(self, name, hp=None, quick=False, mech_prm=None, inner=3):
        m, _, r = name.partition('+')
        r, _, fl = r.partition('~')
        self.use_tf, self.use_sim, self.use_des = 'tf' in fl, 'sim' in fl, 'des' in fl
        self.name, self.mech_name, self.res_kind, self.hp, self.quick, self.mech_prm, self.inner = name, m, r or 'none', hp or {}, quick, mech_prm, inner

    def fit(self, cs, sel=None):
        """cs 只含训练井的样本；sel 见 MechStack.fit。残差在井级折外机理预测上训练。"""
        self.wells_tr = sorted(set(cs.well))
        self.stack = fit_stack(self.mech_name, cs, self.quick, self.mech_prm, sel)
        self.forms = sorted({n for w in self.wells_tr for _, n in cs.wells[w].tops})
        self.res = Residual(self.res_kind, self.hp)
        if self.res_kind != 'none':
            ws = list(self.wells_tr); np.random.RandomState(1).shuffle(ws); k = min(self.inner, len(ws))
            parts = []
            if k >= 2:
                for f in range(k):
                    out = set(ws[f::k])
                    st = fit_stack(self.mech_name, cs.take(~cs.in_wells(out)), self.quick, self.mech_prm, sel)
                    c = cs.take(cs.in_wells(out))
                    if len(c):
                        m = st.predict(c); parts.append((c, m, *features(c, m, st, self.forms, self.use_tf, self.use_des)))
            else:
                m = self.stack.predict(cs); parts.append((cs, m, *features(cs, m, self.stack, self.forms, self.use_tf, self.use_des)))
            idx = [np.where(cs.in_wells(set(p[0].well)))[0] for p in parts]
            mech = {key: np.concatenate([p[1][key] for p in parts]) for key in parts[0][1]}
            self.res.fit(cs.take(np.concatenate(idx)), mech, np.concatenate([p[2] for p in parts]), np.concatenate([p[3] for p in parts]), self._sim(cs))
        return self

    def _sim(self, cs):
        """模拟样本：模板只用本折训练井；机理预测用完整 stack（模拟井不参与 stack 拟合）。"""
        if not self.use_sim:
            return None
        from . import simulate as SM
        hp = {k[4:]: v for k, v in self.hp.items() if k.startswith('sim_')}; H = dict(SM.HP, **hp)
        W = SM.make([cs.wells[w] for w in self.wells_tr], hp)
        c = SM.cases(cs.kind, W, hp)
        self.sim_info = dict(wells=len(W), cases=len(c), weight=H['weight'])
        if len(c) == 0:
            return None
        m = self.stack.predict(c)
        return (c, m, *features(c, m, self.stack, self.forms, self.use_tf, self.use_des), H['weight'])

    def predict(self, cs, scenario='continue'):
        """返回 dict(inc, azi, sd_inc, sd_azi, inc_mech, azi_mech)。"""
        m = self.stack.predict(cs, scenario)
        inc, azi = m['inc'], m['azi']
        if self.res.model is not None and np.any(self.res.alpha):
            inc, azi = self.res.predict(cs, m, *features(cs, m, self.stack, self.forms, self.use_tf, getattr(self, 'use_des', False)))      # 旧模型文件无 use_des
        return dict(inc=inc, azi=azi, sd_inc=m['sd'][:, 0], sd_azi=m['sd'][:, 1], inc_mech=m['inc'], azi_mech=m['azi'])

    def describe(self):
        d = dict(name=self.name, extrapolator=self.stack.ex.cfg, online_cal=self.stack.ex.cal, residual=self.res_kind, tf_feat=self.use_tf, des_feat=getattr(self, 'use_des', False), sim=getattr(self, 'sim_info', None), alpha=[float(x) for x in self.res.alpha], gate=self.res.gate)
        if self.stack.um:
            h = self.stack.mode.hmm
            d['hmm'] = dict(mu=h.mu.round(3).tolist(), var=h.var.round(3).tolist(), L_rotary_m=round(1 / h.a, 1), L_slide_m=round(1 / h.b, 1))
            d['mech'] = self.stack.prior.describe()
        return d

    def save(self, path):
        t = self.stack.prior.table; self.stack.prior.table = None       # 表可由 bha_mech 重算，不入模型文件
        try:
            pickle.dump(self, open(path, 'wb'))
        finally:
            self.stack.prior.table = t

    @staticmethod
    def load(path):
        """只加载自己训练产生的文件（pickle）。"""
        from ....serialization import load_legacy
        m = load_legacy(path)
        if m.stack.uk:
            m.stack.prior.table = table(m.mech_prm)
        return m
