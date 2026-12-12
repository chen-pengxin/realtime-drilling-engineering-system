"""Read-only final checks of imported sources, the formal package and SF tables."""
import gzip
import hashlib
import json
import math
from collections import Counter
from datetime import datetime
from pathlib import Path

import numpy as np

from verify_ae_obstacle_paper import connect, q

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/obstacle-redesign-20261212'
PACKAGE = ROOT / 'outputs/ae-replacement-20261211'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text())


def main():
    acceptance = load(OUT / 'database-acceptance.json')
    assert acceptance['passed'] and len(acceptance['wells']) == 10
    protected = load(OUT / 'formal-protection-before.json')
    assert len(protected) == 590
    for item in protected:
        path = Path(item['path'])
        assert path.is_relative_to(PACKAGE) and sha(path) == item['sha256'], str(path)

    exports = load(OUT / 'export-manifest.json')
    for item in exports:
        target = Path(item['original_xlsx'])
        assert target.is_relative_to(PACKAGE)
        assert sha(target) == item['xlsx_sha256']
        assert sha(target.with_name('设计文档.docx')) == item['design_sha256']
        source_payload = json.loads(gzip.decompress(Path(item['payload']).read_bytes()))
        formal_payload = json.loads(gzip.decompress(
            (PACKAGE / '表格输入' / Path(item['payload']).name).read_bytes()))
        assert formal_payload.pop('output') == str(target)
        source_payload.pop('output')
        assert source_payload == formal_payload
    for block in 'ABCDE':
        manifest = load(PACKAGE / '文件清单' / (block + '.json'))
        assert len(manifest['wells']) == 60
        h = hashlib.sha256()
        for well in manifest['wells']:
            for kind in ('docx', 'xlsx'):
                path = Path(well[kind])
                assert path.is_relative_to(PACKAGE)
                h.update(str(path.relative_to(PACKAGE)).encode())
                h.update(bytes.fromhex(sha(path)))
        assert h.hexdigest() == manifest['current_document_set_sha256']

    db, env, _ = connect()
    profile = Path(env.get('RUOYI_PROFILE', str(ROOT / '.local-runtime/uploadPath'))).resolve()
    cleanup = load(OUT / 'old-actual-cleanup.json')
    before = load(OUT / 'protection-before.json')
    try:
        old_versions = cleanup['old_version_ids']
        marks = ','.join(['%s'] * len(old_versions))
        for table in ('drilling_trajectory_version', 'drilling_trajectory_station',
                      'drilling_trajectory_head', 'drilling_trajectory_revision',
                      'drilling_trajectory_target_point'):
            assert not q(db, f'SELECT 1 FROM {table} WHERE survey_version_id IN ({marks}) LIMIT 1', old_versions), table
        assert not q(db, f'SELECT 1 FROM data_file WHERE file_id IN ({marks}) LIMIT 1', cleanup['old_file_ids'])
        for item in before['old_actual_files']:
            path = (profile / item['object_key']).resolve()
            assert path.is_relative_to(profile) and not path.exists()
        by_name = {item['well']: item for item in exports}
        for well in acceptance['wells']:
            version = q(db, 'SELECT * FROM drilling_trajectory_version WHERE survey_version_id=%s',
                        (well['survey_version_id'],))[0]
            assert version['trajectory_kind'] == 'ACTUAL' and version['source_file_id'] == well['file_id']
            head = q(db, "SELECT survey_version_id FROM drilling_trajectory_head WHERE wellbore_id=%s AND trajectory_kind='ACTUAL'",
                     (version['wellbore_id'],))[0]
            assert head['survey_version_id'] == well['survey_version_id']
            revision = q(db, 'SELECT revision_type FROM drilling_trajectory_revision WHERE survey_version_id=%s',
                         (well['survey_version_id'],))[0]
            assert revision['revision_type'] == 'FULL'
            source = q(db, 'SELECT * FROM data_file WHERE file_id=%s', (well['file_id'],))[0]
            assert source['confirmed_at'] and source['status'] == source['file_status'] == 'ACTIVE'
            assert source['parse_status'] == 'PARSED' and source['edition_no'] == 2
            path = (profile / source['object_key']).resolve()
            assert path.is_relative_to(profile)
            digest = by_name[well['well']]['xlsx_sha256']
            assert sha(path) == digest
            # All ten hashes are unique; this also catches abandoned duplicate drafts.
            assert q(db, 'SELECT COUNT(*) n FROM data_file WHERE sha256=%s', (digest,))[0]['n'] == 1
            count = q(db, 'SELECT COUNT(*) n FROM drilling_trajectory_station WHERE survey_version_id=%s',
                      (well['survey_version_id'],))[0]['n']
            assert count == well['stations']
        blocks = ['模拟区块' + b for b in 'ABCDE']
        counts = q(db, 'SELECT b.block_name,wb.engineering_status,COUNT(*) n '
                   'FROM drilling_wellbore wb JOIN drilling_well w ON w.well_id=wb.well_id '
                   'JOIN drilling_well_group g ON g.well_group_id=w.well_group_id '
                   'JOIN drilling_block b ON b.block_id=g.block_id '
                   'WHERE b.block_name IN (%s,%s,%s,%s,%s) GROUP BY b.block_name,wb.engineering_status', blocks)
        assert {(r['block_name'], r['engineering_status']): r['n'] for r in counts} == {
            (b, s): n for b in blocks for s, n in [('COMPLETED', 50), ('DRILLING', 10)]}
    finally:
        db.rollback()
        db.close()

    sf = load(ROOT / 'docs/verification/sf-distance-500m-after-20261212.json')
    meta = load(OUT / 'database-after/snapshot.json')
    defaults = meta['config']['algorithm_defaults_json']
    model = defaults['errorModel']
    assert model['k'] == 1 and model['sfMethod'] == 'major_axis_sum'
    margin = (model['referenceDiameterM'] + model['neighborDiameterM']) / 2 + model['radiiMarginM']
    orange = defaults['thresholds']['orangeSf']
    yellow = defaults['thresholds']['yellowSf']
    center = defaults['thresholds']['redDistance']
    collision = defaults['planning']['scenarios']['COLLISION']
    assert margin == 0
    for row in sf['checkpoints']:
        radius = row['reference_radius_m'] + row['neighbor_radius_m']
        assert math.isclose(row['error_envelope_radius_m'], radius, rel_tol=1e-10, abs_tol=1e-10)
        assert math.isclose(row['sf'], row['center_distance_m'] / radius, rel_tol=1e-10, abs_tol=1e-10)
        for field, limit, floor in [
            ('orange_critical_distance_m', orange, center),
            ('yellow_critical_distance_m', yellow, center),
            ('collision_profile_critical_distance_m', collision['minimumSf'],
             collision['nativeOptions']['centerline_min_distance_m'])]:
            assert math.isclose(row[field], max(floor, margin + limit * radius), rel_tol=1e-10, abs_tol=1e-10)
    for group in sf['summary']:
        rows = [r for r in sf['checkpoints'] if r['basis'] == group['basis'] and r['level_m'] == group['depth_m']]
        values = [r['orange_critical_distance_m'] for r in rows]
        assert len(rows) == group['well_count']
        assert group['orange_min_m'] == min(values) and group['orange_max_m'] == max(values)
        assert math.isclose(group['orange_median_m'], float(np.median(values)), abs_tol=1e-10)

    report = {'passed': True, 'project': ROOT.name, 'checked_at': datetime.now().astimezone().isoformat(),
              'formal_retained_documents': len(protected), 'formal_replaced_xlsx': len(exports),
              'formal_replaced_payloads': len(exports), 'formal_manifests': 5,
              'confirmed_full_current_sources': 10, 'superseded_sources_and_objects_absent': 10,
              'duplicate_new_source_hashes': 0, 'block_engineering_status_counts': counts,
              'sf_formula_checkpoints': len(sf['checkpoints']), 'sf_summary_groups': len(sf['summary']),
              'sf_checkpoint_counts': dict(Counter(r['basis'] for r in sf['checkpoints'])),
              'direction_line_foot_beyond_straight_target_gap': [w['well'] for w in acceptance['wells']
                  if w['direction_line_nearest_along_m'] > w['target_gap_m']]}
    (OUT / 'delivery-acceptance.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
