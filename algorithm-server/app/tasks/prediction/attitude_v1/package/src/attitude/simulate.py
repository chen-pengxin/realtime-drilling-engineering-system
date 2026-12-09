"""模拟井（半合成）：以训练井为模板，用工具面公式闭环模拟"司钻按设计纠偏"的滑动/复合钻进，生成带真值模式和工具面的孪生井，用于扩充残差模型的训练样本。

每个孪生井
  1. 目标轨迹 = 模板井实钻轨迹（平滑后）；每根单根（约 9.6 m）按 toolface.advice 求到达前方 look 米目标所需的工具面和滑动比例；
  2. 需要的滑动比例 < 0.15 时全程复合，否则先滑动后复合；执行时工具面带摆动误差、造斜能力带随井深缓变的乘性误差、复合趋势带缓变误差；
  3. 按最小曲率逐段推进，在模板井的真实测深处取测站，并加测斜噪声；钻具、地层、钻井参数沿用模板井。
参数（造斜能力 ks、复合趋势 kr）只由**训练井**估计；误差幅度是假设值，可用 hp 覆盖。

边界（必须遵守）
  * 模拟井名以 SIM_ 开头，只进残差训练，不进拟合 HMM/机理/超参数，不进任何评估（run_cv 有断言）。
  * 它是假设的产物，不是现场数据：不能计入测试样本数，不能用于验收，报告里必须注明。
  * 残差模型的早停和收缩门只看真实井，模拟样本没有帮助时 α 会自动归零。
自检：python3 -m attitude.simulate        # 真实井与模拟井的统计量、基线命中率对照；差得多就不该用
"""
import argparse
import numpy as np
from . import geom as G, toolface as TF, data as D

HP = dict(twins=2, weight=0.3, tf_sd=15.0, ks_sd=0.25, kr_sd=0.25, corr=60.0, noise_i=0.08, noise_a=0.4, look=30.0, stand=9.6, min_ratio=0.15, max_cases=20000)


def well_params(w):
    """(ks, kr_b, kr_t)：造斜能力取井斜>3° 区间曲率的 90% 分位；复合趋势取低曲率区间的中位数。"""
    _, K = TF.effective_tf(w)
    m = np.isfinite(K) & (w.gap >= 5) & (w.gap <= 40) & (w.inc >= 3)
    if m.sum() < 15:
        return None
    ks = float(np.clip(np.percentile(K[m], 90), 1.5, 10.0)); lo = m & (K <= np.percentile(K[m], 40))
    return ks, float(np.clip(np.median(w.kb[lo]), -1, 1)), float(np.clip(np.median(w.kt[lo]), -1, 1))


def _step(inc, azi, kb, kt, ds):
    i, a = G.arc_step(inc, azi, kb, kt, ds)
    return float(i), float(a)


def twin(w, seed, hp=None):
    """返回 w 的一口模拟孪生井（Well，src 加 'sim'），没有足够数据时返回 None。"""
    hp = dict(HP, **(hp or {})); par = well_params(w)
    if par is None or len(w.md) < 12:
        return None
    r = np.random.RandomState(seed); ks0, krb0, krt0 = par; ks0 *= float(np.exp(r.normal(0, 0.15)))
    s0 = int(np.argmax(w.inc >= 0)); md0, mdN = w.md[s0], w.md[-1]
    # 平滑后的目标轨迹（单位切向量插值）
    v = np.array([D.S.vec(a, b) for a, b in zip(w.inc, w.azi)])
    vs = v.copy()
    for k in range(1, len(v) - 1):
        q = v[k - 1] + 2 * v[k] + v[k + 1]; vs[k] = q / np.linalg.norm(q)

    def target(m):
        m = min(max(m, md0), mdN); j = min(max(int(np.searchsorted(w.md, m, side='right') - 1), 0), len(w.md) - 2)
        t = (m - w.md[j]) / max(w.md[j + 1] - w.md[j], 1e-9); return D.S.unvec(D.S.slerp(vs[j], vs[j + 1], t))
    inc, azi = float(w.inc[s0]), float(w.azi[s0]); m = md0; segs, st = [], [(md0, inc, azi)]; nxt = s0 + 1
    e_k = e_b = e_t = 0.0; rho = np.exp(-hp['stand'] / hp['corr']); sq = np.sqrt(1 - rho ** 2)
    while m < mdN - 1e-6:
        L = min(hp['stand'] * float(r.uniform(0.9, 1.05)), mdN - m)
        e_k, e_b, e_t = rho * e_k + sq * r.normal(0, hp['ks_sd']), rho * e_b + sq * r.normal(0, hp['kr_sd']), rho * e_t + sq * r.normal(0, hp['kr_sd'])
        ti, ta = target(m + hp['look']); ad = TF.advice(inc, azi, ti, ta, hp['look'], ks0, krb0, krt0)
        f = ad['slide_ratio'] if ad['slide_ratio'] >= hp['min_ratio'] else 0.0
        tf = (ad['toolface'] + r.normal(0, hp['tf_sd'])) % 360; ks = ks0 * float(np.clip(1 + e_k, 0.3, 1.8)); Ls = f * L
        for kind, a, b in (('slide', m, m + Ls), ('rotary', m + Ls, m + L)):
            if b - a < 0.05:
                continue
            segs.append((a, b, kind, tf if kind == 'slide' else np.nan)); x = a
            while x < b - 1e-9:                                        # 推进；遇到测站测深处停一下取值
                stop = min(b, x + 2.0)
                if nxt < len(w.md) and x < w.md[nxt] <= stop:
                    stop = w.md[nxt]
                if kind == 'slide':
                    t = np.radians(tf + r.normal(0, 5)); kb, kt = ks * np.cos(t), ks * np.sin(t)
                else:
                    kb, kt = krb0 + e_b, krt0 + e_t
                inc, azi = _step(inc, azi, kb, kt, stop - x); x = stop
                if nxt < len(w.md) and abs(x - w.md[nxt]) < 1e-9:
                    st.append((x, inc, azi)); nxt += 1
        m += L
    S_ = np.array(st); ni = np.maximum(S_[:, 1] + r.normal(0, hp['noise_i'], len(S_)), 0.0)
    na = (S_[:, 2] + r.normal(0, hp['noise_a'], len(S_)) / np.maximum(np.sin(np.radians(S_[:, 1])) / np.sin(np.radians(30)), 0.35).clip(None, 1.0)) % 360
    t = D.Well(f'SIM_{w.name}_{seed}', S_[:, 0], ni, na, runs=w.runs, comps=w.comps, segs=[], logs=w.logs, daily=w.daily, tops=w.tops, bend=w.bend, src=w.src + 'sim', plan=w.plan)
    t.true_segs, t.true_md = segs, S_                                  # 真值，仅供检查
    return t


def make(wells, hp=None, seed=0):
    """训练井列表 → 模拟井 dict。"""
    hp = dict(HP, **(hp or {})); out = {}
    for j, w in enumerate(sorted(wells, key=lambda x: x.name)):
        for k in range(int(hp['twins'])):
            t = twin(w, seed * 1000003 + j * 101 + k, hp)
            if t is not None and len(t.md) > D.MIN_KNOWN + 2:
                out[t.name] = t
    return out


def cases(kind, wells, hp=None, seed=0):
    """按同一测试台规则取样；样本过多时随机抽取。"""
    hp = dict(HP, **(hp or {})); cs = D.build_T1(wells) if kind == 'T1' else D.build_T2(wells)
    if len(cs) > hp['max_cases']:
        cs = cs.take(np.sort(np.random.RandomState(seed).choice(len(cs), int(hp['max_cases']), replace=False)))
    return cs


def check(hp=None, block2=True):
    """真实开发井 vs 模拟井：曲率分布、曲率自相关、基线命中率。只用开发井。"""
    from .extrapolate import Extrapolator, hits
    W = D.load_wells64(); dv = D.split()['dev_wells']; groups = {'李字头': [W[w] for w in dv if w in W]}
    if block2:
        o = D.load_oldbatch(); groups['煤岩气'] = [o[w] for w in D.split_block2(o)['dev_wells'] if np.nanmedian(o[w].gap) < 12]
    for g, ws in groups.items():
        sim = make(ws, hp); real = {w.name: w for w in ws}
        for nm, D_ in (('真实', real), ('模拟', sim)):
            K, ac, pair = [], [], []
            for w in D_.values():
                k = w.kb[(w.gap >= 5) & (w.gap <= 40) & np.isfinite(w.kb)]; K += list(np.abs(k))
                if len(k) > 20 and k.std() > 0:
                    ac.append(np.corrcoef(k[1:], k[:-1])[0, 1])
            c = D.build_T1(D_); h = {}
            for n in ('hold', 'rate'):
                o_ = Extrapolator(n).predict(c); h[n] = float(hits(c, o_[0], o_[1])[0].mean()) if len(c) else float('nan')
            print(f"{g} {nm}: 井 {len(D_)}，T1 样本 {len(c)}，|kb| p50/p90 {np.percentile(K,50):.2f}/{np.percentile(K,90):.2f} °/30m，kb 自相关 {np.mean(ac):.2f}，T1 命中 hold {100*h['hold']:.1f}% rate {100*h['rate']:.1f}%")
    print('判断：hold/rate 命中率、自相关与真实差得明显（例如 >8 个百分点或 >0.2）时，先调 HP 里的误差幅度再用；不要为了对齐封存井去调。')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--hp', default='{}'); a = ap.parse_args()
    import json
    check(json.loads(a.hp))
