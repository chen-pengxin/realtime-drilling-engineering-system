"""Documented common boreholes, never a proximity based collision exemption."""
import numpy as np
from wellpath.geometry.minimum_curvature import interpolate_minimum_curvature

POLICY_VERSION = 'documented-shared-prefix-v2'


def shared_prefix(reference, neighbor, a, b):
    """Return an auditable cutoff only for a documented parent/child or sibling.

    Coordinates and directions must also agree throughout the common prefix.
    An absent ancestor cannot establish a relationship. A second evidence
    path recognizes copied, confirmed survey history in two branch documents
    for the same physical well, bounded by both documented kickoff depths.
    """
    if not a or not b or a['well_id'] != b['well_id']:
        return {'status': 'INDEPENDENT'}
    limits = []
    if a.get('parent_name') == b.get('bore_name'):
        limits.append(a.get('kickoff_md'))
    if b.get('parent_name') == a.get('bore_name'):
        limits.append(b.get('kickoff_md'))
    if a.get('parent_name') and a.get('parent_name') == b.get('parent_name'):
        limits.extend([a.get('kickoff_md'), b.get('kickoff_md')])
    def arrays(rows):
        return (np.array([s.md for s in rows]), np.array([s.inclination for s in rows]),
                np.array([s.azimuth for s in rows]), np.array([[s.north,s.east,s.tvd] for s in rows]))
    am, ai, aa, ap = arrays(reference); bm, bi, ba, bp = arrays(neighbor)
    coincident_start = abs(am[0]-bm[0]) < 1e-7 and np.linalg.norm(ap[0]-bp[0]) <= .01
    unconfirmed = {'status': 'UNCONFIRMED_SHARED_PREFIX',
                   'reason': f"{a['bore_name']} 与 {b['bore_name']} 存在重合起点，缺少完整分支关系或公共段几何核验不一致；保留保守扫描"}
    evidence_kind='DOCUMENTED_RELATIONSHIP'
    if not limits:
        # A and BT2 can inherit the same actual survey history through absent
        # intermediate parents. This requires the original measurement rows,
        # source well identity and branch documents; proximity alone never
        # grants an exemption. Keep later returns/intersections in the scan.
        document_history=(a.get('trajectory_kind')==b.get('trajectory_kind')=='ACTUAL'
                          and a.get('document_well_name')
                          and a.get('document_well_name')==b.get('document_well_name')
                          and a.get('document_bore_name')==a.get('bore_name')
                          and b.get('document_bore_name')==b.get('bore_name')
                          and a.get('parent_name') and b.get('parent_name')
                          and a.get('kickoff_md') is not None and b.get('kickoff_md') is not None)
        if not document_history:return unconfirmed if coincident_start else {'status':'INDEPENDENT'}
        end=min(a['kickoff_md'],b['kickoff_md'])
        left=np.column_stack((am,ai,np.mod(aa,360),ap))[am<=end]
        right=np.column_stack((bm,bi,np.mod(ba,360),bp))[bm<=end]
        if len(left)<2 or left.shape!=right.shape or not np.allclose(left,right,atol=1e-7,rtol=0):
            return unconfirmed
        # Exempt only the measured common history, without extrapolating it
        # to a later missing branch point or inventing a buffer around it.
        limits=[min(end,float(left[-1,0]))]
        evidence_kind='IDENTICAL_CONFIRMED_SURVEY_HISTORY'
    if any(v is None for v in limits):return unconfirmed
    end = min(limits)
    if not coincident_start or end <= am[0] or end > min(am[-1],bm[-1]):
        return unconfirmed
    md = np.unique(np.r_[am[am<=end],bm[bm<=end],end])
    pa, ia, aza = interpolate_minimum_curvature(am, ai, aa, ap, md)
    pb, ib, azb = interpolate_minimum_curvature(bm, bi, ba, bp, md)
    def direction(inc, azi):
        inc, azi = np.radians(inc), np.radians(azi)
        return np.column_stack((np.sin(inc)*np.cos(azi),np.sin(inc)*np.sin(azi),np.cos(inc)))
    if np.max(np.linalg.norm(pa-pb,axis=1)) > .01 or np.max(np.linalg.norm(direction(ia,aza)-direction(ib,azb),axis=1)) > np.radians(.01):
        return unconfirmed
    return {'status': 'VERIFIED_SHARED_PREFIX', 'from_md': float(am[0]), 'through_md': float(end),
            'evidence': [a,b], 'evidence_kind': evidence_kind, 'policy_version': POLICY_VERSION,
            'note': '仅排除公共段与公共段的自身比较；连接点及分支回靠风险按原阈值评价，保留完整误差传播历史'}
