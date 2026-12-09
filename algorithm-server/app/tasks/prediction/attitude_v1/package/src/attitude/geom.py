"""井眼几何（批量 numpy）。角度单位 °，曲率单位 °/30 m。
曲率向量在井眼横截面内分解为 kb（指向高边，增斜为正）和 kt（指向高边右侧，增方位为正）；工具面 TF（重力，0=高边，顺时针）下 kb=K·cosTF, kt=K·sinTF。"""
import numpy as np

SIN3 = float(np.sin(np.radians(3.0)))


def wrap(d):
    return (np.asarray(d) + 180.0) % 360.0 - 180.0


def arc_step(inc, azi, kb, kt, ds):
    """沿恒定曲率向量的圆弧前进 ds（最小曲率法的正解）。返回新的 (inc, azi)。参数可为标量或同形数组。"""
    i, a = np.radians(inc), np.radians(azi)
    si, ci, sa, ca = np.sin(i), np.cos(i), np.sin(a), np.cos(a)
    t = np.stack([si * ca, si * sa, ci])
    hs = np.stack([ci * ca, ci * sa, -si])
    rt = np.stack([-sa, ca, np.zeros_like(sa)])
    k = np.hypot(kb, kt)
    ang = np.radians(k * ds / 30.0)
    kk = np.where(k > 1e-12, k, 1.0)
    n = (kb * hs + kt * rt) / kk
    v = np.cos(ang) * t + np.sin(ang) * n
    inc2 = np.degrees(np.arctan2(np.hypot(v[0], v[1]), v[2]))
    azi2 = np.degrees(np.arctan2(v[1], v[0])) % 360.0
    return inc2, np.where(np.hypot(v[0], v[1]) > 1e-9, azi2, azi)


def interval_curv(md, inc, azi):
    """相邻测站间的平均曲率 (kb, kt)；下标 i 对应 i-1→i，第 0 个为 nan。"""
    md, inc, azi = map(np.asarray, (md, inc, azi))
    kb, kt = np.full(len(md), np.nan), np.full(len(md), np.nan)
    ds = np.diff(md)
    kb[1:] = np.diff(inc) / ds * 30.0
    kt[1:] = wrap(np.diff(azi)) * np.sin(np.radians(0.5 * (inc[1:] + inc[:-1]))) / ds * 30.0
    return kb, kt


def tvd(md, inc, azi):
    """最小曲率法垂深（井口取第一站测深）。"""
    md, i, a = np.asarray(md, float), np.radians(inc), np.radians(azi)
    z = np.empty(len(md)); z[0] = md[0]
    c = np.cos(np.diff(i)) - np.sin(i[:-1]) * np.sin(i[1:]) * (1 - np.cos(np.diff(a)))
    b = np.arccos(np.clip(c, -1, 1))
    rf = np.where(b > 1e-7, 2 / np.where(b > 1e-7, b, 1) * np.tan(b / 2), 1.0)
    z[1:] = z[0] + np.cumsum(np.diff(md) / 2 * (np.cos(i[:-1]) + np.cos(i[1:])) * rf)
    return z
