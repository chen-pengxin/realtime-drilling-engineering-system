"""Compare identical read-only import queries before/after projection optimization."""
import hashlib
import json
from pathlib import Path
import time
from purge_simulated_datasets import connect

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/ae-replacement-20261211'
REPORT = ROOT / 'docs/verification/ae-replacement-final-20261211/query-regression.json'
queries = json.loads((OUT / 'import-slow-queries.json').read_text())
db, _, _ = connect()
result = []
for query in queries:
    changed = query.replace('(SELECT MIN(g.well_group_id) FROM drilling_well_group g WHERE g.block_id=f.block_id)', 'first_group.well_group_id')
    changed = changed.replace('LEFT JOIN drilling_well_group bg ON bg.well_group_id=bw.well_group_id)', 'LEFT JOIN drilling_well_group bg ON bg.well_group_id=bw.well_group_id LEFT JOIN (SELECT block_id,MIN(well_group_id) well_group_id FROM drilling_well_group GROUP BY block_id) first_group ON first_group.block_id=f.block_id)')
    changed = changed.replace('(SELECT JSON_ARRAYAGG(p.purpose_code) FROM drilling_file_purpose p WHERE p.file_id=f.file_id)', 'purposes.document_roles')
    changed = changed.replace('LEFT JOIN drilling_wellbore b ON b.wellbore_id=f.wellbore_id)', 'LEFT JOIN drilling_wellbore b ON b.wellbore_id=f.wellbore_id LEFT JOIN (SELECT file_id,JSON_ARRAYAGG(purpose_code) document_roles FROM drilling_file_purpose GROUP BY file_id) purposes ON purposes.file_id=f.file_id)')
    assert changed != query
    evidence = {}
    for label, sql in [('before', query), ('after', changed)]:
        with db.cursor() as cursor:
            started = time.monotonic()
            cursor.execute(sql)
            rows = cursor.fetchall()
            elapsed = time.monotonic() - started
            digest = hashlib.sha256(json.dumps(rows, sort_keys=True, default=str).encode()).hexdigest()
            cursor.execute('EXPLAIN FORMAT=TREE ' + sql)
            plan = cursor.fetchone()['EXPLAIN']
        evidence[label] = {'seconds': elapsed, 'rows': len(rows), 'result_sha256': digest, 'plan': plan}
    assert evidence['before']['rows'] == evidence['after']['rows']
    assert evidence['before']['result_sha256'] == evidence['after']['result_sha256']
    result.append(evidence)
    print(json.dumps({k:{f:v for f,v in e.items() if f != 'plan'} for k,e in evidence.items()}), flush=True)
db.close()
REPORT.write_text(json.dumps({'queries': result, 'results_equal': True}, indent=2) + '\n')
