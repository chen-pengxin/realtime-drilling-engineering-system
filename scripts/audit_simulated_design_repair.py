#!/usr/bin/env python3
"""Read-only inventory of the isolated A–E design repair; never publish candidates."""
import argparse
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def target_gap(plan, latest_xyz):
    """Audit the constrained target in 3D; the horizontal extension is not a target."""
    if len(latest_xyz) != 3 or not all(math.isfinite(v) for v in latest_xyz):
        raise ValueError('最新测点坐标无效')
    targets = [t for t in plan['targets'] if t.get('constrained', True)]
    if not targets:
        raise ValueError('设计方案缺少受约束靶点')
    distances = []
    for target in targets:
        xyz = [target[k] for k in ('north', 'east', 'tvd')]
        if not all(math.isfinite(v) for v in xyz):
            raise ValueError('受约束靶点坐标无效')
        distance = math.dist(latest_xyz, xyz)
        if not math.isfinite(distance):
            raise ValueError('最新测点与靶点距离无效')
        distances.append((distance, target['id']))
    distance, target = min(distances)
    return {'target_id': target, 'distance_m': distance,
            'margin_m': distance - 200.0, 'passed': distance > 200.0}


def gap_acceptance(inventory):
    """A partial or failing inventory cannot certify the 50 replanning cases."""
    blocks = []
    for letter in 'ABCDE':
        matches = [b for b in inventory if b['block'] == letter]
        wells = matches[0]['wells'] if len(matches) == 1 else []
        active = [w for w in wells if w['status'] == '正钻井']
        completed = [w for w in wells if w['status'] == '已钻井']
        failures = [{'well': w['well'], 'target_gap': w.get('target_gap')}
                    for w in active if not w.get('target_gap', {}).get('passed', False)]
        complete = (len(matches) == 1 and len(wells) == 60 and
                    len(active) == 10 and len(completed) == 50)
        blocks.append({'block': letter, 'inventory_complete': complete,
                       'replanning_well_count': len(active),
                       'failed_wells': failures, 'passed': complete and not failures})
    return {'scope': 'replanning_target_gap_only',
            'strictly_greater_than_m': 200,
            'expected_replanning_well_count': 50,
            'replanning_well_count': sum(b['replanning_well_count'] for b in blocks),
            'failed_well_count': sum(len(b['failed_wells']) for b in blocks),
            'passed': all(b['passed'] for b in blocks), 'blocks': blocks}


def numeric_inventory(root):
    import numpy as np
    result = []
    for block in 'ABCDE':
        files = sorted((root / ('模拟区块' + block)).glob('*-??.json'))
        rows = []
        for file in files:
            well = json.loads(file.read_text())
            with np.load(file.with_suffix('.npz')) as data:
                row = {'well': well['name'], 'status': well['status']}
                if well['status'] == '正钻井':
                    row['target_gap'] = target_gap(well['plan'], data['actual'][-1, 3:6])
                else:
                    row['completed_equal'] = bool(np.array_equal(data['design'], data['actual']))
                rows.append(row)
        result.append({'block': block, 'well_count': len(rows),
                       'completed_mismatch': sum(not r.get('completed_equal', True) for r in rows),
                       'insufficient_target_gap': sum(not r.get('target_gap', {}).get('passed', True) for r in rows),
                       'wells': rows})
    return result


def main():
    from purge_simulated_datasets import connect
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset-project', required=True, type=Path)
    parser.add_argument('--report', type=Path, default=ROOT / 'docs/verification/ae-design-safety-repair-pending-20261211.json')
    args = parser.parse_args()
    project = args.dataset_project.resolve()
    assert project.name == '构造模拟数据集'
    report_path = args.report.resolve()
    assert report_path.is_relative_to(ROOT)
    source = project / '代码/区块AE重构'
    old_stage = source / '待发布/深靶同侧修订'
    stage = source / '待发布/联合重构'
    audit = json.loads((old_stage / '候选逐井核实.json').read_text())
    baseline = json.loads((stage / '原始口径核验.json').read_text())
    construction = []
    for file in sorted((stage / '验收').glob('*.json')):
        if file.stem not in 'ABCDE' and not file.stem.startswith('联合防碰_'):
            continue
        item = json.loads(file.read_text())
        construction.append({'file': str(file.relative_to(project)), 'result': item})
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
        'rules': {
            'design_comparison': 'DESIGN_DESIGN', 'actual_comparison': 'ACTUAL_ACTUAL',
            'completed_design_actual_pointwise_equal': True,
            'design_safety': 'SF>1.5 AND center_distance_m>5',
            'ordinary_actual_safety': 'SF>1.5 AND center_distance_m>5',
            'obstacle_history': 'All earlier evaluated points have SF>1.5 AND center_distance_m>5; the latest point first triggers its designated criterion.',
            'replanning_target_gap': {'metric': 'N/E/TVD 3D Euclidean distance',
                                      'strictly_greater_than_m': 200,
                                      'constrained_targets_only': True},
            'azimuth_rate_constraint': False
        },
        'superseded_findings': 'The earlier mixed DESIGN_ACTUAL scan (105 unsafe / 95 proposals) is superseded and does not approve any candidate.',
        'baseline_separate_network_audit': baseline,
        'formal_numeric_inventory': numeric_inventory(source / '定稿数值'),
        'joint_stage_numeric_inventory': numeric_inventory(stage / '数值结果'),
        'joint_stage_checks': construction,
        'unresolved_scan_scope': [],
        'database_blocks': database_blocks, 'current_ae_heads': heads,
        'delivered_office_files': {'count': count, 'sha256': digest.hexdigest()},
        'limitations': [
            'Joint construction files are pending full geometry, coverage and scenario acceptance; partial or stale stage reports are not publication approval.',
            'The 200m distance rule applies to simulated replanning cases; no global system planning restriction was introduced.',
            'No formal Office files or database trajectories have been replaced by this audit.',
            'No frontend regression has been performed for an unpublished dataset.'
        ]
    }
    report['replanning_target_gap_acceptance'] = {
        'formal': gap_acceptance(report['formal_numeric_inventory']),
        'joint_stage': gap_acceptance(report['joint_stage_numeric_inventory'])
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str) + '\n')
    print(json.dumps({'report': str(report_path),
        'baseline_design_unsafe': sum(r['design_unsafe'] for r in baseline['blocks']),
        'formal_insufficient_target_gap': sum(r['insufficient_target_gap'] for r in report['formal_numeric_inventory']),
        'staged_wells': sum(r['well_count'] for r in report['joint_stage_numeric_inventory']),
        'staged_target_gap_failed_wells': report['replanning_target_gap_acceptance']['joint_stage']['failed_well_count'],
        'staged_target_gap_passed': report['replanning_target_gap_acceptance']['joint_stage']['passed'],
        'published': False}, ensure_ascii=False))


if __name__ == '__main__':
    main()
