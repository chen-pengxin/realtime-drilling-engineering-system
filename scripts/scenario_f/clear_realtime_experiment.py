#!/usr/bin/env python3
"""清除指定井眼与专用连接器的实时试验；默认仅列清单，不删除设计和连接器。"""
import argparse
import collections
import getpass
import hashlib
import json
import os
import re
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--field',type=int,required=True)
    p.add_argument('--wellbore',type=int,required=True)
    p.add_argument('--connectors',type=int,nargs='+',required=True)
    p.add_argument('--retain-design',type=int,required=True)
    p.add_argument('--temporary-designs',type=int,nargs='*',default=[])
    p.add_argument('--temporary-actuals',type=int,nargs='*',default=[])
    p.add_argument('--temporary-wellbores',type=int,nargs='*',default=[])
    p.add_argument('--upload-root',type=Path,default=ROOT/'.local-runtime/uploadPath')
    p.add_argument('--report',type=Path,required=True)
    p.add_argument('--execute',action='store_true')
    p.add_argument('--previous-report',type=Path)
    p.add_argument('--algorithm-url',default='http://127.0.0.1:8000')
    p.add_argument('--local-services',action='store_true',help='从本项目运行中的 Java 服务读取数据库与内部服务凭据，不输出凭据')
    a=p.parse_args()
    if a.local_services:
        import importlib.util
        import subprocess
        spec=importlib.util.spec_from_file_location('local_services',ROOT/'deploy/local_services.py')
        services=importlib.util.module_from_spec(spec);spec.loader.exec_module(services)
        service=services.records()['java']
        assert services.same_process(service),'本项目 Java 服务未运行或进程已变化'
        raw=subprocess.check_output(['ps','eww','-p',str(service['pid']),'-o','command='],text=True)
        values=dict(re.findall(r'(?<!\S)([A-Za-z_][A-Za-z0-9_]*)=(.*?)(?= [A-Za-z_][A-Za-z0-9_]*=|$)',raw,re.S))
        for key in ('MYSQL_HOST','MYSQL_PORT','MYSQL_USER','MYSQL_PASSWORD','MYSQL_DATABASE','SPRING_DATASOURCE_DRUID_MASTER_PASSWORD','DRILLING_CONNECTOR_TOKEN','DRILLING_SERVICE_TOKEN'):
            if key in values:os.environ[key]=values[key]
    import pymysql
    password=os.getenv('MYSQL_PASSWORD') or os.getenv('SPRING_DATASOURCE_DRUID_MASTER_PASSWORD') or getpass.getpass('数据库密码：')
    db=pymysql.connect(host=os.getenv('MYSQL_HOST','127.0.0.1'),port=int(os.getenv('MYSQL_PORT','3306')),user=os.getenv('MYSQL_USER','root'),password=password,database=os.getenv('MYSQL_DATABASE','ry'),cursorclass=pymysql.cursors.DictCursor,autocommit=True)
    def q(sql,args=()):
        with db.cursor() as c:c.execute(sql,args);return c.fetchall()
    def marks(xs):return ','.join(['%s']*len(xs))
    if a.execute:
        assert q("SELECT GET_LOCK('drilling:experiment-cleanup',0) acquired")[0]['acquired']==1,'已有清理操作正在执行'
        # The scheduler observes this connection-owned lock. Finish in-flight
        # work before collecting a stable dependency closure; disconnecting
        # this process releases the lock even after an exception.
        deadline=time.monotonic()+120
        while q("SELECT COUNT(*) n FROM drilling_automation_job WHERE status='RUNNING'")[0]['n']:
            assert time.monotonic()<deadline,'自动任务尚未结束，未删除数据；稍后重试'
            time.sleep(.5)
    bore=q('SELECT well_id FROM drilling_wellbore WHERE wellbore_id=%s',(a.wellbore,))
    assert len(bore)==1,'井眼不存在'
    well=bore[0]['well_id']
    assert q('SELECT COUNT(*) n FROM drilling_well_group_wellbore WHERE well_group_id=%s AND wellbore_id=%s',(a.field,a.wellbore))[0]['n']==1
    assert q("SELECT COUNT(*) n FROM drilling_trajectory_version WHERE survey_version_id=%s AND wellbore_id=%s AND trajectory_kind='DESIGN'",(a.retain_design,a.wellbore))[0]['n']==1
    connectors=q('SELECT connector_id,well_id,status,config_json FROM drilling_realtime_connector WHERE well_group_id=%s AND connector_id IN ('+marks(a.connectors)+')',[a.field]+a.connectors)
    assert len(connectors)==len(set(a.connectors))
    assert all(c['well_id']==well and c['status']=='DISABLED' and json.loads(c['config_json'])['wellboreId']==a.wellbore for c in connectors),'先停止发送并在前端停用所有指定连接器'
    sources=['CONNECTOR:'+str(c)+':wellbore:'+str(a.wellbore) for c in a.connectors]
    # The current schema stores trajectory version metadata and stations in
    # drilling_trajectory_version / drilling_trajectory_station. Older cleanup
    # code referenced the retired drilling_survey_version table.
    versions=q("SELECT survey_version_id,source_file_id,JSON_UNQUOTE(JSON_EXTRACT(quality_summary_json,'$.source')) source FROM drilling_trajectory_version WHERE wellbore_id=%s AND trajectory_kind='ACTUAL'",(a.wellbore,))
    declared=set(a.temporary_actuals)
    assert declared<={v['survey_version_id'] for v in versions if v['source_file_id'] is not None},'临时实钻版本必须为本井眼的上传资料'
    assert all(v['source'] in sources or v['survey_version_id'] in declared for v in versions),'该井眼包含未明确指定的其他实钻资料，拒绝清理'
    vids=[v['survey_version_id'] for v in versions]
    extra=[v for v in versions if v['survey_version_id'] in declared]
    for v in a.temporary_designs:
        assert v!=a.retain_design,'不能删除保留设计'
        rows=q("SELECT survey_version_id,source_file_id FROM drilling_trajectory_version WHERE survey_version_id=%s AND wellbore_id=%s AND trajectory_kind='DESIGN'",(v,a.wellbore))
        assert len(rows)==1 and rows[0]['source_file_id'] is not None,'临时设计必须为本井眼的上传资料'
        assert not q('SELECT 1 FROM drilling_trajectory_head WHERE survey_version_id=%s',(v,)),'请先在前端选用保留设计'
        extra.extend(rows)
    temp_wells=[]
    for b in a.temporary_wellbores:
        assert b!=a.wellbore
        rows=q('SELECT b.well_id FROM drilling_wellbore b JOIN drilling_well_group_wellbore x ON x.wellbore_id=b.wellbore_id WHERE b.wellbore_id=%s AND x.well_group_id=%s',(b,a.field))
        assert len(rows)==1 and rows[0]['well_id']!=well,'临时邻井必须属于本井场且不能是参考井'
        w=rows[0]['well_id']
        assert q('SELECT COUNT(*) n FROM drilling_wellbore WHERE well_id=%s',(w,))[0]['n']==1,'临时井存在其他井眼，拒绝删除'
        assert q('SELECT COUNT(*) n FROM drilling_well_group_wellbore WHERE wellbore_id=%s',(b,))[0]['n']==1,'临时井眼被其他井场使用'
        assert not q('SELECT 1 FROM drilling_realtime_connector WHERE well_id=%s',(w,)),'临时邻井关联其他连接器'
        rows=q('SELECT survey_version_id,source_file_id FROM drilling_trajectory_version WHERE wellbore_id=%s',(b,))
        assert rows and all(r['source_file_id'] is not None for r in rows),'临时邻井存在未明确来源的版本'
        extra.extend(rows);temp_wells.append(w)
    temp_files=sorted({r['source_file_id'] for r in extra})
    vids=sorted(set(vids+[r['survey_version_id'] for r in extra]))
    if vids:
        retained_children=q('SELECT survey_version_id FROM drilling_trajectory_version WHERE parent_version_id IN ('+marks(vids)+') AND survey_version_id NOT IN ('+marks(vids)+')',vids+vids)
        assert not retained_children,('保留版本引用待删除实钻，拒绝清理',retained_children)
    for f in temp_files:
        assert q('SELECT COUNT(*) n FROM data_file WHERE file_id=%s AND well_group_id=%s',(f,a.field))[0]['n']==1
        assert all(r['survey_version_id'] in vids for r in q('SELECT survey_version_id FROM drilling_trajectory_version WHERE source_file_id=%s',(f,))),'临时文件仍被保留版本使用'
    if a.previous_report:
        prior=json.loads(a.previous_report.read_text())
        assert prior['scope']=={'field':a.field,'wellbore':a.wellbore,'connectors':a.connectors,'retained_design':a.retain_design}
        old=prior['versions']
        assert not old or q('SELECT COUNT(*) n FROM drilling_trajectory_version WHERE survey_version_id IN ('+marks(old)+')',old)[0]['n']==0,'前次报告仍有在用版本'
        vids=sorted(set(vids+old))
    cols=collections.defaultdict(set);pk=collections.defaultdict(list)
    for r in q('SELECT TABLE_NAME,COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE()'):cols[r['TABLE_NAME']].add(r['COLUMN_NAME'])
    for r in q("SELECT TABLE_NAME,COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE WHERE CONSTRAINT_SCHEMA=DATABASE() AND CONSTRAINT_NAME='PRIMARY' ORDER BY TABLE_NAME,ORDINAL_POSITION"):pk[r['TABLE_NAME']].append(r['COLUMN_NAME'])
    relations=[(r['TABLE_NAME'],r['COLUMN_NAME'],r['REFERENCED_TABLE_NAME'],r['REFERENCED_COLUMN_NAME']) for r in q('SELECT TABLE_NAME,COLUMN_NAME,REFERENCED_TABLE_NAME,REFERENCED_COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE WHERE CONSTRAINT_SCHEMA=DATABASE() AND REFERENCED_TABLE_NAME IS NOT NULL')]
    for table,columns in cols.items():
        for col in columns:
            if col in {'survey_version_id','reference_survey_version_id','current_survey_version_id','parent_version_id','root_version_id','pinned_version_id'} and table.startswith(('drilling_','prediction_','trajectory_','anti_collision_')):
                relations.append((table,col,'drilling_trajectory_version','survey_version_id'))
        for col in ('source_file_id','input_file_id'):
            if col in columns and table.startswith(('drilling_','prediction_','trajectory_','anti_collision_')):
                relations.append((table,col,'data_file','file_id'))
    relations.extend([
        ('drilling_automation_job','event_id','drilling_automation_event','event_id'),
        ('drilling_alarm_notification','alarm_id','drilling_alarm','alarm_id'),
        ('drilling_alarm_notification_read','notification_id','drilling_alarm_notification','notification_id'),
        ('drilling_task_event','task_id','anti_collision_task','task_id'),
        ('drilling_system_audit','task_id','anti_collision_task','task_id'),
    ])
    # task_event.task_id is polymorphic; it is collected explicitly below.
    relations=[r for r in set(relations) if not(r[0]=='drilling_task_event' and r[1]=='task_id')
               and r[0] in cols and r[1] in cols[r[0]] and r[2] in cols and r[3] in cols[r[2]]]
    chosen=collections.defaultdict(set);todo=collections.deque()
    def collect(table,where,args=()):
        if table not in pk:return
        assert pk[table],table
        rows=q('SELECT '+','.join('`'+k+'`' for k in pk[table])+' FROM `'+table+'` WHERE '+where,args)
        fresh={tuple(row[k] for k in pk[table]) for row in rows}-chosen[table]
        if fresh:chosen[table].update(fresh);todo.append((table,fresh))
    def collect_ids(table,col,values):
        for i in range(0,len(values),200):
            chunk=values[i:i+200];collect(table,'`'+col+'` IN ('+marks(chunk)+')',chunk)
    def closure():
        while todo:
            table,fresh=todo.popleft()
            for child,col,parent,ref in relations:
                if parent==table and child!=table:
                    assert pk[parent]==[ref],(parent,ref)
                    collect_ids(child,col,[r[0] for r in fresh])
    collect_ids('drilling_trajectory_version','survey_version_id',vids)
    collect_ids('data_file','file_id',temp_files)
    collect_ids('drilling_source_document','file_id',temp_files)
    collect_ids('drilling_wellbore','wellbore_id',a.temporary_wellbores)
    collect_ids('drilling_well','well_id',temp_wells)
    collect('drilling_realtime_ingest_event','well_group_id=%s AND well_id=%s AND source_name IN ('+marks(sources)+')',[a.field,well]+sources)
    collect('drilling_realtime_event_identity','well_group_id=%s AND well_id=%s AND source_name IN ('+marks(sources)+')',[a.field,well]+sources)
    collect('drilling_mwd_measurement','well_group_id=%s AND wellbore_id=%s AND source_name IN ('+marks(sources)+')',[a.field,a.wellbore]+sources)
    collect_ids('drilling_connector_run','connector_id',a.connectors)
    collect('drilling_automation_trigger_state','well_group_id=%s AND wellbore_id=%s',(a.field,a.wellbore))
    collect('drilling_automation_pending','well_group_id=%s AND wellbore_id=%s',(a.field,a.wellbore))
    collect('drilling_automation_job','well_group_id=%s AND wellbore_id=%s AND NOT EXISTS(SELECT 1 FROM drilling_automation_event e WHERE e.event_id=drilling_automation_job.event_id)',(a.field,a.wellbore))
    if vids:collect('anti_collision_task','task_id IN (SELECT task_id FROM anti_collision_task_well WHERE survey_version_id IN ('+marks(vids)+'))',vids)
    closure()
    for d in q('SELECT d.document_id,d.node_id,d.revision_id FROM drilling_engineering_document d WHERE EXISTS(SELECT 1 FROM drilling_engineering_document_file df JOIN drilling_source_document s ON s.source_id=df.source_id WHERE df.document_id=d.document_id AND s.file_id IN ('+(marks(temp_files) if temp_files else '-1')+'))',temp_files) if 'drilling_engineering_document' in cols and 'drilling_source_document' in cols else []:
        children=q('SELECT document_file_id FROM drilling_engineering_document_file WHERE document_id=%s',(d['document_id'],))
        if all((r['document_file_id'],) in chosen['drilling_engineering_document_file'] for r in children):
            collect('drilling_engineering_document','document_id=%s',(d['document_id'],))
    closure()
    for r in q("SELECT revision_id,node_id FROM drilling_engineering_revision WHERE node_id IN (SELECT node_id FROM drilling_engineering_node WHERE wellbore_id=%s)",(a.wellbore,)) if 'drilling_engineering_revision' in cols and 'drilling_engineering_node' in cols else []:
        children=q('SELECT document_id FROM drilling_engineering_document WHERE revision_id=%s',(r['revision_id'],))
        if children and all((d['document_id'],) in chosen['drilling_engineering_document'] for d in children):
            collect('drilling_engineering_revision','revision_id=%s',(r['revision_id'],))
    closure()
    removed_results={r[0] for r in chosen['anti_collision_result']}
    removed_blocks=set();retained_blocks=set()
    for row in q('SELECT `'+pk['anti_collision_result'][0]+"` result_id,JSON_EXTRACT(result_json,'$.profile_blocks[*].key') block_keys FROM anti_collision_result"):
        keys=json.loads(row['block_keys'] or '[]')
        (removed_blocks if row['result_id'] in removed_results else retained_blocks).update(keys)
    exclusive_blocks=sorted(removed_blocks-retained_blocks)
    collect_ids('drilling_collision_profile_block','block_key',exclusive_blocks)
    def referenced_versions(value):
        if isinstance(value,str):
            try:value=json.loads(value)
            except (ValueError,TypeError):return set()
        found=set()
        if isinstance(value,dict):
            for key,item in value.items():
                if key.endswith('version_id') and isinstance(item,(int,str)):
                    try:found.add(int(item))
                    except ValueError:pass
                found.update(referenced_versions(item))
        elif isinstance(value,list):
            for item in value:found.update(referenced_versions(item))
        return found
    for row in q('SELECT job_id,input_json,result_json FROM drilling_automation_job WHERE well_group_id=%s',(a.field,)):
        if (referenced_versions(row['input_json'])|referenced_versions(row['result_json']))&set(vids):collect('drilling_automation_job','job_id=%s',(row['job_id'],))
    collect('drilling_alarm',"well_group_id=%s AND well_id=%s AND CAST(JSON_EXTRACT(rule_snapshot_json,'$.connector_id') AS UNSIGNED) IN ("+marks(a.connectors)+')',[a.field,well]+a.connectors)
    closure()
    # Imported realtime data appears as a library revision, never as an uploaded source document.
    revisions=[r[0] for r in chosen['drilling_engineering_revision_data']]
    collect_ids('drilling_engineering_revision','revision_id',revisions)
    closure()
    for node in q("SELECT node_id FROM drilling_engineering_node WHERE wellbore_id=%s AND node_type='SURVEY'",(a.wellbore,)) if 'drilling_engineering_node' in cols else []:
        child=q('SELECT revision_id FROM drilling_engineering_revision WHERE node_id=%s',(node['node_id'],))
        if all((r['revision_id'],) in chosen['drilling_engineering_revision'] for r in child):collect('drilling_engineering_node','node_id=%s',(node['node_id'],))
    closure()
    for table,kind,key in [('anti_collision_task','COLLISION','task_id'),('prediction_task','PREDICTION','prediction_id'),('trajectory_plan','REPLANNING','plan_id')]:
        ids=[r[0] for r in chosen[table]]
        if not ids:continue
        for child in ['drilling_center_snapshot','drilling_center_execution']:
            collect(child,'task_type=%s AND source_id IN ('+marks(ids)+')',[kind]+ids)
        collect('drilling_task_event','task_type=%s AND task_id IN ('+marks(ids)+')',[kind]+ids)
        collect('drilling_center_origin','origin_type=%s AND resource_id IN ('+marks(ids)+')',[kind]+ids)
    closure()
    # A target trajectory can also be referenced by a task in another well
    # group. Such a record is outside this cleanup even though it is a direct
    # database dependency; reject the whole operation instead of deleting it.
    for table,rows in chosen.items():
        if not rows or 'well_group_id' not in cols[table]:continue
        keys=pk[table]
        for start in range(0,len(rows),200):
            batch=sorted(rows)[start:start+200]
            condition=' OR '.join('('+' AND '.join('`'+key+'`=%s' for key in keys)+')' for _ in batch)
            args=[value for row in batch for value in row]+[a.field]
            outside=q('SELECT COUNT(*) n FROM `'+table+'` WHERE ('+condition+') AND (well_group_id IS NULL OR well_group_id<>%s)',args)[0]['n']
            assert outside==0,('拒绝清理跨井组关联记录',table,outside)
    assert (a.retain_design,) not in chosen['drilling_trajectory_version']
    assert chosen['data_file']=={(f,) for f in temp_files}
    assert chosen['drilling_well']=={(w,) for w in temp_wells}
    assert chosen['drilling_wellbore']=={(b,) for b in a.temporary_wellbores}
    assert not chosen['drilling_realtime_connector']
    running=q("SELECT job_id,input_json FROM drilling_automation_job WHERE status='RUNNING' AND well_group_id=%s",(a.field,))
    affected_jobs={r[0] for r in chosen['drilling_automation_job']}
    assert not any(r['job_id'] in affected_jobs or any(re.search(r'(?<!\d)'+str(v)+r'(?!\d)',str(r['input_json'])) for v in vids) for r in running),'相关自动任务仍在运行，等待完成后重试'
    def signature():
        retained=q('SELECT t.survey_version_id FROM drilling_trajectory_version t JOIN drilling_well w ON w.well_id=t.well_id WHERE w.well_group_id=%s AND t.survey_version_id NOT IN ('+(marks(vids) if vids else '-1')+') ORDER BY t.survey_version_id',[a.field]+vids)
        digest=hashlib.sha256()
        for item in retained:
            v=item['survey_version_id']
            for sql in ['SELECT * FROM drilling_trajectory_version WHERE survey_version_id=%s','SELECT * FROM drilling_trajectory_station WHERE survey_version_id=%s ORDER BY md']:
                digest.update(json.dumps(q(sql,(v,)),default=str,sort_keys=True).encode())
        return digest.hexdigest()
    before=signature()
    upload=a.upload_root.resolve();assert upload.is_relative_to(ROOT),'上传目录须位于本项目内'
    objects=q('SELECT file_id,object_key FROM data_file WHERE file_id IN ('+(marks(temp_files) if temp_files else '-1')+')',temp_files)
    for item in objects:assert (upload/item['object_key']).resolve().is_relative_to(upload),'上传文件路径异常'
    report={'scope':{'field':a.field,'wellbore':a.wellbore,'connectors':a.connectors,'retained_design':a.retain_design},'versions':vids,'temporary_source_files':objects,'temporary_wellbores':a.temporary_wellbores,'inventory':{t:len(v) for t,v in chosen.items() if v},'removed_keys':{t:sorted(v) for t,v in chosen.items() if v},'retained_input_sha256':before,'executed':False}
    a.report=a.report.resolve();assert a.report.is_relative_to(ROOT),'报告须保存在本项目内'
    a.report.parent.mkdir(parents=True,exist_ok=True)
    a.report.write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps({k:v for k,v in report.items() if k!='removed_keys'},ensure_ascii=False,indent=2))
    if not a.execute:return
    req=urllib.request.Request(a.algorithm_url+'/internal/experiments/reset-runtime',data=json.dumps({'wellbore_id':a.wellbore,'block_keys':exclusive_blocks}).encode(),headers={'Content-Type':'application/json','X-Connector-Token':os.getenv('DRILLING_CONNECTOR_TOKEN',''),'X-Algorithm-Token':os.getenv('DRILLING_SERVICE_TOKEN','')},method='POST')
    with urllib.request.urlopen(req,timeout=180) as response:runtime_reset=json.load(response)
    # Stop in-memory transport, remove all fingerprints and partial frames before resetting cursors.
    reset=[]
    for c in a.connectors:
        req=urllib.request.Request(a.algorithm_url+'/internal/connectors/reset',data=json.dumps({'sessionKey':f'{a.field}:{c}'}).encode(),headers={'Content-Type':'application/json','X-Connector-Token':os.getenv('DRILLING_CONNECTOR_TOKEN',''),'X-Algorithm-Token':os.getenv('DRILLING_SERVICE_TOKEN','')},method='POST')
        with urllib.request.urlopen(req,timeout=10) as response:reset.append(json.load(response))
    active={t for t,v in chosen.items() if v};order=[]
    while active:
        leaves={t for t in active if not any(child in active and parent==t and child!=t for child,_,parent,_ in relations)}
        assert leaves,('依赖环',active)
        order.extend(sorted(leaves));active-=leaves
    def chunks(t):
        values=sorted(chosen[t]);keys=pk[t]
        self_columns={col for child,col,parent,_ in relations if child==t and parent==t}
        levels=[values]
        if self_columns:
            assert len(keys)==1,(t,'自引用表需要单列主键')
            parents={}
            for start in range(0,len(values),200):
                group=values[start:start+200]
                rows=q('SELECT '+','.join('`'+k+'`' for k in [keys[0]]+sorted(self_columns))+' FROM `'+t+'` WHERE `'+keys[0]+'` IN ('+marks(group)+')',[v[0] for v in group])
                parents.update({(r[keys[0]],):{(r[c],) for c in self_columns if r[c] is not None and r[c]!=r[keys[0]]} for r in rows})
            remaining=set(values);levels=[]
            while remaining:
                referenced=set().union(*(parents.get(row,set()) for row in remaining))
                leaves=remaining-referenced
                assert leaves,(t,'自引用依赖环')
                levels.append(sorted(leaves));remaining-=leaves
        for level in levels:
            for i in range(0,len(level),200):
                group=level[i:i+200]
                yield '('+','.join('`'+k+'`' for k in keys)+') IN ('+','.join(['('+marks(keys)+')']*len(group))+')',[v for row in group for v in row]
    db.begin()
    try:
        with db.cursor() as c:
            c.execute('SELECT well_id FROM drilling_well WHERE well_id=%s FOR UPDATE',(well,))
            for t in order:
                for where,args in chunks(t):c.execute('DELETE FROM `'+t+'` WHERE '+where,args)
            c.execute("UPDATE drilling_realtime_connector SET cursor_json=JSON_OBJECT(),last_heartbeat=NULL,last_error=NULL WHERE status='DISABLED' AND connector_id IN ("+marks(a.connectors)+')',a.connectors)
        assert before==signature(),'保留资料摘要发生变化，回滚清理'
        db.commit()
    except BaseException:db.rollback();raise
    residual={t:sum(q('SELECT COUNT(*) n FROM `'+t+'` WHERE '+where,args)[0]['n'] for where,args in chunks(t)) for t in order}
    assert not any(residual.values()),residual
    assert before==signature(),'保留资料摘要发生变化'
    for item in objects:
        assert q('SELECT COUNT(*) n FROM data_file WHERE object_key=%s',(item['object_key'],))[0]['n']==0
        (upload/item['object_key']).resolve().unlink(missing_ok=True)
    report['upload_residuals']=sum((upload/item['object_key']).exists() for item in objects)
    report.update(executed=True,residual=residual,transport_reset=reset,runtime_reset=runtime_reset,retained_inputs_unchanged=True)
    a.report.write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print('清理完成；设计、井眼和连接器保留，实时测点与所列关联记录为零。')
    db.close()

if __name__=='__main__':main()
