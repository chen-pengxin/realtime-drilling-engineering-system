"""Real isolated MySQL coverage for all-history cleanup; no business rows seeded."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import uuid
import pytest

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('wellbore_actual_cleanup',ROOT/'scripts/verification/wellbore_actual_cleanup.py')
cleanup=importlib.util.module_from_spec(spec);spec.loader.exec_module(cleanup)

@pytest.fixture
def fixture(monkeypatch):
    if os.getenv('ACCEPTANCE_MYSQL_TEST')!='1':pytest.skip('explicit independent MySQL schema required')
    schema='actual_cleanup_'+uuid.uuid4().hex[:12]
    monkeypatch.setattr(cleanup,'CLEANUP_LOCK_NAME',schema)
    db,_,_=cleanup._common.connect_local()
    def execute(sql,args=()):
        with db.cursor() as c:c.execute(sql,args);return c.fetchall() if c.description else c.rowcount
    with tempfile.TemporaryDirectory(prefix='actual-cleanup-fixture-',dir=ROOT/'.local-runtime') as folder:
        uploads=Path(folder)
        for name in ('design','actual-one','actual-two','other','pending'): (uploads/(name+'.csv')).write_text(name)
        try:
            execute('CREATE DATABASE `'+schema+'`');db.select_db(schema)
            for sql in [
                'CREATE TABLE drilling_well_group(well_group_id BIGINT PRIMARY KEY,well_group_name VARCHAR(128))',
                'CREATE TABLE drilling_well(well_id BIGINT PRIMARY KEY,well_group_id BIGINT,well_name VARCHAR(128))',
                'CREATE TABLE drilling_wellbore(wellbore_id BIGINT PRIMARY KEY,well_id BIGINT,wellbore_name VARCHAR(128))',
                'CREATE TABLE drilling_well_group_wellbore(well_group_id BIGINT,wellbore_id BIGINT,PRIMARY KEY(well_group_id,wellbore_id))',
                'CREATE TABLE data_file(file_id BIGINT PRIMARY KEY,well_group_id BIGINT,wellbore_id BIGINT,object_key VARCHAR(255))',
                'CREATE TABLE drilling_file_parse_cache(file_id BIGINT PRIMARY KEY,parse_result_json JSON,FOREIGN KEY(file_id) REFERENCES data_file(file_id))',
                'CREATE TABLE drilling_trajectory_version(survey_version_id BIGINT PRIMARY KEY,well_id BIGINT,wellbore_id BIGINT,trajectory_kind VARCHAR(16),source_file_id BIGINT,parent_version_id BIGINT,FOREIGN KEY(source_file_id) REFERENCES data_file(file_id))',
                'CREATE TABLE drilling_trajectory_station(station_id BIGINT PRIMARY KEY,survey_version_id BIGINT,md DOUBLE,FOREIGN KEY(survey_version_id) REFERENCES drilling_trajectory_version(survey_version_id))',
                'CREATE TABLE drilling_trajectory_head(wellbore_id BIGINT,trajectory_kind VARCHAR(16),survey_version_id BIGINT,PRIMARY KEY(wellbore_id,trajectory_kind),FOREIGN KEY(survey_version_id) REFERENCES drilling_trajectory_version(survey_version_id))',
                'CREATE TABLE drilling_realtime_connector(connector_id BIGINT PRIMARY KEY,well_group_id BIGINT,well_id BIGINT,status VARCHAR(24),run_lease_until TIMESTAMP(3),config_json JSON,cursor_json JSON,last_heartbeat TIMESTAMP,last_error VARCHAR(200))',
                'CREATE TABLE drilling_connector_run(run_id BIGINT PRIMARY KEY,connector_id BIGINT,well_group_id BIGINT,survey_version_id BIGINT)',
                'CREATE TABLE drilling_realtime_ingest_event(event_id BIGINT PRIMARY KEY,well_group_id BIGINT,well_id BIGINT,source_name VARCHAR(100),survey_version_id BIGINT)',
                'CREATE TABLE drilling_realtime_event_identity(well_group_id BIGINT,well_id BIGINT,source_name VARCHAR(100),event_key VARCHAR(50),PRIMARY KEY(well_group_id,well_id,source_name,event_key))',
                'CREATE TABLE drilling_mwd_measurement(measurement_id BIGINT PRIMARY KEY,well_group_id BIGINT,wellbore_id BIGINT,survey_version_id BIGINT)',
                'CREATE TABLE drilling_automation_event(event_id BIGINT PRIMARY KEY,well_group_id BIGINT,wellbore_id BIGINT,survey_version_id BIGINT)',
                'CREATE TABLE drilling_automation_job(job_id BIGINT PRIMARY KEY,event_id BIGINT,well_group_id BIGINT,wellbore_id BIGINT,status VARCHAR(24),lease_until TIMESTAMP(3),input_json JSON,result_json JSON)',
                'CREATE TABLE anti_collision_task(task_id BIGINT PRIMARY KEY,reference_well_id BIGINT,reference_survey_version_id BIGINT,well_group_id BIGINT,status VARCHAR(24))',
                'CREATE TABLE anti_collision_task_well(task_id BIGINT,well_id BIGINT,survey_version_id BIGINT,PRIMARY KEY(task_id,well_id),FOREIGN KEY(task_id) REFERENCES anti_collision_task(task_id),FOREIGN KEY(survey_version_id) REFERENCES drilling_trajectory_version(survey_version_id))',
                'CREATE TABLE anti_collision_result(result_id BIGINT PRIMARY KEY,task_id BIGINT,result_json JSON,FOREIGN KEY(task_id) REFERENCES anti_collision_task(task_id))',
                'CREATE TABLE drilling_task_run(execution_id BIGINT PRIMARY KEY,well_group_id BIGINT,task_type VARCHAR(24),source_id BIGINT,status VARCHAR(24),input_json JSON,result_json JSON)',
                'CREATE TABLE drilling_alarm(alarm_id BIGINT PRIMARY KEY,well_group_id BIGINT,well_id BIGINT,task_id BIGINT,rule_snapshot_json JSON,FOREIGN KEY(task_id) REFERENCES anti_collision_task(task_id))',
                'CREATE TABLE drilling_alarm_notification(notification_id BIGINT PRIMARY KEY,alarm_id BIGINT)',
                'CREATE TABLE drilling_alarm_notification_read(notification_id BIGINT,user_id BIGINT,PRIMARY KEY(notification_id,user_id))',
            ]:execute(sql)
            execute("INSERT INTO drilling_well_group VALUES(1,'target group'),(2,'other group')")
            for n in (1,2):
                execute('INSERT INTO drilling_well VALUES(%s,%s,%s)',(n,n,'well-'+str(n)))
                execute('INSERT INTO drilling_wellbore VALUES(%s,%s,%s)',(n,n,'bore-'+str(n)))
                execute('INSERT INTO drilling_well_group_wellbore VALUES(%s,%s)',(n,n))
            execute("INSERT INTO drilling_wellbore VALUES(3,1,'same-well-other-bore')")
            execute('INSERT INTO drilling_well_group_wellbore VALUES(1,3)')
            for fid,gid,bid,name in [(10,1,1,'design'),(11,1,1,'actual-one'),(12,1,1,'actual-two'),(20,2,2,'other'),(13,1,1,'pending')]:
                execute('INSERT INTO data_file VALUES(%s,%s,%s,%s)',(fid,gid,bid,name+'.csv'))
            execute('INSERT INTO drilling_file_parse_cache VALUES(13,%s)',(json.dumps({'metadata':{'trajectory_kind':'ACTUAL'}}),))
            for vid,wid,bid,kind,fid,parent in [(100,1,1,'DESIGN',10,None),(101,1,1,'ACTUAL',11,100),(102,1,1,'ACTUAL',None,101),(103,1,1,'ACTUAL',12,102),(200,2,2,'ACTUAL',20,None),(300,1,3,'ACTUAL',None,None)]:
                execute('INSERT INTO drilling_trajectory_version VALUES(%s,%s,%s,%s,%s,%s)',(vid,wid,bid,kind,fid,parent))
                execute('INSERT INTO drilling_trajectory_station VALUES(%s,%s,10)',(vid,vid))
            execute("INSERT INTO drilling_trajectory_head VALUES(1,'DESIGN',100),(1,'ACTUAL',103),(2,'ACTUAL',200),(3,'ACTUAL',300)")
            execute("INSERT INTO drilling_realtime_connector VALUES(1,1,1,'DISABLED',NULL,%s,%s,NULL,NULL)",(json.dumps({'wellboreId':1}),json.dumps({'lastMd':123})))
            execute("INSERT INTO drilling_connector_run VALUES(1,1,1,NULL)")
            execute("INSERT INTO drilling_realtime_ingest_event VALUES(1,1,1,'CONNECTOR:old:wellbore:1',NULL),(2,1,1,'CONNECTOR:old:wellbore:3',300)")
            execute("INSERT INTO drilling_realtime_event_identity VALUES(1,1,'CONNECTOR:old:wellbore:1','old-batch'),(1,1,'CONNECTOR:old:wellbore:3','keep')")
            execute('INSERT INTO drilling_automation_event VALUES(1,1,1,101)')
            execute("INSERT INTO drilling_automation_job VALUES(1,1,1,1,'QUEUED',NULL,NULL,NULL),(2,NULL,1,3,'COMPLETED',NULL,%s,NULL)",(json.dumps({'neighbor_survey_version_id':103}),))
            execute("INSERT INTO anti_collision_task VALUES(1,1,101,1,'COMPLETED'),(2,2,200,1,'COMPLETED')")
            execute('INSERT INTO anti_collision_task_well VALUES(1,1,101),(2,1,103),(2,2,200)')
            execute("INSERT INTO anti_collision_result VALUES(1,1,'{}'),(2,2,'{}')")
            execute("INSERT INTO drilling_task_run VALUES(1,1,'COLLISION',2,'COMPLETED','{}','{}')")
            execute("INSERT INTO drilling_alarm VALUES(1,1,2,2,'{}')")
            execute('INSERT INTO drilling_alarm_notification VALUES(1,1)')
            execute('INSERT INTO drilling_alarm_notification_read VALUES(1,1)')
            db.commit()
            yield db,uploads,execute
        finally:
            db.rollback();execute('SET FOREIGN_KEY_CHECKS=1');execute('DROP DATABASE IF EXISTS `'+schema+'`');db.close()


def test_all_batches_sources_and_dependents_deleted_design_and_other_bores_preserved(fixture):
    db,uploads,q=fixture
    preview=cleanup.cleanup(db,1,1,upload_root=uploads)
    assert preview['actual_version_ids']==[101,102,103]
    assert preview['before_counts']['anti_collision_task']==2 and preview['physical_file_count']==3
    assert preview['status']=='PREVIEW'
    result=cleanup.cleanup(db,1,1,True,preview['fingerprint'],upload_root=uploads)
    assert result['status']=='DELETED' and result['remaining_actual_versions']==0 and result['protected_inputs_unchanged']
    assert not any(result['after_counts'].values()) and result['upload_residuals']==0
    assert [r['survey_version_id'] for r in q('SELECT survey_version_id FROM drilling_trajectory_version ORDER BY survey_version_id')]==[100,200,300]
    assert (uploads/'design.csv').read_text()=='design' and (uploads/'other.csv').exists()
    assert not any((uploads/(name+'.csv')).exists() for name in ['actual-one','actual-two','pending'])
    assert q('SELECT connector_id,cursor_json FROM drilling_realtime_connector')[0]['cursor_json']=='{}'
    assert [r['event_id'] for r in q('SELECT event_id FROM drilling_realtime_ingest_event')]==[2]
    assert q('SELECT * FROM drilling_alarm_notification_read')==()


def test_preview_reports_active_connector_and_execute_refuses(fixture):
    db,uploads,q=fixture
    q("UPDATE drilling_realtime_connector SET status='CONNECTED'");db.commit()
    preview=cleanup.cleanup(db,1,1,upload_root=uploads)
    assert preview['status']=='BLOCKED'
    with pytest.raises(ValueError,match='停用'):cleanup.cleanup(db,1,1,True,preview['fingerprint'],upload_root=uploads)
    assert (uploads/'actual-one.csv').exists()


def test_stale_preview_and_live_lease_refused(fixture):
    db,uploads,q=fixture
    preview=cleanup.cleanup(db,1,1,upload_root=uploads)
    q('INSERT INTO drilling_connector_run VALUES(9,1,1,NULL)');db.commit()
    with pytest.raises(ValueError,match='范围发生变化'):cleanup.cleanup(db,1,1,True,preview['fingerprint'],upload_root=uploads)
    q('UPDATE drilling_realtime_connector SET run_lease_until=TIMESTAMPADD(MINUTE,1,CURRENT_TIMESTAMP(3))');db.commit()
    assert cleanup.cleanup(db,1,1,upload_root=uploads)['status']=='BLOCKED'


def test_retained_design_reference_and_shared_source_are_refused(fixture):
    db,uploads,q=fixture
    q('UPDATE drilling_trajectory_version SET source_file_id=11 WHERE survey_version_id=100');db.commit()
    with pytest.raises(ValueError,match='设计或其他井眼'):cleanup.cleanup(db,1,1,upload_root=uploads)


def test_other_group_derived_dependency_is_refused(fixture):
    db,uploads,q=fixture
    q('UPDATE anti_collision_task SET well_group_id=2 WHERE task_id=2');db.commit()
    with pytest.raises(ValueError,match='其他井组'):cleanup.cleanup(db,1,1,upload_root=uploads)


def test_runtime_preflight_failure_keeps_all_database_inputs(fixture,monkeypatch):
    db,uploads,q=fixture
    preview=cleanup.cleanup(db,1,1,upload_root=uploads)
    def refused(*args):raise ValueError('模型尚在训练')
    monkeypatch.setattr(cleanup,'runtime_request',refused)
    with pytest.raises(ValueError,match='模型'):
        cleanup.cleanup(db,1,1,True,preview['fingerprint'],upload_root=uploads,env={},services={'prediction':{'url':'http://independent.invalid'}})
    assert len(q('SELECT * FROM drilling_trajectory_version'))==6
    assert (uploads/'actual-one.csv').exists()


def test_postcommit_upload_failure_is_tracked_and_retryable(fixture,monkeypatch):
    db,uploads,q=fixture;preview=cleanup.cleanup(db,1,1,upload_root=uploads)
    original=Path.unlink
    def fail(path,*args,**kwargs):
        if path.name=='actual-one.csv':raise PermissionError('fixture disk failure')
        return original(path,*args,**kwargs)
    monkeypatch.setattr(Path,'unlink',fail)
    result=cleanup.cleanup(db,1,1,True,preview['fingerprint'],upload_root=uploads)
    assert result['status']=='PARTIAL' and result['remaining_actual_versions']==0 and result['upload_residuals']==1
    retry=cleanup.cleanup(db,1,1,upload_root=uploads)
    assert retry['post_commit_retry'] and retry['fingerprint']==preview['fingerprint']
    monkeypatch.setattr(Path,'unlink',original)
    result=cleanup.cleanup(db,1,1,True,retry['fingerprint'],upload_root=uploads)
    assert result['status']=='DELETED' and result['upload_residuals']==0


def test_saved_reports_and_polymorphic_file_sources_are_physically_deleted(fixture):
    db,uploads,q=fixture
    q('CREATE TABLE drilling_center_report(report_id BIGINT PRIMARY KEY,well_group_id BIGINT,source_key VARCHAR(128),report_type VARCHAR(32),snapshot_json JSON,object_key VARCHAR(255))')
    q("INSERT INTO drilling_center_report VALUES(1,1,'SURVEY:101','SURVEY','{}','actual.pdf'),(2,1,'SURVEY:100','SURVEY','{}','design.pdf'),(3,1,'COLLISION:2','COLLISION','{}','derived.pdf')")
    reports=uploads/'drilling-reports/1';reports.mkdir(parents=True)
    for name in ['actual.pdf','design.pdf','derived.pdf']:(reports/name).write_bytes(b'fixture')
    q('CREATE TABLE drilling_file_data_source(file_data_source_id BIGINT PRIMARY KEY,file_id BIGINT,data_table VARCHAR(64),data_record_id BIGINT)')
    q("INSERT INTO drilling_file_data_source VALUES(1,10,'drilling_trajectory_version',101),(2,10,'drilling_trajectory_version',100)")
    db.commit()
    preview=cleanup.cleanup(db,1,1,upload_root=uploads)
    assert preview['before_counts']['drilling_center_report']==2
    result=cleanup.cleanup(db,1,1,True,preview['fingerprint'],upload_root=uploads)
    assert result['status']=='DELETED' and result['connector_config_unchanged']
    assert not (reports/'actual.pdf').exists() and not (reports/'derived.pdf').exists()
    assert (reports/'design.pdf').exists() and q('SELECT report_id FROM drilling_center_report')==[{'report_id':2}]
    assert q('SELECT file_data_source_id FROM drilling_file_data_source')==[{'file_data_source_id':2}]
