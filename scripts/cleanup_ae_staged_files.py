"""Remove only the 264 unconfirmed originals from the interrupted A–C batch."""
import argparse
import hashlib
import json
from pathlib import Path

from verify_ae_replacement import ROOT, REPORT, connect, q, save


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    package = json.loads((REPORT / 'package.json').read_text())
    hashes = {item[key] for item in package['wells'] for key in ('docx_sha256', 'xlsx_sha256')}
    db, env, _ = connect()
    files = q(db, """SELECT f.* FROM data_file f
        JOIN drilling_well_group g ON g.well_group_id=f.well_group_id
        JOIN drilling_block b ON b.block_id=g.block_id
        WHERE f.file_id BETWEEN 2352 AND 2625 AND f.confirmed_at IS NULL
        AND f.wellbore_id IS NULL AND f.well_id IS NULL
        AND b.block_name REGEXP '^模拟区块[A-C]$' ORDER BY f.file_id FOR UPDATE""")
    assert len(files) == 264, ('旧暂存批次数量与已核定清单不符', len(files))
    assert all(f['sha256'] in hashes and f['create_by'] == 'admin' for f in files)
    ids = [f['file_id'] for f in files]
    marks = ','.join(['%s'] * len(ids))
    # Check every explicit file-reference column, including references without
    # database foreign keys. Only the disposable parser cache/purpose may exist.
    refs = q(db, """SELECT TABLE_NAME,COLUMN_NAME FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA=DATABASE() AND COLUMN_NAME IN ('file_id','source_file_id','input_file_id')
        AND TABLE_NAME REGEXP '^(drilling_|prediction_|training_|data_)'""")
    allowed = {'data_file', 'drilling_file_parse_cache', 'drilling_file_purpose'}
    references = {}
    for ref in refs:
        table, col = ref['TABLE_NAME'], ref['COLUMN_NAME']
        n = q(db, f'SELECT COUNT(*) n FROM `{table}` WHERE `{col}` IN ({marks})', ids)[0]['n']
        if table not in allowed:
            assert n == 0, ('暂存原件仍有业务引用', table, col, n)
        if n:
            references[table + '.' + col] = n
    profile = Path(env.get('RUOYI_PROFILE', ROOT / '.local-runtime/uploadPath')).resolve()
    for f in files:
        path = (profile / f['object_key']).resolve()
        assert path.is_relative_to(profile) and path.is_file(), f['file_id']
        assert hashlib.sha256(path.read_bytes()).hexdigest() == f['sha256'], f['file_id']
        assert q(db, 'SELECT COUNT(*) n FROM data_file WHERE object_key=%s', (f['object_key'],))[0]['n'] == 1
    report = {'executed': False, 'count': len(files), 'references': references,
              'files': [{key: f[key] for key in ('file_id', 'object_key', 'sha256')} for f in files]}
    save('stale-staged-cleanup.json', report)
    if not args.execute:
        db.rollback()
        print(json.dumps({'executed': False, 'count': len(files), 'references': references}, ensure_ascii=False))
        db.close()
        return
    try:
        with db.cursor() as cursor:
            cursor.execute(f'DELETE FROM drilling_file_parse_cache WHERE file_id IN ({marks})', ids)
            cursor.execute(f'DELETE FROM drilling_file_purpose WHERE file_id IN ({marks})', ids)
            deleted = cursor.execute(f'DELETE FROM data_file WHERE file_id IN ({marks}) AND confirmed_at IS NULL', ids)
        assert deleted == len(files)
        db.commit()
    except Exception:
        db.rollback()
        raise
    report['executed'] = True
    report['physical_files_deleted'] = 0
    save('stale-staged-cleanup.json', report)
    for f in files:
        (profile / f['object_key']).unlink()
        report['physical_files_deleted'] += 1
    assert q(db, f'SELECT COUNT(*) n FROM data_file WHERE file_id IN ({marks})', ids)[0]['n'] == 0
    assert all(not (profile / f['object_key']).exists() for f in files)
    report['verified_absent'] = True
    save('stale-staged-cleanup.json', report)
    print(json.dumps({key: value for key, value in report.items() if key != 'files'}, ensure_ascii=False))
    db.close()


if __name__ == '__main__':
    main()
