"""Remove only the ten superseded ACTUAL sources and dependent computed results.

Default is inventory. Requires accepted new files and a read-only input baseline.
Never removes wells, wellbores, DESIGN inputs, or any other source file.
"""
import argparse,gzip,hashlib,json,sys,tarfile,urllib.request
from collections import defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from verify_ae_obstacle_paper import connect,q
OUT=ROOT/'outputs/obstacle-redesign-20261212'

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--execute',action='store_true');args=ap.parse_args();accept=json.loads((OUT/'joint-acceptance.json').read_text());assert accept['passed'] and len(accept['wells'])==10;before=json.loads((OUT/'protection-before.json').read_text());oldfiles=before['old_actual_files'];fids=[f['file_id'] for f in oldfiles];wids=[r['well_id'] for r in accept['wells']];db,env,services=connect()
 def run(sql,v=()):
  with db.cursor() as c:return c.execute(sql,v)
 # INSERT ... SELECT into temporary inventories must not next-key lock live tables.
 run('SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED')
 cols=defaultdict(set);pk=defaultdict(list)
 for r in q(db,'SELECT TABLE_NAME,COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE()'):cols[r['TABLE_NAME']].add(r['COLUMN_NAME'])
 for r in q(db,"SELECT TABLE_NAME,COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE WHERE CONSTRAINT_SCHEMA=DATABASE() AND CONSTRAINT_NAME='PRIMARY' ORDER BY TABLE_NAME,ORDINAL_POSITION"):pk[r['TABLE_NAME']].append(r['COLUMN_NAME'])
 relations={(r['TABLE_NAME'],r['COLUMN_NAME'],r['REFERENCED_TABLE_NAME'],r['REFERENCED_COLUMN_NAME']) for r in q(db,'SELECT TABLE_NAME,COLUMN_NAME,REFERENCED_TABLE_NAME,REFERENCED_COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE WHERE CONSTRAINT_SCHEMA=DATABASE() AND REFERENCED_TABLE_NAME IS NOT NULL')}
 aliases={**{k:('drilling_trajectory_version','survey_version_id') for k in ('survey_version_id','reference_survey_version_id','neighbor_survey_version_id','current_survey_version_id','parent_version_id','root_version_id','pinned_version_id')},**{k:('data_file','file_id') for k in ('file_id','source_file_id','input_file_id')},'alarm_id':('drilling_alarm','alarm_id'),'notification_id':('drilling_alarm_notification','notification_id')}
 for table,fields in cols.items():
  if not table.startswith(('drilling_','data_','anti_collision_','trajectory_','prediction_','training_')):continue
  for col,(parent,key) in aliases.items():
   if col in fields and table!=parent:relations.add((table,col,parent,key))
 relations.add(('drilling_automation_job','event_id','drilling_automation_event','event_id'))
 relations={r for r in relations if r[0] in pk and r[2] in pk and pk[r[2]]==[r[3]]}
 temp={t:'obstacle_replace_'+str(i) for i,t in enumerate(pk)}
 for t,keys in pk.items():
  fields=','.join('`'+k+'`' for k in keys);run(f'CREATE TEMPORARY TABLE `{temp[t]}` AS SELECT {fields} FROM `{t}` WHERE 1=0');run(f'ALTER TABLE `{temp[t]}` ADD PRIMARY KEY ({fields})')
 marks=','.join(['%s']*10);versions=q(db,f"SELECT * FROM drilling_trajectory_version WHERE source_file_id IN ({marks})",fids);assert len(versions)==10 and all(v['trajectory_kind']=='ACTUAL' and v['well_id'] in wids for v in versions);vids=[v['survey_version_id'] for v in versions]
 run(f'INSERT INTO `{temp["drilling_trajectory_version"]}` SELECT survey_version_id FROM drilling_trajectory_version WHERE survey_version_id IN ({marks})',vids);run(f'INSERT INTO `{temp["data_file"]}` SELECT file_id FROM data_file WHERE file_id IN ({marks})',fids)
 # A task is indivisible: remove stale computed outputs if any selected version was an input.
 tids=q(db,f'SELECT DISTINCT task_id FROM anti_collision_task_well WHERE survey_version_id IN ({marks})',vids)
 if tids:run(f'INSERT IGNORE INTO `{temp["anti_collision_task"]}` SELECT task_id FROM anti_collision_task WHERE task_id IN ('+','.join(['%s']*len(tids))+')',[r['task_id'] for r in tids])
 def closure():
  for _ in range(30):
   changed=0
   for t,c,p,k in sorted(relations):
    if t==p:continue
    changed+=run(f'INSERT IGNORE INTO `{temp[t]}` SELECT '+','.join('c.`'+k+'`' for k in pk[t])+f' FROM `{t}` c JOIN `{temp[p]}` p ON c.`{c}`=p.`{k}`')
   if not changed:return
  raise AssertionError('closure')
 closure()
 # These logical task links have no database foreign keys.
 for table,kind,key in [('anti_collision_task','COLLISION','task_id'),('prediction_task','PREDICTION','prediction_id'),('trajectory_plan','REPLANNING','plan_id')]:
  for child,kind_col,id_col in [('drilling_center_snapshot','task_type','source_id'),('drilling_center_execution','task_type','source_id'),('drilling_task_event','task_type','task_id'),('drilling_center_origin','origin_type','resource_id')]:
   if child in pk and kind_col in cols[child] and id_col in cols[child]:
    run(f'INSERT IGNORE INTO `{temp[child]}` SELECT '+','.join('c.`'+k+'`' for k in pk[child])+f' FROM `{child}` c JOIN `{temp[table]}` p ON c.`{id_col}`=p.`{key}` WHERE c.`{kind_col}`=%s',(kind,))
 closure()
 # Profile blobs can be shared: remove only keys no retained result references.
 removed,retained=set(),set()
 if 'drilling_collision_profile_block' in pk:
  for row in q(db,f"SELECT c.result_id,p.result_id selected_id,JSON_EXTRACT(c.result_json,'$.profile_blocks[*].key') block_keys FROM anti_collision_result c LEFT JOIN `{temp['anti_collision_result']}` p USING(result_id)"):
   (removed if row['selected_id'] is not None else retained).update(json.loads(row['block_keys'] or '[]'))
  exclusive=sorted(removed-retained)
  for start in range(0,len(exclusive),1000):
   keys=exclusive[start:start+1000]
   run(f'INSERT IGNORE INTO `{temp["drilling_collision_profile_block"]}` SELECT block_key FROM drilling_collision_profile_block WHERE block_key IN ('+','.join(['%s']*len(keys))+')',keys)
 inventory={t:q(db,f'SELECT COUNT(*) n FROM `{tmp}`')[0]['n'] for t,tmp in temp.items()};inventory={t:n for t,n in inventory.items() if n}
 for table in ['drilling_well','drilling_wellbore','drilling_block','drilling_well_group','drilling_target','drilling_design_node']:assert not inventory.get(table),(table,inventory.get(table))
 assert inventory.get('data_file')==10 and inventory.get('drilling_trajectory_version')==10,inventory
 # Profile payloads are derived caches; their keys suffice for audit and regeneration.
 selected={t:q(db,f'SELECT c.* FROM `{t}` c JOIN `{temp[t]}` p USING ('+','.join('`'+k+'`' for k in pk[t])+')') for t in inventory if t!='drilling_collision_profile_block'};backup=OUT/'old-actual-backup.json.gz';backup.write_bytes(gzip.compress(json.dumps(selected,ensure_ascii=False,default=str).encode()))
 report={'executed':False,'old_file_ids':fids,'old_version_ids':vids,'inventory':inventory,'scope':'10 obstacle ACTUAL sources only; wells/bores/designs retained'};(OUT/'old-actual-cleanup.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
 profile=Path(env.get('RUOYI_PROFILE',str(ROOT/'.local-runtime/uploadPath'))).resolve()
 for f in oldfiles:
  location=(profile/f['object_key']).resolve();assert location.is_relative_to(profile)
  assert location.is_file() and hashlib.sha256(location.read_bytes()).hexdigest()==f['sha256'],f['file_id']
 if not args.execute:db.rollback();db.close();return
 # Recovery archive is outside the active catalog and formal dataset package.
 with tarfile.open(OUT/'old-actual-objects.tar.gz','w:gz') as archive:
  for f in oldfiles:archive.add(profile/f['object_key'],arcname=f['object_key'])
 assert q(db,"SELECT GET_LOCK('drilling:obstacle-replace',0) acquired")[0]['acquired']==1
 assert not q(db,'SELECT job_id FROM drilling_automation_job WHERE status=\'RUNNING\' AND wellbore_id IN ('+','.join(['%s']*10)+') LIMIT 1',[r['wellbore_id'] for r in accept['wells']]),'selected automation running'
 # Child tables precede parents where possible; defer FK checks inside this exact inventory.
 run('SET FOREIGN_KEY_CHECKS=0')
 try:
  for t in sorted(inventory):run(f'DELETE c FROM `{t}` c JOIN `{temp[t]}` p USING ('+','.join('`'+k+'`' for k in pk[t])+')')
  for t,c,p,k in relations:assert not q(db,f'SELECT 1 FROM `{t}` c JOIN `{temp[p]}` p ON c.`{c}`=p.`{k}` LIMIT 1'),(t,c)
  db.commit()
 except:db.rollback();raise
 finally:run('SET FOREIGN_KEY_CHECKS=1')
 deleted=[]
 for f in oldfiles:
  location=(profile/f['object_key']).resolve();assert location.is_relative_to(profile)
  if location.exists():assert hashlib.sha256(location.read_bytes()).hexdigest()==f['sha256'];location.unlink()
  deleted.append(f['object_key'])
 failures=[]
 for well in accept['wells']:
  payload=json.dumps({'wellbore_id':well['wellbore_id'],'block_keys':[]}).encode()
  request=urllib.request.Request(services['algorithm']['url']+'/internal/experiments/reset-runtime',data=payload,
   headers={'Content-Type':'application/json','X-Connector-Token':env.get('DRILLING_CONNECTOR_TOKEN',''),'X-Algorithm-Token':env.get('DRILLING_SERVICE_TOKEN','')},method='POST')
  try:
   with urllib.request.urlopen(request,timeout=30) as response:response.read()
  except Exception as error:failures.append({'wellbore_id':well['wellbore_id'],'error':str(error)})
 report.update(executed=True,deleted_objects=deleted,runtime_cleanup_failures=failures);(OUT/'old-actual-cleanup.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');db.close();print('Removed old ACTUAL sources; cache failures:',len(failures),flush=True)
if __name__=='__main__':main()
