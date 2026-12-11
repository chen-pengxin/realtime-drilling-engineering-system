#!/usr/bin/env python3
"""Read-only inventory of the isolated A–E design repair; never publish candidates."""
import argparse
import hashlib
import json
from pathlib import Path
from purge_simulated_datasets import connect

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset-project', required=True, type=Path)
    parser.add_argument('--report', type=Path, default=ROOT / 'docs/verification/ae-design-safety-repair-pending-20261211.json')
    args = parser.parse_args()
    project = args.dataset_project.resolve()
    assert project.name == '构造模拟数据集'
    report_path = args.report.resolve()
    assert report_path.is_relative_to(ROOT)
    stage = project / '代码/区块AE重构/待发布/深靶同侧修订'
    audit = json.loads((stage / '候选逐井核实.json').read_text())
    scans = []
    for block in 'ABCDE':
        item = json.loads((stage / '全设计安全扫描' / (block + '_修订.json')).read_text())
        assert len(item['wells']) == 60
        failures = [row for row in item['wells'] if not row['passed']]
        scans.append({'block': block, 'scanned': 60, 'detected_unsafe': len(failures), 'failures': failures})
    candidates = []
    for file in sorted((stage / '安全设计数值').glob('*/*.json')):
        item = json.loads(file.read_text())
        candidates.append({'well': item['name'], 'minimum': item['design_safety_minimum']})
    linked = json.loads((stage / '实钻联动检查.json').read_text())
    db, _, _ = connect()
    try:
        with db.cursor() as cursor:
            cursor.execute("""SELECT b.block_name,COUNT(*) well_count FROM drilling_well w
                JOIN drilling_well_group g USING(well_group_id) JOIN drilling_block b USING(block_id)
                WHERE b.block_name REGEXP '^模拟区块[A-G]$' GROUP BY b.block_name ORDER BY b.block_name""")
            database_blocks = cursor.fetchall()
            cursor.execute("""SELECT b.block_name,w.well_id,w.well_name,wb.wellbore_id,wb.wellbore_name,
                h.trajectory_kind,h.survey_version_id,v.source_file_id
                FROM drilling_well w JOIN drilling_well_group g USING(well_group_id)
                JOIN drilling_block b USING(block_id) JOIN drilling_wellbore wb USING(well_id)
                LEFT JOIN drilling_trajectory_head h USING(wellbore_id)
                LEFT JOIN drilling_trajectory_version v ON v.survey_version_id=h.survey_version_id
                WHERE b.block_name REGEXP '^模拟区块[A-E]$'
                ORDER BY b.block_name,w.well_id,wb.wellbore_id,h.trajectory_kind""")
            heads = cursor.fetchall()
        db.rollback()
    finally:
        db.close()
    # Hash delivered Office files; all numeric work remains in the isolated stage.
    source_files = sorted((project / '模拟数据集').glob('模拟区块[A-G]/*/*/*'))
    digest = hashlib.sha256()
    count = 0
    for file in source_files:
        if file.suffix.lower() not in ('.docx', '.xlsx'):
            continue
        digest.update(str(file.relative_to(project)).encode())
        digest.update(hashlib.sha256(file.read_bytes()).digest())
        count += 1
    report = {
        'status': 'PENDING_VALIDATION', 'published': False,
        'physical_deletion_executed': False, 'system_import_executed': False,
        'candidate_screen_count': audit['candidate_count'],
        'confirmed_reversing_wells': [row['well'] for row in audit['wells'] if row['confirmed_backtracking']],
        'initial_design_vs_actual_scan': scans,
        'safe_design_candidates': candidates,
        'linked_actual_checks': linked,
        'unresolved_scan_scope': ['design_vs_actual', 'design_vs_design'],
        'database_blocks': database_blocks, 'current_ae_heads': heads,
        'delivered_office_files': {'count': count, 'sha256': digest.hexdigest()},
        'limitations': [
            'Candidate safety minima were computed against the draft actual inputs, not the regenerated linked inputs.',
            'Remaining geometry and scenario checks must pass before final Office export, replacement or import.',
            'No frontend regression has been performed for an unpublished dataset.'
        ]
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str) + '\n')
    print(json.dumps({'report': str(report_path), 'scanned': sum(r['scanned'] for r in scans),
        'detected_unsafe': sum(r['detected_unsafe'] for r in scans), 'safe_candidates': len(candidates),
        'linked_actual_pending': sum(not r['passed'] for r in linked), 'published': False}, ensure_ascii=False))


if __name__ == '__main__':
    main()
