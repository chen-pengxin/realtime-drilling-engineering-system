"""随钻单点预测接口（与回放评估同一代码路径）和时效测试（技术要求 3.2-5：单点<=0.1 s，i5 级 CPU）。

  from attitude.predict_api import Online
  o = Online('outputs/attitude/models/att_v1/model.pkl')
  o.prepare(runs, comps, bend)           # 下钻前调用一次：预计算该 BHA 的力学表（有限元约 30 ms/工况，不能放在随钻调用里）
  o.predict(stations=[(md,inc,azi),...], D_bit=钻头深度, horizons=(0,9,28), L0=传感器偏距,
            segs=[(md_from,md_to,'slide'|'rotary',工具面或nan),...], ops=[(md,wob,rpm,flow),...], daily=[(md,wob,rpm,flow),...],
            runs=[dict(id=,a=起深,b=止深,hole=,motor_od=,n_stab=,stab_od=,stab_pos=),...], comps={id:[组件,...]}, tops=[(设计底垂深,层名)], bend=1.25,
            plan=[(md,inc,网格方位,垂深,北,东,狗腿度),...] 或 plan.Plan（设计轨道，~des 模型用；可选 plan_tgt_md=靶点测深）)
返回 {h: dict(inc, azi, sd_inc, sd_azi, azi_reliable, delta, hit_prob_inc)}。只允许传入已到达的测站（md+L0<=D），否则报错。
时效: python3 -m attitude.predict_api --model ../outputs/attitude/models/att_v1/model.pkl --n 300
"""
import argparse, math, time
import numpy as np
from . import data as D, pipeline as P
from .plan import Plan
from .mech_term import INC_BIN


def _runs(runs, L0):
    d = dict(motor_od=np.nan, n_stab=0.0, stab_od=np.nan, stab_pos=np.nan, a=0.0, b=1e9, L0=L0)
    return [dict(d, **r) for r in runs or []]


class Online:
    def __init__(self, path):
        self.m = P.AttitudeModel.load(path)

    def prepare(self, runs, comps, bend=None, wob=range(20, 161, 10), inc=range(0, 95, int(INC_BIN))):
        """预计算力学表。未用力学项的模型直接返回。返回 (组合数, 秒)。"""
        pr = self.m.stack.prior
        if not self.m.stack.uk:
            return 0, 0.0
        t = time.perf_counter(); n = 0
        for r in _runs(runs, 10.0):
            w = D.Well('prep', [0., 1., 2.], [0., 0., 0.], [0., 0., 0.], runs=[dict(r, a=0.0, b=1e9)], comps=comps, bend=bend)
            for wb in wob:
                for ic in inc:
                    pr.table.get(w, 1.0, ic, float(wb), pr.og); n += 1
        pr.table.save()
        return n, time.perf_counter() - t

    def predict(self, stations, D_bit, horizons=(0, 9, 28), L0=10.0, segs=(), ops=(), daily=(), runs=None, comps=None, tops=(), bend=None, name='online', plan=None, plan_tgt_md=None):
        st = sorted(stations)
        if len(st) < D.MIN_KNOWN:
            raise ValueError(f'至少需要 {D.MIN_KNOWN} 个已知测站')
        if any(s[0] + L0 > D_bit + 1e-6 for s in st):
            raise ValueError('含尚未到达的测站（md+L0>D），违反因果规则')
        arr = lambda x: np.array(sorted(map(tuple, x)), float).reshape(-1, 4)
        w = D.Well(name, *zip(*st), runs=_runs(runs, L0), comps=comps, segs=[(a, min(b, D_bit), m, t) for a, b, m, t in segs if a < D_bit],
                   logs=arr(ops), daily=arr(daily), tops=sorted(tops), bend=bend,
                   plan=plan if plan is None or isinstance(plan, Plan) else Plan(plan, plan_tgt_md))
        cs = D._mk({name: w}, [dict(well=name, D=D_bit, h=h, L0=L0, l=len(st) - 1, inc_t=np.nan, azi_t=np.nan, tol_i=.5 if h < 20 else 1., tol_a=2. if h < 20 else 3.) for h in horizons])
        o = self.m.predict(cs)
        out = {}
        for j, h in enumerate(horizons):
            sd = float(o['sd_inc'][j]); tol = cs.tol_i[j]
            out[h] = dict(inc=float(o['inc'][j]), azi=float(o['azi'][j]), sd_inc=sd, sd_azi=float(o['sd_azi'][j]), azi_reliable=bool(o['inc'][j] >= 3), delta=float(cs.delta[j]),
                          hit_prob_inc=math.erf(tol / (sd * math.sqrt(2))) if np.isfinite(sd) and sd > 0 else None)
        return out


def replay_args(w, l, D_bit):
    """从回放井取出签发时刻可见的输入（测试和时效用）。"""
    m = w.md[l]
    return dict(stations=list(zip(w.md[:l + 1], w.inc[:l + 1], w.azi[:l + 1])), D_bit=D_bit, segs=w.segs, ops=w.logs[w.logs[:, 0] <= m].tolist(), daily=w.daily[w.daily[:, 0] <= m].tolist(),
                runs=w.runs, comps=w.comps, tops=w.tops, bend=w.bend, plan=w.plan)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--model', required=True); ap.add_argument('--n', type=int, default=300); ap.add_argument('--wells', type=int, default=2); a = ap.parse_args()
    o = Online(a.model); W = D.load_wells64(); names = [w for w in sorted(W) if W[w].runs][:a.wells]; r = np.random.RandomState(0); K = []
    for _ in range(a.n):
        w = W[names[r.randint(len(names))]]; l = r.randint(D.MIN_KNOWN, len(w.md) - 1); K.append(replay_args(w, l, w.md[l] + 12))
    t = time.perf_counter()
    for kw in K:                                                  # 预热：力学表（相当于下钻前 prepare；每趟 BHA 全工况约 285 组，数十秒）
        o.predict(L0=10.0, **kw)
    print(f'预热（含力学有限元）{time.perf_counter() - t:.1f}s'); T = []
    for kw in K:
        t = time.perf_counter(); o.predict(L0=10.0, **kw); T.append(time.perf_counter() - t)
    T = 1000 * np.sort(T)
    print(f'n={len(T)} 一次调用(3 个预测点) ms: p50={T[len(T)//2]:.1f} p95={T[int(.95*len(T))]:.1f} max={T[-1]:.1f}  要求<=100 ms')
