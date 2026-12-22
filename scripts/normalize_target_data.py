#!/usr/bin/env python3
"""Normalize existing target records. Default: preview; --apply: backup and update."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
import json
import math
from pathlib import Path

from purge_simulated_datasets import connect

AXES = ('longitudinal_tolerance_m', 'lateral_tolerance_m', 'vertical_tolerance_m')
COORDS = ('north', 'east', 'tvd')
BACKUPS = Path(__file__).resolve().parents[1] / '.local-backups'


def positive(*values):
    for v in values:
        try:
            n = float(v)
        except (ValueError, TypeError):
            continue
        if math.isfinite(n) and n > 0:
            return n
    return None


def shape_of(row):
    g = row['geometry']
    s = {**g, **(g.get('geometry') or {})}
    raw = g.get('shape')
    if isinstance(raw, dict):
        s.update(raw)
        raw = raw.get('type') or raw.get('kind')
    label = str(raw or s.get('type') or s.get('kind') or row['target_type']).upper()
    if any(x in label for x in ('RECT', '矩形', 'BOX', '盒', '长方体')):
        return 'RECTANGLE', s
    if any(x in label for x in ('CIRCLE', '圆', 'SPHERE', '球')):
        return 'CIRCLE', s
    return 'POINT', s


def dimensions(row):
    kind, s = shape_of(row)
    t = row['tolerance']
    sizes = []
    for axis, dim in zip(AXES, ('length', 'width', 'height')):
        full = positive(s.get(dim + '_m'), s.get(dim))
        sizes.append(positive(s.get(axis), t.get(axis), full / 2 if full else None))
    if kind == 'POINT' and not any(sizes):
        sizes = [positive(s.get('tolerance_' + k), t.get('tolerance_' + k))
                 for k in COORDS]
    radius = positive(s.get('radius_m'), s.get('radius'), t.get('radius_m'), t.get('radius'))
    return radius, sizes


def target_update(row, kind, sibling, angles):
    source_kind, s = shape_of(row)
    radius, (longitudinal, lateral, vertical) = dimensions(row)
    if sibling:
        sr, (slong, slat, svert) = dimensions(sibling)
    else:
        sr, slong, slat, svert = None, None, None, None
    g, t = dict(row['geometry']), dict(row['tolerance'])
    for key in ('shape', 'type', 'kind', 'geometry', 'radius', 'radius_m', 'length', 'length_m',
                'width', 'width_m', 'height', 'height_m', *AXES):
        g.pop(key, None)
    for key in ('radius', 'radius_m', *AXES):
        t.pop(key, None)
    g['shape'] = kind
    # Solver requests already carry their own region kind and native tolerances.
    if 'kind' in row['geometry']:
        g['kind'] = kind
    if kind == 'CIRCLE':
        # For a former rectangle, the largest disk inside its window uses its smaller half span.
        r = radius or (min(lateral, vertical) if lateral and vertical else None) or sr
        if r is None and slat and svert:
            r = min(slat, svert)
        if r is None:
            vals = [v for v in (longitudinal, lateral, vertical) if v is not None]
            r = min(vals) if vals else None
        if not r:
            raise ValueError(f"圆形靶缺少有依据的半径: {row['target_id']}")
        g['radius'] = t['radius'] = r
        if source_kind == 'RECTANGLE' and angles is not None and 'dip_angle' not in s:
            inc, azi = map(float, angles)
            g['dip_angle'] = min(inc, 180 - inc)
            g['dip_direction'] = (azi + (180 if inc <= 90 else 0)) % 360
        for key in ('dip_angle', 'dip_direction'):
            if key in s:
                g[key] = s[key]
        if longitudinal:
            g[AXES[0]] = t[AXES[0]] = longitudinal
    else:
        # Keep each original half span. A disk without a matching same-well window
        # supplies the half spans of a rectangle inscribed in that disk.
        disk_half = radius / math.sqrt(2) if radius else None
        lateral, vertical = lateral or slat or disk_half, vertical or svert or disk_half
        longitudinal = longitudinal or slong
        if not lateral or not vertical:
            raise ValueError(f"矩形靶缺少有依据的横向或上下允许偏差: {row['target_id']}")
        for key, size in zip(AXES, (longitudinal, lateral, vertical)):
            if size is not None:
                g[key] = t[key] = size
        inc, azi = angles if angles is not None else (90, 0)
        g['target_plane_inclination_deg'] = float(s.get('target_plane_inclination_deg', inc))
        g['target_plane_azimuth_deg'] = float(s.get('target_plane_azimuth_deg', s.get('axis_azimuth_deg', azi))) % 360
    return g, t


def collection(cursor, lock=False):
    cursor.execute('SELECT * FROM drilling_target ORDER BY target_id' + (' FOR UPDATE' if lock else ''))
    all_rows = cursor.fetchall()
    cursor.execute('SELECT target_id,well_id FROM trajectory_plan WHERE target_id IS NOT NULL')
    owners = defaultdict(set)
    for plan in cursor.fetchall():
        owners[plan['target_id']].add(plan['well_id'])
    by_well = defaultdict(list)
    for row in all_rows:
        row['geometry'] = json.loads(row['geometry_json'] or '{}')
        row['tolerance'] = json.loads(row['tolerance_json'] or '{}')
        linked = owners[row['target_id']]
        row['owner'] = row['well_id'] or (next(iter(linked)) if len(linked) == 1 else None)
        if row['owner'] and row['well_id'] and row['status'] == 'ACTIVE':
            by_well[row['owner']].append(row)
    cursor.execute('''SELECT w.well_id,w.well_type,w.metadata_json,w.wellhead_n,w.wellhead_e,
         v.survey_version_id,v.reference_json,s.inclination,s.azimuth
        FROM drilling_well w LEFT JOIN drilling_trajectory_version v ON v.survey_version_id=(
          SELECT d.survey_version_id FROM drilling_trajectory_version d
          WHERE d.well_id=w.well_id AND d.trajectory_kind='DESIGN'
          ORDER BY d.is_current DESC,d.trajectory_version_no DESC,d.version_no DESC,d.survey_version_id DESC LIMIT 1)
        LEFT JOIN drilling_trajectory_station s ON s.station_id=(
          SELECT st.station_id FROM drilling_trajectory_station st WHERE st.survey_version_id=v.survey_version_id
          ORDER BY st.md DESC LIMIT 1)''')
    wells = {w['well_id']: w for w in cursor.fetchall()}
    return all_rows, by_well, wells


def classification(row, well):
    if well:
        meta = json.loads(well['metadata_json'] or '{}')
        labels = [str(well['well_type'] or ''), str(meta.get('well_subtype', ''))]
        if any(x in ('HORIZONTAL', '水平井') for x in labels):
            return 'RECTANGLE'
        if 'VERTICAL' in labels or '直井' in labels:
            return 'CIRCLE'
        if well['inclination'] is not None:
            return 'RECTANGLE' if 88 <= well['inclination'] <= 92 else 'CIRCLE'
    return shape_of(row)[0] if shape_of(row)[0] != 'POINT' else 'CIRCLE'


def target_angles(cursor, row, well):
    if not well or not well['survey_version_id']:
        return None
    g = row['geometry']
    p = [float(g[k]) for k in COORDS]
    ref = json.loads(well['reference_json'] or '{}')
    absolute_target = g.get('coordinate_type') != 'OFFSET'
    offsets = bool(ref.get('coordinates_are_offsets'))
    if absolute_target == offsets:
        sign = -1 if offsets else 1
        for i, key in enumerate(COORDS[:2]):
            origin = ref.get('origin_' + key, ref.get('wellhead_' + key, well['wellhead_' + key[0]]))
            if origin is None:
                raise ValueError(f"无法归算靶面方向: {row['target_id']}")
            p[i] += sign * float(origin)
    cursor.execute('''SELECT inclination,azimuth FROM drilling_trajectory_station WHERE survey_version_id=%s
        ORDER BY POW(north-%s,2)+POW(east-%s,2)+POW(tvd-%s,2),md LIMIT 1''', (well['survey_version_id'], *p))
    found = cursor.fetchone()
    return (found['inclination'], found['azimuth']) if found else None


def preview(cursor, lock=False):
    rows, by_well, wells = collection(cursor, lock)
    updates, inventory, sources = [], Counter(), Counter()
    for row in rows:
        well = wells.get(row['owner'])
        kind = classification(row, well)
        source = shape_of(row)[0]
        peers = [r for r in by_well[row['owner']] if r['target_id'] != row['target_id'] and shape_of(r)[0] != 'POINT']
        peer = min(peers, key=lambda r: (shape_of(r)[0] != kind, r['target_name'] != 'T1', r['target_id']), default=None)
        angles = target_angles(cursor, row, well) if kind == 'RECTANGLE' or source == 'RECTANGLE' else None
        g, t = target_update(row, kind, peer, angles)
        for field in COORDS:
            assert math.isfinite(float(g[field])) and g[field] == row['geometry'][field]
        inventory[kind] += 1
        sources[f'{source}->{kind}'] += 1
        if (kind, g, t) != (row['target_type'], row['geometry'], row['tolerance']):
            updates.append((row, kind, g, t))
    return rows, updates, inventory, sources


def backup(updates):
    BACKUPS.mkdir(mode=0o700, exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    path = BACKUPS / f'target-data-before-{stamp}.json'
    with path.open('x', encoding='utf-8') as f:
        json.dump([dict(id=r['target_id'], old=[r['target_type'], r['geometry'], r['tolerance']],
                        new=[k, g, t], update_time=r['update_time']) for r, k, g, t in updates],
                  f, ensure_ascii=False, default=str, indent=2)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--apply', action='store_true')
    mode.add_argument('--restore', type=Path)
    args = parser.parse_args()
    with connect()[0] as db, db.cursor() as cursor:
        if args.restore:
            path = args.restore.resolve()
            if path.parent != BACKUPS or not path.name.startswith('target-data-before-'):
                parser.error('回退文件须为本项目内创建的靶区备份')
            data = json.loads(path.read_text(encoding='utf-8'))
            for item in data:
                cursor.execute('SELECT target_type,geometry_json,tolerance_json FROM drilling_target WHERE target_id=%s FOR UPDATE', (item['id'],))
                r = cursor.fetchone()
                if not r or [r['target_type'], json.loads(r['geometry_json']), json.loads(r['tolerance_json'])] != item['new']:
                    raise ValueError(f"靶区 {item['id']} 已变化，取消回退")
                k, g, t = item['old']
                cursor.execute('UPDATE drilling_target SET target_type=%s,geometry_json=%s,tolerance_json=%s,update_time=%s WHERE target_id=%s',
                               (k, json.dumps(g, ensure_ascii=False), json.dumps(t, ensure_ascii=False), item['update_time'], item['id']))
            db.commit()
            print(f'已回退 {len(data)} 条靶区')
            return
        rows, changes, inventory, sources = preview(cursor, args.apply)
        print(f'总数={len(rows)} 待改={len(changes)} 分布={dict(inventory)} 转换={dict(sources)}')
        if args.apply and changes:
            path = backup(changes)
            for row, kind, g, t in changes:
                cursor.execute('UPDATE drilling_target SET target_type=%s,geometry_json=%s,tolerance_json=%s WHERE target_id=%s',
                               (kind, json.dumps(g, ensure_ascii=False), json.dumps(t, ensure_ascii=False), row['target_id']))
                assert cursor.rowcount == 1
            after, remaining, result, _ = preview(cursor)
            immutable = lambda data: [(r['target_id'], r['well_group_id'], r['well_id'], r['target_name'], r['status'],
                                       tuple(r['geometry'][k] for k in COORDS)) for r in data]
            assert not remaining and result == inventory and immutable(after) == immutable(rows)
            db.commit()
            print(f'已更新 {len(changes)} 条，备份：{path}')


if __name__ == '__main__':
    main()
