#!/usr/bin/env python3
"""Physically clear all historical ACTUAL inputs for one explicitly selected bore.

The catalog, DESIGN versions, connector configurations and other bores' inputs
are retained. The local simulator invokes this tool; preview is the default.
"""
import argparse
from collections import defaultdict, deque
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location('acceptance_cleanup', ROOT/'scripts/verification/acceptance_cleanup.py')
_common = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_common)
CLEANUP_LOCK_NAME = 'drilling:experiment-cleanup'
PREFIXES = _common.PREFIXES


def version_references(value):
    if isinstance(value, str):
        try: value = json.loads(value)
        except (ValueError, TypeError): return set()
    found = set()
    if isinstance(value, dict):
        for key, item in value.items():
            if key.endswith(('version_id', 'VersionId')) and isinstance(item, (int, str)):
                try: found.add(int(item))
                except ValueError: pass
            found.update(version_references(item))
    elif isinstance(value, list):
        for item in value: found.update(version_references(item))
    return found


def runtime_request(url, route, payload, env):
    request = urllib.request.Request(url+route, data=json.dumps(payload).encode(), headers={
        'Content-Type':'application/json', 'X-Connector-Token':env.get('DRILLING_CONNECTOR_TOKEN',''),
        'X-Algorithm-Token':env.get('DRILLING_SERVICE_TOKEN','')})
    with urllib.request.urlopen(request, timeout=45) as response: return json.load(response)


def cleanup(db, well_group_id, wellbore_id, execute=False, fingerprint='', env=None, services=None, upload_root=None):
    if any(isinstance(n, bool) or not isinstance(n, int) or n<=0 for n in (well_group_id, wellbore_id)):
        raise ValueError('井组与井眼编号无效')
    gid, bid = well_group_id, wellbore_id
    def q(sql, args=()):
        with db.cursor() as cursor:
            cursor.execute(sql, args)
            return cursor.fetchall()
    def update(sql, args=()):
        with db.cursor() as cursor: return cursor.execute(sql, args)
    locked = False
    try:
        if execute:
            locked = q('SELECT GET_LOCK(%s,0) acquired', (CLEANUP_LOCK_NAME,))[0]['acquired']==1
            if not locked: raise ValueError('另一物理清理正在执行，请稍后重试')
        schema=q('SELECT DATABASE() name')[0]['name']
        journal_root=(Path(upload_root)/'.cleanup-journal' if upload_root else ROOT/'.local-runtime/wellbore-cleanup')
        journal=journal_root/hashlib.sha256(schema.encode()).hexdigest()[:12]/str(bid)/'pending.json'
        def persist(value):
            journal.parent.mkdir(parents=True,exist_ok=True)
            temporary=journal.with_suffix('.tmp')
            with temporary.open('w') as stream:
                json.dump(value,stream,ensure_ascii=False,default=str);stream.flush();os.fsync(stream.fileno())
            temporary.replace(journal)
        def finish(plan):
            failures=[];runtime=[];removed=0
            profile,external=_common.upload_profile(env,upload_root)
            objects=[(item['file_id'],_common.upload_target(profile,item['object_key'],gid,external and not str(item['file_id']).startswith('report:'))) for item in plan['objects']]
            for fid,path in objects:
                try:
                    if path.is_file():path.unlink();removed+=1
                except OSError as exc:failures.append({'file_id':fid,'error':type(exc).__name__})
            for cid in plan['report']['connector_ids']:
                if services:
                    try:runtime.append(runtime_request((services.get('connector') or services['algorithm'])['url'],'/internal/connectors/reset',{'sessionKey':f'{gid}:{cid}'},env or {}))
                    except Exception as exc:failures.append({'connector_id':cid,'error':str(exc)})
            for url in plan['runtime_urls']:
                try:runtime.append(runtime_request(url,'/internal/experiments/reset-runtime',{'wellbore_id':bid,'block_keys':plan['blocks'],'clear_actual_history':True},env or {}))
                except Exception as exc:failures.append({'runtime_service':url,'error':str(exc)})
            remaining={}
            for table,entry in plan['selected'].items():
                cols=entry['columns'];rows=entry['rows'];count=0
                for i in range(0,len(rows),1000):
                    chunk=rows[i:i+1000]
                    where='('+','.join('`'+k+'`' for k in cols)+') IN ('+','.join('('+','.join(['%s']*len(cols))+')' for _ in chunk)+')'
                    count+=q('SELECT COUNT(*) n FROM `'+table+'` WHERE '+where,[v for row in chunk for v in row])[0]['n']
                remaining[table]=count
            actual_left=q("SELECT COUNT(*) n FROM drilling_trajectory_version WHERE wellbore_id=%s AND trajectory_kind='ACTUAL'",(bid,))[0]['n']
            result={**plan['report'],'executed':True,'status':'PARTIAL' if failures or actual_left or any(remaining.values()) else 'DELETED',
                'after_counts':remaining,'remaining_actual_versions':actual_left,
                'deleted_upload_files':removed,'upload_residuals':sum(p.exists() for _,p in objects),'runtime_cleanup':runtime,'cleanup_failures':failures,
                'protected_inputs_unchanged':True,'protected_inputs':plan['protected_inputs'],'connector_config_unchanged':True,'connector_config_sha256':plan['connector_config_sha256']}
            if result['status']=='DELETED':journal.unlink(missing_ok=True)
            else:plan['phase']='DB_COMMITTED';persist(plan)
            return result
        if journal.exists():
            saved=json.loads(journal.read_text())
            remaining=[]
            for table,entry in saved['selected'].items():
                cols=entry['columns'];rows=entry['rows'];count=0
                for i in range(0,len(rows),500):
                    chunk=rows[i:i+500]
                    where='('+','.join('`'+k+'`' for k in cols)+') IN ('+','.join('('+','.join(['%s']*len(cols))+')' for _ in chunk)+')'
                    count+=q('SELECT COUNT(*) n FROM `'+table+'` WHERE '+where,[v for row in chunk for v in row])[0]['n']
                remaining.append((count,len(rows)))
            if all(count==0 for count,total in remaining):
                if not execute:return {**saved['report'],'status':'PREVIEW','post_commit_retry':True,'executed':False,'blockers':[]}
                if fingerprint!=saved['report']['fingerprint']:raise ValueError('清理范围发生变化，请重新预检并确认')
                if q("SELECT 1 FROM drilling_realtime_connector WHERE well_group_id=%s AND well_id=%s AND JSON_EXTRACT(config_json,'$.wellboreId')=%s AND (status<>'DISABLED' OR run_lease_until>CURRENT_TIMESTAMP(3)) LIMIT 1",(gid,saved['report']['well_id'],bid)):
                    raise ValueError('请先停用本井眼连接器并等待读取结束')
                return finish(saved)
            if saved['phase']=='PREPARED' and all(count==total for count,total in remaining):
                if execute:journal.unlink()
            else:raise ValueError('上次清理的数据库状态与记录不一致，请核对后重试')
        scopes=q('''SELECT b.well_id,b.wellbore_name,w.well_name,g.well_group_name
            FROM drilling_wellbore b JOIN drilling_well w ON w.well_id=b.well_id
            JOIN drilling_well_group_wellbore x ON x.wellbore_id=b.wellbore_id
            JOIN drilling_well_group g ON g.well_group_id=x.well_group_id
            WHERE x.well_group_id=%s AND b.wellbore_id=%s AND w.well_group_id=%s''',(gid,bid,gid))
        if len(scopes)!=1: raise ValueError('井眼不属于指定井组，或只是其他井组的共享井眼')
        scope=scopes[0]; wid=scope['well_id']
        columns=defaultdict(set); keys=defaultdict(list)
        for row in q('''SELECT c.TABLE_NAME,c.COLUMN_NAME FROM information_schema.COLUMNS c
                JOIN information_schema.TABLES t ON t.TABLE_SCHEMA=c.TABLE_SCHEMA AND t.TABLE_NAME=c.TABLE_NAME
                WHERE c.TABLE_SCHEMA=DATABASE() AND t.TABLE_TYPE='BASE TABLE' '''):
            name=row['TABLE_NAME']
            if name.startswith(PREFIXES) and re.fullmatch('[A-Za-z0-9_]+',name): columns[name].add(row['COLUMN_NAME'])
        for row in q("SELECT TABLE_NAME,COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE WHERE CONSTRAINT_SCHEMA=DATABASE() AND CONSTRAINT_NAME='PRIMARY' ORDER BY TABLE_NAME,ORDINAL_POSITION"):
            if row['TABLE_NAME'] in columns: keys[row['TABLE_NAME']].append(row['COLUMN_NAME'])
        relations={(r['TABLE_NAME'],r['COLUMN_NAME'],r['REFERENCED_TABLE_NAME'],r['REFERENCED_COLUMN_NAME']) for r in q('SELECT TABLE_NAME,COLUMN_NAME,REFERENCED_TABLE_NAME,REFERENCED_COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE WHERE CONSTRAINT_SCHEMA=DATABASE() AND REFERENCED_TABLE_NAME IS NOT NULL')}
        aliases={**{k:('drilling_trajectory_version','survey_version_id') for k in ('survey_version_id','reference_survey_version_id','neighbor_survey_version_id','current_survey_version_id','parent_version_id','root_version_id','pinned_version_id')},
                 **{k:('data_file','file_id') for k in ('file_id','source_file_id','input_file_id')}}
        for table, cols in columns.items():
            for col,(parent,key) in aliases.items():
                if col in cols: relations.add((table,col,parent,key))
        relations.update({('drilling_automation_job','event_id','drilling_automation_event','event_id'),
            ('drilling_alarm_notification','alarm_id','drilling_alarm','alarm_id'),
            ('drilling_alarm_notification_read','notification_id','drilling_alarm_notification','notification_id')})
        relations={r for r in relations if r[0] in keys and r[1] in columns[r[0]] and r[2] in keys and keys[r[2]]==[r[3]]}
        chosen=defaultdict(set); pending=deque()
        def collect(table, where, args=()):
            if table not in keys: return 0
            rows=q('SELECT '+','.join('`'+k+'`' for k in keys[table])+' FROM `'+table+'` WHERE '+where,args)
            fresh={tuple(r[k] for k in keys[table]) for r in rows}-chosen[table]
            if fresh:chosen[table].update(fresh);pending.append((table,fresh))
            return len(fresh)
        def collect_ids(table,col,values):
            values=sorted(set(values))
            return sum(collect(table,'`'+col+'` IN ('+','.join(['%s']*len(values[i:i+1000]))+')',values[i:i+1000]) for i in range(0,len(values),1000))
        def batches(table):
            rows=sorted(chosen[table]);cols=keys[table]
            for i in range(0,len(rows),500):
                chunk=rows[i:i+500]
                yield '('+','.join('`'+k+'`' for k in cols)+') IN ('+','.join('('+','.join(['%s']*len(cols))+')' for _ in chunk)+')',[v for row in chunk for v in row]
        def closure():
            while pending:
                parent,fresh=pending.popleft()
                for child,col,source,key in sorted(relations):
                    if source==parent:collect_ids(child,col,[r[0] for r in fresh])
                if parent=='anti_collision_task_well':
                    task_index=keys[parent].index('task_id')
                    collect_ids('anti_collision_task','task_id',[r[task_index] for r in fresh])
        versions=q("SELECT * FROM drilling_trajectory_version WHERE wellbore_id=%s AND trajectory_kind='ACTUAL' ORDER BY survey_version_id",(bid,))
        vids={r['survey_version_id'] for r in versions}
        collect_ids('drilling_trajectory_version','survey_version_id',vids)
        files={r['source_file_id'] for r in versions if r['source_file_id'] is not None}
        if 'parse_result_json' in columns['drilling_file_parse_cache']:
            # Includes staged/failed ACTUAL uploads before version publication.
            for row in q("""SELECT f.file_id FROM data_file f JOIN drilling_file_parse_cache c ON c.file_id=f.file_id
                WHERE f.wellbore_id=%s AND COALESCE(JSON_UNQUOTE(JSON_EXTRACT(c.parse_result_json,'$.metadata.trajectory_kind')),
                JSON_UNQUOTE(JSON_EXTRACT(c.parse_result_json,'$.confirmation.trajectory_kind')))='ACTUAL'""",(bid,)):
                files.add(row['file_id'])
        collect_ids('data_file','file_id',files)
        connectors=q("SELECT connector_id,status,run_lease_until,config_json FROM drilling_realtime_connector WHERE well_group_id=%s AND well_id=%s AND JSON_EXTRACT(config_json,'$.wellboreId')=%s ORDER BY connector_id",(gid,wid,bid))
        cids=[r['connector_id'] for r in connectors]
        collect_ids('drilling_connector_run','connector_id',cids)
        # Exact suffix handles connectors that were deleted/recreated in earlier sessions.
        source_clause="well_group_id=%s AND well_id=%s AND source_name LIKE %s"
        for table in ('drilling_realtime_ingest_event','drilling_realtime_event_identity'):
            if {'well_group_id','well_id','source_name'}<=columns[table]:
                collect(table,source_clause,(gid,wid,'%:wellbore:'+str(bid)))
        if {'well_group_id','wellbore_id','trajectory_kind'}<=columns['drilling_automation_event']:
            collect('drilling_automation_event',"well_group_id=%s AND wellbore_id=%s AND trajectory_kind='ACTUAL'",(gid,bid))
        for table in ('drilling_mwd_measurement','drilling_automation_pending','drilling_automation_trigger_state'):
            if {'well_group_id','wellbore_id'}<=columns[table]: collect(table,'well_group_id=%s AND wellbore_id=%s',(gid,bid))
        # Include failed jobs and executions with no published version, and jobs
        # on other reference wells whose JSON inputs depend on these ACTUALs.
        for table,key in [('drilling_automation_job','job_id'),('drilling_task_run','execution_id')]:
            if 'input_json' not in columns[table]: continue
            for row in q('SELECT * FROM `'+table+'` WHERE well_group_id=%s',(gid,)):
                refs=version_references(row.get('input_json'))|version_references(row.get('result_json'))
                if refs&vids: collect_ids(table,key,[row[key]])
        if {'data_table','data_record_id'}<=columns['drilling_file_data_source']:
            for vid in vids:collect('drilling_file_data_source',"data_table='drilling_trajectory_version' AND data_record_id=%s",(vid,))
        closure()
        for table,kind,key in [('anti_collision_task','COLLISION','task_id'),('prediction_task','PREDICTION','prediction_id'),('trajectory_plan','REPLANNING','plan_id')]:
            ids=[r[0] for r in chosen[table]]
            for child,kind_col,id_col in [('drilling_task_run','task_type','source_id'),('drilling_center_snapshot','task_type','source_id'),('drilling_center_execution','task_type','source_id'),('drilling_task_event','task_type','task_id'),('drilling_center_origin','origin_type','resource_id')]:
                if {kind_col,id_col}<=columns[child]:
                    for i in range(0,len(ids),200):
                        chunk=ids[i:i+200]
                        collect(child,'`'+kind_col+'`=%s AND `'+id_col+'` IN ('+','.join(['%s']*len(chunk))+')',[kind]+chunk)
        if {'source_key','snapshot_json'}<=columns['drilling_center_report']:
            report_keys={'SURVEY:'+str(v) for v in vids}
            for table,kind in [('anti_collision_task','COLLISION'),('prediction_task','PREDICTION'),('trajectory_plan','REPLANNING'),('drilling_task_run','EXECUTION')]:
                report_keys.update(kind+':'+str(row[0]) for row in chosen[table])
            for row in q('SELECT report_id,source_key,report_type,snapshot_json FROM drilling_center_report WHERE well_group_id=%s',(gid,)):
                if row['source_key'] in report_keys or version_references(row['snapshot_json'])&vids or (vids and row['report_type']=='WELL_GROUP'):
                    collect_ids('drilling_center_report','report_id',[row['report_id']])
        # Connector failures may precede creation of any trajectory version.
        if 'rule_snapshot_json' in columns['drilling_alarm'] and cids:
            collect('drilling_alarm',"well_group_id=%s AND well_id=%s AND CAST(JSON_EXTRACT(rule_snapshot_json,'$.connector_id') AS UNSIGNED) IN ("+','.join(['%s']*len(cids))+')',[gid,wid]+cids)
        closure()
        blocks=set();retained_blocks=set()
        if 'result_json' in columns['anti_collision_result']:
            for row in q("SELECT result_id,JSON_EXTRACT(result_json,'$.profile_blocks[*].key') block_keys FROM anti_collision_result"):
                (blocks if (row['result_id'],) in chosen['anti_collision_result'] else retained_blocks).update(json.loads(row['block_keys'] or '[]'))
        blocks=sorted(blocks-retained_blocks)
        collect_ids('drilling_collision_profile_block','block_key',blocks)
        # Never let dependency closure silently expand into catalog/configuration
        # or another input trajectory (including a DESIGN derived from an ACTUAL).
        for table in ('drilling_block','drilling_well_group','drilling_well','drilling_wellbore','drilling_realtime_connector','drilling_neighbor_selection'):
            if chosen[table]: raise ValueError('待清理数据仍被保留配置引用：'+table)
        if chosen['drilling_trajectory_version']!={(v,) for v in vids}:
            raise ValueError('实钻仍被设计或其他井眼版本引用，不能清除保留资料')
        for table in list(chosen):
            if not chosen[table] or 'well_group_id' not in columns[table]: continue
            for where,args in batches(table):
                if q('SELECT 1 FROM `'+table+'` WHERE ('+where+') AND well_group_id IS NOT NULL AND well_group_id<>%s LIMIT 1',args+[gid]):
                    raise ValueError('实钻仍被其他井组使用：'+table)
        # Source documents that also contain retained design/other-bore inputs
        # cannot be removed just because one extracted ACTUAL is selected.
        if chosen['data_file']!={(f,) for f in files}: raise ValueError('文件依赖扩大到未选资料，拒绝清理')
        profile,external=_common.upload_profile(env,upload_root)
        objects=[]
        for where,args in batches('data_file'):
            for row in q('SELECT file_id,object_key FROM data_file WHERE '+where,args):
                if any((r['file_id'],) not in chosen['data_file'] for r in q('SELECT file_id FROM data_file WHERE object_key=%s',(row['object_key'],))):
                    raise ValueError('上传对象仍被其他文件记录使用')
                objects.append((row['file_id'],_common.upload_target(profile,row['object_key'],gid,external),row['object_key']))
        if 'object_key' in columns['drilling_center_report']:
            for where,args in batches('drilling_center_report'):
                for row in q('SELECT report_id,object_key FROM drilling_center_report WHERE '+where,args):
                    object_key='drilling-reports/'+str(gid)+'/'+row['object_key']
                    path=_common.upload_target(profile,object_key,gid,False)
                    if not path.is_relative_to(profile/'drilling-reports'/str(gid)):raise ValueError('报告存储路径越界')
                    objects.append(('report:'+str(row['report_id']),path,object_key))
        blockers=[]
        if any(r['status']!='DISABLED' for r in connectors): blockers.append('请先停止模拟发送并停用本井眼全部连接器')
        if cids and q('SELECT 1 FROM drilling_realtime_connector WHERE connector_id IN ('+','.join(['%s']*len(cids))+') AND run_lease_until>CURRENT_TIMESTAMP(3) LIMIT 1',cids): blockers.append('连接器仍有活动读取租约')
        for table in ('drilling_automation_job','drilling_task_run','anti_collision_task','prediction_task','trajectory_plan','training_task'):
            if 'status' not in columns[table]: continue
            for where,args in batches(table):
                if q('SELECT 1 FROM `'+table+"` WHERE ("+where+") AND status IN ('RUNNING','SUBMITTED') LIMIT 1",args): blockers.append('关联计算仍在运行：'+table)
                if 'lease_until' in columns[table] and q('SELECT 1 FROM `'+table+'` WHERE ('+where+') AND lease_until>CURRENT_TIMESTAMP(3) LIMIT 1',args): blockers.append('关联计算仍有活动租约：'+table)
        counts={t:len(rows) for t,rows in sorted(chosen.items()) if rows}
        serial={'well_group_id':gid,'wellbore_id':bid,'keys':{t:[list(r) for r in sorted(chosen[t])] for t in counts},'versions':versions}
        digest=hashlib.sha256(json.dumps(serial,sort_keys=True,default=str).encode()).hexdigest()
        report={'scope':'ALL_ACTUAL_HISTORY','well_group_id':gid,'wellbore_id':bid,'well_id':wid,**scope,
            'confirmation':scope['wellbore_name'],'fingerprint':digest,'before_counts':counts,'physical_file_count':sum(p.is_file() for _,p,_ in objects),
            'actual_version_ids':sorted(vids),'connector_ids':cids,'blockers':sorted(set(blockers)),
            'executed':False,'status':'BLOCKED' if blockers else 'PREVIEW','checked_at':datetime.now(timezone.utc).isoformat()}
        if not execute: return report
        if blockers: raise ValueError('；'.join(sorted(set(blockers))))
        if not fingerprint or fingerprint!=digest: raise ValueError('清理范围发生变化，请重新预检并确认')
        # Hash all other input rows, not merely counts or current heads.
        def protected():
            import pymysql
            result={}
            for table in ('drilling_well','drilling_wellbore','drilling_trajectory_version','drilling_trajectory_station','drilling_trajectory_head','data_file'):
                if table not in keys: continue
                h=hashlib.sha256();n=0
                with db.cursor(pymysql.cursors.SSDictCursor) as cursor:
                    cursor.execute('SELECT * FROM `'+table+'` ORDER BY '+','.join('`'+k+'`' for k in keys[table]))
                    while True:
                        batch=cursor.fetchmany(500)
                        if not batch:break
                        for row in batch:
                            if tuple(row[k] for k in keys[table]) not in chosen[table]:
                                h.update(json.dumps(row,sort_keys=True,default=str).encode());n+=1
                result[table]={'count':n,'sha256':h.hexdigest()}
            return result
        def connector_config_digest():
            cols=columns['drilling_realtime_connector']-{'cursor_json','last_heartbeat','last_error','run_owner','run_lease_until','status','update_time','update_by'}
            records=q('SELECT '+','.join('`'+col+'`' for col in sorted(cols))+' FROM drilling_realtime_connector ORDER BY connector_id')
            return hashlib.sha256(json.dumps(records,sort_keys=True,default=str).encode()).hexdigest()
        before=protected();connector_before=connector_config_digest()
        runtime_urls=list(dict.fromkeys(services[name]['url'] for name in ('algorithm','prediction') if services and name in services))
        for url in runtime_urls: runtime_request(url,'/internal/experiments/reset-runtime',{'wellbore_id':bid,'preview':True,'clear_actual_history':True},env or {})
        # Row locks serialize against trajectory writes after the maintenance gate.
        update('SELECT well_id FROM drilling_well WHERE well_id=%s FOR UPDATE',(wid,))
        update('SET FOREIGN_KEY_CHECKS=0')
        try:
            for table in sorted(counts):
                for where,args in batches(table):update('DELETE FROM `'+table+'` WHERE '+where,args)
            for child,col,parent,key in relations:
                parent_values=sorted(r[0] for r in chosen[parent])
                for i in range(0,len(parent_values),1000):
                    values=parent_values[i:i+1000]
                    if q('SELECT 1 FROM `'+child+'` WHERE `'+col+'` IN ('+','.join(['%s']*len(values))+') LIMIT 1',values): raise ValueError('发现残留依赖：'+child)
            after=protected()
            if before!=after or connector_before!=connector_config_digest(): raise ValueError('保留输入或连接器配置发生变化，已回滚')
            if cids: update("UPDATE drilling_realtime_connector SET cursor_json=JSON_OBJECT(),last_heartbeat=NULL,last_error=NULL WHERE connector_id IN ("+','.join(['%s']*len(cids))+')',cids)
            plan={'phase':'PREPARED','report':report,'objects':[{'file_id':fid,'object_key':key} for fid,path,key in objects],
                'runtime_urls':runtime_urls,'blocks':blocks,'protected_inputs':after,'connector_config_sha256':connector_before,
                'selected':{t:{'columns':keys[t],'rows':[list(r) for r in sorted(chosen[t])]} for t in counts}}
            persist(plan)
            db.commit()
        except Exception:db.rollback();raise
        finally:update('SET FOREIGN_KEY_CHECKS=1')
        plan['phase']='DB_COMMITTED';persist(plan)
        return finish(plan)
    finally:
        db.rollback()
        if locked:q('SELECT RELEASE_LOCK(%s)',(CLEANUP_LOCK_NAME,))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--well-group',type=int);parser.add_argument('--wellbore',type=int);parser.add_argument('--list',action='store_true')
    parser.add_argument('--execute',action='store_true');parser.add_argument('--fingerprint',default='');parser.add_argument('--confirmation',default='')
    args=parser.parse_args()
    db,env,services=_common.connect_local()
    try:
        with db.cursor() as c:c.execute('SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED')
        if args.list:
            with db.cursor() as cursor:
                cursor.execute("""SELECT g.well_group_id,b.wellbore_id,b.wellbore_name,w.well_code,
                    CONCAT(k.block_name,' / ',g.well_group_name,' / ',w.well_name,' / ',b.wellbore_name) label
                    FROM drilling_wellbore b JOIN drilling_well w ON w.well_id=b.well_id
                    JOIN drilling_well_group g ON g.well_group_id=w.well_group_id
                    JOIN drilling_block k ON k.block_id=g.block_id
                    WHERE b.catalog_status<>'ARCHIVED' AND w.status<>'ARCHIVED' AND g.status='0' AND k.status='0'
                    ORDER BY k.block_name,g.well_group_name,w.well_name,b.wellbore_name""")
                print(json.dumps({'scopes':cursor.fetchall()},ensure_ascii=False));return
        if args.execute:
            preview=cleanup(db,args.well_group,args.wellbore,env=env,services=services)
            if args.confirmation!=preview['confirmation']:raise ValueError('请输入完整井眼名称确认物理清除')
        result=cleanup(db,args.well_group,args.wellbore,args.execute,args.fingerprint,env,services)
        directory=ROOT/'.local-runtime/wellbore-cleanup'/str(args.wellbore);directory.mkdir(parents=True,exist_ok=True)
        (directory/('result' if args.execute else 'preview')).with_suffix('.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
        print(json.dumps(result,ensure_ascii=False,default=str))
    finally:db.close()

if __name__=='__main__':
    try:main()
    except Exception as error:
        print(json.dumps({'status':'REFUSED','error':str(error)},ensure_ascii=False));raise SystemExit(2)
