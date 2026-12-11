#!/usr/bin/env python3
"""Remove only the 133 identified, unconfirmed uploads from this import attempt."""
import argparse
import hashlib
import json
from pathlib import Path

from purge_simulated_datasets import ROOT, connect

OUT = ROOT / 'outputs/pending-file-cleanup-20261211'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    db, env, _ = connect()
    assert not env.get('DRILLING_STORAGE_ENDPOINT'), 'Remote storage requires separate verification'
    copies = ROOT / 'outputs/import-ae-20261211/模拟数据集'
    hashes = {hashlib.sha256(p.read_bytes()).hexdigest() for p in copies.rglob('*') if p.is_file()}
    ids = list(range(1977, 2110))
    placeholders = ','.join(['%s'] * len(ids))

    def query(sql, values=()):
        with db.cursor() as cursor:
            cursor.execute(sql, values)
            return cursor.fetchall()

    def protected():
        result = {}
        for table, key, where in [
            ('drilling_well', 'well_id', ''),
            ('drilling_wellbore', 'wellbore_id', ''),
            ('drilling_trajectory_version', 'survey_version_id', ''),
            ('drilling_trajectory_station', 'station_id', ''),
            ('data_file', 'file_id', f'WHERE file_id NOT IN ({placeholders})'),
        ]:
            digest, count = hashlib.sha256(), 0
            # Bounded batches include every stored field, including F/G and experimental data.
            last = -1
            while True:
                clause = where + (' AND ' if where else 'WHERE ') + f'{key}>%s'
                rows = query(f'SELECT * FROM {table} {clause} ORDER BY {key} LIMIT 10000',
                             ([*ids] if where else []) + [last])
                if not rows:
                    break
                for row in rows:
                    digest.update(json.dumps(row, sort_keys=True, default=str).encode())
                count += len(rows)
                last = rows[-1][key]
            result[table] = {'count': count, 'sha256': digest.hexdigest()}
        return result

    files = query(f'SELECT * FROM data_file WHERE file_id IN ({placeholders}) ORDER BY file_id FOR UPDATE', ids)
    assert len(files) in (0, 133), 'Upload inventory changed; refusing partial selection'
    if not files:
        print('Identified uploads already absent')
        db.rollback()
        db.close()
        return
    assert all(f['confirmed_at'] is None and f['sha256'] in hashes for f in files)
    assert {f['well_group_id'] for f in files} == {80, 81, 82}
    refs = query("SELECT TABLE_NAME,COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE WHERE CONSTRAINT_SCHEMA=DATABASE() AND REFERENCED_TABLE_NAME='data_file'")
    for ref in refs:
        if ref['TABLE_NAME'] in {'drilling_file_parse_cache', 'drilling_file_purpose'}:
            continue
        assert not query(f"SELECT 1 FROM `{ref['TABLE_NAME']}` WHERE `{ref['COLUMN_NAME']}` IN ({placeholders}) LIMIT 1", ids), ref
    profile = Path(env['RUOYI_PROFILE']).resolve()
    originals = {}
    for file in files:
        path = (profile / file['object_key']).resolve()
        assert path.is_relative_to(profile) and path != profile
        assert not query('SELECT 1 FROM data_file WHERE object_key=%s AND file_id NOT IN (' + placeholders + ') LIMIT 1', [file['object_key'], *ids])
        content = path.read_bytes()
        assert hashlib.sha256(content).hexdigest() == file['sha256']
        originals[path] = content
    before = protected()
    report = {'project': ROOT.name, 'file_ids': ids, 'count': len(files),
              'preserved_later_upload_ids': [2110, 2111], 'protected_before': before,
              'executed': False}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / '清理结果.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    if not args.execute:
        db.rollback()
        db.close()
        print('Verified 133 originals and database dependencies; dry run only')
        return
    try:
        with db.cursor() as cursor:
            for table in ['drilling_file_parse_cache', 'drilling_file_purpose', 'data_file']:
                cursor.execute(f'DELETE FROM {table} WHERE file_id IN ({placeholders})', ids)
        for path in originals:
            path.unlink()
        after = protected()
        assert before == after, 'Protected data changed'
        assert not query(f'SELECT 1 FROM data_file WHERE file_id IN ({placeholders})', ids)
        assert all(not path.exists() for path in originals)
        db.commit()
    except Exception:
        db.rollback()
        for path, content in originals.items():
            if not path.exists():
                path.write_bytes(content)
        raise
    finally:
        db.close()
    report.update(executed=True, deleted_originals=len(originals), protected_after=after,
                  protected_unchanged=before == after)
    (OUT / '清理结果.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print('Physically removed 133 originals and associated file/cache/purpose rows; protected data unchanged')


if __name__ == '__main__':
    main()
