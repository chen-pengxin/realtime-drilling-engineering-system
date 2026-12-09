"""Short live-update RSS probe; deliberately does not extrapolate a 24-hour rate."""
import argparse,copy,csv,hashlib,json,time
from pathlib import Path
import httpx,psutil

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True);parser.add_argument('--pid',type=int,required=True)
    parser.add_argument('--url',default='http://127.0.0.1:18000');parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--warmup',type=int,default=15);parser.add_argument('--samples',type=int,default=30)
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    request=json.loads(args.input.read_text());request['profile_mode']='blocks';process=psutil.Process(args.pid)
    for item in request['neighbors']:item['geometry_key']=hashlib.sha256(json.dumps(item,sort_keys=True).encode()).hexdigest()
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
    from app.shared.trajectory.min_curvature import compute_minimum_curvature
    records=[];started=time.perf_counter()
    with httpx.Client(base_url=args.url,trust_env=False,timeout=180) as client:
        for i in range(args.warmup+args.samples):
            if i:
                last=request['reference']['stations'][-1];next_point=dict(last,md=last['md']+1)
                result=compute_minimum_curvature([last,next_point],tuple(last[k] for k in ('north','east','tvd')))
                request['reference']['stations'].append(result[-1].to_dict())
                request['incremental_from_md']=last['md'];request['incremental_to_md']=next_point['md']
            call=time.perf_counter();response=client.post('/api/algorithm/anti-collision/network-scan',json=request);response.raise_for_status();body=response.json()
            assert body['status']=='COMPLETED' and body['scanned_pair_count']==len(request['neighbors'])
            request['known_profile_blocks']=[b['key'] for pair in body['results'] for b in pair['profile_blocks']]
            for item in request['neighbors']:item.pop('stations',None)
            record=dict(iteration=i+1,phase='warmup' if i<args.warmup else 'measured',elapsed_seconds=time.perf_counter()-started,http_seconds=time.perf_counter()-call,rss_bytes=process.memory_info().rss,neighbor_count=body['neighbor_count'],scanned_pairs=body['scanned_pair_count'],reused_blocks=body['incremental']['reused_blocks'],recomputed_blocks=body['incremental']['recomputed_blocks'])
            records.append(record)
            if i%10==0:print(record,flush=True)
    with (args.output/'memory-samples.csv').open('w',newline='',encoding='utf-8-sig') as stream:
        writer=csv.DictWriter(stream,fieldnames=records[0],lineterminator="\n");writer.writeheader();writer.writerows(records)
    measured=records[args.warmup:];baseline=measured[0]['rss_bytes'];peak=max(r['rss_bytes'] for r in measured)
    summary=dict(samples=args.samples,warmup=args.warmup,duration_seconds=records[-1]['elapsed_seconds'],baseline_rss_bytes=baseline,final_rss_bytes=measured[-1]['rss_bytes'],peak_rss_bytes=peak,final_growth_percent=(measured[-1]['rss_bytes']/baseline-1)*100,peak_growth_percent=(peak/baseline-1)*100,observation='SHORT_STRESS_ONLY',observed_24_hours=False,extrapolated_24h_growth_percent=None)
    (args.output/'memory-summary.txt').write_text(json.dumps(summary,ensure_ascii=False,indent=2));print(summary)

if __name__=='__main__':main()
