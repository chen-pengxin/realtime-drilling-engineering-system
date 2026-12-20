#!/usr/bin/env python3
"""Physically clear derived scan results from this local checkout. Preview by default."""
import argparse
from contextlib import closing
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
from urllib.parse import urlparse

from purge_simulated_datasets import ROOT, connect

BLOCK = 'drilling_collision_profile_block'
TABLES = ('anti_collision_result', 'anti_collision_task_well', 'anti_collision_task', BLOCK)
PROTECTED = ('drilling_well', 'drilling_wellbore', 'drilling_trajectory_station',
             'drilling_trajectory_version', 'drilling_trajectory_head', 'data_file',
             'prediction_task', 'trajectory_plan', 'drilling_engineering_config',
             'drilling_alarm_notification', 'drilling_alarm_notification_read')
TASK_KEY = "JSON_UNQUOTE(JSON_EXTRACT(result_json,'$.record_key')) REGEXP '^COLLISION:[0-9]+$'"
ALARM_LINK = 'a.task_id IS NOT NULL OR a.result_id IS NOT NULL'
EVIDENCE = ('neighbor_well_id', 'min_distance', 'sf', 'reference_md', 'neighbor_md')
COLLISION_STATE = "stage='COLLISION' OR (stage='RISK' AND (source_key IN ('ACTUAL','PREDICTED') OR LEFT(source_key,8)='NUMERIC_'))"


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--through-task', required=True, type=int, help='Highest task ID authorized for removal')
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    require(args.through_task > 0, 'Task boundary must be positive')
    require(Path.cwd().resolve() == ROOT, 'Run from the project root')
    spec = spec_from_file_location('local_services', ROOT / 'deploy/local_services.py')
    services = module_from_spec(spec)
    spec.loader.exec_module(services)
    db, java_env, processes = connect()
    require(java_env.get('MYSQL_HOST', '127.0.0.1') in {'127.0.0.1', 'localhost', '::1'}, 'Only a local installation is supported')

    def q(sql, *params):
        with db.cursor() as cur:
            cur.execute(sql, params or None)
            return cur.fetchall() if cur.description else cur.rowcount

    def value(sql, *params):
        return next(iter(q(sql, *params)[0].values()))

    def sizes():
        rows = q("SELECT SUBSTRING_INDEX(NAME,'/',-1) n,ALLOCATED_SIZE bytes FROM information_schema.INNODB_TABLESPACES WHERE NAME IN ("
                 + ','.join(["CONCAT(DATABASE(),'/',%s)"]*4) + ')', *TABLES)
        return {row['n']: row['bytes'] for row in rows}

    def preflight():
        scope = q('SELECT COUNT(*) tasks,MAX(task_id) boundary FROM anti_collision_task')[0]
        require(scope['boundary'] in {None, args.through_task}, 'Task boundary changed; run preview again')
        require(not value("SELECT COUNT(*) FROM anti_collision_task WHERE status NOT IN ('SUCCESS','INCOMPLETE','FAILED','CANCELLED')"), 'Unfinished collision tasks')
        require(not value("SELECT COUNT(*) FROM drilling_automation_job WHERE status IN ('RUNNING','QUEUED')"), 'Unfinished automation jobs')
        require(not value("SELECT COUNT(*) FROM drilling_center_report WHERE UPPER(report_type) LIKE '%COLLISION%' OR source_key LIKE 'COLLISION:%'"), 'Stored collision reports require a separate inventory')
        require(value('SELECT @@innodb_file_per_table') == 1 and len(sizes()) == 4, 'Expected dedicated InnoDB tablespaces')
        keys = q('SELECT TABLE_SCHEMA s,TABLE_NAME t,COLUMN_NAME c,REFERENCED_TABLE_NAME p FROM information_schema.KEY_COLUMN_USAGE WHERE REFERENCED_TABLE_SCHEMA=DATABASE() AND REFERENCED_TABLE_NAME IN (%s,%s,%s,%s)', *TABLES)
        schema = value('SELECT DATABASE()')
        known = {(schema, t, 'task_id', 'anti_collision_task') for t in ('anti_collision_result','anti_collision_task_well','drilling_alarm')}
        known.add((schema,'drilling_alarm','result_id','anti_collision_result'))
        require({(r['s'],r['t'],r['c'],r['p']) for r in keys} <= known, 'Unknown scan references')
        scope['alarms'] = value('SELECT COUNT(*) FROM drilling_alarm WHERE task_id IS NOT NULL OR result_id IS NOT NULL')
        scope['automation_links'] = value('SELECT COUNT(*) FROM drilling_automation_job WHERE '+TASK_KEY)
        scope['allocated_bytes'] = sizes()
        print(json.dumps(scope, default=str), flush=True)

    try:
        preflight()
        if not args.execute:
            return
        require(value("SELECT GET_LOCK('drilling:experiment-cleanup',0)") == 1, 'Another maintenance task is running')
        launch_env = dict(os.environ)
        for key, val in java_env.items():
            if key.startswith(('MYSQL_', 'SPRING_DATASOURCE_', 'DRILLING_', 'RUOYI_', 'TRAIN_', 'VITE_', 'ALGORITHM_')):
                launch_env[key] = val
        for key, row in processes.items():
            launch_env[key.upper()+'_PORT'] = str(urlparse(row['url']).port)
        paths = {ROOT/'algorithm-server/data/native_scan_cache.sqlite3', ROOT/'data/native_scan_cache.sqlite3'}
        for name, row in processes.items():
            if name in {'frontend','java'} or not services.same_process(row):
                continue
            raw = subprocess.check_output(['ps','eww','-p',str(row['pid']),'-o','command='], text=True, errors='surrogateescape')
            match = re.search(r'(?:^| )DRILLING_SCAN_CACHE=(.*?)(?= [A-Za-z_][A-Za-z0-9_]*=|$)', raw)
            if match:
                paths.add(ROOT / 'algorithm-server' / match[1])
                require(launch_env.get('DRILLING_SCAN_CACHE', match[1]) == match[1], 'Workers have different scan cache paths')
                launch_env['DRILLING_SCAN_CACHE'] = match[1]
        paths = {p.resolve() for p in paths}
        require(all(p.is_relative_to(ROOT) for p in paths), 'An active cache path is outside the project')
        cache_files(paths)
        db.rollback()
        rebuilding = []
        try:
            services.stop()
            require(not any(services.same_process(row) for row in processes.values()), 'Managed worker still alive')
            for row in processes.values():
                require(not services.port_open(urlparse(row['url']).port), 'A service port still has a listener')
            require(not value("SELECT COUNT(*) FROM information_schema.PROCESSLIST WHERE DB=DATABASE() AND ID<>CONNECTION_ID() AND COMMAND<>'Sleep'"), 'Another database client is active')
            require(not value('SELECT COUNT(*) FROM information_schema.INNODB_TRX WHERE trx_mysql_thread_id<>CONNECTION_ID()'), 'Another transaction is active')
            db.rollback()
            preflight()
            files = cache_files(paths)
            if files:
                held = subprocess.run(['lsof', '-t', '--', *(str(file) for file in files)], capture_output=True, text=True)
                require(held.returncode == 1 and not held.stdout and not held.stderr, 'Scan cache files are in use or could not be inspected')
            purge(db, q, value, sizes, files, args.through_task, rebuilding)
        finally:
            db.rollback()
            if not rebuilding and not services.records():
                launch = ['start'] + (['--split'] if 'parsing' in processes else [])
                subprocess.run([str(ROOT/'algorithm-server/.venv/bin/python'), str(Path(services.__file__)), *launch], cwd=ROOT, env=launch_env, check=True)
            elif rebuilding:
                print('Maintenance stopped during tablespace rebuild; inspect the last completed step before restarting.', flush=True)
    finally:
        db.close()

def cache_files(paths):
    files = {}
    for path in paths:
        related = [Path(str(path) + suffix) for suffix in ('', '-wal', '-shm', '-journal')]
        require(not any(p.is_symlink() for p in related), 'Unexpected cache symlink')
        if not path.exists():
            require(not any(p.exists() for p in related), 'Scan cache sidecars have no base database')
            continue
        with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as cache:
            names = {r[0] for r in cache.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
        require('scan_block' in names and names <= {'scan_block','scan_block_summary','scan_cache_policy'},
                f'Unexpected SQLite schema: {path.relative_to(ROOT)}')
        for p in related:
            if p.exists():
                require(p.is_file(), f'Scan cache is not a regular file: {p.relative_to(ROOT)}')
                files[p] = p.stat().st_size
    return files


def purge(db, q, value, sizes, files, boundary, rebuilding):
    before = sizes()
    counts = {table: value(f'SELECT COUNT(*) FROM {table}') for table in TABLES}
    q('SET SESSION information_schema_stats_expiry=0')
    counters = q('SELECT TABLE_NAME t,AUTO_INCREMENT next_id FROM information_schema.TABLES '
                 'WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME IN (%s,%s,%s,%s)', *TABLES)
    next_ids = {r['t']: r['next_id'] for r in counters if r['next_id'] is not None}
    # Persist the floors across TRUNCATE so old links can never resolve to newly created rows.
    next_ids['anti_collision_task'] = max(boundary + 1, next_ids['anti_collision_task'])
    next_ids['anti_collision_result'] = max(1 + (value('SELECT MAX(result_id) FROM anti_collision_result') or 0),
                                           next_ids['anti_collision_result'])
    print(json.dumps(dict(rows=counts, next_ids=next_ids)), flush=True)
    checksums = q('CHECKSUM TABLE ' + ','.join(PROTECTED))
    require(all(r['Checksum'] is not None for r in checksums), 'Could not verify all protected tables')

    join = ' FROM drilling_alarm a LEFT JOIN anti_collision_result r ON r.result_id=a.result_id WHERE (' + ALARM_LINK + ')'
    # Some evaluation models legitimately yield null SF, for example when
    # ellipsoids overlap. Keep that state rather than inventing a number.
    require(not value('SELECT COUNT(*)' + join + ' AND (r.result_id IS NULL OR r.neighbor_well_id IS NULL' +
                      " OR (a.task_id IS NOT NULL AND a.task_id<>r.task_id) OR (a.rule_snapshot_json IS NOT NULL AND JSON_TYPE(a.rule_snapshot_json)<>'OBJECT'))"),
            'A linked alarm is missing its rule or evaluation evidence')
    evidence = ','.join(f"'{field}',r.{field}" for field in EVIDENCE)
    alarm_count = value('SELECT COUNT(*)' + join)
    migrated = q(f'''UPDATE drilling_alarm a JOIN anti_collision_result r ON r.result_id=a.result_id
        SET a.rule_snapshot_json=JSON_SET(COALESCE(a.rule_snapshot_json,JSON_OBJECT()),'$.scan_evidence',JSON_OBJECT({evidence})),
            a.task_id=NULL,a.result_id=NULL WHERE {ALARM_LINK}''')
    require(migrated == alarm_count and not value('SELECT COUNT(*) FROM drilling_alarm a WHERE ' + ALARM_LINK),
            'Alarm migration did not detach every reference')
    side = {'alarm_snapshots': migrated}
    side['run_records'] = q("DELETE FROM drilling_task_run WHERE task_type='COLLISION' AND (source_id IS NULL OR source_id<=%s)", boundary)
    side['task_events'] = q("DELETE FROM drilling_task_event WHERE task_type='COLLISION' AND task_id<=%s", boundary)
    # Preserve workflow history and unrelated result metadata. The old scan no
    # longer supplies live coverage, even when the workflow previously succeeded.
    side['automation_links'] = q("UPDATE drilling_automation_job SET result_json=JSON_REMOVE(result_json,"
                                 "'$.record_key','$.covered_through_md','$.input_is_current','$.evaluation_reused') WHERE " + TASK_KEY +
                                 " AND CAST(SUBSTRING_INDEX(JSON_UNQUOTE(JSON_EXTRACT(result_json,'$.record_key')),':',-1) AS UNSIGNED)<=%s", boundary)
    side['automation_risk_links'] = q("UPDATE drilling_automation_job SET input_json=JSON_REMOVE(input_json,'$.risk_task_id') WHERE "
                                      "stage='REPLANNING' AND JSON_TYPE(JSON_EXTRACT(input_json,'$.risk_task_id'))='INTEGER' AND "
                                      "CAST(JSON_UNQUOTE(JSON_EXTRACT(input_json,'$.risk_task_id')) AS UNSIGNED)<=%s", boundary)
    side['automation_cursors'] = q('DELETE FROM drilling_automation_trigger_state WHERE ' + COLLISION_STATE)
    require(checksums == q('CHECKSUM TABLE ' + ','.join(PROTECTED)), 'Protected tables changed as part of scan cleanup')
    require(not value('SELECT COUNT(*) FROM anti_collision_task WHERE task_id>%s', boundary), 'Scan boundary changed')
    db.commit()

    # Each DDL statement commits separately. The only incoming foreign keys have
    # now been inventoried and their rows detached or scheduled before parents.
    rebuilding.append(True)
    print(json.dumps(dict(detached=side)), flush=True)
    q('SET SESSION lock_wait_timeout=5')
    q('SET SESSION foreign_key_checks=0')
    try:
        for table in TABLES:
            q(f'TRUNCATE TABLE {table}')
            if table in next_ids:
                q(f'ALTER TABLE {table} AUTO_INCREMENT={int(next_ids[table])}')
            require(not value(f'SELECT EXISTS(SELECT 1 FROM {table})'), f'{table} is not empty')
            print(f'{table} rebuilt', flush=True)
    finally:
        q('SET SESSION foreign_key_checks=1')
    require(checksums == q('CHECKSUM TABLE ' + ','.join(PROTECTED)), 'Protected tables changed during tablespace rebuild')
    for path in files:
        path.unlink(missing_ok=True)
    after = sizes()
    require(before.keys() == after.keys(), 'Could not measure rebuilt tablespaces')
    print(json.dumps(dict(rows_removed=counts, side_changes=side, protected_tables_verified=len(checksums),
                          allocated_before=before, allocated_after=after,
                          tablespace_bytes_reclaimed=sum(before.values()) - sum(after.values()),
                          cache_files_removed={str(p.relative_to(ROOT)): n for p,n in files.items()},
                          cache_file_bytes_removed=sum(files.values()))), flush=True)
    rebuilding.clear()


if __name__ == '__main__':
    main()
