#!/usr/bin/env python3
"""Remove configuration-triggered derived work from an explicit date, preserving sources and other results."""
import argparse
import hashlib
import json
import pathlib
import pymysql

ROOT = pathlib.Path(__file__).resolve().parents[1]
PROTECTED = ('drilling_trajectory_station', 'drilling_trajectory_version', 'drilling_trajectory_head',
             'drilling_well', 'drilling_wellbore', 'drilling_engineering_config', 'drilling_neighbor_selection')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--since', required=True)
    parser.add_argument('--private-env', required=True, type=pathlib.Path)
    parser.add_argument('--report', required=True, type=pathlib.Path)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    assert args.private_env.resolve().is_relative_to(ROOT)
    assert args.report.resolve().is_relative_to(ROOT)
    env = json.loads(args.private_env.read_text())['java']['env']
    db = pymysql.connect(host=env.get('MYSQL_HOST', '127.0.0.1'), port=int(env.get('MYSQL_PORT', 3306)),
                         user=env.get('MYSQL_USER', 'root'),
                         password=env.get('MYSQL_PASSWORD', env.get('SPRING_DATASOURCE_DRUID_MASTER_PASSWORD', '')),
                         database=env.get('MYSQL_DATABASE', 'ry'), cursorclass=pymysql.cursors.DictCursor,
                         autocommit=False)

    def q(sql, values=()):
        with db.cursor() as c:
            c.execute(sql, values)
            return c.fetchall()

    def run(sql, values=()):
        with db.cursor() as c:
            c.execute(sql, values)
            return c.rowcount

    def marks(values):
        return ','.join(['%s'] * len(values)) or 'NULL'

    def fingerprint(sql, values=()):
        digest = hashlib.sha256()
        count = 0
        with db.cursor(pymysql.cursors.SSDictCursor) as c:
            c.execute(sql, values)
            for row in c:
                digest.update(json.dumps(row, sort_keys=True, ensure_ascii=False, default=str).encode())
                count += 1
        return dict(count=count, sha256=digest.hexdigest())

    assert q("SELECT IS_USED_LOCK('drilling:experiment-cleanup') AS owner")[0]['owner'], 'maintenance lock required'
    events = q("SELECT event_id,created_at,well_group_id FROM drilling_automation_event WHERE event_type='CONFIG_CHANGED' AND created_at>=%s ORDER BY event_id", (args.since,))
    event_ids = [r['event_id'] for r in events]
    assert event_ids, 'no matching events'
    event_filter = marks(event_ids)
    jobs = q('SELECT * FROM drilling_automation_job WHERE event_id IN (' + event_filter + ')', event_ids)
    job_ids = [r['job_id'] for r in jobs]
    task_ids = {r['task_id'] for r in q("SELECT task_id FROM anti_collision_task WHERE JSON_EXTRACT(result_summary_json,'$.automation_event_id') IN (" + event_filter + ')', event_ids)}
    prediction_names = []
    plan_ids = set()
    for job in jobs:
        result = json.loads(job['result_json'] or '{}')
        key = str(result.get('record_key', ''))
        if key.startswith('COLLISION:'):
            task_ids.add(int(key.split(':')[1]))
        if key.startswith('REPLANNING:'):
            plan_ids.add(int(key.split(':')[1]))
        if result.get('prediction_task_id'):
            prediction_names.append(result['prediction_task_id'])
    task_ids = sorted(task_ids)
    task_filter = marks(task_ids)
    predictions = q('SELECT prediction_id,task_id FROM prediction_task WHERE task_id IN (' + marks(prediction_names) + ')', prediction_names)
    prediction_ids = [r['prediction_id'] for r in predictions]
    all_pairs = q('SELECT result_id,task_id,result_json FROM anti_collision_result ORDER BY result_id')
    selected_result_ids = {pair['result_id'] for pair in all_pairs if pair['task_id'] in task_ids}
    for pair in all_pairs:
        parent = json.loads(pair['result_json'] or '{}').get('profile_history_parent_result_id')
        assert pair['task_id'] in task_ids or parent not in selected_result_ids, 'selected results are still referenced by retained incremental collision history'
    removed_keys, retained_keys = set(), set()
    for pair in all_pairs:
        keys = {b['key'] for b in json.loads(pair['result_json'] or '{}').get('profile_blocks', [])}
        (removed_keys if pair['task_id'] in task_ids else retained_keys).update(keys)
    orphan_keys = sorted(removed_keys - retained_keys)
    checksums = q('CHECKSUM TABLE ' + ','.join(PROTECTED))
    retained_sql = 'SELECT task_id,SHA2(result_summary_json,256) summary FROM anti_collision_task WHERE task_id NOT IN (' + task_filter + ') ORDER BY task_id'
    retained_pairs_sql = 'SELECT result_id,task_id,SHA2(result_json,256) payload FROM anti_collision_result WHERE task_id NOT IN (' + task_filter + ') ORDER BY result_id'
    preserved = {'tasks': fingerprint(retained_sql, task_ids), 'pairs': fingerprint(retained_pairs_sql, task_ids)}
    # Existing active alarms can have their evidence link updated in place by
    # a batch. Reattach them to the last retained result, preserving the alarm.
    alarms = q('SELECT * FROM drilling_alarm WHERE task_id IN (' + task_filter + ') OR replanning_job_id IN (' + marks(job_ids) + ')', task_ids + job_ids)
    restore_alarms, remove_alarms = [], []
    since = min(e['created_at'] for e in events)
    for alarm in alarms:
        if alarm['create_time'] >= since:
            remove_alarms.append(alarm['alarm_id'])
            continue
        previous = q("SELECT r.result_id,r.task_id,r.risk_level FROM anti_collision_result r JOIN anti_collision_task t USING(task_id) JOIN drilling_trajectory_version ref ON ref.survey_version_id=t.reference_survey_version_id JOIN drilling_trajectory_version neighbor ON neighbor.survey_version_id=CAST(JSON_UNQUOTE(JSON_EXTRACT(r.result_json,'$.neighbor_survey_version_id')) AS UNSIGNED) WHERE t.well_group_id=%s AND ref.wellbore_id=%s AND neighbor.wellbore_id=%s AND neighbor.trajectory_kind=%s AND t.task_id NOT IN (" + task_filter + ') ORDER BY t.task_id DESC LIMIT 1', [alarm['well_group_id'], alarm['reference_wellbore_id'], alarm['neighbor_wellbore_id'], alarm['neighbor_trajectory_kind']] + task_ids)
        assert previous and previous[0]['risk_level'] == alarm['current_level'], 'old alarm needs explicit evidence restoration'
        restore_alarms.append(dict(alarm_id=alarm['alarm_id'], **previous[0]))
    report = dict(since=args.since, events=events, jobs=len(jobs), collision_tasks=len(task_ids),
                  predictions=len(predictions), plans=len(plan_ids), exclusive_profile_blocks=len(orphan_keys),
                  original_checksums_before=checksums, retained_results_before=preserved,
                  restored_alarm_links=restore_alarms, removed_alarm_ids=remove_alarms, executed=False)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str) + '\n')
    print(json.dumps({k: v for k, v in report.items() if k not in ('original_checksums_before', 'retained_results_before')}, ensure_ascii=False, default=str), flush=True)
    if not args.execute:
        db.rollback()
        db.close()
        return
    removed = {}
    for alarm in restore_alarms:
        run('UPDATE drilling_alarm SET task_id=%s,result_id=%s WHERE alarm_id=%s', (alarm['task_id'], alarm['result_id'], alarm['alarm_id']))
    alarm_ids = [r['alarm_id'] for r in alarms]
    notifications = q('SELECT notification_id FROM drilling_alarm_notification WHERE alarm_id IN (' + marks(alarm_ids) + ') AND created_at>=%s', alarm_ids + [since])
    notification_ids = [r['notification_id'] for r in notifications]
    removed['notification_reads'] = run('DELETE FROM drilling_alarm_notification_read WHERE notification_id IN (' + marks(notification_ids) + ')', notification_ids)
    removed['notifications'] = run('DELETE FROM drilling_alarm_notification WHERE notification_id IN (' + marks(notification_ids) + ')', notification_ids)
    removed['alarms'] = run('DELETE FROM drilling_alarm WHERE alarm_id IN (' + marks(remove_alarms) + ')', remove_alarms)
    removed['drilling_task_event'] = run("DELETE FROM drilling_task_event WHERE task_type='COLLISION' AND task_id IN (" + task_filter + ')', task_ids)
    removed['drilling_operation_log'] = run("DELETE FROM drilling_operation_log WHERE resource_type IN ('COLLISION','anti_collision_task') AND task_id IN (" + task_filter + ')', task_ids)
    removed['collision_runs'] = run("DELETE FROM drilling_task_run WHERE task_type='COLLISION' AND source_id IN (" + task_filter + ')', task_ids)
    removed['prediction_runs'] = run("DELETE FROM drilling_task_run WHERE task_type='PREDICTION' AND source_id IN (" + marks(prediction_ids) + ')', prediction_ids)
    removed['predictions'] = run('DELETE FROM prediction_task WHERE prediction_id IN (' + marks(prediction_ids) + ')', prediction_ids)
    assert not plan_ids, 'planning outputs require associated geometry review before removal'
    for table in ('anti_collision_result', 'anti_collision_task_well', 'anti_collision_task'):
        removed[table] = run('DELETE FROM ' + table + ' WHERE task_id IN (' + task_filter + ')', task_ids)
    removed['pending'] = run('DELETE FROM drilling_automation_pending WHERE event_id IN (' + event_filter + ')', event_ids)
    # Restore data cursors from the latest retained completed stage; never
    # leave a deleted batch claiming the current input was evaluated.
    cursor_count = 0
    touched = {(j['well_group_id'], j['wellbore_id'], j['stage']) for j in jobs if j['stage'] in ('COLLISION', 'PREDICTION')}
    for field, bore, stage in touched:
        old = q("SELECT input_json,finished_at FROM drilling_automation_job WHERE well_group_id=%s AND wellbore_id=%s AND stage=%s AND status='SUCCEEDED' AND event_id NOT IN (" + event_filter + ') ORDER BY job_id DESC LIMIT 1', [field, bore, stage] + event_ids)
        if old:
            value = json.loads(old[0]['input_json'] or '{}')
            cursor_count += run("UPDATE drilling_automation_trigger_state SET survey_version_id=%s,last_md=%s,station_count=%s,last_fired_at=%s,config_version=%s,scope_hash=%s WHERE well_group_id=%s AND wellbore_id=%s AND stage=%s AND source_key=''", [value.get('survey_version_id'), value.get('maximum_md'), value.get('station_count', 0), old[0]['finished_at'], value.get('engineering_config_version'), value.get('scope_hash'), field, bore, stage])
        else:
            cursor_count += run("DELETE FROM drilling_automation_trigger_state WHERE well_group_id=%s AND wellbore_id=%s AND stage=%s AND source_key=''", (field, bore, stage))
    removed['automation_jobs'] = run('DELETE FROM drilling_automation_job WHERE event_id IN (' + event_filter + ')', event_ids)
    removed['automation_events'] = run('DELETE FROM drilling_automation_event WHERE event_id IN (' + event_filter + ')', event_ids)
    for start in range(0, len(orphan_keys), 500):
        batch = orphan_keys[start:start + 500]
        removed['exclusive_profile_blocks'] = removed.get('exclusive_profile_blocks', 0) + run('DELETE FROM drilling_collision_profile_block WHERE block_key IN (' + marks(batch) + ')', batch)
    after_checksums = q('CHECKSUM TABLE ' + ','.join(PROTECTED))
    after_preserved = {'tasks': fingerprint(retained_sql, task_ids), 'pairs': fingerprint(retained_pairs_sql, task_ids)}
    assert checksums == after_checksums, 'original data changed'
    assert preserved == after_preserved, 'retained results changed'
    assert not q('SELECT task_id FROM anti_collision_task WHERE task_id IN (' + task_filter + ')', task_ids)
    db.commit()
    report.update(executed=True, removed=removed, restored_cursors=cursor_count,
                  original_checksums_after=after_checksums, retained_results_after=after_preserved)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str) + '\n')
    print('committed', json.dumps(removed, ensure_ascii=False), flush=True)
    db.close()


if __name__ == '__main__':
    main()
