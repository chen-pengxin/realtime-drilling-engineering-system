"""Check the unified draw.io artifacts and preservation of the earlier deliverables."""
from pathlib import Path
from xml.etree import ElementTree as ET
from urllib.parse import unquote
import hashlib, json, re

ROOT=Path(__file__).resolve().parents[2]
DOCS=ROOT/'docs'
E=DOCS/'evidence/20261205-system-overview'
D=DOCS/'diagrams/system-overview-20261205'
text=(DOCS/'系统完整自动处理流程与时序.md').read_text()
original=json.loads((E/'original-files-before.json').read_text())
changed=[p for p,h in original.items() if hashlib.sha256((ROOT/p).read_bytes()).hexdigest()!=h]
geometry=json.loads((E/'rendered-geometry.json').read_text())
checks={'originalFilesUnchanged':not changed,'exactlyTwoEmbeddedImages':len(re.findall(r'!\[',text))==2}
report={'project':'realtime-drilling-engineering-system','implementationBaseline':'61476d5','configurationVersion':23,'originalFilesChecked':len(original),'changedOriginalFiles':changed,'checks':checks,'diagrams':{}}
for name in ['system-complete-flow','system-complete-sequence']:
    root=ET.parse(D/(name+'.drawio')).getroot()
    pages=root.findall('diagram')
    cells=geometry[name]['cells']
    segments=[]
    for c in cells:
        if not c.get('edge'):continue
        pts=c.get('points') or []
        for a,b in zip(pts,pts[1:]):
            if a and b:segments.append({'id':c['id'],'source':c.get('source'),'target':c.get('target'),'a':a,'b':b})
    diagonal=[s['id'] for s in segments if abs(s['a']['x']-s['b']['x'])>.2 and abs(s['a']['y']-s['b']['y'])>.2]
    hidden=[]
    for c in cells:
        if not c.get('edge') or not c['id'].startswith('m') or not c.get('textBounds') or not c.get('text'):continue
        t=c['textBounds']
        if any(p and t['x']<=p['x']<=t['x']+t['w'] and t['y']<=p['y']<=t['y']+t['h'] for p in c.get('points',[])):hidden.append(c['id'])
    result={'pages':len(pages),'diagonalSegments':diagonal,'labelsCoveringMessageEndpoints':hidden}
    checks[name+'SinglePage']=len(pages)==1
    checks[name+'Orthogonal']=not diagonal
    checks[name+'VisibleMessageEndpoints']=not hidden
    if name.endswith('flow'):
        verts=[c for c in cells if not c.get('edge') and c['id'] not in ['title','legend']]
        crossings=[];overlaps=[]
        for s in segments:
            a,b=s['a'],s['b'];vertical=abs(a['x']-b['x'])<.2
            for v in verts:
                if v['id'] in [s['source'],s['target']]:continue
                if vertical:
                    cross=v['x']+2<a['x']<v['x']+v['w']-2 and max(min(a['y'],b['y']),v['y']+2)<min(max(a['y'],b['y']),v['y']+v['h']-2)
                else:
                    cross=v['y']+2<a['y']<v['y']+v['h']-2 and max(min(a['x'],b['x']),v['x']+2)<min(max(a['x'],b['x']),v['x']+v['w']-2)
                if cross:crossings.append({'edge':s['id'],'node':v['id']})
        for i,a in enumerate(segments):
            for b in segments[i+1:]:
                if a['id']==b['id']:continue
                av=abs(a['a']['x']-a['b']['x'])<.2;bv=abs(b['a']['x']-b['b']['x'])<.2
                if av!=bv:continue
                fixed='x' if av else 'y';axis='y' if av else 'x'
                if abs(a['a'][fixed]-b['a'][fixed])>.2:continue
                aa=[a['a'][axis],a['b'][axis]];bb=[b['a'][axis],b['b'][axis]]
                length=min(max(aa),max(bb))-max(min(aa),min(bb))
                if length>8:overlaps.append({'a':a['id'],'b':b['id'],'length':length,'opposite':(aa[1]-aa[0])*(bb[1]-bb[0])<0})
        graph={v['id']:set() for v in verts}
        for c in cells:
            if c.get('source') in graph and c.get('target') in graph:
                graph[c['source']].add(c['target']);graph[c['target']].add(c['source'])
        seen=set();stack=['start']
        while stack:
            v=stack.pop()
            if v not in seen:seen.add(v);stack.extend(graph[v]-seen)
        result.update({'processingNodes':len(verts),'edges':sum(bool(c.get('edge')) for c in cells),'disconnectedNodes':sorted(set(graph)-seen),'crossedNodes':crossings,'collinearOverlaps':overlaps})
        checks['flowConnected']=len(seen)==len(graph)
        checks['flowNoNodeCrossings']=not crossings
        checks['flowNoCollinearOverlaps']=not overlaps
    report['diagrams'][name]=result
links=re.findall(r'\]\(([^)]+)\)',text)
missing=[]
for link in links:
    if '://' in link or link.startswith('#'):continue
    path=(DOCS/unquote(link.split('#')[0])).resolve()
    if path==E/'validation.json':continue
    if not path.exists():missing.append(link)
checks['localLinksExist']=not missing
report['missingLocalLinks']=missing
config=json.loads((DOCS/'evidence/20261205-automation/effective-configuration.json').read_text())['configuration']
leaves=[]
def flatten(value,prefix=''):
    if isinstance(value,dict) and value:
        for k,v in value.items():flatten(v,prefix+'.'+k if prefix else k)
    elif isinstance(value,list) and value and all(isinstance(v,dict) for v in value):
        for i,v in enumerate(value):flatten(v,prefix+'['+str(i)+']')
    else:leaves.append(prefix)
flatten(config)
absent=[k for k in leaves if '| `'+k+'` |' not in text]
checks['completeConfigurationSnapshot']=not absent
report['configurationLeaves']=len(leaves)
report['missingConfigurationPaths']=absent
browser=json.loads((E/'browser-check.json').read_text())
checks['browserHasTwoLoadedImages']=len(browser['images'])==2 and all(i['complete'] and i['width']>0 for i in browser['images'])
checks['browserNoPageErrors']=not browser['errors']
checks['browserAllLinksReachable']=all(r['status']<400 for r in browser['links'])
report['browser']={'tables':browser['tables'],'badLinks':[r for r in browser['links'] if r['status']>=400]}
report['passed']=all(checks.values())
(E/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(report,ensure_ascii=False,indent=2))
