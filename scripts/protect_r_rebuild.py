"""Read-only fingerprints of all inputs outside the explicit 20-well scope."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from verify_ae_obstacle_paper import connect,q
from protect_rq_existing_inputs import digest
OUT=ROOT/'outputs/r-rebuild-20261213'
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--verify',action='store_true');args=ap.parse_args()
 source=json.loads((OUT/'current.json').read_text());excluded=sorted({w['well_id'] for w in source['ae_removal']}|{w['well_id'] for w in source['wells'] if '绕障' in w['well_name']})
 db,_,_=connect();tables={}
 try:
  old=json.loads((OUT/'protected-before.json').read_text()) if args.verify else None
  ids=old['well_ids'] if old else [r['well_id'] for r in q(db,'SELECT well_id FROM drilling_well WHERE well_id NOT IN ('+','.join(['%s']*len(excluded))+') ORDER BY well_id',excluded)]
  marks=','.join(['%s']*len(ids))
  for table,where in [('drilling_well',f'well_id IN ({marks})'),('drilling_wellbore',f'well_id IN ({marks})'),('drilling_trajectory_version',f'well_id IN ({marks})'),('drilling_trajectory_head',f'wellbore_id IN (SELECT wellbore_id FROM drilling_wellbore WHERE well_id IN ({marks}))'),('drilling_target',f'well_id IN ({marks})'),('drilling_design_node',f'survey_version_id IN (SELECT survey_version_id FROM drilling_trajectory_version WHERE well_id IN ({marks}))')]:
   keys=[r['Column_name'] for r in q(db,f"SHOW KEYS FROM {table} WHERE Key_name='PRIMARY'")];rows=q(db,f'SELECT * FROM {table} WHERE {where} ORDER BY '+','.join(keys),ids);tables[table]=dict(count=len(rows),sha256=digest(rows))
  with db.cursor() as c:c.execute('SET SESSION group_concat_max_len=16777216')
  fields=[r['Field'] for r in q(db,'SHOW COLUMNS FROM drilling_trajectory_station')];expression="CONCAT_WS(',',"+','.join("COALESCE(CAST(`"+f+"` AS CHAR),'NULL')" for f in fields)+')'
  rows=q(db,'SELECT survey_version_id,COUNT(*) n,SHA2(GROUP_CONCAT('+expression+" ORDER BY md SEPARATOR '|'),256) h FROM drilling_trajectory_station WHERE survey_version_id IN (SELECT survey_version_id FROM drilling_trajectory_version WHERE well_id IN ("+marks+')) GROUP BY survey_version_id ORDER BY survey_version_id',ids);tables['drilling_trajectory_station']=dict(count=sum(r['n'] for r in rows),sha256=digest(rows))
  result=dict(project=ROOT.name,excluded_well_ids=excluded,well_ids=ids,tables=tables)
  if args.verify:result['passed']=tables==old['tables'];result['changed_tables']=[k for k in tables if tables[k]!=old['tables'][k]]
  (OUT/('protected-after.json' if args.verify else 'protected-before.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print({k:v for k,v in result.items() if k!='well_ids'},flush=True)
  if args.verify:assert result['passed']
 finally:db.rollback();db.close()
if __name__=='__main__':main()
