#!/usr/bin/env python3
"""按旧A–E测点几何精确识别扫描缓存，排除所有保留轨迹后物理删除。"""
from pathlib import Path
import argparse,csv,io,json,re,subprocess,sqlite3,hashlib,time
import numpy as np
import orjson
from scipy.spatial import cKDTree
from purge_simulated_datasets import connect

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT.parent/'构造模拟数据集'
REPORT=ROOT/'docs/verification/ae-scan-cache-cleanup-20261211.json'

def old_points():
    paths=subprocess.check_output(['git','ls-tree','-rz','--name-only','c04d4e0','代码'],cwd=SOURCE).decode().split('\0')
    parts=[]
    for path in paths:
        if not path.endswith('.csv') or not re.search(r'模拟区块[A-E]-',path):continue
        raw=subprocess.check_output(['git','show','c04d4e0:'+path],cwd=SOURCE).decode('utf-8-sig')
        reader=csv.reader(io.StringIO(raw));header=next(reader)
        def col(key):return next(i for i,s in enumerate(header) if s.startswith(key))
        try:ids=[col(k) for k in ('MD','北坐标','东坐标','TVD')]
        except StopIteration:continue
        points=[]
        for row in reader:
            try:points.append([float(row[i]) for i in ids])
            except (ValueError,IndexError):continue
        if points:parts.append(np.array(points))
    assert parts,'没有可核验的旧A–E数值来源'
    return np.vstack(parts),len(parts)

def protected_points():
    db,_,_=connect();values=[]
    with db.cursor() as cursor:
        cursor.execute('SELECT md,north,east,tvd FROM drilling_trajectory_station ORDER BY station_id')
        while True:
            rows=cursor.fetchmany(10000)
            if not rows:break
            values.append(np.array([[r[k] for k in ('md','north','east','tvd')] for r in rows],float))
    db.rollback();db.close();assert values
    return np.vstack(values)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--execute',action='store_true');args=parser.parse_args()
    old,sources=old_points();protected=protected_points();oldtree=cKDTree(old);safe=cKDTree(protected)
    print('几何索引',sources,len(old),'保留测点',len(protected),flush=True)
    path=ROOT/'algorithm-server/data/native_scan_cache.sqlite3';db=sqlite3.connect(path,timeout=30)
    db.execute('PRAGMA busy_timeout=30000');candidates={};totals={};proofs={};protected_matches={}
    for table in ('scan_block','scan_block_summary'):
        counts=0;keys=[];verified=0;samples=[]
        pairs=[('reference_md','reference_point'),('sf_reference_md','sf_reference_point'),('neighbor_md','neighbor_point'),('sf_neighbor_md','sf_neighbor_point')]
        if table=='scan_block_summary':pairs[0]=('md','reference_point')
        paths=','.join("'$."+key+"'" for md,p in pairs for key in (md,p+'[0]',p+'[1]',p+'[2]'))
        # 多路径json_extract只解析一次大payload，避免16次重复解析完整剖面。
        last_rowid=0
        while True:
            cursor=db.execute('SELECT rowid,cache_key,json_extract(payload,'+paths+') FROM '+table+' WHERE rowid>? ORDER BY rowid LIMIT 2000',(last_rowid,))
            rows=cursor.fetchall();cursor.close()
            if not rows:break
            last_rowid=rows[-1][0]
            values=np.array([[float(x) if x is not None else 1e20 for x in orjson.loads(r[2])] for r in rows]).reshape(-1,4,4)
            a=oldtree.query(values.reshape(-1,4),distance_upper_bound=.001001)[0].reshape(-1,4)
            b=safe.query(values.reshape(-1,4),distance_upper_bound=.010001)[0].reshape(-1,4)
            # 数值来源四维MD/N/E/TVD匹配至1mm，且与任何保留轨迹测点相距超过1cm。
            mask=np.any((a<=.001)&(b>.01),axis=1);keep=np.any(b<=.001,axis=1)
            keys.extend(r[1] for r,flag in zip(rows,mask) if flag);verified+=int(np.sum(keep&~mask));counts+=len(rows)
            if len(samples)<20:
                for row,flag,av,bv in zip(rows,mask,a,b):
                    if flag and len(samples)<20:samples.append(dict(cache_key=row[1],old_distance=float(av.min()),protected_distance_lower_bound_m=.01))
            if counts%100000==0:print('缓存识别',table,counts,'旧A–E',len(keys),flush=True)
        candidates[table]=keys;totals[table]=counts;proofs[table]=samples;protected_matches[table]=verified
    report=dict(scope='旧A–E扫描缓存；F/G和其他保留轨迹不纳入删除',source_csv_count=sources,old_point_count=len(old),protected_point_count=len(protected),
        before_counts=totals,candidate_counts={k:len(v) for k,v in candidates.items()},protected_matches_retained=protected_matches,proof_samples=proofs,executed=False,
        identity_limit='无旧A–E精确几何证据的哈希缓存保持原样。')
    REPORT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    if args.execute:
        db.execute('PRAGMA secure_delete=ON');assert db.execute('PRAGMA secure_delete').fetchone()[0]==1
        for table,keys in candidates.items():
            for start in range(0,len(keys),1000):
                db.executemany('DELETE FROM '+table+' WHERE cache_key=?',[(key,) for key in keys[start:start+1000]])
                db.commit();db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
                if start%50000==0:print('安全删除缓存',table,start,len(keys),flush=True)
        report.update(executed=True,secure_delete=True,after_counts={table:db.execute('SELECT COUNT(*) FROM '+table).fetchone()[0] for table in candidates})
        REPORT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    db.close();print('扫描缓存核验完成',report['candidate_counts'],'执行',args.execute,flush=True)

if __name__=='__main__':main()
