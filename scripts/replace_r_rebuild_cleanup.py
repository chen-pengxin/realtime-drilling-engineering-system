"""Physical cleanup of the explicitly authorized A–E/R replacement scope.

Preview first; execution requires the exact inventory fingerprint. R well and
bore identities and every obstacle input are retained.
"""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from purge_simulated_datasets import connect
from protect_rq_existing_inputs import digest

OUT = ROOT / 'outputs/r-rebuild-20261213'
AE = [825, 848, 855, 861, 900, 924, 964, 978, 1008, 1012]
R = [1118, 1120, 1122, 1125, 1129, 1134, 1140, 1142, 1145, 1149]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--execute', action='store_true')
    ap.add_argument('--fingerprint', default='')
    args = ap.parse_args()
    db, env, _ = connect()
    def q(sql, values=()):
        with db.cursor() as c:
            c.execute(sql, values)
            return c.fetchall()
    def run(sql, values=()):
        with db.cursor() as c:
            return c.execute(sql, values)
    def marks(values):
        return ','.join(['%s'] * len(values))
    selected = defaultdict(set)
    columns, keys = defaultdict(set), defaultdict(list)
    for row in q("SELECT c.TABLE_NAME,c.COLUMN_NAME FROM information_schema.COLUMNS c JOIN information_schema.TABLES t USING(TABLE_SCHEMA,TABLE_NAME) WHERE c.TABLE_SCHEMA=DATABASE() AND t.TABLE_TYPE='BASE TABLE'"):
        if row['TABLE_NAME'].startswith(('drilling_', 'data_', 'anti_collision_', 'prediction_', 'trajectory_', 'training_', 'model_')):
            columns[row['TABLE_NAME']].add(row['COLUMN_NAME'])
    for row in q("SELECT TABLE_NAME,COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE WHERE CONSTRAINT_SCHEMA=DATABASE() AND CONSTRAINT_NAME='PRIMARY' ORDER BY TABLE_NAME,ORDINAL_POSITION"):
        if row['TABLE_NAME'] in columns:
            keys[row['TABLE_NAME']].append(row['COLUMN_NAME'])
    def collect(table, where, values=()):
        if table not in keys:
            return 0
        found = {tuple(r[k] for k in keys[table]) for r in q('SELECT '+','.join('`'+k+'`' for k in keys[table])+' FROM `'+table+'` WHERE '+where, values)}
        fresh = found-selected[table]
        selected[table].update(fresh)
        return len(fresh)
    def ids(table, column, values):
        values = sorted(set(values))
        return sum(collect(table, '`'+column+'` IN ('+marks(chunk)+')', chunk) for chunk in (values[i:i+500] for i in range(0, len(values), 500)))
    def batches(table):
        rows = sorted(selected[table])
        for i in range(0, len(rows), 500):
            chunk = rows[i:i+500]
            yield '('+','.join('`'+k+'`' for k in keys[table])+') IN ('+','.join('('+marks(row)+')' for row in chunk)+')', [v for row in chunk for v in row]
    def protected():
        result = {}
        retained = q('SELECT well_id FROM drilling_well WHERE well_id NOT IN ('+marks(AE+R)+') ORDER BY well_id', AE+R)
        keep = [r['well_id'] for r in retained]
        for table, where in [('drilling_well', 'well_id'), ('drilling_wellbore', 'well_id'), ('drilling_trajectory_version', 'well_id'), ('drilling_target', 'well_id')]:
            rows = q('SELECT * FROM `'+table+'` WHERE '+where+' IN ('+marks(keep)+') ORDER BY '+','.join(keys[table]), keep)
            result[table] = dict(count=len(rows), sha256=digest(rows))
        run('SET SESSION group_concat_max_len=16777216')
        fields = sorted(columns['drilling_trajectory_station'])
        expression = "CONCAT_WS(',',"+','.join("COALESCE(CAST(`"+f+"` AS CHAR),'NULL')" for f in fields)+')'
        rows = q('SELECT survey_version_id,COUNT(*) n,SHA2(GROUP_CONCAT('+expression+" ORDER BY md SEPARATOR '|'),256) h FROM drilling_trajectory_station WHERE survey_version_id IN (SELECT survey_version_id FROM drilling_trajectory_version WHERE well_id IN ("+marks(keep)+')) GROUP BY survey_version_id ORDER BY survey_version_id', keep)
        result['drilling_trajectory_station'] = dict(count=sum(r['n'] for r in rows), sha256=digest(rows))
        return result
    wells = q('SELECT well_id,well_name FROM drilling_well WHERE well_id IN ('+marks(AE+R)+') ORDER BY well_id', AE+R)
    assert len(wells) == 20 and all('绕障' in r['well_name'] for r in wells), wells
    bores = q('SELECT wellbore_id,well_id FROM drilling_wellbore WHERE well_id IN ('+marks(AE+R)+')', AE+R)
    bids = [r['wellbore_id'] for r in bores]
    versions = q('SELECT survey_version_id,source_file_id FROM drilling_trajectory_version WHERE well_id IN ('+marks(AE+R)+')', AE+R)
    vids = [r['survey_version_id'] for r in versions]
    ids('drilling_well', 'well_id', AE)
    ids('drilling_trajectory_version', 'survey_version_id', vids)
    ids('drilling_target', 'well_id', R)
    ids('data_file', 'well_id', AE+R)
    ids('data_file', 'wellbore_id', bids)
    ids('data_file', 'file_id', [r['source_file_id'] for r in versions if r['source_file_id']])
    for table in ('drilling_task_run', 'trajectory_plan', 'prediction_task', 'drilling_alarm'):
        ids(table, 'well_id', R)
    for table in ('drilling_automation_job', 'drilling_automation_event', 'drilling_automation_pending', 'drilling_automation_trigger_state', 'drilling_mwd_measurement', 'drilling_trajectory_target_point'):
        ids(table, 'wellbore_id', bids)
    relations = {(r['TABLE_NAME'], r['COLUMN_NAME'], r['REFERENCED_TABLE_NAME'], r['REFERENCED_COLUMN_NAME']) for r in q('SELECT TABLE_NAME,COLUMN_NAME,REFERENCED_TABLE_NAME,REFERENCED_COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE WHERE CONSTRAINT_SCHEMA=DATABASE() AND REFERENCED_TABLE_NAME IS NOT NULL')}
    aliases = {**{k: ('drilling_well', 'well_id') for k in ('well_id', 'reference_well_id', 'neighbor_well_id')},
               **{k: ('drilling_wellbore', 'wellbore_id') for k in ('wellbore_id', 'reference_wellbore_id', 'neighbor_wellbore_id', 'parent_wellbore_id')},
               **{k: ('drilling_trajectory_version', 'survey_version_id') for k in ('survey_version_id', 'reference_survey_version_id', 'neighbor_survey_version_id', 'current_survey_version_id', 'parent_version_id', 'root_version_id', 'pinned_version_id')},
               **{k: ('data_file', 'file_id') for k in ('file_id', 'source_file_id', 'input_file_id')}}
    for t, cols in columns.items():
        for col, (parent, key) in aliases.items():
            if col in cols:
                relations.add((t, col, parent, key))
    relations.update({('drilling_automation_job', 'event_id', 'drilling_automation_event', 'event_id'), ('drilling_alarm_notification', 'alarm_id', 'drilling_alarm', 'alarm_id'), ('drilling_alarm_notification_read', 'notification_id', 'drilling_alarm_notification', 'notification_id')})
    relations = {r for r in relations if r[0] in keys and r[1] in columns[r[0]] and r[2] in keys and keys[r[2]] == [r[3]]}
    for _ in range(40):
        changed = 0
        for child, col, parent, key in sorted(relations):
            changed += ids(child, col, [r[0] for r in selected[parent]])
        for row in list(selected['anti_collision_task_well']):
            changed += ids('anti_collision_task', 'task_id', [row[keys['anti_collision_task_well'].index('task_id')]])
        for table, kind, key in [('anti_collision_task', 'COLLISION', 'task_id'), ('prediction_task', 'PREDICTION', 'prediction_id'), ('trajectory_plan', 'REPLANNING', 'plan_id')]:
            for row in list(selected[table]):
                value = row[0]
                for child, kc, ic in [('drilling_task_run', 'task_type', 'source_id'), ('drilling_center_snapshot', 'task_type', 'source_id'), ('drilling_center_execution', 'task_type', 'source_id'), ('drilling_task_event', 'task_type', 'task_id'), ('drilling_center_origin', 'origin_type', 'resource_id')]:
                    if {kc, ic} <= columns[child]:
                        changed += collect(child, '`'+kc+'`=%s AND `'+ic+'`=%s', (kind, value))
        for table in list(selected):
            if len(keys[table]) == 1:
                for row in list(selected[table]):
                    changed += collect('drilling_file_data_source', 'data_table=%s AND data_record_id=%s', (table, row[0]))
        if not changed:
            break
    else:
        raise ValueError('依赖闭包未收敛')
    # Core inputs outside the exact authorized sets can never enter the closure.
    assert {r[0] for r in selected['drilling_well']} == set(AE)
    assert {r[0] for r in selected['drilling_wellbore']} == {r['wellbore_id'] for r in bores if r['well_id'] in AE}
    assert {r[0] for r in selected['drilling_trajectory_version']} == set(vids)
    assert not selected['drilling_block'] and not selected['drilling_well_group']
    for where, values in batches('drilling_target'):
        assert not q('SELECT 1 FROM drilling_target WHERE '+where+' AND well_id NOT IN ('+marks(AE+R)+') LIMIT 1', values+AE+R)
    files = []
    profile = Path(env['RUOYI_PROFILE']).resolve()
    assert profile != Path(profile.anchor), '上传目录不能为文件系统根目录'
    for where, values in batches('data_file'):
        files += q('SELECT file_id,original_name,object_key,sha256 FROM data_file WHERE '+where, values)
    for file in files:
        path = (profile/file['object_key']).resolve()
        assert path.is_relative_to(profile/'drilling-files'), '仅清理系统上传对象'
        assert len(q('SELECT file_id FROM data_file WHERE object_key=%s', (file['object_key'],))) == 1
        if path.is_file():
            assert hashlib.sha256(path.read_bytes()).hexdigest() == file['sha256']
    scope = {t: [list(r) for r in sorted(rows)] for t, rows in sorted(selected.items()) if rows}
    fingerprint = hashlib.sha256(json.dumps(scope, sort_keys=True).encode()).hexdigest()
    report = dict(project=ROOT.name, checked_at=datetime.now(timezone.utc).isoformat(), fingerprint=fingerprint, executed=False,
                  removed_ae_wells=[r for r in wells if r['well_id'] in AE], rebuilt_r_wells=[r for r in wells if r['well_id'] in R],
                  counts={t: len(rows) for t, rows in scope.items()}, selected_keys=scope, files=files,
                  retained_r_obstacle_wells=25, retained_other_wells=489)
    (OUT/'cleanup-preview.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps({k: v for k, v in report.items() if k not in ('selected_keys', 'files')}, ensure_ascii=False, indent=2), flush=True)
    if not args.execute:
        db.rollback(); db.close(); return
    assert args.fingerprint == fingerprint, '预检指纹已改变'
    assert q("SELECT GET_LOCK('drilling:experiment-cleanup',0) acquired")[0]['acquired'] == 1
    assert not q("SELECT 1 FROM drilling_automation_job WHERE wellbore_id IN ("+marks(bids)+") AND (status='RUNNING' OR lease_until>NOW()) LIMIT 1", bids), '存在活动任务'
    before = protected()
    run('SET FOREIGN_KEY_CHECKS=0')
    try:
        removed = {}
        for table in sorted(scope):
            removed[table] = sum(run('DELETE FROM `'+table+'` WHERE '+where, values) for where, values in batches(table))
        for child, col, parent, key in relations:
            values = [r[0] for r in selected[parent]]
            if values:
                assert not q('SELECT 1 FROM `'+child+'` WHERE `'+col+'` IN ('+marks(values)+') LIMIT 1', values), (child, col)
        after = protected()
        assert before == after, '保留井数据发生变化，回滚'
        db.commit()
    except Exception:
        db.rollback(); raise
    finally:
        run('SET FOREIGN_KEY_CHECKS=1')
    removed_files = 0
    for file in files:
        path = (profile/file['object_key']).resolve()
        if path.is_file():
            path.unlink(); removed_files += 1
    report.update(executed=True, removed_counts=removed, removed_physical_files=removed_files, protected_before=before, protected_after=after)
    (OUT/'cleanup-result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
    print('物理清理完成', sum(removed.values()), '条，文件', removed_files, '个', flush=True)
    db.close()


if __name__ == '__main__':
    main()
