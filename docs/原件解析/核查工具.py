"""只读调用现有解析器；只在本目录生成说明和证据，不连接数据库。"""
from __future__ import annotations
import argparse, hashlib, json, math, os, re, sys, time
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[2]
DOCS=Path(__file__).resolve().parent
EVIDENCE=DOCS/'逐文件核查证据'
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT/'algorithm-server'))

def dump(path,value):
    def safe(x):
        if isinstance(x,float) and not math.isfinite(x):return str(x)
        if isinstance(x,dict):return {str(k):safe(v) for k,v in x.items()}
        if isinstance(x,(list,tuple)):return [safe(v) for v in x]
        return x
    path.write_text(json.dumps(safe(value),ensure_ascii=False,indent=2,default=str),encoding='utf-8')

def inputs():
    records=[]
    for doc in sorted(DOCS.glob('[0-9][0-9]_*.md')):
        if int(doc.name[:2])>21:continue
        text=doc.read_text(encoding='utf-8')
        match=re.search(r'^\| 原件路径 \| (.*?) \|$',text,re.M)
        if not match:
            match=re.search(r'<!-- source-path: (.*?) -->',text)
        if not match:raise RuntimeError('缺少原件路径 '+doc.name)
        path=Path(match[1]);assert path.is_file(),path
        records.append({'number':int(doc.name[:2]),'report':doc.name,'source':str(path)})
    assert len(records)==21,len(records)
    return records

def extract():
    from app.adapters.source_documents import inspect_document,clean_rows
    from app.adapters.document_structure import inspect_structure
    records=inputs();EVIDENCE.mkdir(exist_ok=True)
    dump(EVIDENCE/'输入清单.json',records)
    for entry in records:
        number=entry['number'];source=Path(entry['source']);out=EVIDENCE/f'{number:02d}';out.mkdir(exist_ok=True)
        started=time.perf_counter();data=source.read_bytes();before=hashlib.sha256(data).hexdigest()
        print(f'{number:02d}/21 开始 {source.name}',flush=True)
        result=inspect_document(source)
        elapsed=time.perf_counter()-started
        dump(out/'当前解析器完整输出.json',result)
        # 单独再次抽取原始结构，不执行CASING业务过滤，用于核对主动排除与真正漏解析。
        stage=time.perf_counter()
        raw,native=inspect_structure(data,source.name,kind=result.get('engineering',{}).get('trajectory_kind') or 'ACTUAL')
        dump(out/'未清洗原文结构.json',raw)
        independent=[]
        if data.startswith(b'%PDF'):
            import pymupdf
            reader=pymupdf.open(source)
            for pi,page in enumerate(reader,1):
                text=page.get_text('text',sort=True) or ''
                independent.append({'page':pi,'text':text})
            reader.close()
            dump(out/'独立PDF逐页原文.json',independent)
        source_md=['# 未清洗原文及表格','',f'原件：{source.name}。下列定位来自现有读取器；PDF另有独立读取结果用于核对。',
                   '此Markdown仅为可读排版，移除行尾空白并统一换行；精确单元格及原换行保存在同目录“未清洗原文结构.json”中。','']
        for b in raw.get('blocks',[]):
            source_md += [f"## {b['locator']} {b.get('title','')}",'']
            if b.get('rows'):
                source_md+=['```text']+[' | '.join(str(v).replace('\n',' / ') for v in row) for row in b['rows']]+['```','']
            if b.get('text'):source_md+=['```text',b['text'],'```','']
            if b.get('records'):source_md+=['```json',json.dumps(b['records'],ensure_ascii=False,indent=2),'```','']
            if b['type'] in ('FIGURE','CHART'):source_md+=[f"原图/图表，定位 {b['locator']}，不将像素当结构化业务值。",'']
        rendered='\n'.join(line.rstrip() for line in '\n'.join(source_md).splitlines()).rstrip()+'\n'
        (out/'逐块原文.md').write_text(rendered,encoding='utf-8')
        cleaned=[]
        for t in result.get('trajectories',[]):
            rows,issues=clean_rows(t['rows'])
            cleaned.append({'locator':t['locator'],'kind':t['kind'],'label':t['label'],'mapping':t['mapping'],
                            'headers':t['headers'],'reference':t.get('reference',{}),'rows':rows,'issues':issues,
                            'before_count':len(t['rows']),'after_count':len(rows)})
        dump(out/'轨迹清洗结果.json',cleaned)
        meta={'source':str(source),'sha256':before,'source_bytes':len(data),'report':entry['report'],'number':number,
              'executed_at':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),'parse_seconds':elapsed,
              'independent_structure_seconds':time.perf_counter()-stage,
              'source_sha256_after':hashlib.sha256(source.read_bytes()).hexdigest(),
              'parser_version':result.get('document',{}).get('parser_version'),'format':result.get('format'),
              'status':result.get('status'),'python':sys.version.split()[0]}
        assert meta['source_sha256_after']==before
        dump(out/'本次运行.json',meta)
        basic=result.get('metadata',{}).get('engineering_tables',{})
        print(f"{number:02d}/21 {result.get('status')} {elapsed:.3f}s 基础{len(basic.get('basic',{}))} 靶区{len(basic.get('targets',[]))} 节点{len(basic.get('design_nodes',[]))} 详细{len(basic.get('design_details',[]))} 实测{len(basic.get('survey',[]))} 入靶{len(basic.get('target_points',[]))} 轨迹{[len(t['rows']) for t in result.get('trajectories',[])]}",flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['extract']);args=parser.parse_args()
    if args.action=='extract':extract()
