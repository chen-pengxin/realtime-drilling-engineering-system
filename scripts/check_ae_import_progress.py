"""Checkpoint A–E import progress without changing any business records."""
from collections import defaultdict
from datetime import datetime
import json

from verify_ae_replacement import REPORT, connect, q, save


def main():
    package = json.loads((REPORT / 'package.json').read_text())
    db, _, _ = connect()
    by_hash = defaultdict(list)
    for row in q(db, 'SELECT file_id,sha256,confirmed_at FROM data_file'):
        by_hash[row['sha256']].append(row)
    wells = q(db, """SELECT w.well_name FROM drilling_well w
        JOIN drilling_well_group g USING(well_group_id) JOIN drilling_block b USING(block_id)
        WHERE b.block_name REGEXP '^模拟区块[A-E]$'""")
    known = {w['well_name'] for w in wells}
    assert len(known) == len(wells), 'Duplicate well names'
    blocks, remaining, unused = [], [], []
    for block in 'ABCDE':
        expected = [w for w in package['wells'] if w['well'].startswith('模拟区块' + block + '-')]
        completed = confirmed_files = 0
        for well in expected:
            pair = []
            for kind in ('docx', 'xlsx'):
                same = by_hash[well[kind + '_sha256']]
                accepted = [f for f in same if f['confirmed_at']]
                assert len(accepted) <= 1, ('Duplicate confirmed originals', well['well'], kind)
                pair.append(bool(accepted))
                confirmed_files += len(accepted)
                if accepted:
                    unused.extend(f['file_id'] for f in same if not f['confirmed_at'])
                else:
                    remaining.append({'well': well['well_name'], 'path': well[kind],
                                      'staged_file_ids': [f['file_id'] for f in same]})
            completed += all(pair) and well['well_name'] in known
        blocks.append({'block': block, 'created_wells': sum(w['well_name'] in known for w in expected),
                       'confirmed_wells': completed, 'confirmed_files': confirmed_files, 'expected_wells': 60})
    db.close()
    count = sum(b['confirmed_wells'] for b in blocks)
    state = {'project': 'realtime-drilling-engineering-system', 'updated_at': datetime.now().isoformat(),
             'blocks': blocks, 'confirmed_wells': count, 'remaining_wells': 300 - count,
             'catalog_import_complete': count == 300, 'replacement_complete': False,
             'blocked_by': None, 'phase': 'awaiting_final_verification' if count == 300 else 'visible_browser_import_in_progress',
             'unconfirmed_duplicate_file_ids': unused, 'remaining_files': remaining}
    save('pending-import.json', state)
    compact = {k: v for k, v in state.items() if k not in ('remaining_files', 'unconfirmed_duplicate_file_ids')}
    save('resume-state.json', compact)
    print(json.dumps(compact, ensure_ascii=False))


if __name__ == '__main__':
    main()
