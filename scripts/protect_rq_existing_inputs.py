"""Read-only fingerprints of existing A-G and retained field engineering inputs."""
import argparse
import hashlib
import json
from pathlib import Path
from verify_ae_obstacle_paper import connect, q

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/rq-simulated-20261212'


def digest(rows):
    h = hashlib.sha256()
    for row in rows:
        h.update(json.dumps(row, ensure_ascii=False, sort_keys=True, default=str).encode() + b'\n')
    return h.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    db, _, _ = connect()
    old = json.loads((OUT / 'existing-inputs-before.json').read_text()) if args.verify else None
    tables = {}
    try:
        ids = old['well_ids'] if old else [r['well_id'] for r in q(db,
            "SELECT well_id FROM drilling_well WHERE well_name REGEXP '^模拟区块[A-G]-' "
            "OR well_name IN ('15/9-19','李20-24','李20-32H2') ORDER BY well_id")]
        marks = ','.join(['%s'] * len(ids))
        for table, where in [
            ('drilling_well', f'well_id IN ({marks})'),
            ('drilling_wellbore', f'well_id IN ({marks})'),
            ('drilling_trajectory_version', f'well_id IN ({marks})'),
            ('drilling_trajectory_head', f'wellbore_id IN (SELECT wellbore_id FROM drilling_wellbore WHERE well_id IN ({marks}))'),
            ('drilling_target', f'well_id IN ({marks})'),
            ('drilling_design_node', f'survey_version_id IN (SELECT survey_version_id FROM drilling_trajectory_version WHERE well_id IN ({marks}))')]:
            keys = [r['Column_name'] for r in q(db, f"SHOW KEYS FROM {table} WHERE Key_name='PRIMARY'")]
            rows = q(db, f'SELECT * FROM {table} WHERE {where} ORDER BY ' + ','.join(keys), ids)
            tables[table] = {'count': len(rows), 'sha256': digest(rows)}
        vids = [r['survey_version_id'] for r in q(db, f'SELECT survey_version_id FROM drilling_trajectory_version WHERE well_id IN ({marks}) ORDER BY survey_version_id', ids)]
        with db.cursor() as c:
            c.execute('SET SESSION group_concat_max_len=16777216')
        fields = [r['Field'] for r in q(db, 'SHOW COLUMNS FROM drilling_trajectory_station')]
        expression = "CONCAT_WS(','," + ','.join("COALESCE(CAST(`" + f + "` AS CHAR),'NULL')" for f in fields) + ')'
        stations = q(db, f'SELECT survey_version_id,COUNT(*) n,SHA2(GROUP_CONCAT({expression} ORDER BY md SEPARATOR \'|\'),256) sha256 '
                     'FROM drilling_trajectory_station WHERE survey_version_id IN (' + ','.join(['%s'] * len(vids)) + ') GROUP BY survey_version_id ORDER BY survey_version_id', vids)
        tables['drilling_trajectory_station'] = {'count': sum(r['n'] for r in stations), 'sha256': digest(stations)}
        result = {'project': ROOT.name, 'well_ids': ids, 'tables': tables}
        if args.verify:
            result['passed'] = tables == old['tables']
            assert result['passed'], {k: v for k, v in tables.items() if v != old['tables'][k]}
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / ('existing-inputs-after.json' if args.verify else 'existing-inputs-before.json')).write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
        print(json.dumps({k: v for k, v in result.items() if k != 'well_ids'}, ensure_ascii=False), flush=True)
    finally:
        db.rollback(); db.close()


if __name__ == '__main__':
    main()
