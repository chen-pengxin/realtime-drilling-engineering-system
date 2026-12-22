"""Capture immutable inputs for the R-only revision and authorised A-E removals."""
import sys,json,hashlib
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from verify_ae_obstacle_paper import connect,q,FIELDS
OUT=ROOT/'outputs/r-rebuild-20261213'
def main():
 OUT.mkdir(exist_ok=True)
 db,_,_=connect()
 try:
  with db.cursor() as c:c.execute('SET TRANSACTION READ ONLY');c.execute('START TRANSACTION WITH CONSISTENT SNAPSHOT')
  config=q(db,'SELECT * FROM drilling_engineering_config ORDER BY config_version DESC LIMIT 1')[0];config['algorithm_defaults_json']=json.loads(config['algorithm_defaults_json'])
  rows=q(db,"""SELECT w.well_id,w.well_name,w.well_group_id,b.wellbore_id,b.wellbore_name,g.well_group_name,h.trajectory_kind,h.survey_version_id,v.reference_json FROM drilling_well w JOIN drilling_well_group g USING(well_group_id) JOIN drilling_block bl USING(block_id) JOIN drilling_wellbore b USING(well_id) JOIN drilling_trajectory_head h USING(wellbore_id) JOIN drilling_trajectory_version v ON v.survey_version_id=h.survey_version_id WHERE bl.block_name='模拟区块R' ORDER BY g.well_group_name,w.well_name,h.trajectory_kind""")
  arrays={}
  for r in rows:
   a=q(db,'SELECT '+','.join(FIELDS)+' FROM drilling_trajectory_station WHERE survey_version_id=%s ORDER BY md',[r['survey_version_id']]);arrays[str(r['survey_version_id'])]=np.array([[float(s[k]) for k in FIELDS] for s in a]);r['station_count']=len(a)
  targets=q(db,"SELECT t.* FROM drilling_target t JOIN drilling_well w USING(well_id) JOIN drilling_well_group g ON g.well_group_id=w.well_group_id JOIN drilling_block b USING(block_id) WHERE b.block_name='模拟区块R'")
  ae=q(db,"SELECT w.well_id,w.well_name,w.well_group_id,b.wellbore_id FROM drilling_well w JOIN drilling_well_group g USING(well_group_id) JOIN drilling_block bl USING(block_id) JOIN drilling_wellbore b USING(well_id) WHERE bl.block_name REGEXP '^模拟区块[A-E]$' AND w.well_name LIKE %s",['%绕障%'])
  print('R',len(rows),'AE removal',ae)
  np.savez_compressed(OUT/'current-trajectories.npz',**arrays)
  (OUT/'current.json').write_text(json.dumps(dict(config=config,wells=rows,targets=targets,ae_removal=ae),ensure_ascii=False,indent=2,default=str)+'\n')
 finally:db.rollback();db.close()
if __name__=='__main__':main()
