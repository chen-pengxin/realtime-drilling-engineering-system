"""Remove unused A–E staging copies only after all 600 originals are confirmed."""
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
    hashes = {w[key] for w in package['wells'] for key in ('docx_sha256', 'xlsx_sha256')}
    assert len(hashes) == 600
    db, env, _ = connect()
    assert not env.get('DRILLING_STORAGE_ENDPOINT'), 'Only local originals are supported'
    marks = ','.join(['%s'] * len(hashes))
    accepted = q(db, f'SELECT file_id,sha256 FROM data_file WHERE sha256 IN ({marks}) AND confirmed_at IS NOT NULL', sorted(hashes))
    assert len(accepted) == 600 and {f['sha256'] for f in accepted} == hashes, 'All originals must be confirmed first'
    files = q(db, f"""SELECT f.* FROM data_file f
        LEFT JOIN drilling_well_group g ON g.well_group_id=f.well_group_id
        JOIN drilling_block b ON b.block_id=COALESCE(f.block_id,g.block_id)
        WHERE f.sha256 IN ({marks}) AND f.confirmed_at IS NULL
        AND f.well_id IS NULL AND f.wellbore_id IS NULL
        AND b.block_name REGEXP '^模拟区块[A-E]$' ORDER BY f.file_id FOR UPDATE""", sorted(hashes))
    if not files:
        db.rollback()
        db.close()
        print('No unused A–E staging copies remain')
        return
    assert all(f['create_by'] == 'admin' for f in files)
    ids = [f['file_id'] for f in files]
    id_marks = ','.join(['%s'] * len(ids))
    refs = q(db, """SELECT TABLE_NAME,COLUMN_NAME FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA=DATABASE() AND COLUMN_NAME IN ('file_id','source_file_id','input_file_id')
        AND TABLE_NAME REGEXP '^(drilling_|prediction_|training_|data_)'""")
    allowed = {'data_file', 'drilling_file_parse_cache', 'drilling_file_purpose'}
    for ref in refs:
        if ref['TABLE_NAME'] not in allowed:
            n = q(db, f"SELECT COUNT(*) n FROM `{ref['TABLE_NAME']}` WHERE `{ref['COLUMN_NAME']}` IN ({id_marks})", ids)[0]['n']
            assert n == 0, ('Staging copy has business references', ref, n)
    profile = Path(env.get('RUOYI_PROFILE', ROOT / '.local-runtime/uploadPath')).resolve()
    for f in files:
        path = (profile / f['object_key']).resolve()
        assert path.is_relative_to(profile) and path.is_file()
        assert hashlib.sha256(path.read_bytes()).hexdigest() == f['sha256']
        assert q(db, 'SELECT COUNT(*) n FROM data_file WHERE object_key=%s', (f['object_key'],))[0]['n'] == 1
    report = {'executed': False, 'count': len(files), 'confirmed_originals_preserved': accepted,
              'files': [{k: f[k] for k in ('file_id', 'object_key', 'sha256')} for f in files]}
    save('resumed-staging-cleanup.json', report)
    if not args.execute:
        db.rollback()
        db.close()
        print(json.dumps({'executed': False, 'count': len(files)}))
        return
    try:
        with db.cursor() as cursor:
            for table in ('drilling_file_parse_cache', 'drilling_file_purpose'):
                cursor.execute(f'DELETE FROM {table} WHERE file_id IN ({id_marks})', ids)
            deleted = cursor.execute(f'DELETE FROM data_file WHERE file_id IN ({id_marks}) AND confirmed_at IS NULL', ids)
            assert deleted == len(files)
        db.commit()
    except Exception:
        db.rollback()
        raise
    report['executed'] = True
    report['physical_files_deleted'] = 0
    save('resumed-staging-cleanup.json', report)
    for f in files:
        (profile / f['object_key']).unlink()
        report['physical_files_deleted'] += 1
    assert q(db, f'SELECT COUNT(*) n FROM data_file WHERE file_id IN ({id_marks})', ids)[0]['n'] == 0
    assert all(not (profile / f['object_key']).exists() for f in files)
    assert q(db, f'SELECT COUNT(*) n FROM data_file WHERE sha256 IN ({marks}) AND confirmed_at IS NOT NULL', sorted(hashes))[0]['n'] == 600
    report['verified_absent'] = True
    save('resumed-staging-cleanup.json', report)
    db.close()
    print(json.dumps({k: v for k, v in report.items() if k not in ('files', 'confirmed_originals_preserved')}))


if __name__ == '__main__':
    main()
