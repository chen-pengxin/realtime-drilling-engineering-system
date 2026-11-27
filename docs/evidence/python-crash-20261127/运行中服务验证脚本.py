import concurrent.futures,datetime,json,time,urllib.request,statistics
from pathlib import Path
root=Path.cwd();folder=root/'docs/evidence/python-crash-20261127'
reports=Path.home()/'Library/Logs/DiagnosticReports'
state=json.loads((root/'.local-runtime/services.json').read_text());pid=state['algorithm']['pid']
before={p.name for p in reports.glob('Python*.ips')};started=time.monotonic()
def health(_=None):
 t=time.monotonic()
 with urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=5) as response:data=json.load(response)
 assert data['status']=='UP' and data['memory_metric_source']=='PROCESS_RSS_PSUTIL',data
 return {'elapsed_seconds':time.monotonic()-t,'rss_bytes':data['process_rss_bytes'],'uptime_seconds':data['uptime_seconds']}
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:burst=list(pool.map(health,range(200)))
samples=[health()];resources=[]
for _ in range(3):
 with urllib.request.urlopen('http://127.0.0.1:8000/api/algorithm/resources',timeout=10) as response:r=json.load(response)
 resources.append({'http_status':response.status,'keys':list(r)})
while time.monotonic()-started<125:
 time.sleep(5);samples.append(health())
after_state=json.loads((root/'.local-runtime/services.json').read_text());new_reports=[]
for name in sorted({p.name for p in reports.glob('Python*.ips')}-before):
 s=(reports/name).read_text();decoder=json.JSONDecoder();_,n=decoder.raw_decode(s);d,_=decoder.raw_decode(s[n:].lstrip())
 new_reports.append({'report':name,'pid':d.get('pid'),'parent_pid':d.get('parentPid'),'capture_time':d.get('captureTime')})
latencies=sorted(x['elapsed_seconds'] for x in burst)
result={'project':'realtime-drilling-engineering-system','completed_at':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),'algorithm_pid':pid,'same_algorithm_pid':pid==after_state['algorithm']['pid'],'duration_seconds':time.monotonic()-started,'burst_health_requests':len(burst),'burst_concurrency':8,'health_p95_seconds':latencies[int(.95*(len(latencies)-1))],'periodic_health_samples':len(samples),'memory_metric_source':'PROCESS_RSS_PSUTIL','first_uptime_seconds':samples[0]['uptime_seconds'],'last_uptime_seconds':samples[-1]['uptime_seconds'],'resource_requests':resources,'new_python_crash_reports':new_reports,'scope':'Live local read-only health/resource checks over two 60-second sampler periods; not a 72h stability guarantee.'}
(folder/'运行中服务验证.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
assert result['same_algorithm_pid']
assert not [r for r in new_reports if r['parent_pid']==pid],new_reports
print(json.dumps(result,ensure_ascii=False))
