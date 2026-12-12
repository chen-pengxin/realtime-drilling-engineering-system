"""Export accepted obstacle candidates into the retained two-document layout."""
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from verify_ae_obstacle_paper import tangents

STAGE=ROOT/'outputs/obstacle-redesign-20261212'
PACKAGE=ROOT/'outputs/ae-replacement-20261211'


def main():
    (STAGE/'previews').mkdir(parents=True,exist_ok=True)
    acceptance=json.loads((STAGE/'joint-acceptance.json').read_text())
    assert acceptance['passed'] and len(acceptance['wells'])==10
    manifests={w['well']:w for b in 'ABCDE' for w in json.loads((PACKAGE/'文件清单'/(b+'.json')).read_text())['wells']}
    exported=[]
    for record in acceptance['wells']:
        name=record['well'];plain=name.removesuffix('-绕障')
        source=json.loads(gzip.decompress((PACKAGE/'表格输入'/(plain+'.json.gz')).read_bytes()))
        a=np.load(STAGE/'forward'/(name+'.npz'))['actual']
        data=deepcopy(source);original=source['sheets'][1]['rows'];tail=original[source['actual_count']+1:]
        t=tangents(a);beta=np.arctan2(np.linalg.norm(np.cross(t[:-1],t[1:]),axis=1),np.einsum('ij,ij->i',t[:-1],t[1:]))
        dls=np.r_[0.,np.rad2deg(beta)*30/np.diff(a[:,0])]
        horizontal=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(a[:,3:5],axis=0),axis=1))]
        dn,de=(a[:,3:5]-a[0,3:5]).T;closure=np.hypot(dn,de);azimuth=np.rad2deg(np.arctan2(de,dn))%360
        rows=[]
        for i,row in enumerate(a):
            remark=''
            if i==0:remark='第1段起点'
            if abs(row[0]-record['safety_start_md'])<1e-6:remark='绕障判别安全段起点'
            if i==len(a)-1:remark='当前测点；安全段后首次d1<20m'
            md,inc,azi,n,e,tvd=row
            rows.append([float(v) for v in [md,inc,azi,tvd,n,e,closure[i],azimuth[i],horizontal[i],dls[i]]]+[remark])
        data['actual_count']=len(a);data['target_title_row']=len(a)+3;data['target_header_row']=len(a)+4
        data['sheets'][1]['rows']=[original[0]]+rows+tail
        # Preserve the original basic and target sheets/fields, change only the survey edition.
        for row in data['sheets'][0]['rows']:
            if row[0]=='实钻测斜版次':row[1]='V2'
        group=source['sheets'][0]['rows'][2][1];block=source['block']
        folder=STAGE/'模拟数据集'/block/group/plain;folder.mkdir(parents=True,exist_ok=True)
        target=folder/'实钻轨迹.xlsx';data['output']=str(target)
        payload=STAGE/'表格输入'/(plain+'.json.gz');payload.parent.mkdir(parents=True,exist_ok=True)
        payload.write_bytes(gzip.compress(json.dumps(data,ensure_ascii=False,allow_nan=False).encode()))
        design_source=Path(manifests[plain]['docx']);design_target=folder/design_source.name
        shutil.copy2(design_source,design_target)
        exported.append({'well':name,'payload':str(payload),'xlsx':str(target),'docx':str(design_target),
                         'design_sha256':hashlib.sha256(design_target.read_bytes()).hexdigest(),
                         'actual_count':len(a),'design_geometry_changed':False,'original_xlsx':manifests[plain]['xlsx'],
                         'xlsx_sha256':None})
    (STAGE/'export-manifest.json').write_text(json.dumps(exported,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':main()
