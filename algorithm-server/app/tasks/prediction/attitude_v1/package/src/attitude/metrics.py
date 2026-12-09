"""按技术要求 3.2 口径汇总：两角命中率、按井（或 100 m 井段块）bootstrap 区间、配对增益、分组、默认启用判定。"""
import numpy as np
from .extrapolate import hits
from . import geom as G

SEGS = (('井斜<3', 0, 3), ('3-30', 3, 30), ('30-80', 30, 80), ('>=80', 80, 999))
TARGET = {0: 0.98, 9: 0.98, 28: 0.90}


def h_groups(cs):
    """T1 的 h 是 7.5–11 m 的实际站距，归为 9 m 档。"""
    h = np.where(np.isclose(cs.h, 0), 0, np.where(cs.h > 20, 28, 9))
    return h, sorted(set(h))


def groups_of(cs, block):
    return np.array([f'{w}|{int(d // 100)}' for w, d in zip(cs.well, cs.D)]) if block else np.asarray(cs.well)


def boot(num, grp, n_boot=1000, seed=0):
    """num: 逐样本数值（命中 0/1 或命中差）；按组重采样均值的 95% 区间。"""
    u, inv = np.unique(grp, return_inverse=True)
    s, c = np.bincount(inv, num.astype(float)), np.bincount(inv)
    r = np.random.RandomState(seed).randint(0, len(u), (n_boot, len(u)))
    v = s[r].sum(1) / c[r].sum(1)
    return [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))]


def summarize(cs, pred, base=None, block=False):
    """pred/base: dict(inc, azi)。返回 {h: {...}}。"""
    hg, hs = h_groups(cs); ok, oi, oa = hits(cs, pred['inc'], pred['azi']); grp = groups_of(cs, block); out = {}
    b = hits(cs, base['inc'], base['azi'])[0] if base is not None else None
    for h in hs:
        m = hg == h
        lo_hi = boot(ok[m], grp[m])
        r = dict(n=int(m.sum()), wells=len(set(cs.well[m])), joint=float(ok[m].mean()), ci=lo_hi, inc=float(oi[m].mean()),
                 azi=float(oa[m & (cs.inc_t >= 3)].mean()) if (m & (cs.inc_t >= 3)).any() else None,
                 inc_mae=float(np.nanmean(np.abs(pred['inc'] - cs.inc_t)[m])), target=TARGET[h], passed=bool(ok[m].mean() >= TARGET[h]), passed_ci=bool(lo_hi[0] >= TARGET[h]),
                 refused=float(np.mean(~np.isfinite(pred['inc'][m]))))
        if 'sd_inc' in pred and np.isfinite(pred['sd_inc'][m]).any():        # 不确定度校准：标称 95% 区间的实际覆盖率
            r['cover95_inc'] = float(np.mean(np.abs(pred['inc'] - cs.inc_t)[m] <= 1.96 * np.sqrt(pred['sd_inc'][m] ** 2 + 0.1 ** 2)))
        if b is not None:
            d = ok[m].astype(float) - b[m]; r['gain'] = float(d.mean()); r['gain_ci'] = boot(d, grp[m])
        r['segments'] = {n: [int((m & (cs.inc_t >= a) & (cs.inc_t < z)).sum()), float(ok[m & (cs.inc_t >= a) & (cs.inc_t < z)].mean())]
                         for n, a, z in SEGS if (m & (cs.inc_t >= a) & (cs.inc_t < z)).any()}
        out[int(h)] = r
    return out


def fmt_azi(x):
    return '—' if x is None else f'{100*x:.1f}%'


def md_table(title, res, base_name):
    L = [f'### {title}', '', f'配对增益相对 **{base_name}**；"可启用"= 增益 95% 区间下界 > 0。', '']
    for h in sorted({h for r in res.values() for h in r}):
        L += [f'**h = {h} m**（目标 {100*TARGET[h]:.0f}%）', '', '| 配置 | 样本/井 | 两角命中 | 95% 区间 | 井斜 | 方位 | 井斜 MAE | 增益(百分点) | 可启用 | 达标 |', '|---|---|---|---|---|---|---|---|---|---|']
        for n, rr in res.items():
            if h not in rr:
                continue
            r = rr[h]; g = '—' if 'gain' not in r else f"{100*r['gain']:+.1f} [{100*r['gain_ci'][0]:+.1f}, {100*r['gain_ci'][1]:+.1f}]"
            L.append(f"| {n} | {r['n']}/{r['wells']} | {100*r['joint']:.1f}% | [{100*r['ci'][0]:.1f}, {100*r['ci'][1]:.1f}] | {100*r['inc']:.1f}% | {fmt_azi(r['azi'])} | "
                     f"{r['inc_mae']:.3f}° | {g} | {'—' if 'gain' not in r else ('是' if r['gain_ci'][0] > 0 else '否')} | {'是' if r['passed'] else '否'} |")
        L += ['', '分井段（两角命中 / 样本数）：', '']
        for n, rr in res.items():
            if h in rr:
                L.append(f"- {n}： " + '；'.join(f"{s} {100*v[1]:.1f}% ({v[0]})" for s, v in rr[h]['segments'].items()))
        L.append('')
    return '\n'.join(L)
