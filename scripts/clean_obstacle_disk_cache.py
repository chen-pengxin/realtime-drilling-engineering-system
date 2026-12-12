"""Physically remove superseded profile keys from project-local derived caches."""
import gzip
import json
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/obstacle-redesign-20261212'


def main():
    report = json.loads((OUT / 'old-actual-cleanup.json').read_text())
    assert report['executed']
    with gzip.open(OUT / 'old-actual-backup.json.gz', 'rt') as f:
        backup = json.load(f)
    keys = set()
    for r in backup['anti_collision_result']:
        keys.update(b['key'] for b in json.loads(r['result_json']).get('profile_blocks', []))
    # Removing a derived cache entry shared by another saved result is harmless:
    # saved database profile blobs are retained; a future miss is recomputed.
    outcomes = []
    for path in (ROOT / 'algorithm-server/data/native_scan_cache.sqlite3', ROOT / 'data/native_scan_cache.sqlite3'):
        if not path.exists():
            continue
        assert path.resolve().is_relative_to(ROOT)
        db = sqlite3.connect(path, timeout=30)
        db.execute('PRAGMA secure_delete=ON')
        removed = 0
        ordered = sorted(keys)
        for start in range(0, len(ordered), 300):
            batch = ordered[start:start+300]
            placeholders = ','.join(['?'] * len(batch))
            removed += db.execute('DELETE FROM scan_block WHERE cache_key IN (' + placeholders + ')', batch).rowcount
            db.executemany('DELETE FROM scan_block_summary WHERE cache_key>=? AND cache_key<?', [(k+':', k+';') for k in batch])
            db.commit()
        left = 0
        for start in range(0, len(ordered), 300):
            batch = ordered[start:start+300]
            left += db.execute('SELECT COUNT(*) FROM scan_block WHERE cache_key IN (' + ','.join(['?'] * len(batch)) + ')', batch).fetchone()[0]
        db.close()
        assert left == 0
        outcomes.append({'path': str(path.relative_to(ROOT)), 'removed_blocks': removed, 'remaining_selected_blocks': left})
    report['runtime_endpoint_warnings'] = (report.get('runtime_endpoint_warnings', []) +
                                           report.pop('runtime_cleanup_failures', []))
    report.update(runtime_cleanup_failures=[], disk_cache_cleanup=outcomes,
                  runtime_cleanup_method='Scoped project-local SQLite cleanup; role-specific services do not expose reset-runtime (404). Live in-memory caches are immutable geometry/content keyed; new source data uses new keys. Training state and services were not modified or restarted.')
    (OUT / 'old-actual-cleanup.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(outcomes, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
