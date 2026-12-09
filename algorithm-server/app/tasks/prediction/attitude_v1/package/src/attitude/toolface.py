"""工具面的几何公式（重力工具面，0=高边，顺时针；°）。
  正算 forward(I1,A1,TF,DLS,L) → (I2,A2)：已知工具面和造斜率，求终点姿态
  反算 inverse(I1,A1,I2,A2)   → (TF, 狗腿角)：已知两测站姿态，求"等效工具面"
  advice(...)：要到达目标姿态所需的工具面和滑动比例（技术要求 3.1(2) 的导向建议）

两点必须分清
  1. 反算得到的是两测站之间全部因素（工具面、复合趋势、地层、测斜误差）合成的**等效方向**，不是 MWD 工具面实测值；区间里滑动和复合混钻时两者会差很多。
  2. 反算需要终点姿态。对已钻区间可以用（因果）；对要预测的区间用它等于拿答案算答案，是泄漏。本项目只在已到达测站的区间上反算，
     向前只做"沿用最近滑动段等效工具面"的持续性假设（ModeProvider.tf_from_survey）。
反扭角公式 θ=ΣT·L/(G·J) 需要装置角摆放值、螺杆扭矩（压差）和钻柱结构；班报表装置角栏全空，无法使用，故不实现。
"""
import numpy as np
from . import geom as G


def forward(I1, A1, TF, DLS, L):
    r = np.radians; b = r(DLS * L / 30.0)
    I2 = np.arccos(np.clip(np.cos(r(I1)) * np.cos(b) - np.sin(r(I1)) * np.sin(b) * np.cos(r(TF)), -1, 1))
    dA = np.arctan2(np.sin(b) * np.sin(r(TF)), np.sin(r(I1)) * np.cos(b) + np.cos(r(I1)) * np.sin(b) * np.cos(r(TF)))
    return np.degrees(I2), (np.asarray(A1) + np.degrees(dA)) % 360


def inverse(I1, A1, I2, A2):
    r = np.radians; d = r(G.wrap(np.asarray(A2) - A1))
    y = np.sin(r(I2)) * np.sin(d)
    x = np.cos(r(I1)) * np.sin(r(I2)) * np.cos(d) - np.sin(r(I1)) * np.cos(r(I2))
    b = np.arctan2(np.hypot(x, y), np.cos(r(I1)) * np.cos(r(I2)) + np.sin(r(I1)) * np.sin(r(I2)) * np.cos(d))
    return np.degrees(np.arctan2(y, x)) % 360, np.degrees(b)


def effective_tf(w):
    """每个测站区间的等效工具面和造斜率 (TF[n], K[n] °/30 m)；下标 i 对应 i-1→i。"""
    n = len(w.md); tf, K = np.full(n, np.nan), np.full(n, np.nan)
    if n > 1:
        t, b = inverse(w.inc[:-1], w.azi[:-1], w.inc[1:], w.azi[1:])
        tf[1:], K[1:] = t, b / np.diff(w.md) * 30.0
    return tf, K


def advice(I1, A1, I2, A2, L, ks, kr_b=0.0, kr_t=0.0):
    """从 (I1,A1) 用 L 米到达 (I2,A2)：所需总曲率扣除复合趋势后，由滑动承担。返回 dict(toolface, dls_required, slide_ratio, feasible)。
    ks 滑动造斜能力、kr_* 复合趋势（°/30 m，取在线标定值）。滑动比例 f 由 |k_need-(1-f)·kr| = f·ks 求最小正根。"""
    tf, b = inverse(I1, A1, I2, A2); K = float(b) / L * 30.0
    kb, kt = K * np.cos(np.radians(float(tf))), K * np.sin(np.radians(float(tf)))
    f = np.linspace(0, 1, 1001); need = np.hypot(kb - (1 - f) * kr_b, kt - (1 - f) * kr_t)
    ok = np.where(need <= f * ks + 1e-9)[0]
    i = ok[0] if len(ok) else 1000
    return dict(toolface=float(np.degrees(np.arctan2(kt - (1 - f[i]) * kr_t, kb - (1 - f[i]) * kr_b)) % 360), dls_required=K, slide_ratio=float(f[i]), feasible=bool(len(ok)))
