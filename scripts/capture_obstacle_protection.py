"""Read-only baseline for ten-well replacement; every existing input protected."""
import hashlib,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from verify_ae_obstacle_paper import connect,q
OUT=ROOT/'outputs/obstacle-redesign-20261212'

def main():
 meta=json.loads((ROOT/'.local-runtime/obstacle-paper-review-20261212/snapshot.json').read_text());selected=[r for r in meta['versions'] if r['trajectory_kind']=='DESIGN'];wells=[r['well_id'] for r in selected];db,env,_=connect();profile=Path(env.get('RUOYI_PROFILE',str(ROOT/'.local-runtime/uploadPath'))).resolve();marks=','.join(['%s']*len(wells));old=q(db,f"SELECT f.* FROM data_file f JOIN drilling_trajectory_version v ON v.source_file_id=f.file_id JOIN drilling_trajectory_head h ON h.survey_version_id=v.survey_version_id WHERE v.well_id IN ({marks}) AND v.trajectory_kind='ACTUAL'",wells);assert len(old)==10
 result={'old_actual_files':old,'selected_well_ids':wells,'tables':{}}
 for table in ['drilling_well','drilling_wellbore','drilling_trajectory_version','drilling_trajectory_station','drilling_trajectory_head','drilling_target','drilling_trajectory_target_point','drilling_design_node','data_file']:
  key=q(db,f"SHOW KEYS FROM {table} WHERE Key_name='PRIMARY'")[0]['Column_name'];where='1=1';args=[]
  if table in ('drilling_trajectory_version','drilling_trajectory_station','drilling_trajectory_target_point'):
   if table=='drilling_trajectory_version':where=f"NOT (well_id IN ({marks}) AND trajectory_kind='ACTUAL')"
   else:where=f"survey_version_id NOT IN (SELECT survey_version_id FROM drilling_trajectory_version WHERE well_id IN ({marks}) AND trajectory_kind='ACTUAL')"
   args=wells
  elif table=='drilling_trajectory_head':where=f"NOT (wellbore_id IN (SELECT wellbore_id FROM drilling_wellbore WHERE well_id IN ({marks})) AND trajectory_kind='ACTUAL')";args=wells
  elif table=='data_file':where='file_id NOT IN ('+','.join(['%s']*len(old))+')';args=[f['file_id'] for f in old]
  if table=='drilling_trajectory_station':
   with db.cursor() as cursor:cursor.execute('SET SESSION group_concat_max_len=16777216')
   fields=[r['Field'] for r in q(db,'SHOW COLUMNS FROM drilling_trajectory_station')]
   expression="CONCAT_WS(',',"+','.join("COALESCE(CAST(`"+f+"` AS CHAR),'NULL')" for f in fields)+")"
   digests=q(db,f"SELECT survey_version_id,COUNT(*) n,SHA2(GROUP_CONCAT({expression} ORDER BY md SEPARATOR '|'),256) sha256 FROM {table} WHERE {where} GROUP BY survey_version_id ORDER BY survey_version_id",args)
   result['station_digests']=digests;result['tables'][table]={'count':sum(r['n'] for r in digests),'sha256':hashlib.sha256(json.dumps(digests,sort_keys=True).encode()).hexdigest()};print(table,result['tables'][table]['count'],flush=True);continue
  rows=q(db,f'SELECT * FROM {table} WHERE {where} ORDER BY {key}',args);h=hashlib.sha256()
  for row in rows:h.update(json.dumps(row,ensure_ascii=False,sort_keys=True,default=str).encode());h.update(b'\n')
  result['tables'][table]={'key':key,'count':len(rows),'sha256':h.hexdigest(),'ids':[r[key] for r in rows]}
  if table=='data_file':
   result['protected_files']=[{'file_id':r['file_id'],'object_key':r['object_key'],'sha256':hashlib.sha256((profile/r['object_key']).read_bytes()).hexdigest() if (profile/r['object_key']).is_file() else None} for r in rows]
  print(table,len(rows),flush=True)
 (OUT/'protection-before.json').write_text(json.dumps(result,ensure_ascii=False,default=str)+'\n');db.rollback();db.close()
if __name__=='__main__':main()
