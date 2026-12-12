"""Compare retained engineering inputs by original primary keys and row digests."""
import argparse
import hashlib
import json
from pathlib import Path

from verify_ae_obstacle_paper import connect, q

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/obstacle-redesign-20261212'


def digest_rows(rows):
    h = hashlib.sha256()
    for row in rows:
        h.update(json.dumps(row, ensure_ascii=False, sort_keys=True, default=str).encode())
        h.update(b'\n')
    return h.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--establish', action='store_true')
    args = parser.parse_args()
    before = json.loads((OUT / 'protection-before.json').read_text())
    db, env, _ = connect()
    tables = {}
    failures = []
    for table, spec in before['tables'].items():
        if table == 'drilling_trajectory_station':
            continue
        key = spec['key']
        ids = spec['ids']
        where = f'`{key}` IN (' + ','.join(['%s'] * len(ids)) + ')'
        values = list(ids)
        if table == 'drilling_trajectory_head':
            versions = before['tables']['drilling_trajectory_version']['ids']
            where += (' AND survey_version_id IN (' + ','.join(['%s'] * len(versions)) + ')')
            values.extend(versions)
        rows = q(db, f'SELECT * FROM `{table}` WHERE {where} ORDER BY `{key}`', values)
        table_hash = digest_rows(rows)
        if args.establish and (len(rows) != spec['count'] or table_hash != spec['sha256']):
            failures.append({'table': table, 'issue': 'original baseline differs'})
        # Uploaded sources owned by this replacement legitimately change on confirmation.
        if table == 'data_file':
            rows = [row for row in rows if row['file_id'] not in (3478, 3479)]
        tables[table] = {
            'count': len(rows), 'sha256': digest_rows(rows),
            'row_hashes': {str(row[key]) + (':' + row['trajectory_kind'] if table == 'drilling_trajectory_head' else ''): digest_rows([row]) for row in rows},
        }
        print(table, len(rows), flush=True)
    with db.cursor() as cursor:
        cursor.execute('SET SESSION group_concat_max_len=16777216')
    fields = [r['Field'] for r in q(db, 'SHOW COLUMNS FROM drilling_trajectory_station')]
    expression = "CONCAT_WS(','," + ','.join(
        "COALESCE(CAST(`" + f + "` AS CHAR),'NULL')" for f in fields) + ')'
    vids = [r['survey_version_id'] for r in before['station_digests']]
    stations = q(db, f'SELECT survey_version_id,COUNT(*) n,SHA2(GROUP_CONCAT({expression} '
                 "ORDER BY md SEPARATOR '|'),256) sha256 FROM drilling_trajectory_station "
                 'WHERE survey_version_id IN (' + ','.join(['%s'] * len(vids)) +
                 ') GROUP BY survey_version_id ORDER BY survey_version_id', vids)
    if stations != before['station_digests']:
        prev = {r['survey_version_id']: r for r in before['station_digests']}
        now = {r['survey_version_id']: r for r in stations}
        failures.append({'table': 'drilling_trajectory_station',
                         'changed_versions': [vid for vid in prev if prev[vid] != now.get(vid)]})
    profile = Path(env.get('RUOYI_PROFILE', str(ROOT / '.local-runtime/uploadPath'))).resolve()
    checked_files = 0
    for f in before['protected_files']:
        if f['file_id'] in (3478, 3479):
            continue
        path = (profile / f['object_key']).resolve()
        assert path.is_relative_to(profile)
        sha = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
        if sha != f['sha256']:
            failures.append({'file_id': f['file_id'], 'issue': 'protected source bytes differ'})
        checked_files += 1
    if not args.establish:
        expanded = json.loads((OUT / 'protection-expanded-before.json').read_text())
        for table, spec in expanded['tables'].items():
            if tables[table] != spec:
                old = spec['row_hashes']; new = tables[table]['row_hashes']
                failures.append({'table': table, 'changed_ids': [i for i in old if old[i] != new.get(i)]})
    report = {'passed': not failures, 'tables': tables,
              'station_versions': len(stations), 'stations': sum(r['n'] for r in stations),
              'protected_source_files': checked_files, 'failures': failures}
    output = 'protection-expanded-before.json' if args.establish else 'protection-after.json'
    (OUT / output).write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    db.rollback(); db.close()
    print(json.dumps({k: v for k, v in report.items() if k != 'tables'}, ensure_ascii=False), flush=True)
    assert report['passed'], failures


if __name__ == '__main__':
    main()
