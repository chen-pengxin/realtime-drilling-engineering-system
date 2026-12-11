#!/usr/bin/env python3
"""Extract existing HAR evidence for WPS. Never sends or repeats HTTP requests."""
import argparse
import base64
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIELDS = ('序号','方法','完整URL','HTTP状态码','请求开始时间','HTTP总耗时ms','请求文件','响应文件','响应是否保留','查询参数','业务编号')
IDENTIFIERS = {'task_id','plan_id','survey_version_id','wellbore_id','connector_id','alarm_id','notification_id','run_id','source_id','extraction_id','reference_survey_version_id','neighbor_survey_version_id'}

def local_path(value):
    path=Path(value).expanduser().resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError('证据文件与输出目录必须在realtime-drilling-engineering-system项目内')
    return path

def find_ids(value):
    found=set()
    def walk(obj):
        if isinstance(obj,dict):
            for key,item in obj.items():
                if key in IDENTIFIERS and isinstance(item,(str,int)):found.add(f'{key}={item}')
                if isinstance(item,(dict,list)):walk(item)
        elif isinstance(obj,list):
            for item in obj:walk(item)
    walk(value)
    return '; '.join(sorted(found))

def extract(har_path,out,url_contains='',method=''):
    har_path=local_path(har_path);out=local_path(out)
    data=json.loads(har_path.read_text(encoding='utf-8-sig'))
    entries=data.get('log',{}).get('entries')
    if not isinstance(entries,list):raise ValueError('不是HAR：缺少log.entries数组')
    if out.exists():raise ValueError('输出目录已存在；请另选新目录，禁止覆盖原证据')
    out.mkdir(parents=True)
    rows=[]
    for index,entry in enumerate(entries,1):
        req=entry.get('request',{});resp=entry.get('response',{})
        if url_contains not in req.get('url','') or method and req.get('method','').upper()!=method.upper():continue
        record={'序号':index,'方法':req.get('method'),'完整URL':req.get('url'),'HTTP状态码':resp.get('status'),
                '请求开始时间':entry.get('startedDateTime'),'HTTP总耗时ms':entry.get('time'),
                '请求文件':'','响应文件':'','响应是否保留':'未保留','查询参数':json.dumps(req.get('queryString',[]),ensure_ascii=False),'业务编号':''}
        ids=[]
        for name,content in [('request',req.get('postData',{})),('response',resp.get('content',{}))]:
            raw=content.get('text')
            if raw is None:
                if name=='request' and content.get('params'):
                    raw=json.dumps(content['params'],ensure_ascii=False,indent=2)
                else:continue
            if content.get('encoding')=='base64':
                try:raw=base64.b64decode(raw,validate=True).decode('utf-8')
                except (ValueError,UnicodeError):
                    if name=='response':record['响应是否保留']='二进制或无法解码；保留原HAR'
                    continue
            suffix='.txt'
            try:
                value=json.loads(raw);ids.append(find_ids(value));suffix='.json'
            except (ValueError,TypeError):pass
            filename=f'{index:04d}-{name}{suffix}'
            (out/filename).write_text(raw,encoding='utf-8')
            record['请求文件' if name=='request' else '响应文件']=filename
            if name=='response':record['响应是否保留']='已保留' if raw else '空正文'
        record['业务编号']='; '.join(x for x in ids if x)
        rows.append(record)
    with (out/'index.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=FIELDS);writer.writeheader();writer.writerows(rows)
    (out/'说明.txt').write_text('本目录只从现有HAR提取，未发送网络请求。序号从1开始，对应原HAR log.entries[序号-1]。完整URL/状态/输入/响应/开始时间/HTTP耗时按同一条目关联。缺失响应不会补造；HTTP耗时不等于计算耗时。原HAR与截图仍须保留。HAR请先按指南脱敏，本工具不改变原文。\n',encoding='utf-8')
    return {'entries_in_har':len(entries),'matched':len(rows),'index':str(out/'index.csv')}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--har',required=True);parser.add_argument('--out',required=True)
    parser.add_argument('--url-contains',default='');parser.add_argument('--method',default='')
    args=parser.parse_args()
    try:print(json.dumps(extract(args.har,args.out,args.url_contains,args.method),ensure_ascii=False))
    except (ValueError,OSError,KeyError) as exc:parser.exit(2,str(exc)+'\n')

if __name__=='__main__':main()
