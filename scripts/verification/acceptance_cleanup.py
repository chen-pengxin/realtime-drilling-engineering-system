#!/usr/bin/env python3
"""Physical cleanup of one explicitly named, isolated acceptance well group.

Default is preview. Never interprets ordinary catalog archive as physical deletion.
Only ACCEPT-... groups created using the simulator's current run identifiers qualify.
"""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import urllib.request

ROOT=Path(__file__).resolve().parents[2]
RUN=re.compile(r'ACCEPT-\d{8}T\d{6}-[0-9a-f]{8}')
PREFIXES=('drilling_','data_','anti_collision_','prediction_','trajectory_','training_','model_')
CLEANUP_LOCK_NAME='drilling:experiment-cleanup'

def validate_run(run_id):
    if not isinstance(run_id,str) or not RUN.fullmatch(run_id):
        raise ValueError('只接受模拟钻头生成的完整ACCEPT测试轮次编号')
    return run_id

def connect_local():
    spec=importlib.util.spec_from_file_location('acceptance_connection',ROOT/'scripts/purge_simulated_datasets.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module.connect()

def upload_profile(env=None,override=None):
    configured=(env or {}).get('RUOYI_PROFILE')
    profile=Path(override or configured or ROOT/'.local-runtime/uploadPath').resolve()
    external=not profile.is_relative_to(ROOT)
    if profile==Path(profile.anchor) or (external and (override is not None or not configured)):
        raise ValueError('上传目录不是项目目录或服务配置的上传目录，拒绝清理')
    return profile,external

def upload_target(profile,object_key,gid,external=False):
    target=(profile/object_key).resolve()
    allowed=profile/'drilling-files'/str(gid) if external else profile
    if not target.is_relative_to(allowed) or target==allowed:
        raise ValueError('上传对象路径越界')
    return target

def cleanup(db,run_id,execute=False,fingerprint='',env=None,services=None,upload_root=None,discard_pending_automation=False):
    validate_run(run_id)
    def q(sql,args=()):
        with db.cursor() as c:c.execute(sql,args);return c.fetchall()
    def update(sql,args=()):
        with db.cursor() as c:return c.execute(sql,args)
    locked=False
    try:
        if execute:
            locked=q('SELECT GET_LOCK(%s,0) acquired',(CLEANUP_LOCK_NAME,))[0]['acquired']==1
            if not locked:raise ValueError('另一清理作业正在执行')
        groups=q('SELECT well_group_id,well_group_code,well_group_name FROM drilling_well_group WHERE well_group_code=%s',(run_id,))
        if len(groups)!=1 or groups[0]['well_group_name']!='独立验收-'+run_id:
            raise ValueError('未找到本轮独立井组；编码及名称必须与本轮预设完全一致。普通工程禁止清理')
        group=groups[0];gid=group['well_group_id']
        columns=defaultdict(set);keys=defaultdict(list)
        for row in q('SELECT TABLE_NAME,COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE()'):
            if row['TABLE_NAME'].startswith(PREFIXES) and re.fullmatch(r'[A-Za-z0-9_]+',row['TABLE_NAME']):columns[row['TABLE_NAME']].add(row['COLUMN_NAME'])
        for row in q("SELECT TABLE_NAME,COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE WHERE CONSTRAINT_SCHEMA=DATABASE() AND CONSTRAINT_NAME='PRIMARY' ORDER BY TABLE_NAME,ORDINAL_POSITION"):
            if row['TABLE_NAME'] in columns:keys[row['TABLE_NAME']].append(row['COLUMN_NAME'])
        real_relations={(r['TABLE_NAME'],r['COLUMN_NAME'],r['REFERENCED_TABLE_NAME'],r['REFERENCED_COLUMN_NAME']) for r in q('SELECT TABLE_NAME,COLUMN_NAME,REFERENCED_TABLE_NAME,REFERENCED_COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE WHERE CONSTRAINT_SCHEMA=DATABASE() AND REFERENCED_TABLE_NAME IS NOT NULL')}
        aliases={'well_group_id':('drilling_well_group','well_group_id'),
            **{k:('drilling_well','well_id') for k in ('well_id','reference_well_id','neighbor_well_id')},
            **{k:('drilling_wellbore','wellbore_id') for k in ('wellbore_id','reference_wellbore_id','neighbor_wellbore_id','parent_wellbore_id')},
            **{k:('drilling_trajectory_version','survey_version_id') for k in ('survey_version_id','reference_survey_version_id','neighbor_survey_version_id','parent_version_id','root_version_id','current_survey_version_id','pinned_version_id')},
            **{k:('data_file','file_id') for k in ('file_id','source_file_id','input_file_id')}}
        relations=set(real_relations)
        # These production tables intentionally have no SQL foreign keys.
        relations.update({('drilling_automation_job','event_id','drilling_automation_event','event_id'),
            ('drilling_alarm_notification','alarm_id','drilling_alarm','alarm_id'),
            ('drilling_alarm_notification_read','notification_id','drilling_alarm_notification','notification_id')})
        for table,cols in columns.items():
            for col,(parent,key) in aliases.items():
                if col in cols and table!=parent:relations.add((table,col,parent,key))
        relations={r for r in relations if r[0] in keys and r[2] in keys and keys[r[2]]==[r[3]]}
        selected=defaultdict(set)
        def collect(table,where,args=()):
            if table not in keys:return 0
            rows=q('SELECT '+','.join('`'+k+'`' for k in keys[table])+' FROM `'+table+'` WHERE '+where,args)
            old=len(selected[table]);selected[table].update(tuple(row[k] for k in keys[table]) for row in rows)
            return len(selected[table])-old
        collect('drilling_well_group','well_group_id=%s',(gid,))
        if {'block_id','block_name'}<=columns['drilling_block'] and 'block_id' in columns['drilling_well_group']:
            blocks=q('SELECT b.block_id,b.block_name FROM drilling_block b JOIN drilling_well_group g ON g.block_id=b.block_id WHERE g.well_group_id=%s',(gid,))
            if blocks and blocks[0]['block_name']=='独立验收区块-'+run_id:
                bid=blocks[0]['block_id']
                if q('SELECT 1 FROM drilling_well_group WHERE block_id=%s AND well_group_id<>%s LIMIT 1',(bid,gid)):raise ValueError('本轮区块含其他井组，拒绝整体清理')
                collect('drilling_block','block_id=%s',(bid,))
        def closure():
            for _ in range(50):
                changed=0
                for child,col,parent,key in sorted(relations):
                    values=sorted(row[0] for row in selected[parent])
                    for start in range(0,len(values),200):
                        batch=values[start:start+200];changed+=collect(child,'`'+col+'` IN ('+','.join(['%s']*len(batch))+')',batch)
                if not changed:break
            else:raise ValueError('依赖关系未收敛，拒绝执行')
        closure()
        # Polymorphic task references have no SQL foreign key.
        for table,kind,key in [('anti_collision_task','COLLISION','task_id'),('prediction_task','PREDICTION','prediction_id'),('trajectory_plan','REPLANNING','plan_id')]:
            ids=sorted(r[0] for r in selected[table])
            for start in range(0,len(ids),200):
                batch=ids[start:start+200];marks=','.join(['%s']*len(batch))
                for child,kind_col,id_col in [('drilling_center_snapshot','task_type','source_id'),('drilling_center_execution','task_type','source_id'),('drilling_task_event','task_type','task_id'),('drilling_center_origin','origin_type','resource_id')]:
                    if {kind_col,id_col}<=columns[child]:collect(child,'`'+kind_col+'`=%s AND `'+id_col+'` IN ('+marks+')',[kind]+batch)
        # Role grants and profile blocks use polymorphic references.
        for kind,table,key in [('BLOCK','drilling_block','block_id'),('WELL_GROUP','drilling_well_group','well_group_id'),('WELL','drilling_well','well_id'),('WELLBORE','drilling_wellbore','wellbore_id')]:
            if {'node_type','node_id'}<=columns['drilling_role_node']:
                for row in list(selected[table]):collect('drilling_role_node','node_type=%s AND node_id=%s',(kind,row[0]))
        exclusive_blocks=[]
        if 'result_json' in columns['anti_collision_result'] and 'drilling_collision_profile_block' in keys:
            removed=set();retained=set()
            for row in q("SELECT result_id,JSON_EXTRACT(result_json,'$.profile_blocks[*].key') block_keys FROM anti_collision_result"):
                (removed if (row['result_id'],) in selected['anti_collision_result'] else retained).update(json.loads(row['block_keys'] or '[]'))
            exclusive_blocks=sorted(removed-retained)
            for key in exclusive_blocks:collect('drilling_collision_profile_block','block_key=%s',(key,))
        closure()
        def each_batch(table):
            rows=sorted(selected[table]);cols=keys[table]
            for start in range(0,len(rows),200):
                batch=rows[start:start+200]
                where=' OR '.join('('+' AND '.join('`'+c+'`=%s' for c in cols)+')' for _ in batch)
                yield where,[v for row in batch for v in row]
        # Cross-project dependency closure is never silently deleted.
        owner_sets={'well_group_id':{gid},'well_id':{r[0] for r in selected['drilling_well']},'wellbore_id':{r[0] for r in selected['drilling_wellbore']}}
        for table in list(selected):
            if not selected[table]:continue
            for where,args in each_batch(table):
                owners=[c for c in owner_sets if c in columns[table]]
                if owners:
                    for row in q('SELECT '+','.join('`'+c+'`' for c in owners)+' FROM `'+table+'` WHERE '+where,args):
                        if any(row[c] is not None and row[c] not in owner_sets[c] for c in owners):raise ValueError('存在跨工程共享或引用，拒绝物理删除：'+table)
        if 'drilling_realtime_connector' in columns and q("SELECT connector_id FROM drilling_realtime_connector WHERE well_group_id=%s AND COALESCE(status,'')<>'DISABLED' LIMIT 1",(gid,)):
            raise ValueError('请先在系统停用本轮全部连接器，等待当前读取结束后重新预检')
        if 'run_lease_until' in columns['drilling_realtime_connector']:
            if q('SELECT connector_id FROM drilling_realtime_connector WHERE well_group_id=%s AND run_lease_until>CURRENT_TIMESTAMP(3) LIMIT 1',(gid,)):
                raise ValueError('连接器仍在完成读取，请等待租约释放后重新预检')
        for table in ('anti_collision_task','prediction_task','trajectory_plan'):
            if {'well_group_id','status'}<=columns[table] and q('SELECT 1 FROM `'+table+"` WHERE well_group_id=%s AND status IN ('QUEUED','PENDING','RUNNING','WAITING','SUBMITTED') LIMIT 1",(gid,)):
                raise ValueError('本轮仍有未结束的计算作业：'+table)
        pending_states=('RUNNING',) if discard_pending_automation else ('QUEUED','PENDING','RUNNING','WAITING','RETRY')
        if 'drilling_automation_job' in columns and q("SELECT job_id FROM drilling_automation_job WHERE well_group_id=%s AND status IN ("+','.join(['%s']*len(pending_states))+") LIMIT 1",(gid,*pending_states)):
            raise ValueError('本轮存在未结束的自动任务，请等待终态')
        if 'lease_until' in columns['drilling_automation_job'] and q('SELECT job_id FROM drilling_automation_job WHERE well_group_id=%s AND lease_until>CURRENT_TIMESTAMP(3) LIMIT 1',(gid,)):
            raise ValueError('本轮自动任务仍有活动租约，请等待释放')
        discarded_jobs=q("SELECT job_id FROM drilling_automation_job WHERE well_group_id=%s AND status IN ('QUEUED','PENDING','WAITING','RETRY')",(gid,)) if discard_pending_automation else []
        scope={t:[list(row) for row in sorted(rows)] for t,rows in sorted(selected.items()) if rows}
        digest=hashlib.sha256(json.dumps(scope,sort_keys=True,default=str).encode()).hexdigest()
        counts={t:len(rows) for t,rows in scope.items()}
        def protected():
            result={}
            for table in ('drilling_well','drilling_wellbore','drilling_trajectory_version','drilling_trajectory_station'):
                if table not in keys:continue
                h=hashlib.sha256();n=0
                # Streaming protects all non-selected core input rows without loading them at once.
                import pymysql
                with db.cursor(pymysql.cursors.SSDictCursor) as cursor:
                    cursor.execute('SELECT * FROM `'+table+'` ORDER BY '+','.join('`'+c+'`' for c in keys[table]))
                    while True:
                        batch=cursor.fetchmany(500)
                        if not batch:break
                        for row in batch:
                            if tuple(row[k] for k in keys[table]) not in selected[table]:h.update(json.dumps(row,sort_keys=True,default=str).encode());n+=1
                result[table]={'count':n,'sha256':h.hexdigest()}
            return result
        files=[]
        profile,external_profile=upload_profile(env,upload_root)
        if 'object_key' in columns['data_file']:
            for where,args in each_batch('data_file'):
                for row in q('SELECT file_id,object_key FROM data_file WHERE '+where,args):
                    target=upload_target(profile,row['object_key'],gid,external_profile)
                    shared=q('SELECT file_id FROM data_file WHERE object_key=%s',(row['object_key'],))
                    if any((item['file_id'],) not in selected['data_file'] for item in shared):raise ValueError('上传对象仍被其他文件记录使用，拒绝删除')
                    files.append((row['file_id'],target))
        report={'run_id':run_id,'well_group_id':gid,'group_name':group['well_group_name'],'fingerprint':digest,'before_counts':counts,'physical_file_count':sum(p.is_file() for _,p in files),'profile_block_count':len(exclusive_blocks),'discarded_pending_automation_ids':[r['job_id'] for r in discarded_jobs],'executed':False,'status':'PREVIEW','checked_at':datetime.now(timezone.utc).isoformat()}
        if not execute:return report
        if not fingerprint or fingerprint!=digest:raise ValueError('清理范围发生变化或未预检，请重新预检后执行')
        # The local gateway checks this advisory lock before launching automation.
        before=protected()
        # The maintenance lock prevents workers from claiming these disposable
        # queued jobs. Running jobs and live leases were rejected above.
        if discarded_jobs:update("UPDATE drilling_automation_job SET status='CANCELLED' WHERE well_group_id=%s AND status IN ('QUEUED','PENDING','WAITING','RETRY')",(gid,))
        update('SET FOREIGN_KEY_CHECKS=0')
        try:
            for table in sorted(scope):
                for where,args in each_batch(table):update('DELETE FROM `'+table+'` WHERE '+where,args)
            for child,col,parent,key in relations:
                ids=[r[0] for r in selected[parent]]
                for start in range(0,len(ids),200):
                    batch=ids[start:start+200]
                    if q('SELECT 1 FROM `'+child+'` WHERE `'+col+'` IN ('+','.join(['%s']*len(batch))+') LIMIT 1',batch):raise ValueError('发现残留依赖：'+child)
            remaining={}
            for table in counts:
                remaining[table]=sum(q('SELECT COUNT(*) n FROM `'+table+'` WHERE '+where,args)[0]['n'] for where,args in each_batch(table))
            if any(remaining.values()):raise ValueError('物理删除后仍有本轮记录，回滚')
            after=protected()
            if before!=after:raise ValueError('非本轮工程输入发生变化，回滚')
            db.commit()
        except Exception:db.rollback();raise
        finally:update('SET FOREIGN_KEY_CHECKS=1')
        failures=[];removed=0
        for fid,path in files:
            try:
                if path.is_file():path.unlink();removed+=1
            except OSError as exc:failures.append({'file_id':fid,'error':type(exc).__name__})
        runtime=[]
        for connector in sorted(row[0] for row in selected['drilling_realtime_connector']):
            if services and env:
                try:
                    connector_url=(services.get('connector') or services['algorithm'])['url']
                    request=urllib.request.Request(connector_url+'/internal/connectors/reset',data=json.dumps({'sessionKey':str(gid)+':'+str(connector)}).encode(),headers={'Content-Type':'application/json','X-Connector-Token':env.get('DRILLING_CONNECTOR_TOKEN',''),'X-Algorithm-Token':env.get('DRILLING_SERVICE_TOKEN','')})
                    with urllib.request.urlopen(request,timeout=30) as response:runtime.append({'connector_id':connector,'inbox':json.load(response)})
                except Exception as exc:failures.append({'connector_id':connector,'runtime_error':type(exc).__name__})
        for bore in sorted(owner_sets['wellbore_id']):
            if services and env:
                for url in dict.fromkeys(services[name]['url'] for name in ('algorithm','prediction') if name in services):
                    try:
                        req=urllib.request.Request(url+'/internal/experiments/reset-runtime',data=json.dumps({'wellbore_id':bore,'block_keys':exclusive_blocks,'clear_actual_history':True}).encode(),headers={'Content-Type':'application/json','X-Connector-Token':env.get('DRILLING_CONNECTOR_TOKEN',''),'X-Algorithm-Token':env.get('DRILLING_SERVICE_TOKEN','')})
                        with urllib.request.urlopen(req,timeout=30) as response:runtime.append(json.load(response))
                    except Exception as exc:failures.append({'wellbore_id':bore,'runtime_service':url,'runtime_error':type(exc).__name__})
        return {**report,'executed':True,'status':'PARTIAL' if failures else 'DELETED','after_counts':remaining,'protected_inputs_unchanged':before==after,'protected_inputs':after,'deleted_upload_files':removed,'cleanup_failures':failures,'runtime_cleanup':runtime}
    finally:
        db.rollback()
        if locked:q('SELECT RELEASE_LOCK(%s)',(CLEANUP_LOCK_NAME,))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run-id',required=True);p.add_argument('--execute',action='store_true');p.add_argument('--fingerprint',default='');p.add_argument('--discard-pending-automation',action='store_true');a=p.parse_args()
    validate_run(a.run_id)
    db,env,services=connect_local()
    try:result=cleanup(db,a.run_id,a.execute,a.fingerprint,env,services,discard_pending_automation=a.discard_pending_automation)
    finally:db.close()
    out=ROOT/'test_root/test_data/results/runs'/a.run_id;out.mkdir(parents=True,exist_ok=True)
    name='cleanup-'+('result' if a.execute else 'preview')+'.json'
    (out/name).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':
    try:main()
    except Exception as error:
        print(json.dumps({'status':'REFUSED','error':str(error)},ensure_ascii=False));raise SystemExit(2)
