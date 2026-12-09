"""底部钻具组合（BHA）二维纵横弯曲静力模型 + 零侧向钻速极限曲率求解（第 2 版，2026-11-25）。

对应 Li 等预印本 §2.1：把三维问题拆成井斜面 P、方位面 Q 两个平面，各平面求钻头侧向力 F 和钻头倾角 A_t，
再用钻头—地层相互作用求"侧向钻速为零"时的井眼曲率（极限造斜率）。

第 2 版依据三篇新文献修改（详见 力学模型说明.md 的"第 2 版改动"）：
  [B85] 白家祉, 林小敏. 纵横弯曲法对钻具组合的二维分析. 石油学报, 1985, 6(3)
  [S91] 苏义脑, 白家祉. 用纵横弯曲法对弯接头—井下动力钻具组合的三维分析. 石油学报, 1991, 12(3)
  [W22] 王舸, 黄文君, 高德利. 滑动钻进造斜率预测与分析. 石油钻采工艺, 2022, 44(2)  ← 预印本所引 "Wang 等(2022)"
1. 上边界改为上切点 T：T 的位置未知，由三个条件确定——T 处钻柱贴井壁（井斜面贴下井壁，方位面按 [W22] λ2=0 取井眼中心）、
   转角等于井眼转角 K·L_T、内弯矩等于 EI·K（[B85] 式 18、M_T=EI/ρ；[S91] 式 2；[W22] 式 3）。第 1 版是在"最上稳定器+20 m"处固支。
2. 稳定器（欠尺寸时）与钻铤一样作为单边接触处理，贴哪一侧由求解决定（[B85] 式 10–12 的 ±e），可脱离；满眼稳定器（间隙≤1 mm）为铰支。
   第 1 版把欠尺寸稳定器固定在下井壁，且接触只增不减。
3. 螺杆按"等效钻铤"处理，抗弯刚度取 [S91] 实验值 LZ165：EI=4.467e6 N·m²，其他外径按 (OD/165 mm)^4 换算（换算是本实现的假设）。
   第 1 版按钢管 OD/ID 计算，ID 用的是接头水眼，刚度约为实验值的 1.6 倍。
4. 工具面分解用 [S91] 式 10–11 的精确式 γ_P=arctan(tanγ·cosΩ)、γ_Q=arctan(tanγ·sinΩ)。
   注：[W22] 式 (10) 印刷为 θsinω（井斜面）/θcosω（方位面），与其图 6"ω=0 指向高边、造斜率最大"矛盾，按 [S91] 取 cos 在井斜面。
5. 弯曲井眼中沿钻具的井斜变化 α(s)=α−K·s 计入横向重力分量和轴向力（[B85] 式 4–9，[W22] 式 5）。
6. 钻头—地层相互作用默认按 [W22] 简化：地层各向同性 I_r=1，钻头各向异性 I_b=0.2，并用折算系数 λ 修正：K_A=λ·K_L（[W22] 式 12，
   λ 一般 0.3–0.9，涪陵 0.45）。λ 只用于滑动模式。I_r≠1 的各向异性形式仍保留（旋转角定义仍是第 1 版的假设）。

坐标与符号（与第 1 版相同）
- s：自钻头向上沿井眼的距离 (m)。y：垂直井眼的侧向位移，正方向=井斜面内的高边（增斜方向）/方位面内的增方位侧。
- 井眼中心线：y_h(s) = +k s²/2（k>0 为增斜曲率）。
- 钻头侧向力 F>0：钻头作用于岩石、指向高边（增斜）。与 [S91] 的 P_α 同号，与 [B85] 的 P_α 反号（[B85] 以降斜为正）。
- 钻头倾角 A_t>0：钻头轴线向高边倾斜（[S91] 式 17 的 A_tP）。
- 单位：长度 m，力 N（对外接口 kN），角度对外为度，曲率对外为 °/30 m。
"""
from dataclasses import dataclass, field
import math
import numpy as np

E_STEEL = 206e9      # Pa
RHO_STEEL = 7850.0   # kg/m3
G = 9.81
EI_LZ165 = 4.467e6   # N·m²，[S91] 实验测定的 LZ165-I 螺杆等效抗弯刚度（4.467e10 N·cm²）
OD_LZ165 = 0.165     # m
FULL_GAUGE_CLEAR = 1.0e-3   # 稳定器半径间隙不超过此值视为满眼（铰支在井眼中心线）
MIN_CONTACT_CLEAR = 0.005   # 非稳定器构件间隙小于此值（钻头等）不作为接触候选点


@dataclass
class Comp:
    name: str
    od: float          # m
    id: float          # m
    length: float      # m
    kind: str = 'other'  # bit / motor / stab / other
    bottom: float = 0.0  # 距钻头底端的距离 m（由 build 填充）


@dataclass
class BHA:
    comps: list                      # 自钻头向上
    hole_d: float                    # m 井眼直径
    bend_deg: float = 1.25           # 螺杆弯角 °
    bend_to_bit: float = 1.5         # 弯点到钻头的距离 m（假设值）
    top_extra: float = 20.0          # 仅 top_bc='clamped' 用：最上稳定器以上建模长度 m
    motor_ei: str = 'su1991'         # 'su1991'：螺杆用 [S91] 等效刚度；'nominal'：按钢管 OD/ID（第 1 版）
    top_search: float = 60.0         # 上切点搜索范围：最上支点（稳定器/弯点）以上的最大长度 m

    def stabs(self):
        return [(c.bottom + c.length / 2, c) for c in self.comps if c.kind == 'stab']


def classify(name: str) -> str:
    n = name.replace(' ', '')
    if 'PDC' in n.upper() or '钻头' in n:
        return 'bit'
    if '螺杆' in n or '马达' in n:
        return 'motor'
    if '稳定器' in n or '扶正器' in n or '螺扶' in n:
        return 'stab'
    return 'other'


def bha_from_rows(rows, hole_d_mm, bend_deg=1.25, bend_to_bit=1.5, top_extra=20.0, motor_ei='su1991'):
    """rows: 自上而下的组件字典，含 name, od(mm), id(mm), length(m)，来自 bha_components.csv。"""
    comps = []
    for r in reversed(rows):  # 变成自钻头向上
        comps.append(Comp(r['name'], float(r['od']) / 1000, float(r.get('id') or 0) / 1000, float(r['length']), classify(r['name'])))
    s = 0.0
    for c in comps:
        c.bottom = s
        s += c.length
    return BHA(comps, hole_d_mm / 1000, bend_deg, bend_to_bit, top_extra, motor_ei)


# ---------------------------------------------------------------------------
# 有限元梁柱
# ---------------------------------------------------------------------------

def _props(c: Comp, rho_m, motor_ei='nominal'):
    """返回 (EI, 浮重线密度 q)。螺杆在 motor_ei='su1991' 时用 [S91] 等效刚度按外径四次方换算；重量仍按 OD/ID。"""
    a = math.pi / 4 * (c.od ** 2 - c.id ** 2)
    ei = E_STEEL * math.pi / 64 * (c.od ** 4 - c.id ** 4)
    if c.kind == 'motor' and motor_ei == 'su1991':
        ei = EI_LZ165 * (c.od / OD_LZ165) ** 4
    q = RHO_STEEL * G * a * (1 - rho_m / RHO_STEEL)  # N/m 浮重
    return ei, q


def _mesh(bha: BHA, top, extra_nodes, hmax=0.5):
    pts = {0.0, top}
    for c in bha.comps:
        for p in (c.bottom, c.bottom + c.length):
            if 0 <= p <= top:
                pts.add(round(p, 6))
    for p in extra_nodes:
        if 0 <= p <= top:
            pts.add(round(p, 6))
    pts = sorted(pts)
    out = [pts[0]]
    for a, b in zip(pts, pts[1:]):
        n = max(1, math.ceil((b - a) / hmax))
        out += [a + (b - a) * i / n for i in range(1, n + 1)]
    return out


def _find_comp(bha, s):
    for c in bha.comps:
        if c.bottom - 1e-9 <= s <= c.bottom + c.length + 1e-9:
            return c
    return bha.comps[-1]


@dataclass
class Plane:
    """一个平面内的求解结果，在固定接触集和固定上切点位置下对曲率 k 线性：F(k)=F0+F1*k, A_t(k)=A0+A1*k。"""
    F0: float
    F1: float
    A0: float
    A1: float
    flags: list = field(default_factory=list)
    L_T: float = float('nan')        # 上切点距钻头 m（clamped 时为建模上端）
    contacts: list = field(default_factory=list)


class _Model:
    """一个平面、一组工况下组装好的整体刚度矩阵（建模到最大长度），可按任意节点截断作为上端。"""

    def __init__(self, bha, wob_kN, rho_m_gcc, incl_deg, plane, top, hmax, k_geom):
        rho_m = rho_m_gcc * 1000.0
        self.bha, self.plane = bha, plane
        self.P = wob_kN * 1e3
        stabs = bha.stabs()
        sk = bha.bend_to_bit
        xs = _mesh(bha, top, [sk] + [p for p, _ in stabs], hmax)
        nodes = []
        for x in xs:
            nodes.append(x)
            if abs(x - sk) < 1e-9:
                nodes.append(x)  # 弯点处重复节点：两个转角自由度
        self.nodes = nodes
        n = self.n = len(nodes)
        ndof = 2 * n
        K = np.zeros((ndof, ndof))
        f = np.zeros(ndof)
        self.part = [None] * (n - 1)     # 每个单元对其下端节点的贡献（截断时扣除）
        self.EIe = np.zeros(n - 1)
        alpha = math.radians(incl_deg)
        cumN = 0.0
        for e in range(n - 1):
            x0, x1 = nodes[e], nodes[e + 1]
            L = x1 - x0
            if L < 1e-9:
                self.EIe[e] = self.EIe[e - 1] if e > 0 else 0.0
                continue
            mid = 0.5 * (x0 + x1)
            c = _find_comp(bha, mid)
            EI, q = _props(c, rho_m, bha.motor_ei)
            a_m = alpha - k_geom * mid           # 弯曲井眼中钻头以上井斜变化（[B85] 式 4–9）
            N = self.P - (cumN + q * L / 2 * math.cos(a_m))
            cumN += q * L * math.cos(a_m)
            ke = EI / L ** 3 * np.array([[12, 6 * L, -12, 6 * L], [6 * L, 4 * L * L, -6 * L, 2 * L * L],
                                         [-12, -6 * L, 12, -6 * L], [6 * L, 2 * L * L, -6 * L, 4 * L * L]])
            kg = N / (30 * L) * np.array([[36, 3 * L, -36, 3 * L], [3 * L, 4 * L * L, -3 * L, -L * L],
                                          [-36, -3 * L, 36, -3 * L], [3 * L, -L * L, -3 * L, 4 * L * L]])
            Ke = ke - kg
            fe = np.zeros(4)
            if plane == 'inc':
                fe = (-q * math.sin(a_m)) * L / 2 * np.array([1, L / 6, 1, -L / 6])
            d = [2 * e, 2 * e + 1, 2 * e + 2, 2 * e + 3]
            K[np.ix_(d, d)] += Ke
            f[d] += fe
            self.part[e] = (Ke[:2, :2].copy(), fe[:2].copy())
            self.EIe[e] = EI
        self.K, self.f = K, f
        self.clear = np.array([(bha.hole_d - _find_comp(bha, x).od) / 2 for x in nodes])
        idx_of = {}
        for i, x in enumerate(nodes):
            idx_of.setdefault(round(x, 6), []).append(i)
        self.idx_of = idx_of
        pair = idx_of.get(round(sk, 6), [])
        self.bend_pair = tuple(pair) if len(pair) == 2 else None
        self.stab_nodes = {idx_of[round(p, 6)][-1]: c for p, c in stabs if round(p, 6) in idx_of}
        self.stab_clear = {i: max(0.0, (bha.hole_d - c.od) / 2) for i, c in self.stab_nodes.items()}

    def EI_at(self, j):
        e = j - 1
        while e > 0 and self.part[e] is None:
            e -= 1
        return self.EIe[max(e, 0)]

    def solve(self, jt, k, contacts, kink_rad, top_off, top_slope=True, pinned=None, want_det=False):
        """以节点 jt 为上端求解。pinned: {节点: 相对井眼中心线偏移}（满眼稳定器或指定偏移）。
        返回 (F, A_t, u, lam, rows)，rows 记录每个约束行的含义；want_det=True 时再附 KKT 矩阵行列式符号
        （约束集不变时，该符号翻转表示受约束结构失稳，即这段钻柱在当前钻压下已超过屈曲长度）。"""
        nd = 2 * (jt + 1)
        K = self.K[:nd, :nd].copy()
        f = self.f[:nd].copy()
        if jt < self.n - 1 and self.part[jt] is not None:
            K[nd - 2:nd, nd - 2:nd] -= self.part[jt][0]
            f[nd - 2:nd] -= self.part[jt][1]
        x = self.nodes
        C, dv, rows = [], [], []

        def add(coefs, val, tag):
            r = np.zeros(nd)
            for dof, cval in coefs:
                r[dof] = cval
            C.append(r); dv.append(val); rows.append(tag)
        add([(0, 1.0)], 0.0, ('bit',))
        if self.bend_pair and self.bend_pair[1] <= jt:
            a_, b_ = self.bend_pair
            add([(2 * a_, 1.0), (2 * b_, -1.0)], 0.0, ('bend_y',))
            add([(2 * a_ + 1, 1.0), (2 * b_ + 1, -1.0)], -kink_rad, ('bend_th',))
        for i, off in (pinned or {}).items():
            if i < jt:
                add([(2 * i, 1.0)], k * x[i] ** 2 / 2 + off, ('pin', i))
        for i, side in contacts:
            if i < jt:
                add([(2 * i, 1.0)], k * x[i] ** 2 / 2 + side * self.clear_of(i), ('contact', i, side))
        add([(2 * jt, 1.0)], k * x[jt] ** 2 / 2 + top_off, ('top_y',))
        if top_slope:
            add([(2 * jt + 1, 1.0)], k * x[jt], ('top_th',))
        C = np.array(C)
        m_ = C.shape[0]
        A = np.zeros((nd + m_, nd + m_))
        A[:nd, :nd] = K
        A[:nd, nd:] = C.T
        A[nd:, :nd] = C
        sol = np.linalg.solve(A, np.concatenate([f, np.array(dv)]))
        u, lam = sol[:nd], sol[nd:]
        if want_det:
            return lam[0], -u[1], u, lam, rows, float(np.linalg.slogdet(A)[0])
        return lam[0], -u[1], u, lam, rows

    def clear_of(self, i):
        return self.stab_clear.get(i, self.clear[i])


def solve_plane(bha: BHA, wob_kN, rho_m_gcc, incl_deg, plane='inc', kink_eff_deg=0.0, stab_offset=None, hmax=0.5, top=None,
                top_fixed_slope=True, k_contact=0.003, contact=True, top_wall=True, top_bc='tangent', k_geom=0.0, L_guess=None):
    """求一个平面的 F(k)、A_t(k)。
    top_bc='tangent'（默认）：上端为上切点，位置由"贴壁、转角=K·L、弯矩=EI·K"确定（在 k=k_contact 处确定，再对 k 线性化）。
    top_bc='clamped' 或给定 top：在固定位置 top 处约束位移（top_wall 时贴下井壁）和转角（top_fixed_slope 时），即第 1 版做法。
    plane='inc' 含重力横向分量；'azi' 不含。kink_eff_deg：该平面内弯角分量（正=钻头偏向高边）。
    stab_offset：若给定，所有稳定器铰支在井眼中心线偏移 stab_offset 处（第 1 版的固定做法）；None 时满眼稳定器铰支、欠尺寸稳定器作单边接触。
    contact=True 时用主动集法处理钻铤/欠尺寸稳定器与井壁的接触（可增可减）。k_geom：计算沿钻具井斜变化所用曲率。
    返回 Plane：F0/F1 单位 N、N·m；A0/A1 单位 rad、rad·m。"""
    stabs = bha.stabs()
    total = sum(c.length for c in bha.comps)
    x_sup = max([p for p, _ in stabs] + [bha.bend_to_bit])
    if top is not None:
        top_bc = 'clamped'
    if top_bc == 'clamped':
        if top is None:
            top = (max(p for p, _ in stabs) if stabs else bha.bend_to_bit + 10.0) + bha.top_extra
        top = min(top, total)
    else:
        top = min(total, x_sup + bha.top_search)
    M = _Model(bha, wob_kN, rho_m_gcc, incl_deg, plane, top, hmax, k_geom)
    kink = math.radians(kink_eff_deg)
    x = M.nodes
    flags = []

    # 稳定器：满眼→铰支；欠尺寸→接触候选（井斜面初始放在下井壁）；stab_offset 给定→按第 1 版固定
    pinned, contacts = {}, []
    for i in M.stab_nodes:
        if stab_offset is not None:
            pinned[i] = stab_offset
        elif not contact:                                   # 不做接触迭代时退回第 1 版：欠尺寸稳定器在下井壁
            pinned[i] = -M.stab_clear[i] if plane == 'inc' else 0.0
        elif M.stab_clear[i] <= FULL_GAUGE_CLEAR:
            pinned[i] = 0.0
        elif plane == 'inc':
            contacts.append((i, -1))
    # [S91] 假设 (6) 与附录表 3：弯接头肘点贴井壁，计算弯角 γ>0（钻头偏向高边/外侧）时肘点在下/内井壁。作为主动集初值，受拉时会被释放。
    if contact and M.bend_pair and abs(kink) > 1e-5 and M.clear[M.bend_pair[1]] >= MIN_CONTACT_CLEAR:
        contacts.append((M.bend_pair[1], -1 if kink > 0 else 1))

    def top_off(j):
        if top_bc == 'clamped':
            return -M.clear[j] if (plane == 'inc' and top_wall) else 0.0
        return -M.clear[j] if plane == 'inc' else 0.0   # [W22] λ1=1 贴下井壁；λ2=0 方位面取井眼中心

    k_eval = k_contact if abs(k_contact) > 1e-7 else 0.0
    jhi = M.n - 1
    jlo = next((i for i, xi in enumerate(x) if xi >= max(x_sup + 0.5, 1.0)), jhi)
    if M.bend_pair and jlo <= M.bend_pair[1]:
        jlo = M.bend_pair[1] + 1

    dets = {}

    def g_of(j, cts, cache):
        if j not in cache:
            _, _, _, lam, rows, ds = M.solve(j, k_eval, cts, kink, top_off(j), True, pinned, want_det=True)
            m_top = -lam[rows.index(('top_th',))]      # 约束施加于上端的外力矩 = 上端内弯矩 EI·u''
            cache[j] = m_top - M.EI_at(j) * k_eval
            dets[j] = ds
        return cache[j]

    def find_tangent(cts, guess_x):
        """在最上支点（稳定器、弯点、已有接触点）以上找上切点。接触点视为新的支座（[B85] §4），
        因此搜索区间从最上接触点以上开始，避免候选上端越过接触点时约束突变造成的假根。"""
        cache = {}
        lo = max([jlo] + [i + 2 for i, _ in cts] + [i + 2 for i in pinned])
        if lo >= jhi:
            return jhi, 0.0, 'tangent_range_empty'
        # 总是自下而上找第一个根：上切点是最上支点以上钻柱第一次与井壁相切的点（[B85] 图 1）。
        # 不用上一轮的位置作起点就近搜索——那样会落到更远的另一个根上，使结果随工况跳变。guess_x 只用于退化情形。
        brk = None
        prev = lo
        g_of(lo, cts, cache)
        ref_det, buckled = dets[lo], False
        for j in list(range(lo + 2, jhi, 2)) + [jhi]:
            gj = g_of(j, cts, cache)
            if dets[j] != ref_det:       # 超过屈曲长度：此后的"根"是极点，不再搜索
                buckled = True
                for jj in range(prev + 1, j):
                    g_of(jj, cts, cache)
                    if dets[jj] != ref_det:
                        break
                    if g_of(jj - 1, cts, cache) * cache[jj] <= 0 and dets[jj - 1] == ref_det:
                        brk = (jj - 1, jj); break
                break
            if g_of(prev, cts, cache) * gj <= 0:
                brk = (prev, j); break
            prev = j
        if brk is None and buckled:
            stable = [j for j in cache if dets[j] == ref_det]
            jb = min(stable, key=lambda j: abs(cache[j]))
            return jb, 0.0, 'tangent_buckling_limit'
        if brk is None:
            scale = max(abs(v) for v in cache.values()) if cache else 0.0
            if scale < 1e-6:
                jd = min(max(lo, int(np.searchsorted(x, guess_x if guess_x is not None else x_sup + 10.0))), jhi)
                return jd, 0.0, 'tangent_degenerate'
            jb = min(cache, key=lambda j: abs(cache[j]))
            return jb, 0.0, 'no_tangent'
        a, b = brk
        while b - a > 1:
            mid = (a + b) // 2
            if g_of(a, cts, cache) * g_of(mid, cts, cache) <= 0:
                b = mid
            else:
                a = mid
        ga, gb = g_of(a, cts, cache), g_of(b, cts, cache)
        t = 0.0 if ga == gb else ga / (ga - gb)
        return a, min(max(t, 0.0), 1.0), None

    tflag = None
    if top_bc == 'clamped':
        jt, t = jhi, 0.0
    else:
        jt, t, tflag = find_tangent(contacts, L_guess)

    if contact:
        skip = set(pinned) | {0}
        seen = []
        for it in range(40):
            state = (jt, round(t, 6), frozenset(contacts))
            if state in seen:
                # 两个离散状态来回切换（网格尺度上接触点与上切点重合时会出现）：取环中接触点最多的状态（[S91] 假设 6：肘点贴井壁）
                cyc = seen[seen.index(state):]
                jt, t, cset = max(cyc, key=lambda z: len(z[2]))
                contacts = sorted(cset)
                flags.append('contact_cycle')
                break
            seen.append(state)
            _, _, u, lam, rows = M.solve(jt, k_eval, contacts, kink, top_off(jt), top_bc != 'clamped' or top_fixed_slope, pinned)
            changed = False
            # 1) 释放受拉接触（井壁只能推、不能拉）：side·λ<0
            worst_r, wr = 0.0, None
            for r_i, tag in enumerate(rows):
                if tag[0] == 'contact':
                    val = tag[2] * lam[r_i]
                    if val < worst_r - 1e-6 * (M.P + 1.0):
                        worst_r, wr = val, (tag[1], tag[2])
            if wr is not None:
                contacts.remove(wr); changed = True
            else:
                # 2) 加入侵入井壁最深的节点
                worst, wi, side = 0.0, None, 0
                in_ct = {c_[0] for c_ in contacts}
                for i in range(1, jt):
                    if i in skip or i in in_ct:
                        continue
                    cl = M.clear_of(i)
                    if i not in M.stab_clear and cl < MIN_CONTACT_CLEAR:
                        continue
                    if M.bend_pair and i == M.bend_pair[0]:
                        continue                      # 弯点只用上侧节点作接触点
                    v = u[2 * i] - k_eval * x[i] ** 2 / 2
                    viol = abs(v) - cl
                    if viol > worst + 1e-6:
                        worst, wi, side = viol, i, (1 if v > 0 else -1)
                if wi is not None:
                    contacts.append((wi, side)); changed = True
            if not changed:
                break
            if top_bc != 'clamped':
                jt, t, tflag = find_tangent(contacts, x[jt] + t * (x[min(jt + 1, jhi)] - x[jt]))
            contacts = [c_ for c_ in contacts if c_[0] < jt]
        else:
            flags.append('contact_not_converged')
    if tflag:
        flags.append(tflag)

    slope = top_bc != 'clamped' or top_fixed_slope
    k_ref = 1e-3

    def lin(j):
        F0, A0, *_ = M.solve(j, 0.0, contacts, kink, top_off(j), slope, pinned)
        F1, A1, *_ = M.solve(j, k_ref, contacts, kink, top_off(j), slope, pinned)
        return np.array([F0, (F1 - F0) / k_ref, A0, (A1 - A0) / k_ref])
    vals = lin(jt)
    if t > 1e-9 and jt + 1 <= jhi:
        vals = (1 - t) * vals + t * lin(jt + 1)
    L_T = x[jt] + t * (x[min(jt + 1, jhi)] - x[jt])
    if contacts:
        flags.append(f'contacts={len(contacts)}')
    return Plane(*[float(v) for v in vals], flags, L_T, list(contacts))


# ---------------------------------------------------------------------------
# 钻头—地层相互作用与极限曲率
# ---------------------------------------------------------------------------

def _rot(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s], [s, c]])


def lateral_rop(P, F, At, Ib, Ir, beta_f):
    """[W22] 式 (8) 的侧向分量（归一化，不含 Dn 常数因子）。P、F 同单位；At、beta_f 为弧度。I_r=1 时与 beta_f 无关。"""
    S = _rot(-At)            # 井底→钻头
    Rf = _rot(-beta_f)       # 井底→地层
    v = np.array([P, F])
    vb = S.T @ np.diag([1.0, Ib]) @ S @ v
    vf = Rf.T @ np.diag([1.0, Ir]) @ Rf @ vb
    return vf[1], vf[0]


def limit_curvature(pl: Plane, wob_kN, Ib=0.2, Ir=1.0, beta_f_deg=90.0, kmax=0.02):
    """解 lateral_rop(P, F(k), A_t(k))=0 的曲率 k (1/m)（[W22] 式 9 零侧向钻速准则）。返回 (k, F, A_t, status)。"""
    P = wob_kN * 1e3

    def g(k):
        F = pl.F0 + pl.F1 * k
        At = pl.A0 + pl.A1 * k
        return lateral_rop(P, F, At, Ib, Ir, math.radians(beta_f_deg))[0]
    ks = np.linspace(-kmax, kmax, 81)
    gs = [g(k) for k in ks]
    roots = [(ks[i], ks[i + 1]) for i in range(80) if gs[i] == 0 or gs[i] * gs[i + 1] < 0]
    if not roots:
        k = ks[int(np.argmin(np.abs(gs)))]
        return k, pl.F0 + pl.F1 * k, pl.A0 + pl.A1 * k, 'no_root'
    a, b = roots[0] if len(roots) == 1 else min(roots, key=lambda r: abs(r[0] + r[1]))
    ga = g(a)
    for _ in range(60):
        m = 0.5 * (a + b)
        gm = g(m)
        if ga * gm <= 0:
            b = m
        else:
            a, ga = m, gm
    k = 0.5 * (a + b)
    return k, pl.F0 + pl.F1 * k, pl.A0 + pl.A1 * k, ('multi_root' if len(roots) > 1 else 'ok')


def to_deg30(k):
    return k * 30 * 180 / math.pi


def bend_components(bend_deg, toolface_deg):
    """[S91] 式 (10)(11)：结构弯角 γ 在井斜面 P、方位面 Q 的计算弯角（度）。工具面 Ω 自高边顺时针。"""
    tg = math.tan(math.radians(bend_deg))
    tf = math.radians(toolface_deg)
    return math.degrees(math.atan(tg * math.cos(tf))), math.degrees(math.atan(tg * math.sin(tf)))


def features(bha: BHA, wob_kN, rho_m_gcc, incl_deg, mode='slide', toolface_deg=0.0, Ib=0.2, Ir=1.0, dip_deg=0.0, hmax=1.0,
             lam=0.45, top_bc='tangent', azi_top='shared', max_iter=10):
    """计算论文表 3 的 5 项力学特征及预测造斜率。
    mode='slide'：弯角按工具面分解到两个平面（[S91] 式 10–11）；'rotary'：弯角效应取零。
    默认 I_r=1（[W22] 地层各向同性假设）、I_b=0.2、λ=0.45（[W22] 涪陵值，未在本区标定）。
    azi_top='shared'（默认）：方位面上端取井斜面上切点 T_P，在该点约束方位面位移为井眼中心（[W22] λ2=0）、转角为 K_Q·L。
      理由：T_P 以上钻柱躺在下井壁，投影到方位面就在井眼中心；方位面无重力，若单独找上切点，自由段会长到超过屈曲长度，解不唯一。
    azi_top='tangent'：方位面单独按三条件找上切点（[S91]/[W22] 字面做法），仅供对比。
    返回 dict：
      K_max, K_inc_max, K_azi_max (°/30m)：零侧向钻速极限曲率 K_L（理论值，未乘 λ）；K_max=√(K_inc²+K_azi²)（[W22] 式 11）
      K_pred, K_inc_pred, K_azi_pred：乘折算系数后的预测造斜率 K_A=λ·K_L（仅滑动；转盘不乘，λ_applied 标明）
      Lateral_force_P/Q (kN)、Bitangle_P/Q (°)：极限曲率处的钻头侧向力与钻头倾角；L_tangent_P/Q (m)：上切点距钻头距离。"""
    if mode == 'slide':
        kink_inc, kink_azi = bend_components(bha.bend_deg, toolface_deg)
    else:
        kink_inc = kink_azi = 0.0
    beta = incl_deg - dip_deg  # 仅 I_r≠1 时起作用（第 1 版假设）
    # 迭代初值：井斜面有重力，取 0.003 1/m；方位面无重力，无弯角分量时 K_Q=0 就是解（对称），从 0 开始，
    # 否则从非零初值出发会被井壁接触"锁"在一个符号任意的非零平衡曲率上（第 1 版也有此问题）
    kc_i = 0.003
    kc_a = math.copysign(0.003, kink_azi) if abs(kink_azi) > 1e-6 else 0.0
    conv = False
    hist = []
    for it in range(max_iter):
        pi = solve_plane(bha, wob_kN, rho_m_gcc, incl_deg, 'inc', kink_inc, hmax=hmax, k_contact=kc_i, k_geom=kc_i, top_bc=top_bc)
        ki, Fi, Ai, si = limit_curvature(pi, wob_kN, Ib, Ir, beta)
        if azi_top == 'shared' and top_bc == 'tangent':
            pa = solve_plane(bha, wob_kN, rho_m_gcc, incl_deg, 'azi', kink_azi, hmax=hmax, k_contact=kc_a, k_geom=kc_i,
                             top=pi.L_T, top_fixed_slope=True, top_wall=False)
        else:
            pa = solve_plane(bha, wob_kN, rho_m_gcc, incl_deg, 'azi', kink_azi, hmax=hmax, k_contact=kc_a, k_geom=kc_i, top_bc=top_bc)
        ka, Fa, Aa, sa = limit_curvature(pa, wob_kN, Ib, 1.0, 0.0)
        hist.append((ki, ka))
        if abs(ki - kc_i) < 2e-5 and abs(ka - kc_a) < 2e-5:
            conv = True
            break
        # 后几轮松弛，避免接触集在两个状态间来回跳
        w_ = 1.0 if it < 4 else 0.5
        kc_i, kc_a = kc_i + w_ * (ki - kc_i), kc_a + w_ * (ka - kc_a)
    Ki, Ka = to_deg30(ki), to_deg30(ka)
    lam_eff = lam if mode == 'slide' else 1.0
    flags = [f'P:{x}' for x in pi.flags] + [f'Q:{x}' for x in pa.flags] + ([] if conv else ['outer_not_converged'])
    return dict(K_max=math.hypot(Ki, Ka), K_inc_max=Ki, K_azi_max=Ka, Lateral_force_P=Fi / 1e3, Bitangle_P=math.degrees(Ai),
                Lateral_force_Q=Fa / 1e3, Bitangle_Q=math.degrees(Aa),
                K_pred=lam_eff * math.hypot(Ki, Ka), K_inc_pred=lam_eff * Ki, K_azi_pred=lam_eff * Ka, lam_applied=lam_eff,
                L_tangent_P=pi.L_T, L_tangent_Q=pa.L_T, iters=it + 1,
                status=f'{si}/{sa}', flags=';'.join(flags))
