"""只读提取F/G当前Office交付件，缓存报告数值并准备正钻井再规划输入。"""
from pathlib import Path
from zipfile import ZipFile
from collections import Counter
import json,hashlib,sys
import numpy as np
import openpyxl
from lxml import etree as ET

SYSTEM=Path(__file__).resolve().parents[3]
DATASET=SYSTEM.parent/'构造模拟数据集'
OUTPUT=SYSTEM/'outputs/ag-design-report-20261211'
CACHE=OUTPUT/'current-fg'
N={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}

def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')

def tables(path):
    result=[]
    with ZipFile(path) as package,package.open('word/document.xml') as stream:
        for _,node in ET.iterparse(stream,events=('end',),tag='{'+N['w']+'}tbl'):
            result.append([[''.join(c.xpath('.//w:t/text()',namespaces=N)) for c in r.findall('w:tc',N)] for r in node.findall('w:tr',N)])
            node.clear()
            if len(result)==4:break
    return result

def track(rows):
    # Office列顺序MD/I/A/TVD/N/E，与系统MD/I/A/N/E/TVD之间显式换列。
    return np.array([[float(r[i]) for i in (0,1,2,4,5,3)] for r in rows if r and isinstance(r[0],(int,float)) or r and str(r[0]).replace('.','',1).isdigit()],float)

def main():
    all_records=[];manifest=[]
    for letter in 'FG':
        folder=CACHE/('模拟区块'+letter);folder.mkdir(parents=True,exist_ok=True)
        for doc in sorted((DATASET/'数据'/('模拟区块'+letter)).glob('*/*/设计文档.docx')):
            xlsx=doc.parent/'实钻轨迹.xlsx';paths=[doc]+([xlsx] if xlsx.exists() else [])
            hashes={str(p.relative_to(DATASET)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
            name=doc.parent.name;cache=folder/(name+'.json');numeric=folder/(name+'.npz')
            prior=json.loads(cache.read_text()) if cache.exists() else None
            if prior and prior.get('source_hashes')==hashes and numeric.exists():
                all_records.append(prior);manifest.extend(hashes.items());continue
            t=tables(doc);basic=dict(r[:2] for r in t[0][1:]);nodes=track(t[2][1:]);design=track(t[3][1:]);actual=np.empty((0,6))
            raw_state=basic.get('施工状态',basic.get('状态'))
            status={'已完成':'已钻井','已钻井':'已钻井','钻进中':'正钻井','正钻井':'正钻井','待钻':'设计井','设计井':'设计井'}[raw_state]
            if xlsx.exists():
                book=openpyxl.load_workbook(xlsx,data_only=True,read_only=True)
                sheet=book['实钻轨迹数据'];rr=[]
                for row in sheet.iter_rows(min_row=2,values_only=True):
                    if not isinstance(row[0],(int,float)):break
                    rr.append(row)
                actual=track(rr);book.close()
            targets=[]
            for row in t[1][1:]:
                targets.append(dict(id=row[0],north=float(row[1]),east=float(row[2]),tvd=float(row[3]),inclination=float(row[4]),azimuth=float(row[5]),shape_label=row[6],tolerance_label=row[7],constrained=row[0]!='T2'))
            for target in targets:
                distance=np.linalg.norm(design[:,3:6]-np.array([target[k] for k in ('north','east','tvd')]),axis=1)
                target['md']=float(design[np.argmin(distance),0])
            first=targets[0];subtype=basic.get('定向井子类型')
            if not subtype:subtype='水平井' if 88<=first['inclination']<=92 else '大斜度井' if 30<=first['inclination']<=60 else '斜度井' if 60<first['inclination']<=80 else '范围外（井斜%.3f°）'%first['inclination']
            record=dict(name=name,block='模拟区块'+letter,group=doc.parent.parent.name,status=status,subtype=subtype,
                segment_count=int(basic.get('设计段数',len(nodes)-1-(len(targets)>1))),targets=targets,nodes=nodes.tolist(),
                first_vertical_md=float(nodes[1,0]),source_hashes=hashes,current_actual_points=len(actual),raw_status=raw_state)
            # F/G原设计靶区保留原值，不套用A–E的新生成约束。
            legacy=json.loads((DATASET/'代码/区块FG构建/数值结果'/record['block']/(name+'.json')).read_text())
            shape=legacy['target']['shape'];record['plan']=dict(targets=[dict(first,shape=shape)])
            if shape['type']!='盒体':
                i,a=np.radians([first['inclination'],first['azimuth']]);shape['plane_normal']=[float(np.sin(i)*np.cos(a)),float(np.sin(i)*np.sin(a)),float(np.cos(i))]
            np.savez_compressed(numeric,design=design,actual=actual)
            save(cache,record);all_records.append(record);manifest.extend(hashes.items())
            print('读取当前Office',name,status,len(actual),flush=True)
        block_records=[r for r in all_records if r['block']=='模拟区块'+letter]
        save(folder/'井数据清单.json',block_records)
    save(OUTPUT/'FG当前来源清单.json',dict(files=[dict(path=p,sha256=h) for p,h in manifest],states=dict(Counter(r['status'] for r in all_records)),wells=len(all_records)))
    print('F/G当前文件读取完成',len(all_records),dict(Counter(r['status'] for r in all_records)),flush=True)

if __name__=='__main__':main()
