"""Read-only A-E obstacle audit against Wang et al. (2017), equations (3)-(11).

No business records, runtime caches, parameters or Office originals are written.
Direction lines are infinite; neighboring axes are finite measured polylines.
Every reference station is retained. The maximum minimum-curvature chord-height
bound is reported so a polyline approximation is never presented as analytic arcs.
"""
from pathlib import Path
import argparse
import hashlib
import json
import math
import sys
from datetime import datetime

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'algorithm-server'), str(ROOT / 'scripts')]
from purge_simulated_datasets import connect
from app.tasks.anticollision.evaluation import ErrorModelConfig, _prepare
from app.tasks.anticollision.collision_policy import scan_policy, prepare_neighbor_geometry
from app.shared.trajectory.min_curvature import SurveyStation

FIELDS = ('md', 'inclination', 'azimuth', 'north', 'east', 'tvd')


def q(db, sql, values=()):
    with db.cursor() as cursor:
        cursor.execute(sql, values)
        return cursor.fetchall()


def capture(folder):
    db, _, _ = connect()
    try:
        with db.cursor() as cursor:
            cursor.execute('SET TRANSACTION READ ONLY')
            cursor.execute('START TRANSACTION WITH CONSISTENT SNAPSHOT')
        config = q(db, 'SELECT config_version,algorithm_defaults_json FROM drilling_engineering_config ORDER BY config_version DESC LIMIT 1')[0]
        config['algorithm_defaults_json'] = json.loads(config['algorithm_defaults_json'])
        rows = q(db, """SELECT b.block_name,g.well_group_id,w.well_id,w.well_name,wb.wellbore_id,
             h.trajectory_kind,h.survey_version_id,v.reference_json FROM drilling_well w
             JOIN drilling_well_group g USING(well_group_id) JOIN drilling_block b USING(block_id)
             JOIN drilling_wellbore wb USING(well_id) JOIN drilling_trajectory_head h USING(wellbore_id)
             JOIN drilling_trajectory_version v ON v.survey_version_id=h.survey_version_id
             WHERE b.block_name REGEXP '^模拟区块[A-E]$'
             AND (h.trajectory_kind='ACTUAL' OR (h.trajectory_kind='DESIGN' AND w.well_name LIKE %s))
             ORDER BY b.block_name,w.well_name,h.trajectory_kind""", ('%绕障',))
        arrays = {}
        for i, row in enumerate(rows):
            vid = row['survey_version_id']
            stations = q(db, 'SELECT md,inclination,azimuth,north,east,tvd FROM drilling_trajectory_station WHERE survey_version_id=%s ORDER BY md', (vid,))
            a = np.array([[float(s[k]) for k in FIELDS] for s in stations])
            arrays[str(vid)] = a
            row['reference_json'] = json.loads(row['reference_json'])
            row['sha256_float64'] = hashlib.sha256(a.tobytes()).hexdigest()
            row['station_count'] = len(a)
            if row['trajectory_kind'] == 'DESIGN':
                row['targets'] = q(db, "SELECT target_id,target_name,geometry_json,tolerance_json FROM drilling_target WHERE well_id=%s AND status='ACTIVE' ORDER BY target_id", (row['well_id'],))
            if i % 50 == 0:
                print('loaded', i + 1, '/', len(rows), flush=True)
        bore_ids = [r['wellbore_id'] for r in rows if r['trajectory_kind'] == 'DESIGN']
        selections = q(db, 'SELECT * FROM drilling_neighbor_selection WHERE reference_wellbore_id IN (' + ','.join(['%s'] * len(bore_ids)) + ')', bore_ids)
        memberships = q(db, "SELECT g.well_group_id,x.wellbore_id FROM drilling_well_group_wellbore x JOIN drilling_well_group g USING(well_group_id) JOIN drilling_block b USING(block_id) WHERE b.block_name REGEXP '^模拟区块[A-E]$' ORDER BY g.well_group_id,x.wellbore_id")
        folder.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(folder / 'snapshot.npz', **arrays)
        (folder / 'snapshot.json').write_text(json.dumps({'captured_at':datetime.now().astimezone().isoformat(), 'config': config, 'versions': rows, 'neighbor_selection': selections, 'group_memberships':memberships}, ensure_ascii=False, indent=2, default=str) + '\n')
    finally:
        db.rollback()
        db.close()


def tangents(rows):
    i, a = np.deg2rad(rows[:, 1]), np.deg2rad(rows[:, 2])
    return np.column_stack((np.sin(i) * np.cos(a), np.sin(i) * np.sin(a), np.cos(i)))


def axis_distances(points, direction, offsets, *, chunk=64):
    """Exact point/line to finite polyline distance; no nearest-k pruning."""
    points = np.asarray(points, float)
    directions = np.broadcast_to(direction, points.shape) if direction is not None else None
    offsets = np.asarray(offsets, float)
    if directions is not None:
        assert np.allclose(np.linalg.norm(directions, axis=1), 1., atol=1e-12, rtol=0)
    origin = points[0]
    points = points - origin
    offsets = offsets - origin
    start, seg = offsets[:-1], np.diff(offsets, axis=0)
    lengths = np.einsum('ij,ij->i', seg, seg)
    distances, indices, fractions, along = [], [], [], []
    for k in range(0, len(points), chunk):
        relative = start[None, :, :] - points[k:k+chunk, None, :]
        if directions is not None:
            u = directions[k:k+chunk]
            axial = np.einsum('bij,bj->bi', relative, u)
            perpendicular = relative - axial[:, :, None] * u[:, None, :]
            projected_seg = seg[None, :, :] - (u @ seg.T)[:, :, None] * u[:, None, :]
            norm2 = np.einsum('bij,bij->bi', projected_seg, projected_seg)
            t = np.clip(-np.einsum('bij,bij->bi', perpendicular, projected_seg) / np.maximum(norm2, 1e-30), 0., 1.)
            delta = perpendicular + t[:, :, None] * projected_seg
        else:
            t = np.clip(-np.einsum('bij,ij->bi', relative, seg) / np.maximum(lengths, 1e-30), 0., 1.)
            delta = relative + t[:, :, None] * seg
        d2 = np.einsum('bij,bij->bi', delta, delta)
        at = np.argmin(d2, axis=1)
        owner = np.arange(len(at))
        distances.extend(np.sqrt(d2[owner, at]))
        indices.extend(at)
        fraction = t[owner, at]
        fractions.extend(fraction)
        if directions is not None:
            v = relative[owner, at] + fraction[:, None] * seg[at]
            along.extend(np.einsum('ij,ij->i', v, directions[k:k+chunk]))
    return np.array(distances), np.array(indices), np.array(fractions), np.array(along)


def sanity():
    offsets = np.array([[10., 3., -4.], [10., 3., 4.]])
    assert abs(axis_distances([[0, 0, 0]], [1, 0, 0], offsets)[0][0] - 3) < 1e-12
    assert abs(axis_distances([[0, 0, 0]], None, offsets)[0][0] - math.sqrt(109)) < 1e-12
    # Parallel lines and long crossing segments must retain interior minima.
    assert axis_distances([[0, 0, 0]], [1, 0, 0], [[-100, 2, 0], [100, 2, 0]])[0][0] == 2
    assert axis_distances([[0, 0, 0]], None, [[-100, 0, 0], [100, 0, 0]])[0][0] == 0
    # Independent constrained least-squares verification, including endpoints.
    from scipy.optimize import lsq_linear
    rng = np.random.default_rng(20261212)
    for i in range(80):
        p, s, segment, u = rng.normal(size=(4, 3)) * 10
        u /= np.linalg.norm(u)
        axes = np.array([s, s+segment])
        matrix = np.column_stack((u, -segment))
        solved = lsq_linear(matrix, s-p, bounds=([-np.inf, 0.], [np.inf, 1.]), tol=1e-13)
        expected = np.linalg.norm(matrix @ solved.x - (s-p))
        actual = axis_distances(p[None, :], u, axes)[0][0]
        assert abs(actual-expected) < 1e-7, (i,actual,expected)
        shifted = axis_distances((p+5e6)[None, :], u, axes+5e6)[0][0]
        assert abs(actual-shifted) < 2e-8, (i,actual,shifted)


def summary_first(md, values, limit, *, le=False):
    ids = np.flatnonzero(values <= limit if le else values < limit)
    idx = int(ids[0]) if len(ids) else None
    return {'first_md': float(md[idx]) if idx is not None else None,
            'first_distance_or_sf': float(values[idx]) if idx is not None else None,
            'previous_md':float(md[idx-1]) if idx is not None and idx>0 else None,
            'previous_distance_or_sf':float(values[idx-1]) if idx is not None and idx>0 else None,
            'first_index_in_eligible': idx, 'earlier_count': int(np.sum((values[:-1] <= limit) if le else (values[:-1] < limit))),
            'latest_is_first': idx == len(md)-1 if idx is not None else False}


def policy_from(defaults):
    raw = defaults['errorModel']
    names = {'modelVersion': 'model_version', 'sfMethod': 'sf_method', 'sigmaPaM': 'sigma_pa_m',
             'radiiMarginM': 'radii_margin_m', 'radiusMethod': 'radius_method', 'distanceMethod': 'distance_method',
             'curveToleranceM': 'curve_tolerance_m', 'referenceDiameterM': 'reference_diameter_m', 'neighborDiameterM': 'neighbor_diameter_m'}
    known = set(ErrorModelConfig.__dataclass_fields__)
    return ErrorModelConfig(**{names.get(k, k): v for k, v in raw.items() if names.get(k, k) in known})


def run(folder, output, skip_sf=False):
    sanity()
    meta = json.loads((folder / 'snapshot.json').read_text())
    arrays = np.load(folder / 'snapshot.npz')
    rows = meta['versions']
    actual = [r for r in rows if r['trajectory_kind'] == 'ACTUAL']
    design = [r for r in rows if r['trajectory_kind'] == 'DESIGN']
    assert len(actual) == 300 and len(design) == 10
    defaults = meta['config']['algorithm_defaults_json']
    model = policy_from(defaults)
    prepared = {}
    def prep(row):
        vid = row['survey_version_id']
        if vid not in prepared:
            a = arrays[str(vid)]
            u = row['reference_json'].get('uncertainty')
            prepared[vid] = _prepare([SurveyStation(*p) for p in a], float(defaults['scanStep']), model.for_survey(u))
        return prepared[vid]
    result = []
    for di, drow in enumerate(design):
        own = next(r for r in actual if r['wellbore_id'] == drow['wellbore_id'])
        a, d = arrays[str(own['survey_version_id'])], arrays[str(drow['survey_version_id'])]
        valid_targets = []
        for t in drow['targets']:
            g = json.loads(t['geometry_json'])
            if any(k in str(g) + t['target_name'] for k in ['终止点', '不约束', '无约束']):
                continue
            tp = np.array([g[k] for k in ('north', 'east', 'tvd')])
            at = int(np.argmin(np.linalg.norm(d[:, 3:6]-tp, axis=1)))
            # All ten current data sets have one genuine constrained T1 station.
            assert np.linalg.norm(d[at, 3:6]-tp) < .001
            valid_targets.append((float(np.linalg.norm(tp-a[-1, 3:6])), t, tp, at))
        _, target, tp, at = min(valid_targets, key=lambda r: r[0])
        ut = tangents(d[at:at+1])[0]
        first_nonvertical = int(np.flatnonzero(d[:, 1] > 1e-6)[0])
        kop = float(d[first_nonvertical-1, 0])
        # All ten actual endpoints precede the first target/horizontal extension.
        mask = (a[:, 0] > kop+1e-7) & (a[:, 0] <= d[at, 0]+1e-6)
        aa = a[mask]
        assert np.allclose(aa[-1], a[-1])
        md, points, directions = aa[:, 0], aa[:, 3:6], tangents(aa)
        neighbors = [r for r in actual if r['block_name'] == own['block_name'] and r['well_id'] != own['well_id']]
        assert len(neighbors) == 59
        center = np.full(len(aa), np.inf)
        d1 = np.full(len(aa), np.inf)
        current_sf = np.full(len(aa), np.inf)
        pairs = []
        for j, neighbor in enumerate(neighbors):
            n = arrays[str(neighbor['survey_version_id'])]
            coords = n[:, 3:6]
            cd, ci, cf, _ = axis_distances(points, None, coords)
            ld, li, lf, la = axis_distances(points, directions, coords)
            td, ti, tf, ta = axis_distances(tp[None, :], ut, coords)
            np.minimum(center, cd, out=center)
            np.minimum(d1, ld, out=d1)
            ns = None
            if not skip_sf:
                amd, ap, ai, az, au = prep(own)
                nmd, np_, ni, nz, nu = prep(neighbor)
                selected = np.isin(amd, md)  # _prepare preserves the original eligible MDs.
                assert int(np.sum(selected)) == len(md)
                su = {**au, 'radius_m': au['radius_m'][selected], 'covariance_nev_m2': None if au['covariance_nev_m2'] is None else au['covariance_nev_m2'][selected]}
                scanned = scan_policy(amd[selected], ap[selected], ai[selected], az[selected], su,
                                      (nmd, np_, nu), model, neighbor_geometry=prepare_neighbor_geometry(np_), metrics_only=True)
                ns = scanned['sf']
                np.minimum(current_sf, ns, out=current_sf)
            def nearest(index, fraction):
                return float(n[index, 0]+fraction*(n[index+1, 0]-n[index, 0]))
            pairs.append({'neighbor': neighbor['well_name'], 'neighbor_survey_version_id': neighbor['survey_version_id'],
                          'same_group': neighbor['well_group_id'] == own['well_group_id'],
                          'center_latest_m': float(cd[-1]), 'center_first_lt20': summary_first(md, cd, 20),
                          'd1_latest_m': float(ld[-1]), 'd2_m': float(td[0]),
                          'd1_minus20_m': float(ld[-1]-20), 'd2_minus20_m': float(td[0]-20),
                          'd1_neighbor_md': nearest(li[-1], lf[-1]), 'd1_along_line_m': float(la[-1]),
                          'd2_neighbor_md': nearest(ti[0], tf[0]), 'd2_along_line_m': float(ta[0]),
                          'd1_first_lt20': summary_first(md, ld, 20),
                          'latest_sf': None if ns is None else float(ns[-1]),
                          'first_sf_le1_5': None if ns is None else summary_first(md, ns, 1.5, le=True)})
        controlling = min(pairs, key=lambda p: p['center_latest_m'])
        paper1, paper2 = min(pairs, key=lambda p: p['d1_latest_m']), min(pairs, key=lambda p: p['d2_m'])
        paper_any = np.minimum(d1, min(p['d2_m'] for p in pairs))
        item = {'well': own['well_name'], 'well_id': own['well_id'], 'wellbore_id': own['wellbore_id'],
                'actual_survey_version_id': own['survey_version_id'], 'design_survey_version_id': drow['survey_version_id'],
                'block': own['block_name'], 'latest_md': float(md[-1]), 'eligible_from_md': float(md[0]),
                'vertical_end_md': kop, 'eligible_points': len(md), 'target_name': target['target_name'],
                'target_design_md': float(d[at, 0]), 'target_coordinates_m': tp.tolist(),
                'target_distance_m': float(np.linalg.norm(tp-points[-1])),
                'd1_min_latest_m': paper1['d1_latest_m'], 'd1_min_neighbor': paper1['neighbor'],
                'd2_min_m': paper2['d2_m'], 'd2_min_neighbor': paper2['neighbor'],
                'paper_latest_lt20': bool(paper_any[-1] < 20), 'paper_any_first_lt20': summary_first(md, paper_any, 20),
                'd1_any_first_lt20': summary_first(md, d1, 20),
                'center_latest_m': float(center[-1]), 'center_any_first_lt20': summary_first(md, center, 20),
                'center_any_first_le5': summary_first(md, center, 5, le=True),
                'sf_latest': None if skip_sf else float(current_sf[-1]),
                'sf_any_first_le1_5': None if skip_sf else summary_first(md, current_sf, 1.5, le=True),
                'closest_current_neighbor': controlling['neighbor'], 'same_neighbor_paper_distances': controlling,
                'latest_effective_neighbor_count_lt20': sum(p['center_latest_m'] < 20 for p in pairs),
                'all_pairs': pairs}
        membership_ids = {m['wellbore_id'] for m in meta.get('group_memberships',[]) if m['well_group_id']==own['well_group_id']}
        associated = [n for n in neighbors if n['wellbore_id'] in membership_ids]
        associated_names = {n['well_name'] for n in associated}
        associated_pairs = [p for p in pairs if p['neighbor'] in associated_names]
        item['group_associated_scope'] = {
            'note':'Group membership only; manual inclusion, compatibility and dynamic screening still apply in the service',
            'neighbor_count':len(associated_pairs),
            'd1_min_latest_m':min((p['d1_latest_m'] for p in associated_pairs),default=None),
            'd2_min_m':min((p['d2_m'] for p in associated_pairs),default=None),
            'same_current_closest_neighbor_in_scope':controlling['neighbor'] in associated_names}
        if not skip_sf:
            item['sf_or_center_latest_is_first'] = bool(np.flatnonzero((current_sf<=1.5)|(center<=5))[0] == len(md)-1) if np.any((current_sf<=1.5)|(center<=5)) else False
        result.append(item)
        print(di+1, own['well_name'], 'center=',round(center[-1],6),'d1=',round(paper1['d1_latest_m'],6), 'd2=',round(paper2['d2_m'],6), 'sf=',item['sf_latest'],flush=True)
        # Preserve completed wells in memory for repeated geometry/uncertainty input.
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps({'status':'IN_PROGRESS', 'wells':result},ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    max_sagitta = 0.
    for row in actual:
        a = arrays[str(row['survey_version_id'])]
        u = tangents(a)
        beta = np.arctan2(np.linalg.norm(np.cross(u[:-1],u[1:]),axis=1),np.einsum('ij,ij->i',u[:-1],u[1:]))
        sagitta = np.diff(a[:,0])*np.where(beta>1e-10,(1-np.cos(beta/2))/np.maximum(beta,1e-30),0)
        max_sagitta = max(max_sagitta,float(sagitta.max()))
    report = {'status':'COMPLETED','project':'realtime-drilling-engineering-system','date':'2026-12-12',
              'config_version':meta['config']['config_version'],
              'captured_at':meta.get('captured_at'),
              'definitions':{'d1':'Infinite tangent line at current measurement to finite neighboring ACTUAL axis',
                             'd2':'Infinite tangent line at nearest constrained upcoming target T1 to finite neighboring ACTUAL axis',
                             'reference_scope':'After first vertical design section, before horizontal extension; every stored measured point',
                             'neighbor_scope':'Other 59 complete current ACTUAL trajectories in the same block',
                             'delta':'distance - 20m; negative is inside 20m',
                             'first':'first stored eligible measured station, not a continuous crossing root'},
              'configuration':{'thresholds':defaults['thresholds'],'error_model':defaults['errorModel'],
                               'collision_scenario':{k:defaults['planning']['scenarios']['COLLISION'][k] for k in ['minimumSf','nativeOptions']}},
              'max_neighbor_mc_chord_height_m':max_sagitta,
              'geometry_self_checks':'4 analytic cases + 80 independent scipy bounded least-squares cases + 80 translation-invariance cases passed',
              'counts':{'obstacle_wells':len(result),
                        'latest_paper_any_lt20':sum(r['paper_latest_lt20'] for r in result),
                        'latest_is_first_paper_any_lt20':sum(r['paper_any_first_lt20']['latest_is_first'] for r in result),
                        'latest_is_first_d1_lt20':sum(r['d1_any_first_lt20']['latest_is_first'] for r in result),
                        'latest_is_first_center_lt20':sum(r['center_any_first_lt20']['latest_is_first'] for r in result),
                        'latest_is_first_sf_or_center':None if skip_sf else sum(r['sf_or_center_latest_is_first'] for r in result)},
              'input_versions':[ {k:r[k] for k in ('well_name','survey_version_id','trajectory_kind','station_count','sha256_float64')} for r in rows],
              'neighbor_selection':meta['neighbor_selection'], 'wells':result}
    sources = [Path(__file__), ROOT/'algorithm-server/app/tasks/anticollision/evaluation.py',
               ROOT/'algorithm-server/app/tasks/anticollision/collision_policy.py',
               ROOT/'algorithm-server/app/tasks/replanning/scenarios.py']
    report['audit_source_sha256'] = {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    print(json.dumps(report['counts']),flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot',type=Path,default=ROOT/'.local-runtime/obstacle-paper-review-20261212')
    parser.add_argument('--output',type=Path,default=ROOT/'docs/verification/ae-obstacle-paper-20261212.json')
    parser.add_argument('--capture',action='store_true')
    parser.add_argument('--skip-sf',action='store_true')
    args=parser.parse_args()
    for path in [args.snapshot,args.output]:
        if not path.resolve().is_relative_to(ROOT):parser.error('Outputs must stay inside realtime-drilling-engineering-system')
    if args.capture:capture(args.snapshot)
    run(args.snapshot,args.output,args.skip_sf)
