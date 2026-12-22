#!/usr/bin/env python3
"""仅移除本轮生成的R/Q区块及其关联数据，保留其他工程输入；默认仅预检。"""
from pathlib import Path
from collections import defaultdict
import argparse, hashlib, importlib.util, json, os, re, subprocess, urllib.request
import pymysql

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'outputs/rq-simulated-20261212/superseded-RQ-cleanup.json'

def connect():
    spec = importlib.util.spec_from_file_location('local_services', ROOT/'deploy/local_services.py')
    services = importlib.util.module_from_spec(spec); spec.loader.exec_module(services)
    records = services.records(); service = records['java']
    assert services.same_process(service), '本项目Java服务未运行'
    raw = subprocess.check_output(['ps','eww','-p',str(service['pid']),'-o','command='],text=True,errors='replace')
    values = dict(re.findall(r'(?<!\S)([A-Za-z_][A-Za-z0-9_]*)=(.*?)(?= [A-Za-z_][A-Za-z0-9_]*=|$)',raw,re.S))
    db = pymysql.connect(host=values.get('MYSQL_HOST','127.0.0.1'),port=int(values.get('MYSQL_PORT','3306')),
        user=values.get('MYSQL_USER','root'),password=values.get('MYSQL_PASSWORD',values.get('SPRING_DATASOURCE_DRUID_MASTER_PASSWORD','')),
        database=values.get('MYSQL_DATABASE','ry'),cursorclass=pymysql.cursors.DictCursor,autocommit=False)
    return db, values, records

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--execute',action='store_true')
    parser.add_argument('--release-files',action='store_true',help='仅清除R/Q区块派生任务和当前指针，随后通过系统界面删除源文件')
    parser.add_argument('--report',type=Path,default=REPORT)
    args=parser.parse_args()
    report_path=args.report.resolve()
    assert report_path.is_relative_to(ROOT), '清理报告必须保存在当前项目内'
    db, env, services = connect()
    with db.cursor() as cursor:cursor.execute('SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED')
    def q(sql, values=()):
        with db.cursor() as cursor:cursor.execute(sql,values);return cursor.fetchall()
    def run(sql, values=()):
        with db.cursor() as cursor:return cursor.execute(sql,values)
    cols=defaultdict(set);pk=defaultdict(list)
    for r in q('SELECT TABLE_NAME,COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE()'):cols[r['TABLE_NAME']].add(r['COLUMN_NAME'])
    for r in q("SELECT TABLE_NAME,COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE WHERE CONSTRAINT_SCHEMA=DATABASE() AND CONSTRAINT_NAME='PRIMARY' ORDER BY TABLE_NAME,ORDINAL_POSITION"):pk[r['TABLE_NAME']].append(r['COLUMN_NAME'])
    actual_relations=[(r['TABLE_NAME'],r['COLUMN_NAME'],r['REFERENCED_TABLE_NAME'],r['REFERENCED_COLUMN_NAME']) for r in q('SELECT TABLE_NAME,COLUMN_NAME,REFERENCED_TABLE_NAME,REFERENCED_COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE WHERE CONSTRAINT_SCHEMA=DATABASE() AND REFERENCED_TABLE_NAME IS NOT NULL')]
    relations=set(actual_relations)
    aliases={'block_id':('drilling_block','block_id'),'well_group_id':('drilling_well_group','well_group_id'),
        **{k:('drilling_well','well_id') for k in ('well_id','reference_well_id','neighbor_well_id')},
        **{k:('drilling_wellbore','wellbore_id') for k in ('wellbore_id','reference_wellbore_id','neighbor_wellbore_id','parent_wellbore_id')},
        **{k:('drilling_trajectory_version','survey_version_id') for k in ('survey_version_id','reference_survey_version_id','neighbor_survey_version_id','current_survey_version_id','parent_version_id','root_version_id','pinned_version_id')},
        **{k:('data_file','file_id') for k in ('file_id','source_file_id','input_file_id')}}
    for table,columns in cols.items():
        if not table.startswith(('drilling_','data_','anti_collision_','prediction_','trajectory_','training_','model_')):continue
        for column,(parent,ref) in aliases.items():
            if column in columns and table!=parent:relations.add((table,column,parent,ref))
    for relation in [('drilling_automation_job','event_id','drilling_automation_event','event_id'),
        ('drilling_alarm_notification','alarm_id','drilling_alarm','alarm_id'),
        ('drilling_alarm_notification_read','notification_id','drilling_alarm_notification','notification_id')]:
        if relation[1] in cols[relation[0]]:relations.add(relation)
    relations={r for r in relations if r[0] in pk and r[2] in pk and pk[r[2]]==[r[3]]}
    temp={table:'purge_'+str(i) for i,table in enumerate(pk)}
    for table,keys in pk.items():
        run('CREATE TEMPORARY TABLE `'+temp[table]+'` AS SELECT '+','.join('`'+k+'`' for k in keys)+' FROM `'+table+'` WHERE 1=0')
        run('ALTER TABLE `'+temp[table]+'` ADD PRIMARY KEY ('+','.join('`'+k+'`' for k in keys)+')')
    # Immutable IDs of the superseded batch. New R/Q blocks are never selected
    # even though their engineering names are intentionally identical.
    blocks=q("SELECT block_id,block_name FROM drilling_block WHERE block_id IN (41,42) AND block_name REGEXP '^模拟区块[RQ]$' ORDER BY block_id")
    if not blocks:
        db.rollback();db.close()
        print('旧模拟区块已不存在');return
    run('INSERT INTO `'+temp['drilling_block']+'` SELECT block_id FROM drilling_block WHERE block_id IN ('+','.join(['%s']*len(blocks))+')',[r['block_id'] for r in blocks])
    # 所有保留井的原始表行逐表取摘要；校验不只依赖目录数量。
    protected_ids=[r['well_id'] for r in q("SELECT w.well_id FROM drilling_well w JOIN drilling_well_group f ON f.well_group_id=w.well_group_id JOIN drilling_block b ON b.block_id=f.block_id WHERE b.block_name NOT REGEXP '^模拟区块[RQ]$'")]
    def protected():
        digest=hashlib.sha256();counts={}
        marks=','.join(['%s']*len(protected_ids))
        for table,key in [('drilling_well','well_id'),('drilling_wellbore','wellbore_id'),('drilling_trajectory_version','survey_version_id')]:
            rows=q('SELECT * FROM `'+table+'` WHERE well_id IN ('+marks+') ORDER BY `'+key+'`',protected_ids)
            counts[table]=len(rows);digest.update(json.dumps(rows,sort_keys=True,default=str).encode())
        run('SET SESSION group_concat_max_len=16777216')
        fields=[r['Field'] for r in q('SHOW COLUMNS FROM drilling_trajectory_station')]
        expression="CONCAT_WS(',',"+','.join("COALESCE(CAST(`"+f+"` AS CHAR),'NULL')" for f in fields)+')'
        rows=q('SELECT survey_version_id,COUNT(*) n,SHA2(GROUP_CONCAT('+expression+" ORDER BY md SEPARATOR '|'),256) h FROM drilling_trajectory_station WHERE survey_version_id IN (SELECT survey_version_id FROM drilling_trajectory_version WHERE well_id IN ("+marks+')) GROUP BY survey_version_id ORDER BY survey_version_id',protected_ids)
        counts['drilling_trajectory_station']=sum(r['n'] for r in rows)
        digest.update(json.dumps(rows,sort_keys=True,default=str).encode())
        return dict(sha256=digest.hexdigest(),counts=counts)
    before=protected()
    def closure():
        for iteration in range(40):
            changed=0
            for table,column,parent,ref in sorted(relations):
                if table==parent:continue
                changed+=run('INSERT IGNORE INTO `'+temp[table]+'` SELECT '+','.join('c.`'+k+'`' for k in pk[table])+' FROM `'+table+'` c JOIN `'+temp[parent]+'` p ON c.`'+column+'`=p.`'+ref+'`')
            if not changed:return
        raise RuntimeError('依赖闭包未收敛')
    closure()
    # 防碰剖面块以JSON键关联，不能留成没有业务主记录的二进制缓存。
    removed_blocks=set();retained_blocks=set()
    if 'drilling_collision_profile_block' in pk:
        for r in q('SELECT c.result_id,p.result_id selected_id,JSON_EXTRACT(c.result_json,\'$.profile_blocks[*].key\') block_keys FROM anti_collision_result c LEFT JOIN `'+temp['anti_collision_result']+'` p USING(result_id)'):
            keys=json.loads(r['block_keys'] or '[]');(removed_blocks if r['selected_id'] is not None else retained_blocks).update(keys)
        for key in sorted(removed_blocks-retained_blocks):
            run('INSERT IGNORE INTO `'+temp['drilling_collision_profile_block']+'` SELECT block_key FROM drilling_collision_profile_block WHERE block_key=%s',(key,))
    for kind,table,key in [('BLOCK','drilling_block','block_id'),('WELL_GROUP','drilling_well_group','well_group_id'),('WELL','drilling_well','well_id'),('WELLBORE','drilling_wellbore','wellbore_id')]:
        if 'drilling_role_node' in pk:
            run('INSERT IGNORE INTO `'+temp['drilling_role_node']+'` SELECT c.role_id,c.node_type,c.node_id FROM drilling_role_node c JOIN `'+temp[table]+'` p ON c.node_id=p.`'+key+'` WHERE c.node_type=%s',(kind,))
    for table,kind,key in [('anti_collision_task','COLLISION','task_id'),('prediction_task','PREDICTION','prediction_id'),('trajectory_plan','REPLANNING','plan_id')]:
        for child,kind_col,id_col in [('drilling_center_snapshot','task_type','source_id'),('drilling_center_execution','task_type','source_id'),('drilling_task_event','task_type','task_id'),('drilling_center_origin','origin_type','resource_id')]:
            if kind_col in cols[child] and id_col in cols[child]:
                run('INSERT IGNORE INTO `'+temp[child]+'` SELECT '+','.join('c.`'+k+'`' for k in pk[child])+' FROM `'+child+'` c JOIN `'+temp[table]+'` p ON c.`'+id_col+'`=p.`'+key+'` WHERE c.`'+kind_col+'`=%s',(kind,))
    closure()
    inventory={t:q('SELECT COUNT(*) n FROM `'+tmp+'`')[0]['n'] for t,tmp in temp.items()};inventory={k:v for k,v in inventory.items() if v}
    for table in ('drilling_well','drilling_wellbore','drilling_trajectory_version'):
        if protected_ids:
            assert not q('SELECT 1 FROM `'+table+'` c JOIN `'+temp[table]+'` p USING ('+','.join('`'+k+'`' for k in pk[table])+') WHERE c.well_id IN ('+','.join(['%s']*len(protected_ids))+') LIMIT 1',protected_ids),'保留井输入被纳入清理'
    assert inventory.get('drilling_well') == 37 and inventory.get('drilling_wellbore') == 37, inventory
    assert inventory.get('drilling_well_group') == 11 and inventory.get('drilling_block') == 2, inventory
    files=q('SELECT f.file_id,f.object_key,f.sha256 FROM data_file f JOIN `'+temp['data_file']+'` p USING(file_id)')
    bores=q('SELECT b.wellbore_id FROM drilling_wellbore b JOIN `'+temp['drilling_wellbore']+'` p USING(wellbore_id)')
    selected_keys={table:q('SELECT * FROM `'+temp[table]+'`') for table in
        ('drilling_block','drilling_well_group','drilling_well','drilling_wellbore','drilling_trajectory_version','data_file') if table in inventory}
    report=dict(scope=[b['block_name'] for b in blocks],inventory=inventory,selected_keys=selected_keys,protected_before=before,executed=False,
        pending_object_keys=[f['object_key'] for f in files],pending_wellbore_ids=[b['wellbore_id'] for b in bores])
    report_path.parent.mkdir(parents=True,exist_ok=True);report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='selected_keys'},ensure_ascii=False,indent=2),flush=True)
    if args.release_files:
        released={}
        allowed_prefixes=('anti_collision_','prediction_','trajectory_plan','drilling_automation_','drilling_incremental_learning','drilling_alarm_reference_guard')
        allowed={'drilling_trajectory_head','drilling_neighbor_selection','drilling_collision_profile_block'}
        run('SET FOREIGN_KEY_CHECKS=0')
        try:
            run('UPDATE drilling_well_group g JOIN `'+temp['drilling_well_group']+'` p USING(well_group_id) SET g.status=\'1\'')
            for table in sorted(inventory):
                if table in allowed or table.startswith(allowed_prefixes):
                    released[table]=run('DELETE c FROM `'+table+'` c JOIN `'+temp[table]+'` p USING ('+','.join('`'+k+'`' for k in pk[table])+')')
            assert protected()==before
            db.commit()
        except Exception:
            db.rollback();raise
        finally:run('SET FOREIGN_KEY_CHECKS=1')
        report['released_file_dependencies']=released
        report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
        print('R/Q区块源文件依赖已解除；请通过文件管理界面物理删除源文件',flush=True)
        return
    if not args.execute:return
    profile=Path(env.get('RUOYI_PROFILE',str(ROOT/'.local-runtime/uploadPath'))).resolve()
    for f in files:
        location=(profile/f['object_key']).resolve()
        assert location.is_relative_to(profile) and location.is_file(),f['file_id']
        assert hashlib.sha256(location.read_bytes()).hexdigest()==f['sha256'],f['file_id']
        assert q('SELECT COUNT(*) n FROM data_file WHERE object_key=%s',[f['object_key']])[0]['n']==1
    assert q("SELECT GET_LOCK('drilling:experiment-cleanup',0) acquired")[0]['acquired']==1
    assert not q("SELECT 1 FROM drilling_automation_job j JOIN `"+temp['drilling_automation_job']+"` p USING(job_id) WHERE j.status='RUNNING' LIMIT 1"),'R/Q区块仍有运行中自动任务'
    run('UPDATE drilling_realtime_connector c JOIN `'+temp['drilling_realtime_connector']+'` p USING(connector_id) SET c.status=\'DISABLED\'')
    run('SET FOREIGN_KEY_CHECKS=0')
    try:
        for table in sorted(inventory):
            run('DELETE c FROM `'+table+'` c JOIN `'+temp[table]+'` p USING ('+','.join('`'+k+'`' for k in pk[table])+')')
        for table,column,parent,ref in relations:
            assert not q('SELECT 1 FROM `'+table+'` c JOIN `'+temp[parent]+'` p ON c.`'+column+'`=p.`'+ref+'` LIMIT 1'),('残留关联',table,column)
        after=protected();assert after==before,'保留井的原始输入摘要发生变化'
        db.commit()
        report.update(executed=True,protected_after=after,
            remaining_r_blocks=q("SELECT COUNT(*) n FROM drilling_block WHERE block_name REGEXP '^模拟区块[RQ]$'")[0]['n'],
            physical_files_cleanup='待执行，可按pending_object_keys继续')
        report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    except Exception:
        db.rollback();raise
    finally:run('SET FOREIGN_KEY_CHECKS=1')
    profile=Path(env.get('RUOYI_PROFILE',str(ROOT/'.local-runtime/uploadPath'))).resolve()
    deleted=0
    for f in files:
        location=(profile/f['object_key']).resolve();assert location.is_relative_to(profile.resolve())
        if location.is_file():location.unlink();deleted+=1
    # 清除算法服务相应井眼的传播缓存和试验训练游标。
    failures=[]
    for bore in bores:
        payload=json.dumps({'wellbore_id':bore['wellbore_id'],'block_keys':[]}).encode()
        request=urllib.request.Request(services['algorithm']['url']+'/internal/experiments/reset-runtime',data=payload,
            headers={'Content-Type':'application/json','X-Connector-Token':env.get('DRILLING_CONNECTOR_TOKEN',''),'X-Algorithm-Token':env.get('DRILLING_SERVICE_TOKEN','')},method='POST')
        try:
            with urllib.request.urlopen(request,timeout=30) as response:response.read()
        except Exception as error:failures.append({'wellbore_id':bore['wellbore_id'],'error':str(error)})
    report.update(executed=True,protected_after=after,deleted_upload_files=deleted,runtime_cleanup_failures=failures,
        remaining_simulated_blocks=q("SELECT COUNT(*) n FROM drilling_block WHERE block_name REGEXP '^模拟区块[RQ]$'")[0]['n'])
    report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print('物理删除完成',sum(inventory.values()),'条，上传文件',deleted,'个；缓存失败',len(failures),flush=True)

if __name__=='__main__':main()
