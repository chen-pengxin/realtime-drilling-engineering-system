"""Read back confirmed sources and recheck the first d1 event against all neighbors."""
from concurrent.futures import ThreadPoolExecutor
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from redesign_obstacle_d1 import reduce
from search_obstacle_forward import Geometry
from verify_ae_obstacle_paper import capture, connect, q, tangents, axis_distances, sanity

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/obstacle-redesign-20261212'
SNAP = OUT / 'database-after'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--reuse-snapshot', action='store_true')
    args = parser.parse_args()
    sanity()
    if not args.reuse_snapshot:
        capture(SNAP)
    meta = json.loads((SNAP / 'snapshot.json').read_text())
    arrays = dict(np.load(SNAP / 'snapshot.npz'))
    accepted = json.loads((OUT / 'joint-acceptance.json').read_text())
    manifest = {r['well']: r for r in json.loads((OUT / 'export-manifest.json').read_text())}
    originals = json.loads((ROOT / '.local-runtime/obstacle-paper-review-20261212/snapshot.json').read_text())
    old_actual = {r['well_id']: r for r in originals['versions'] if r['trajectory_kind'] == 'ACTUAL'}
    actual = [r for r in meta['versions'] if r['trajectory_kind'] == 'ACTUAL']
    designs = [r for r in meta['versions'] if r['trajectory_kind'] == 'DESIGN']
    assert len(actual) == 300 and len(designs) == 10
    db, env, _ = connect()
    profile = Path(env.get('RUOYI_PROFILE', str(ROOT / '.local-runtime/uploadPath'))).resolve()
    sources = {}
    for r in accepted['wells']:
        own = next(a for a in actual if a['well_id'] == r['well_id'])
        vid = own['survey_version_id']
        row = q(db, 'SELECT * FROM drilling_trajectory_version WHERE survey_version_id=%s', (vid,))[0]
        assert q(db, "SELECT survey_version_id FROM drilling_trajectory_head WHERE wellbore_id=%s AND trajectory_kind='ACTUAL'", (r['wellbore_id'],))[0]['survey_version_id'] == vid
        source = q(db, 'SELECT * FROM data_file WHERE file_id=%s', (row['source_file_id'],))[0]
        assert source['confirmed_at'] is not None and source['status'] == 'ACTIVE'
        assert row['source_file_id'] not in [f['file_id'] for f in json.loads((OUT / 'protection-before.json').read_text())['old_actual_files']]
        revision = q(db, 'SELECT revision_type FROM drilling_trajectory_revision WHERE survey_version_id=%s', (vid,))[0]
        assert revision['revision_type'] == 'FULL', (r['well'], revision['revision_type'])
        path = (profile / source['object_key']).resolve(); assert path.is_relative_to(profile)
        assert hashlib.sha256(path.read_bytes()).hexdigest() == manifest[r['well']]['xlsx_sha256']
        now_u = own['reference_json']['uncertainty']
        old_u = old_actual[r['well_id']]['reference_json']['uncertainty']
        assert {k: v for k, v in now_u.items() if k != 'confirmed_at'} == {k: v for k, v in old_u.items() if k != 'confirmed_at'}
        sources[r['well']] = {'survey_version_id': vid, 'file_id': source['file_id'],
                              'mode': revision['revision_type'], 'confirmed': True}
    db.rollback(); db.close()

    def audit(r):
        own = next(a for a in actual if a['well_id'] == r['well_id'])
        design = next(a for a in designs if a['well_id'] == r['well_id'])
        assert design['survey_version_id'] == r['baseline_design_version']
        a = arrays[str(own['survey_version_id'])]
        candidate = np.load(OUT / 'forward' / (r['well'] + '.npz'))['actual']
        expected = reduce(np.round(candidate[:, 0], 6), np.round(candidate[:, 1], 6),
                          np.round(candidate[:, 2], 6) % 360, np.round(candidate[0, 3:6], 6))
        assert a.shape == candidate.shape, (r['well'], a.shape, candidate.shape)
        assert np.max(np.abs(a[:, :3] - np.round(candidate[:, :3], 6))) < 2e-6
        assert np.max(np.abs(a[:, 3:6] - expected[:, 3:6])) < 3e-5
        d = arrays[str(design['survey_version_id'])]
        kop = d[np.flatnonzero(d[:, 1] > 1e-6)[0] - 1, 0]
        ids = np.flatnonzero(a[:, 0] > kop + 1e-7)
        ns = [n for n in actual if n['block_name'] == own['block_name'] and n['well_id'] != own['well_id']]
        assert len(ns) == 59
        distance, owners, along = Geometry(ns, arrays, 1).scan(a[ids])
        start = int(np.flatnonzero(distance >= 20)[0])
        first = start + int(np.flatnonzero(distance[start:] < 20)[0])
        assert first == len(ids) - 1 and np.all(distance[start:-1] >= 20), r['well']
        target = next(t for t in design['targets'] if '无约束' not in t['geometry_json'])
        g = json.loads(target['geometry_json']); tp = np.array([g[k] for k in ('north', 'east', 'tvd')])
        ti = np.argmin(np.linalg.norm(d[:, 3:6] - tp, axis=1))
        trigger = ns[int(owners[-1])]
        d2 = float(axis_distances(tp[None, :], tangents(d[ti:ti+1])[0],
                                  arrays[str(trigger['survey_version_id'])][:, 3:6])[0][0])
        gap = float(np.linalg.norm(a[-1, 3:6] - tp))
        assert d2 > 10 and gap > 200
        assert np.all(a[a[:, 0] <= kop, 1:3] == 0)
        return {'well': r['well'], **sources[r['well']], 'stations': len(a),
                'latest_md': float(a[-1, 0]), 'safe_start_md': float(a[ids[start], 0]),
                'previous_d1_m': float(distance[-2]), 'latest_d1_m': float(distance[-1]),
                'trigger_neighbor': trigger['well_name'], 'd2_m': d2, 'delta2_m': d2 - 20,
                'direction_line_nearest_along_m': float(along[-1]), 'target_gap_m': gap,
                'latest_is_first': True, 'neighbors': len(ns), 'design_unchanged': True}

    with ThreadPoolExecutor(max_workers=2) as pool:
        wells = list(pool.map(audit, accepted['wells']))
    report = {'passed': True, 'project': ROOT.name, 'snapshot_time': meta['captured_at'],
              'criteria': accepted['criteria'], 'wells': wells,
              'limitations': ['d1/d2 use infinite direction lines and finite complete neighbor axes.',
                              'First event refers to retained survey stations after the earliest safe station.',
                              'Paper distances do not replace the system SF alarm or prove a feasible replanning solution.']}
    (OUT / 'database-acceptance.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


if __name__ == '__main__':
    main()
