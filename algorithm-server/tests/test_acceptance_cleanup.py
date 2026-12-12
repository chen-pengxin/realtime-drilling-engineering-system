"""Real MySQL isolated-schema regressions; never seeds the business database."""
import importlib.util
import os
from pathlib import Path
import tempfile
import uuid
import pytest
ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('acceptance_cleanup',ROOT/'scripts/verification/acceptance_cleanup.py')
cleanup=importlib.util.module_from_spec(spec);spec.loader.exec_module(cleanup)
RUN='ACCEPT-20261211T010101-abcd1234'

def test_external_uploads_require_configured_profile_and_exact_group(tmp_path):
    profile,external=cleanup.upload_profile({'RUOYI_PROFILE':str(tmp_path)})
    assert external
    assert cleanup.upload_target(profile,'drilling-files/111/source.csv',111,external)==tmp_path/'drilling-files/111/source.csv'
    for key in ('drilling-files/112/source.csv','drilling-files/111/../112/source.csv','other.csv','/tmp/outside.csv'):
        with pytest.raises(ValueError,match='越界'):
            cleanup.upload_target(profile,key,111,external)
    with pytest.raises(ValueError,match='拒绝清理'):
        cleanup.upload_profile({'RUOYI_PROFILE':str(tmp_path)},override=tmp_path)
    with pytest.raises(ValueError,match='拒绝清理'):
        cleanup.upload_profile({'RUOYI_PROFILE':'/'})

def test_external_upload_symlink_escape_is_rejected(tmp_path):
    profile=tmp_path/'uploads';group=profile/'drilling-files/111';group.mkdir(parents=True)
    (group/'escape').symlink_to(tmp_path,target_is_directory=True)
    with pytest.raises(ValueError,match='越界'):
        cleanup.upload_target(profile,'drilling-files/111/escape/outside.csv',111,True)

@pytest.fixture
def isolated(monkeypatch):
    if os.getenv('ACCEPTANCE_MYSQL_TEST')!='1':pytest.skip('explicit isolated MySQL test required')
    # An isolated schema must not contend for the formal cleanup maintenance lock.
    # The production default stays unchanged; only this fixture replaces it.
    schema='acceptance_cleanup_'+uuid.uuid4().hex[:12]
    monkeypatch.setattr(cleanup,'CLEANUP_LOCK_NAME',schema)
    if os.getenv('ACCEPTANCE_MYSQL_DIRECT')=='1':
        import pymysql
        db=pymysql.connect(host='127.0.0.1',port=3306,user=os.getenv('ACCEPTANCE_MYSQL_USER','root'),
            password=os.environ['ACCEPTANCE_MYSQL_PASSWORD'],charset='utf8mb4',
            cursorclass=pymysql.cursors.DictCursor,autocommit=False)
    else:db,_,_=cleanup.connect_local()
    runtime=ROOT/'.local-runtime';runtime.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='cleanup-fixture-',dir=runtime) as directory:
        uploads=Path(directory);(uploads/'source.bin').write_bytes(b'independent fixture');(uploads/'retained.bin').write_bytes(b'protected fixture')
        def execute(sql,args=()):
            with db.cursor() as c:c.execute(sql,args)
        try:
            execute('CREATE DATABASE `'+schema+'`');db.select_db(schema)
            for sql in [
                'CREATE TABLE drilling_block(block_id BIGINT PRIMARY KEY,block_name VARCHAR(128))',
                'CREATE TABLE drilling_well_group(well_group_id BIGINT PRIMARY KEY,block_id BIGINT,well_group_code VARCHAR(128),well_group_name VARCHAR(128),FOREIGN KEY(block_id) REFERENCES drilling_block(block_id))',
                'CREATE TABLE drilling_well(well_id BIGINT PRIMARY KEY,well_group_id BIGINT,name VARCHAR(64),FOREIGN KEY(well_group_id) REFERENCES drilling_well_group(well_group_id))',
                'CREATE TABLE drilling_wellbore(wellbore_id BIGINT PRIMARY KEY,well_id BIGINT,name VARCHAR(64),FOREIGN KEY(well_id) REFERENCES drilling_well(well_id))',
                'CREATE TABLE data_file(file_id BIGINT PRIMARY KEY,well_group_id BIGINT,object_key VARCHAR(255))',
                'CREATE TABLE drilling_trajectory_version(survey_version_id BIGINT PRIMARY KEY,well_id BIGINT,wellbore_id BIGINT,source_file_id BIGINT,FOREIGN KEY(source_file_id) REFERENCES data_file(file_id))',
                'CREATE TABLE drilling_trajectory_station(station_id BIGINT PRIMARY KEY,survey_version_id BIGINT,md DOUBLE,FOREIGN KEY(survey_version_id) REFERENCES drilling_trajectory_version(survey_version_id))',
                'CREATE TABLE drilling_realtime_connector(connector_id BIGINT PRIMARY KEY,well_group_id BIGINT,well_id BIGINT,status VARCHAR(24))',
                'CREATE TABLE drilling_connector_run(run_id BIGINT PRIMARY KEY,connector_id BIGINT,well_group_id BIGINT,FOREIGN KEY(connector_id) REFERENCES drilling_realtime_connector(connector_id))',
                'CREATE TABLE drilling_automation_job(job_id BIGINT PRIMARY KEY,well_group_id BIGINT,status VARCHAR(24))',
                'CREATE TABLE drilling_alarm(alarm_id BIGINT PRIMARY KEY,well_group_id BIGINT)',
                'CREATE TABLE drilling_alarm_notification(notification_id BIGINT PRIMARY KEY,alarm_id BIGINT)',
                'CREATE TABLE drilling_alarm_notification_read(notification_id BIGINT,user_id BIGINT,PRIMARY KEY(notification_id,user_id))',
                'CREATE TABLE drilling_role_node(role_id BIGINT,node_type VARCHAR(24),node_id BIGINT,PRIMARY KEY(role_id,node_type,node_id))',
                'CREATE TABLE anti_collision_task(task_id BIGINT PRIMARY KEY,well_group_id BIGINT,reference_well_id BIGINT,neighbor_well_id BIGINT)',
            ]:execute(sql)
            execute('INSERT INTO drilling_block VALUES(1,%s),(2,%s)',('独立验收区块-'+RUN,'retained block'))
            execute('INSERT INTO drilling_well_group VALUES(1,1,%s,%s),(2,2,%s,%s)',(RUN,'独立验收-'+RUN,'PROTECTED','retained group'))
            for n in (1,2):
                execute('INSERT INTO drilling_well VALUES(%s,%s,%s)',(n,n,'well-'+str(n)))
                execute('INSERT INTO drilling_wellbore VALUES(%s,%s,%s)',(n,n,'bore-'+str(n)))
                execute('INSERT INTO data_file VALUES(%s,%s,%s)',(n,n,'source.bin' if n==1 else 'retained.bin'))
                execute('INSERT INTO drilling_trajectory_version VALUES(%s,%s,%s,%s)',(n,n,n,n))
                execute('INSERT INTO drilling_trajectory_station VALUES(%s,%s,100)',(n,n))
                execute("INSERT INTO drilling_realtime_connector VALUES(%s,%s,%s,'DISABLED')",(n,n,n))
                execute('INSERT INTO drilling_connector_run VALUES(%s,%s,%s)',(n,n,n))
                execute("INSERT INTO drilling_automation_job VALUES(%s,%s,'COMPLETED')",(n,n))
                execute('INSERT INTO drilling_alarm VALUES(%s,%s)',(n,n))
                execute('INSERT INTO drilling_alarm_notification VALUES(%s,%s)',(n,n))
                execute('INSERT INTO drilling_alarm_notification_read VALUES(%s,1)',(n,))
                execute("INSERT INTO drilling_role_node VALUES(1,'WELL_GROUP',%s)",(n,))
            db.commit()
            yield db,uploads,execute
        finally:
            db.rollback();execute('SET FOREIGN_KEY_CHECKS=1');execute('DROP DATABASE IF EXISTS `'+schema+'`');db.close()

def test_preview_then_physical_delete_keeps_other_group_and_files(isolated):
    db,uploads,_=isolated
    preview=cleanup.cleanup(db,RUN,upload_root=uploads)
    assert preview['status']=='PREVIEW' and preview['before_counts']['drilling_trajectory_station']==1
    report=cleanup.cleanup(db,RUN,True,preview['fingerprint'],upload_root=uploads)
    assert report['status']=='DELETED' and report['protected_inputs_unchanged']
    assert all(count==0 for count in report['after_counts'].values())
    assert not (uploads/'source.bin').exists() and (uploads/'retained.bin').read_bytes()==b'protected fixture'
    with db.cursor() as c:
        c.execute('SELECT well_group_id FROM drilling_well_group');assert [r['well_group_id'] for r in c.fetchall()]==[2]
        c.execute('SELECT block_id FROM drilling_block');assert [r['block_id'] for r in c.fetchall()]==[2]
        c.execute('SELECT notification_id FROM drilling_alarm_notification_read');assert [r['notification_id'] for r in c.fetchall()]==[2]

def test_disposable_queued_automation_requires_explicit_discard_and_running_is_rejected(isolated):
    db,uploads,execute=isolated
    execute("UPDATE drilling_automation_job SET status='QUEUED' WHERE well_group_id=1");db.commit()
    with pytest.raises(ValueError,match='自动任务'):cleanup.cleanup(db,RUN,upload_root=uploads)
    preview=cleanup.cleanup(db,RUN,upload_root=uploads,discard_pending_automation=True)
    assert preview['discarded_pending_automation_ids']==[1]
    execute("UPDATE drilling_automation_job SET status='RUNNING' WHERE well_group_id=1");db.commit()
    with pytest.raises(ValueError,match='自动任务'):
        cleanup.cleanup(db,RUN,True,preview['fingerprint'],upload_root=uploads,discard_pending_automation=True)
    execute("UPDATE drilling_automation_job SET status='QUEUED' WHERE well_group_id=1");db.commit()
    result=cleanup.cleanup(db,RUN,True,preview['fingerprint'],upload_root=uploads,discard_pending_automation=True)
    assert result['status']=='DELETED' and result['after_counts']['drilling_automation_job']==0

def test_active_connector_and_stale_scope_are_rejected(isolated):
    db,uploads,execute=isolated
    for status in ('ENABLED','CONNECTED','RECONNECTING'):
        execute('UPDATE drilling_realtime_connector SET status=%s WHERE connector_id=1',(status,));db.commit()
        with pytest.raises(ValueError,match='停用'):cleanup.cleanup(db,RUN,upload_root=uploads)
    execute("UPDATE drilling_realtime_connector SET status='DISABLED' WHERE connector_id=1");db.commit()
    preview=cleanup.cleanup(db,RUN,upload_root=uploads)
    execute('INSERT INTO drilling_connector_run VALUES(3,1,1)');db.commit()
    with pytest.raises(ValueError,match='范围发生变化'):cleanup.cleanup(db,RUN,True,preview['fingerprint'],upload_root=uploads)
    assert (uploads/'source.bin').exists()

def test_shared_cross_group_dependency_is_rejected(isolated):
    db,uploads,execute=isolated
    execute('INSERT INTO anti_collision_task VALUES(1,2,1,2)');db.commit()
    with pytest.raises(ValueError,match='跨工程'):cleanup.cleanup(db,RUN,upload_root=uploads)
    assert (uploads/'source.bin').exists()

def test_ordinary_group_or_invalid_round_is_rejected(isolated):
    db,uploads,execute=isolated
    execute("UPDATE drilling_well_group SET well_group_name='ordinary group' WHERE well_group_id=1");db.commit()
    with pytest.raises(ValueError,match='普通工程'):cleanup.cleanup(db,RUN,upload_root=uploads)
    with pytest.raises(ValueError,match='完整ACCEPT'):cleanup.cleanup(db,'PROTECTED',True,upload_root=uploads)


def test_disabled_connector_with_live_read_lease_is_rejected(isolated):
    db,uploads,execute=isolated
    execute('ALTER TABLE drilling_realtime_connector ADD run_lease_until TIMESTAMP(3) NULL')
    execute('UPDATE drilling_realtime_connector SET run_lease_until=TIMESTAMPADD(MINUTE,1,CURRENT_TIMESTAMP(3)) WHERE connector_id=1');db.commit()
    with pytest.raises(ValueError,match='租约'):cleanup.cleanup(db,RUN,upload_root=uploads)
    assert (uploads/'source.bin').exists()

def test_upload_file_shared_with_retained_record_is_rejected(isolated):
    db,uploads,execute=isolated
    execute("INSERT INTO data_file VALUES(3,2,'source.bin')");db.commit()
    with pytest.raises(ValueError,match='其他文件记录'):cleanup.cleanup(db,RUN,upload_root=uploads)
    assert (uploads/'source.bin').exists()
