"""Reproducible synthetic 50-neighbor performance probe (not an i5 certification)."""
import argparse,json,os,platform,tempfile,time
from pathlib import Path
import numpy as np
from app.shared.trajectory.min_curvature import compute_minimum_curvature
from app.tasks.anticollision.evaluation import scan_network,ErrorModelConfig
p=argparse.ArgumentParser();p.add_argument('--output',required=True);a=p.parse_args()
root=Path(tempfile.mkdtemp(prefix='rdes-scan-'));os.environ['DRILLING_SCAN_CACHE']=str(root/'scan.sqlite3')
ref=compute_minimum_curvature([(md,min(md/40,40),30+md/300) for md in range(0,1201,30)])
neighbors=[(i+2,i+20,compute_minimum_curvature([(r.md,r.inclination,r.azimuth) for r in ref],origin=(8+(i%10)*2,(i//10-2)*3,0))) for i in range(50)]
model=ErrorModelConfig(radius_method='auto',model_version='iscwsa_rev0')
results=[]
for label,reference,others,increment in [('单邻井冷扫描',ref,neighbors[:1],None),('50邻井冷扫描',ref,neighbors,None),('50邻井热扫描',ref,neighbors,None),('50邻井新增测点',compute_minimum_curvature([(r.md,r.inclination,r.azimuth) for r in ref]+[(1210,30,34)]),neighbors,1200)]:
 t=time.perf_counter();r=scan_network(reference,others,step=1,error_model=model,incremental_from_md=increment);elapsed=time.perf_counter()-t
 results.append({'case':label,'seconds':elapsed,'neighbor_count':len(others),'status':r['status'],'scanned':r['scanned_pair_count'],'screened':r['screened_pair_count'],'incremental':r['incremental'],'failed_pairs':r['failed_pairs']})
 print(label,round(elapsed,3),'s',flush=True)
Path(a.output).write_text(json.dumps({'host':platform.platform(),'processor':platform.processor(),'fixture':'合成测点，MD 0～1200 m，30 m 原始采样，1 m 扫描；50口相近邻井全部进入详细扫描','results':results},ensure_ascii=False,indent=2))
