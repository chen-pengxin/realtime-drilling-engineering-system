"""Construct R's four genuine bypass profiles and Q's severe SF example.

All business input is new. ACTUAL is an exact DESIGN prefix; completed wells
have identical complete arrays. No existing source is edited by this builder.
"""
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'algorithm-server')]
from redesign_obstacle_d1 import reduce
from verify_ae_obstacle_paper import axis_distances, tangents, connect, q, policy_from, _prepare, SurveyStation, scan_policy, prepare_neighbor_geometry

OUT = ROOT / 'outputs/rq-simulated-20261212'
COUNTS = [1, 2, 3, 4, 5, 6, 2, 3, 4, 5]
TYPES = ['a', 'a', 'b', 'c', 'd', 'b', 'c', 'd', 'a', 'd']


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


class PathBuilder:
    def __init__(self, origin, azi=0):
        self.origin = np.array(origin, float)
        self.rows = [[0., 0., 0.]]
        self.az = azi
        self.segments = []

    def segment(self, length, inc, azi=None, label='稳斜段', step=30.):
        md0, i0, a0 = self.rows[-1]
        azi = self.az if azi is None else azi
        if i0 == 0:
            a0 = azi
        offsets = np.r_[np.arange(step, length - 1e-8, step), length]
        da = (azi - a0 + 180) % 360 - 180
        for ds in offsets:
            f = ds / length
            inclination = i0 + f * (inc - i0)
            azimuth = (a0 + f * da) % 360 if inclination > 1e-10 else 0.
            self.rows.append([md0 + ds, inclination, azimuth])
        self.az = azi
        self.segments.append({'label': label, 'start_md': md0, 'end_md': md0 + length,
                              'inclination_from': i0, 'inclination_to': inc,
                              'azimuth_from': a0 if i0 > 0 else 0., 'azimuth_to': azi if inc else 0.})
        return self

    def array(self):
        a = np.array(self.rows)
        return reduce(a[:, 0], a[:, 1], a[:, 2], self.origin)


def well(block, group, index, builder, role, suffix=''):
    group_name = f'模拟区块{block}-井组{group:02d}'
    base = f'{group_name}-{index:02d}'
    design = builder.array()
    if role in ('OBSTACLE', 'BACKGROUND') and np.all(design[:, 1] == 0):
        design = design[[0, -1]]
    return {'block': '模拟区块' + block, 'group': group_name, 'name': base + suffix,
            'bore': base + '-井眼01' + suffix, 'role': role,
            'status': '正钻井' if role in ('BYPASS', 'SEVERE_SF') else '已钻井',
            'segments': builder.segments, 'design': design}


def completed_obstacle(group, origin, depth, curved, azimuth, cross_point, radius):
    if curved:
        crossing_angle = 30.
        kop = depth - radius * np.sin(np.deg2rad(crossing_angle))
        lateral = radius * (1 - np.cos(np.deg2rad(crossing_angle)))
        direction = np.array([np.cos(np.deg2rad(azimuth + 90)), np.sin(np.deg2rad(azimuth + 90)), 0.])
        head = cross_point - lateral * direction
        head[2] = 0.
        b = PathBuilder(head).segment(kop, 0., 0., '直井段')
        b.segment(radius * np.deg2rad(65), 65., azimuth + 90., '障碍圆弧段')
        b.segment(600., 65., azimuth + 90., '稳斜段')
    else:
        # A straight obstacle is an inclined hold section, never the surface
        # vertical interval. Continue the same surface-origin trajectory to it.
        hold_inc = 60.
        kop = 500.
        direction = np.array([np.cos(np.deg2rad(azimuth + 90)), np.sin(np.deg2rad(azimuth + 90)), 0.])
        build_depth = radius * np.sin(np.deg2rad(hold_inc))
        hold_to_cross = (depth - kop - build_depth) / np.cos(np.deg2rad(hold_inc))
        assert hold_to_cross > 0
        lateral = radius * (1 - np.cos(np.deg2rad(hold_inc))) + hold_to_cross * np.sin(np.deg2rad(hold_inc))
        head = cross_point - lateral * direction
        head[2] = 0.
        b = PathBuilder(head).segment(kop, 0., 0., '直井段')
        b.segment(radius * np.deg2rad(hold_inc), hold_inc, azimuth + 90., '造斜段')
        b.segment(hold_to_cross + 1600., hold_inc, azimuth + 90., '障碍稳斜段')
    w = well('R', group, 2, b, 'OBSTACLE', '-障碍邻井')
    w['obstacle_kind'] = '圆弧' if curved else '直线'
    w['actual'] = w['design'].copy()
    return w


def connect_horizontal(builder, target, azimuth, radius=360.):
    """Shortest feasible CSC Dubins connection with fixed endpoint tangents."""
    start = builder.array()[-1]
    delta = np.asarray(target[:2]) - start[3:5]
    heading = np.deg2rad(start[2])
    angle = np.arctan2(delta[1], delta[0])
    alpha, beta = (-angle + heading) % (2*np.pi), (np.deg2rad(azimuth)-angle) % (2*np.pi)
    length = np.linalg.norm(delta)/radius
    sa, sb, ca, cb = np.sin(alpha), np.sin(beta), np.cos(alpha), np.cos(beta)
    cab = np.cos(alpha-beta)
    candidates=[]
    for mode in ('LSL','RSR','LSR','RSL'):
        if mode=='LSL':
            p2=2+length**2-2*cab+2*length*(sa-sb)
            tmp=np.arctan2(cb-ca,length+sa-sb)
            t,q=(-alpha+tmp)%(2*np.pi),(beta-tmp)%(2*np.pi)
        elif mode=='RSR':
            p2=2+length**2-2*cab+2*length*(-sa+sb)
            tmp=np.arctan2(ca-cb,length-sa+sb)
            t,q=(alpha-tmp)%(2*np.pi),(-beta+tmp)%(2*np.pi)
        elif mode=='LSR':
            p2=-2+length**2+2*cab+2*length*(sa+sb)
            if p2<0:continue
            tmp=np.arctan2(-ca-cb,length+sa+sb)-np.arctan2(-2,np.sqrt(p2))
            t,q=(-alpha+tmp)%(2*np.pi),(-beta+tmp)%(2*np.pi)
        else:
            p2=length**2-2+2*cab-2*length*(sa+sb)
            if p2<0:continue
            tmp=np.arctan2(ca+cb,length-sa-sb)-np.arctan2(2,np.sqrt(p2))
            t,q=(alpha-tmp)%(2*np.pi),(beta-tmp)%(2*np.pi)
        if p2>=0:candidates.append((t+np.sqrt(p2)+q,mode,(t,np.sqrt(p2),q)))
    _,mode,parts=min(candidates)
    for kind,part in zip(mode,parts):
        if part<1e-10:continue
        end=builder.az+(np.rad2deg(part) if kind=='L' else -np.rad2deg(part) if kind=='R' else 0)
        builder.segment(float(part*radius),90.,float(end),'原设计稳斜段' if kind=='S' else '原设计扭方位段')
    end=builder.array()[-1]
    assert np.linalg.norm(end[3:6]-target)<1e-5,(end,target,mode)
    assert abs((end[2]-azimuth+180)%360-180)<1e-8


def unsafe_original(active):
    """Keep the measured prefix; the original future design hits the obstacle.

    The safe wrapping curve is retained only as a separate geometric witness,
    never imported as the original DESIGN or appended to ACTUAL.
    """
    reference=active['design'].copy()
    old_target=reference[np.argmin(abs(reference[:,0]-active['first_target_md']))]
    actual=active['actual']
    b=PathBuilder(actual[0,3:6]);b.rows=actual[:,:3].tolist();b.az=float(actual[-1,2])
    b.segments=[]
    for s in active['segments']:
        if s['start_md']>=actual[-1,0]:break
        part=dict(s)
        if part['end_md']>actual[-1,0]:
            part.update(end_md=float(actual[-1,0]),inclination_to=float(actual[-1,1]),azimuth_to=float(actual[-1,2]))
        b.segments.append(part)
    delta=np.array(active['obstacle_cross_point'][:2])-actual[-1,3:5]
    az=np.deg2rad(b.az)
    forward=float(delta@np.array([np.cos(az),np.sin(az)]))
    lateral=float(delta@np.array([-np.sin(az),np.cos(az)]))
    turn=2*np.arctan2(lateral,forward)
    radius=float(np.dot(delta,delta)/(2*lateral))
    assert abs(radius)>300 and forward>0
    b.segment(float(abs(radius*turn)),90.,b.az+float(np.rad2deg(turn)),'原设计风险圆弧段')
    risk=b.array()[-1]
    assert np.linalg.norm(risk[3:6]-active['obstacle_cross_point'])<1e-5
    active['risk_intersection_md']=float(risk[0])
    b.segment(45.,90.,b.az,'原设计稳斜段')
    connect_horizontal(b,old_target[3:6],float(old_target[2]))
    target_md=float(b.rows[-1][0])
    b.segment(float(reference[-1,0]-active['first_target_md']),90.,b.az,'T1-T2 水平延伸段')
    active['bypass_reference']=reference
    active['bypass_reference_segments']=active['segments']
    active['bypass_reference_target_md']=active['first_target_md']
    active['first_target_md']=target_md
    active['segments']=b.segments
    active['design']=b.array()
    assert np.max(abs(active['design'][:len(actual)]-actual))<1e-8
    active['case']['original_design_intersects_obstacle']=True
    active['case']['safe_bypass_is_reference_only']=True
    active['case']['reference_design_min_center_m_stored']=active['case'].pop('design_min_center_m_stored')
    active['case']['original_design_hit_center_m']=float(np.linalg.norm(risk[3:6]-active['obstacle_cross_point']))


def generate_r(r02_offset=30.):
    rng = np.random.default_rng(202612121640)
    records, cases = [], []
    shared = None
    for j, (count, kind) in enumerate(zip(COUNTS, TYPES), 1):
        curved = kind in ('c', 'd')
        triple = kind in ('b', 'd')
        rbuild = float(rng.uniform(350, 420))
        r1 = float(rng.uniform(480, 530))
        ox, oy = float(rng.uniform(400, 440)), float(rng.uniform(75, 85))
        theta = 60.
        depth = float(rng.uniform(1050, 1550)) if j != 2 else 1850.
        azimuth = float(rng.uniform(15, 70)) if j != 2 else cases[0]['active']['segments'][1]['azimuth_to'] + r02_offset
        azrad = np.deg2rad(azimuth)
        xaxis = np.array([np.cos(azrad), np.sin(azrad), 0.])
        yaxis = np.array([-np.sin(azrad), np.cos(azrad), 0.])
        origin = np.array([2200000. + j * 26000., 7200000. + j * j * 18000., 0.])
        if j == 2:
            previous_obstacle = cases[0]['obstacle']['actual']
            shared = np.array([np.interp(depth, previous_obstacle[:, 5], previous_obstacle[:, k]) for k in (3, 4, 5)])
            origin = shared - (rbuild + ox) * xaxis - oy * yaxis
            origin[2] = 0.
        b = PathBuilder(origin).segment(depth - rbuild, 0., 0., '直井段')
        b.segment(rbuild * np.pi / 2, 90., azimuth, '造斜段')
        bypass_start = b.rows[-1][0]
        cross = origin + (rbuild + ox) * xaxis + oy * yaxis
        cross[2] = depth
        b.segment(r1 * np.deg2rad(theta), 90., azimuth + theta, 'L1 扭方位段')
        if triple:
            r2 = float(rng.uniform(560, 650))
            desired_d2 = float(rng.uniform(13.5, 17.))
            # The distance to the inclined obstacle axis is a 3D skew-line
            # distance; its in-plane offset is larger than d2.
            axis_inc = 30. if curved else 60.
            terminal_offset = desired_d2 / np.cos(np.deg2rad(axis_inc))
            r3 = r1 - 2 * (oy - terminal_offset)
            b.segment(r2 * np.deg2rad(120.), 90., azimuth - 60., 'L2 扭方位段')
            b.segment(r3 * np.deg2rad(60.), 90., azimuth, 'L3 扭方位段')
        else:
            b.segment(float(rng.uniform(70, 105)), 90., azimuth + 60., 'LH 稳斜段')
            b.segment(float(rng.uniform(850, 950)) * np.deg2rad(120.), 90., azimuth - 60., 'L2 扭方位段')
        target_md = b.rows[-1][0]
        extension = float(rng.uniform(240, 450))
        b.segment(extension, 90., b.az, 'T1-T2 水平延伸段')
        active = well('R', j, 1, b, 'BYPASS', '-绕障' + kind.upper())
        active.update(case_type=kind, first_target_md=target_md, bypass_start_md=bypass_start,
                      obstacle_cross_point=cross.tolist(),
                      constrained_target_tolerance_m=round(float(rng.uniform(6, 18)), 6))
        if j == 1:
            shared = cross.copy()
            obstacle = completed_obstacle(2, origin, depth, False, azimuth, cross, 700.)
            cases.append({'active': active, 'obstacle': obstacle})
        elif j == 2:
            obstacle = cases[0]['obstacle']
            cases.append({'active': active, 'obstacle': obstacle})
            records.append(obstacle)
        else:
            obstacle = completed_obstacle(j, origin, depth, curved, azimuth, cross, float(rng.uniform(650, 800)))
            records.append(obstacle)
            cases.append({'active': active, 'obstacle': obstacle})
        records.append(active)
        for k in range(3, count + 1):
            head = origin - (500 + k * 120) * xaxis + (1800 + 250 * k) * yaxis
            bg = PathBuilder(head).segment(float(rng.uniform(1750, 2700)), 0., 0., '直井段')
            background = well('R', j, k, bg, 'BACKGROUND')
            background['actual'] = background['design'].copy()
            records.append(background)
    assert len(records) == sum(COUNTS)
    # First event is selected from every generated 30 m/boundary measurement.
    # No wellhead exclusion is needed: all samples before this event are safe.
    for case in cases:
        active, obstacle = case['active'], case['obstacle']
        d = active['design']
        ids = np.flatnonzero(d[:, 0] <= active['first_target_md'])
        values, _, _, along = axis_distances(d[ids, 3:6], tangents(d[ids]), obstacle['actual'][:, 3:6])
        events = np.flatnonzero(values < 20.)
        assert len(events), active['name']
        at = int(events[0])
        assert d[at, 0] > active['bypass_start_md'], (active['name'], 'premature', d[at, 0])
        active['actual'] = d[:at + 1].copy()
        target = d[np.argmin(abs(d[:, 0] - active['first_target_md']))]
        d2 = float(axis_distances(target[None, 3:6], tangents(target[None])[0], obstacle['actual'][:, 3:6])[0][0])
        gap = float(np.linalg.norm(target[3:6] - d[at, 3:6]))
        minimum = float(axis_distances(d[:, 3:6], None, obstacle['actual'][:, 3:6])[0].min())
        # A-T1 chord closes the planned bypass. The physical obstacle crossing
        # must lie inside this envelope; a remote bend alone cannot pass.
        planned = d[at:np.argmin(abs(d[:, 0] - active['first_target_md'])) + 1, 3:5]
        center = np.array(active['obstacle_cross_point'][:2])
        closed = np.vstack([planned, planned[0]]) - center
        winding = np.arctan2(np.linalg.det(np.stack([closed[:-1], closed[1:]], axis=1)),
                             np.einsum('ij,ij->i', closed[:-1], closed[1:])).sum() / (2 * np.pi)
        turns = np.unwrap(np.arctan2(closed[:-1, 1], closed[:-1, 0]))
        angular_wrap = abs(float(np.rad2deg(turns[-1] - turns[0])))
        assert abs(winding) > .99 and angular_wrap > 150., (active['name'], winding, angular_wrap)
        assert minimum > 20. and gap > 200. and 0 < along[at] < gap
        assert (10 < d2 < 20) if active['case_type'] in ('b', 'd') else d2 >= 20, (active['name'], d2)
        active['case'] = {'type': active['case_type'], 'obstacle': obstacle['name'],
                          'obstacle_group': obstacle['group'], 'latest_md': float(d[at, 0]),
                          'previous_d1_m': float(values[at - 1]), 'latest_d1_m': float(values[at]),
                          'd2_m': d2, 'target_gap_m': gap, 'forward_foot_m': float(along[at]),
                          'design_min_center_m_stored': minimum, 'all_previous_d1_ge20': True}
        active['case'].update(obstacle_inside_planned_envelope=True, envelope_winding=float(winding),
                              angular_wrap_deg=angular_wrap)
    # All R wells participate; the triggering neighbor must be unique.
    for case in cases:
        own, obstacle = case['active'], case['obstacle']
        a = own['actual']
        pair_values = []
        for other in records:
            if other is own:
                continue
            values = axis_distances(a[:, 3:6], tangents(a), other['actual'][:, 3:6])[0]
            pair_values.append((other['name'], values))
        controlling = np.min([v for _, v in pair_values], axis=0)
        risky = [name for name, v in pair_values if v[-1] < 20]
        assert risky == [obstacle['name']], (own['name'], risky)
        assert np.all(controlling[:-1] >= 20.) and controlling[-1] < 20., (own['name'], controlling.min())
        own['case']['all_block_neighbors'] = len(pair_values)
        own['case']['risky_neighbors_latest'] = risky
    for case in cases:
        unsafe_original(case['active'])
    return records


def scan_sf(design, neighbor, model):
    md, p, inc, az, u = _prepare([SurveyStation(*r) for r in design], 1., model)
    nm, np_, _, _, nu = _prepare([SurveyStation(*r) for r in neighbor], 1., model)
    result = scan_policy(md, p, inc, az, u, (nm, np_, nu), model,
                         neighbor_geometry=prepare_neighbor_geometry(np_), metrics_only=True)
    return md, result['sf']


def generate_q(defaults):
    origin = np.array([4100000., 8100000., 0.])
    b = PathBuilder(origin).segment(650., 0., 0., '直井段')
    b.segment(360. * np.deg2rad(60), 60., 0., '造斜段')
    b.segment(3200., 60., 0., '稳斜段')
    own = well('Q', 1, 1, b, 'SEVERE_SF', '-严重防碰')
    ob = PathBuilder(origin + [0., 60., 0.]).segment(650.,0.,0.,'直井段')
    ob.segment(360.*np.deg2rad(60.),60.,359.,'造斜段')
    ob.segment(4500.,60.,359.,'稳斜段')
    neighbor = well('Q', 1, 2, ob, 'OBSTACLE', '-已钻邻井')
    neighbor['actual'] = neighbor['design'].copy()
    model = policy_from(defaults)
    md, sf = scan_sf(own['design'], neighbor['actual'], model)
    first = int(np.flatnonzero(sf <= .5)[0])
    samples = np.searchsorted(md, own['design'][:, 0])
    samples = np.minimum(samples, len(md) - 1)
    end = int(np.flatnonzero(sf[samples] <= .5)[0])
    own['actual'] = own['design'][:end + 1].copy()
    am,actual_sf=scan_sf(own['actual'],neighbor['actual'],model)
    intervals=np.diff(am)
    left,right=actual_sf[:-1],actual_sf[1:]
    bands={'sf_gt2_5_m':float(intervals[(left>2.5)&(right>2.5)].sum()),
           'sf_1_5_to2_5_m':float(intervals[(left>1.5)&(right>1.5)&(left<=2.5)&(right<=2.5)].sum()),
           'sf_1_to1_5_m':float(intervals[(left>1)&(right>1)&(left<=1.5)&(right<=1.5)].sum()),
           'sf_lt1_m':float(intervals[(left<1)&(right<1)].sum())}
    assert bands['sf_lt1_m']>=100 and min(v for k,v in bands.items() if k!='sf_lt1_m')>=200,bands
    own['first_target_md'] = float(own['design'][-1, 0])
    own['case'] = {'latest_sf': float(sf[samples[end]]), 'previous_sf': float(sf[samples[end - 1]]),
                   'first_dense_sf_le05_md': float(md[first]), 'latest_md': float(own['actual'][-1, 0]),
                   'latest_is_first_stored_sf_le05': True, 'obstacle': neighbor['name'],
                   'continuous_sf_band_lengths_m':bands}
    return [own, neighbor]


def main():
    db, _, _ = connect()
    try:
        config = q(db, 'SELECT config_version,algorithm_defaults_json FROM drilling_engineering_config ORDER BY config_version DESC LIMIT 1')[0]
    finally:
        db.rollback(); db.close()
    defaults = json.loads(config['algorithm_defaults_json'])
    records = generate_r() + generate_q(defaults)
    OUT.mkdir(parents=True, exist_ok=True)
    arrays = {}
    manifest = []
    for w in records:
        design, actual = w.pop('design'), w.pop('actual')
        bypass_reference=w.pop('bypass_reference',None)
        assert np.array_equal(design[:len(actual)], actual)
        w.update(design_rows=len(design), actual_rows=len(actual), wellhead=design[0, 3:6].tolist())
        for kind, a in [('design', design), ('actual', actual)]:
            arrays[w['name'] + ':' + kind] = a
        if bypass_reference is not None:arrays[w['name']+':bypass_reference']=bypass_reference
        manifest.append(w)
        print(w['name'], w['design_rows'], w['actual_rows'], w.get('case', ''), flush=True)
    np.savez_compressed(OUT / 'trajectories.npz', **arrays)
    dump(OUT / 'manifest.json', {'project': ROOT.name, 'surface_tvd_m': 0., 'straight_obstacle': '稳斜段', 'config_version': config['config_version'],
                                'algorithm_defaults': defaults, 'group_counts': COUNTS,
                                'type_definition': {'a': '稳斜直线障碍；扭方位-稳斜-扭方位', 'b': '稳斜直线障碍；三段扭方位',
                                                    'c': '圆弧障碍；扭方位-稳斜-扭方位', 'd': '圆弧障碍；三段扭方位'},
                                'wells': manifest})


if __name__ == '__main__':
    main()
