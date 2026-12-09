"""Disposable MySQL verification of scenario F ingest → outbox → scan → status.

Reads scenario F data from the local business database, copies the selected
group into a new rdes_collision_perf_* database, and runs all writes there.
Run from the repository with MYSQL_PASSWORD in the process environment.
"""
import argparse,json,os,subprocess,sys,time
from pathlib import Path
import pymysql

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'algorithm-server'))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--engine',default='http://127.0.0.1:18000')
    p.add_argument('--engine-port',type=int,default=18100)
    p.add_argument('--connector-port',type=int,default=18101)
    p.add_argument('--parsing-port',type=int,default=18102)
    p.add_argument('--refresh-samples',type=int,default=5)
    p.add_argument('--wait-seconds',type=int,default=180)
    p.add_argument('--scenario-group-id',type=int,default=71)
    p.add_argument('--reference-well-id',type=int,default=496)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    if not 1<=args.refresh_samples<=50:raise ValueError('--refresh-samples must be between 1 and 50')
    if not 5<=args.wait_seconds<=300:raise ValueError('--wait-seconds must be between 5 and 300')
    name='rdes_collision_perf_'+str(int(time.time()))
    group_id=args.scenario_group_id
    reference_well_id=args.reference_well_id
    reference_bore_id=None
    db=pymysql.connect(host='127.0.0.1',user='root',password=os.environ['MYSQL_PASSWORD'],autocommit=True,cursorclass=pymysql.cursors.DictCursor)
    created=False;children=[];database_dropped=False
    try:
        with db.cursor() as q:
            q.execute('CREATE DATABASE `'+name+'` CHARACTER SET utf8mb4');created=True
            q.execute('SHOW TABLES FROM ry')
            for row in q.fetchall():
                table=next(iter(row.values()));q.execute(f'CREATE TABLE `{name}`.`{table}` LIKE ry.`{table}`')
            def ids(sql,*params):
                q.execute(sql,params);return [row[next(iter(row))] for row in q.fetchall()]
            def copy(table,column,values):
                values=list(dict.fromkeys(value for value in values if value is not None))
                if not values:return
                marks=','.join(['%s']*len(values))
                q.execute(f'INSERT INTO `{name}`.`{table}` SELECT * FROM ry.`{table}` WHERE `{column}` IN ({marks})',values)
            q.execute('SELECT * FROM ry.drilling_well_group WHERE well_group_id=%s',(group_id,));group=q.fetchone()
            if not group:raise RuntimeError(f'simulated scenario group {group_id} was not found')
            q.execute('SELECT well_id FROM ry.drilling_well WHERE well_group_id=%s ORDER BY well_id',(group_id,));well_ids=[r['well_id'] for r in q.fetchall()]
            if reference_well_id not in well_ids:raise RuntimeError(f'reference well {reference_well_id} is not in simulated scenario group {group_id}')
            q.execute('SELECT * FROM ry.drilling_wellbore WHERE well_id=%s ORDER BY wellbore_id',(reference_well_id,));reference_bores=q.fetchall()
            if len(reference_bores)!=1:raise RuntimeError('reference well must have exactly one wellbore in the source scenario')
            reference_bore_id=reference_bores[0]['wellbore_id']
            bore_ids=ids('SELECT wellbore_id FROM ry.drilling_wellbore WHERE well_id IN ('+','.join(['%s']*len(well_ids))+') ORDER BY wellbore_id',*well_ids)
            q.execute('SELECT survey_version_id,source_file_id FROM ry.drilling_trajectory_version WHERE wellbore_id IN ('+','.join(['%s']*len(bore_ids))+') ORDER BY survey_version_id',bore_ids);version_rows=q.fetchall()
            version_ids=[r['survey_version_id'] for r in version_rows]
            source_ids=[r['source_file_id'] for r in version_rows if r['source_file_id'] is not None]
            if not version_ids:raise RuntimeError('simulated scenario has no trajectory versions')
            block_id=group.get('block_id')
            copy('drilling_block','block_id',[block_id])
            copy('drilling_well_group','well_group_id',[group_id])
            copy('drilling_well','well_id',well_ids)
            copy('drilling_wellbore','wellbore_id',bore_ids)
            copy('drilling_trajectory_version','survey_version_id',version_ids)
            copy('drilling_trajectory_station','survey_version_id',version_ids)
            copy('drilling_trajectory_head','wellbore_id',bore_ids)
            copy('drilling_trajectory_revision','survey_version_id',version_ids)
            # Preserve the scenario's audit chain in the disposable copy. The
            # current actual trajectory for F-51 is a confirmed realtime
            # derivative, so its provenance row and committed ingest events
            # are required for the production validation path to accept it.
            copy('drilling_trajectory_provenance','survey_version_id',version_ids)
            copy('drilling_realtime_ingest_event','survey_version_id',version_ids)
            copy('drilling_well_group_wellbore','well_group_id',[group_id])
            copy('data_file','file_id',source_ids)
            copy('drilling_engineering_config','config_version',ids('SELECT config_version FROM ry.drilling_engineering_config'))
            copy('drilling_account_policy','user_id',[1])
            q.execute('UPDATE `'+name+'`.drilling_well SET status=\'DRILLING\' WHERE well_id=%s',(reference_well_id,))
            q.execute('UPDATE `'+name+'`.drilling_wellbore SET engineering_status=\'DRILLING\' WHERE wellbore_id=%s',(reference_bore_id,))
            q.execute('INSERT INTO `'+name+'`.drilling_neighbor_selection(well_group_id,reference_wellbore_id,neighbor_wellbore_id,included,version_policy) SELECT %s,%s,b.wellbore_id,1,\'CURRENT_ACTUAL\' FROM ry.drilling_wellbore b JOIN ry.drilling_well_group_wellbore m ON m.wellbore_id=b.wellbore_id JOIN ry.drilling_trajectory_version v ON v.wellbore_id=b.wellbore_id AND v.trajectory_kind=\'ACTUAL\' WHERE m.well_group_id=%s AND b.wellbore_id<>%s GROUP BY b.wellbore_id ORDER BY b.wellbore_id LIMIT 50',(group_id,reference_bore_id,group_id,reference_bore_id))
            # Persist an explicit exclusion for every other wellbore in this
            # isolated group. A missing selection row means "use automatic
            # defaults", which would silently add further neighbors.
            q.execute('INSERT INTO `'+name+'`.drilling_neighbor_selection(well_group_id,reference_wellbore_id,neighbor_wellbore_id,included,version_policy) SELECT %s,%s,b.wellbore_id,0,\'CURRENT_ACTUAL\' FROM ry.drilling_wellbore b JOIN ry.drilling_well_group_wellbore m ON m.wellbore_id=b.wellbore_id WHERE m.well_group_id=%s AND b.wellbore_id<>%s AND NOT EXISTS(SELECT 1 FROM `'+name+'`.drilling_neighbor_selection n WHERE n.well_group_id=%s AND n.reference_wellbore_id=%s AND n.neighbor_wellbore_id=b.wellbore_id)',(group_id,reference_bore_id,group_id,reference_bore_id,group_id,reference_bore_id))
            q.execute('SELECT COUNT(*) n FROM `'+name+'`.drilling_neighbor_selection WHERE well_group_id=%s AND reference_wellbore_id=%s AND included=TRUE',(group_id,reference_bore_id));neighbor_count=q.fetchone()['n']
            if neighbor_count!=50:raise RuntimeError(f'simulated scenario supplies {neighbor_count} actual neighbors; exactly 50 are required')
            q.execute('SELECT v.* FROM ry.drilling_trajectory_head h JOIN ry.drilling_trajectory_version v ON v.survey_version_id=h.survey_version_id WHERE h.wellbore_id=%s AND h.trajectory_kind=\'ACTUAL\'',(reference_bore_id,));reference=q.fetchone()
            if not reference:raise RuntimeError('reference well has no current actual trajectory')
            q.execute('SELECT algorithm_defaults_json FROM `'+name+'`.drilling_engineering_config ORDER BY config_version DESC LIMIT 1');defaults=json.loads(q.fetchone()['algorithm_defaults_json'])
            defaults['automation'].update(enabled=True,collisionEnabled=True,predictionEnabled=False,replanningEnabled=False,trainingEnabled=False,eventBatchWindowMs=200,collisionMinimumNewSamples=1,collisionMinimumAdvanceM=0,collisionMinimumIntervalSeconds=0)
            defaults['scanStep']=1;defaults['errorModel'].update(modelVersion='iscwsa_rev0',radiusMethod='auto',distanceMethod='closest',k=1,referenceDiameterM=0,neighborDiameterM=0)
            q.execute("INSERT INTO `"+name+"`.drilling_engineering_config(algorithm_defaults_json,create_by) VALUES(%s,'isolated-performance')",(json.dumps(defaults),))
            q.execute('SELECT COUNT(*) n FROM ry.drilling_trajectory_station WHERE survey_version_id=%s',(reference['survey_version_id'],));reference_stations=q.fetchone()['n']
            q.execute('SELECT COUNT(*) n FROM `'+name+'`.drilling_trajectory_station s JOIN `'+name+'`.drilling_trajectory_version v ON v.survey_version_id=s.survey_version_id JOIN `'+name+'`.drilling_neighbor_selection n ON n.neighbor_wellbore_id=v.wellbore_id WHERE n.well_group_id=%s AND n.reference_wellbore_id=%s AND n.included=TRUE',(group_id,reference_bore_id));neighbor_stations=q.fetchone()['n']
            (args.output/'fixture.txt').write_text(json.dumps(dict(database=name,disposable=True,source_scenario='F',source_group_id=group_id,reference_well_id=reference_well_id,reference_wellbore_id=reference_bore_id,reference_survey_version_id=reference['survey_version_id'],reference_station_count=reference_stations,neighbor_station_count=neighbor_stations,neighbor_count=neighbor_count,reference_status='DRILLING in isolated copy only',scan_step_m=1,model='ISCWSA Rev.0',defaults=defaults),ensure_ascii=False,indent=2))
        run_env=dict(os.environ,RDES_COLLISION_PERF_GROUP_ID=str(group_id),RDES_COLLISION_PERF_REFERENCE_WELL_ID=str(reference_well_id),RDES_COLLISION_PERF_REFERENCE_BORE_ID=str(reference_bore_id))
        for port,role in ((args.engine_port,'all'),(args.connector_port,'connector'),(args.parsing_port,'parsing')):
            with (args.output/(role+'.log')).open('w') as log:
                child=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port',str(port)],cwd=ROOT/'algorithm-server',env=dict(os.environ,DRILLING_SERVICE_ROLE=role),stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            children.append(child)
        import httpx
        for port in (args.engine_port,args.connector_port,args.parsing_port):
            deadline=time.monotonic()+30
            while True:
                try:
                    with httpx.Client(trust_env=False) as client:
                        if client.get(f'http://127.0.0.1:{port}/health').status_code==200:break
                except httpx.HTTPError:pass
                if time.monotonic()>deadline:raise RuntimeError('isolated role service did not start')
                time.sleep(.1)
        engine=f'http://127.0.0.1:{args.engine_port}'
        env=dict(run_env,RDES_COLLISION_PERF_JDBC=f'jdbc:mysql://127.0.0.1:3306/{name}?useUnicode=true&characterEncoding=utf8&useSSL=false&allowPublicKeyRetrieval=true&serverTimezone=GMT%2B8',RDES_COLLISION_PERF_ENGINE=engine,RDES_COLLISION_PERF_CONNECTOR=f'http://127.0.0.1:{args.connector_port}',RDES_COLLISION_PERF_PARSING=f'http://127.0.0.1:{args.parsing_port}',RDES_COLLISION_PERF_EVIDENCE=str(args.output.resolve()/'refresh-results.txt'),RDES_COLLISION_PERF_REFRESH_SAMPLES=str(args.refresh_samples),RDES_COLLISION_PERF_WAIT_SECONDS=str(args.wait_seconds))
        with (args.output/'java-test.log').open('w') as log:
            result=subprocess.run(['mvn','-q','-pl','ruoyi-admin','-am','test','-Dtest=CollisionRefreshPerformanceTest','-Dsurefire.failIfNoSpecifiedTests=false'],cwd=ROOT/'ruoyi-java',env=env,stdout=log,stderr=subprocess.STDOUT,timeout=1200)
        if result.returncode:raise RuntimeError('performance integration failed; see '+str(args.output/'java-test.log'))
        print('Isolated ingest-to-status verification passed: '+str(args.output/'refresh-results.txt'))
    finally:
        import signal
        for child in children:
            if child.poll() is None:os.killpg(child.pid,signal.SIGTERM)
        for child in children:
            try:child.wait(timeout=5)
            except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait()
        if created:
            with db.cursor() as q:q.execute('DROP DATABASE `'+name+'`')
            database_dropped=True
        db.close()
        (args.output/'cleanup.json').write_text(json.dumps(dict(database=name,database_dropped=database_dropped,services_stopped=all(child.poll() is not None for child in children)),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
