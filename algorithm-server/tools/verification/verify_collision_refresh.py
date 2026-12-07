"""Disposable MySQL verification of production ingest → outbox → scan → durable status.

Run from the repository with MYSQL_PASSWORD in the process environment. Reads
the existing confirmed field-13 source metadata, but creates synthetic geometry
only in a new rdes_collision_perf_* database. Never writes the business database.
"""
import argparse,hashlib,json,os,subprocess,sys,time
from pathlib import Path
import pymysql

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'algorithm-server'))
from app.shared.trajectory.min_curvature import compute_minimum_curvature

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--engine',default='http://127.0.0.1:18000')
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    name='rdes_collision_perf_'+str(int(time.time()))
    db=pymysql.connect(host='127.0.0.1',user='root',password=os.environ['MYSQL_PASSWORD'],autocommit=True,cursorclass=pymysql.cursors.DictCursor)
    created=False;children=[]
    try:
        with db.cursor() as q:
            q.execute('CREATE DATABASE `'+name+'` CHARACTER SET utf8mb4');created=True
            q.execute('SHOW TABLES FROM ry')
            for row in q.fetchall():
                table=next(iter(row.values()));q.execute(f'CREATE TABLE `{name}`.`{table}` LIKE ry.`{table}`')
            q.execute('USE `'+name+'`')
            for table,predicate in (
                ('drilling_block','block_id IN (SELECT block_id FROM ry.drilling_well_group WHERE well_group_id=13)'),
                ('drilling_well_group','well_group_id=13'),('drilling_file_source','well_group_id=13'),
                ('drilling_file_source','well_group_id=13'),('data_file','well_group_id=13'),
                ('drilling_engineering_config','1=1'),('drilling_account_policy','1=1')):
                q.execute(f'INSERT INTO `{table}` SELECT * FROM ry.`{table}` WHERE '+predicate)
            q.execute('SELECT source_file_id FROM ry.drilling_trajectory_version WHERE survey_version_id=271');source=q.fetchone()['source_file_id']
            q.execute('SELECT * FROM ry.drilling_well WHERE well_id=68');well=q.fetchone()
            q.execute('SELECT * FROM ry.drilling_wellbore WHERE wellbore_id=208');bore=q.fetchone()
            q.execute('SELECT * FROM ry.drilling_trajectory_version WHERE survey_version_id=271');survey=q.fetchone()
            q.execute('SELECT * FROM ry.drilling_trajectory_version WHERE survey_version_id=271');version=q.fetchone()
            q.execute('SELECT algorithm_defaults_json FROM drilling_engineering_config ORDER BY config_version DESC LIMIT 1');defaults=json.loads(q.fetchone()['algorithm_defaults_json'])
            defaults['automation'].update(enabled=True,collisionEnabled=True,predictionEnabled=False,replanningEnabled=False,trainingEnabled=False,eventBatchWindowMs=200,collisionMinimumNewSamples=1,collisionMinimumAdvanceM=0,collisionMinimumIntervalSeconds=0)
            defaults['scanStep']=1;defaults['errorModel'].update(modelVersion='iscwsa_rev0',radiusMethod='auto',distanceMethod='closest',k=1,referenceDiameterM=0,neighborDiameterM=0)
            q.execute("INSERT INTO drilling_engineering_config(algorithm_defaults_json,create_by) VALUES(%s,'isolated-performance')",(json.dumps(defaults),))
            ref=json.loads(version['reference_json']);ref.update(reference_status='READY',coordinate_system='ISOLATED_PERFORMANCE_GRID',length_unit='m',angle_unit='deg',north_reference='GRID_NORTH',meridian_convergence=0)
            ref.pop('crs',None);ref.pop('depth_datum_elevation_m',None)
            reference=compute_minimum_curvature([{'md':i,'inclination':min(max(i-300,0)/35,55),'azimuth':35+i/500} for i in range(2343)])
            other=compute_minimum_curvature([{'md':i,'inclination':min(max(i-300,0)/40,55),'azimuth':36+i/500} for i in range(2864)])
            def insert(table,row):
                q.execute('INSERT INTO `'+table+'` ('+','.join('`'+k+'`' for k in row)+') VALUES ('+','.join(['%s']*len(row))+')',list(row.values()))
            for i in range(51):
                wid,bid,vid=900000+i,920000+i,910000+i
                w=dict(well,well_id=wid,well_code=f'ISOLATED-{i}',well_name=f'隔离性能井{i}',well_group_id=13,status='DRILLING' if i==0 else 'COMPLETED')
                b=dict(bore,wellbore_id=bid,well_id=wid,parent_wellbore_id=None,engineering_status='DRILLING' if i==0 else 'COMPLETED')
                s=dict(survey,survey_version_id=vid,well_id=wid,version_no=1,parent_version_id=None,source_file_id=source,is_current='1',max_md=2342 if i==0 else 2863)
                v=dict(version,survey_version_id=vid,wellbore_id=bid,trajectory_kind='ACTUAL',trajectory_version_no=1,reference_json=json.dumps(ref),quality_status='READY')
                insert('drilling_well',w);insert('drilling_wellbore',b);insert('drilling_trajectory_version',s);insert('drilling_trajectory_version',v)
                q.execute("INSERT INTO drilling_well_group_wellbore(well_group_id,wellbore_id) VALUES(13,%s)",(bid,))
                q.execute("INSERT INTO drilling_trajectory_head VALUES(%s,'ACTUAL',%s)",(bid,vid))
                points=reference if i==0 else other
                q.executemany('INSERT INTO drilling_trajectory_station(survey_version_id,md,inclination,azimuth,north,east,tvd) VALUES(%s,%s,%s,%s,%s,%s,%s)',[(vid,r.md,r.inclination,r.azimuth,r.north+(0 if i==0 else 6+i*4),r.east+(0 if i==0 else i*3),r.tvd) for r in points])
                if i:q.execute("INSERT INTO drilling_neighbor_selection(well_group_id,reference_wellbore_id,neighbor_wellbore_id,included,version_policy) VALUES(13,920000,%s,1,'CURRENT_ACTUAL')",(bid,))
            (args.output/'fixture.txt').write_text(json.dumps(dict(database=name,disposable=True,reference_station_count=len(reference),neighbor_station_count=len(other),neighbor_count=50,scan_step_m=1,model='ISCWSA Rev.0',defaults=defaults),ensure_ascii=False,indent=2))
        for port,role in ((18001,'connector'),(18002,'parsing')):
            with (args.output/(role+'.log')).open('w') as log:
                child=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port',str(port)],cwd=ROOT/'algorithm-server',env=dict(os.environ,DRILLING_SERVICE_ROLE=role),stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            children.append(child)
        import httpx
        for port in (18001,18002):
            deadline=time.monotonic()+30
            while True:
                try:
                    with httpx.Client(trust_env=False) as client:
                        if client.get(f'http://127.0.0.1:{port}/health').status_code==200:break
                except httpx.HTTPError:pass
                if time.monotonic()>deadline:raise RuntimeError('isolated role service did not start')
                time.sleep(.1)
        env=dict(os.environ,RDES_COLLISION_PERF_JDBC=f'jdbc:mysql://127.0.0.1:3306/{name}?useUnicode=true&characterEncoding=utf8&useSSL=false&allowPublicKeyRetrieval=true&serverTimezone=GMT%2B8',RDES_COLLISION_PERF_ENGINE=args.engine,RDES_COLLISION_PERF_CONNECTOR='http://127.0.0.1:18001',RDES_COLLISION_PERF_PARSING='http://127.0.0.1:18002',RDES_COLLISION_PERF_EVIDENCE=str(args.output.resolve()/'refresh-results.txt'))
        with (args.output/'java-test.log').open('w') as log:
            result=subprocess.run(['mvn','-q','-pl','ruoyi-admin','-am','test','-Dtest=CollisionRefreshPerformanceTest','-Dsurefire.failIfNoSpecifiedTests=false'],cwd=ROOT/'ruoyi-java',env=env,stdout=log,stderr=subprocess.STDOUT,timeout=300)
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
        db.close()

if __name__=='__main__':main()
