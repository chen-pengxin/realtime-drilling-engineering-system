"""Render the single-well flow as an editable draw.io diagram and a standalone SVG."""
from pathlib import Path
from xml.etree.ElementTree import Element, SubElement, ElementTree, indent
from html import escape

out = Path(__file__).resolve().parents[1] / 'diagrams' / 'single-well-control-flow'
W, H = 1460, 2625
svg = Element('svg', xmlns='http://www.w3.org/2000/svg', width=str(W), height=str(H), viewBox=f'0 0 {W} {H}', role='img')
SubElement(svg, 'title').text = '单井井眼轨迹控制流程'
SubElement(svg, 'desc').text = '从输入、预测和防碰评价，经按需再规划和下步控制，至现场复核、测斜反馈和完井输出。'
style = SubElement(svg, 'style')
style.text = 'text{font-family:"PingFang SC","Noto Sans CJK SC","Microsoft YaHei",sans-serif;fill:#142b43} .muted{fill:#4c657d}'
arrow = SubElement(SubElement(svg, 'defs'), 'marker', id='arr', viewBox='0 0 10 10', refX='9', refY='5', markerWidth='6', markerHeight='6', orient='auto')
SubElement(arrow, 'path', d='M0 0L10 5L0 10Z', fill='#47657f')
SubElement(svg, 'rect', width=str(W), height=str(H), fill='#ffffff')
mx = Element('mxfile', host='app.diagrams.net', type='device')
model = SubElement(SubElement(mx, 'diagram', name='单井井眼轨迹控制流程', id='single-well'), 'mxGraphModel', page='1', pageWidth=str(W), pageHeight=str(H), grid='1', gridSize='10')
root = SubElement(model, 'root')
SubElement(root, 'mxCell', id='0'); SubElement(root, 'mxCell', id='1', parent='0')


def geom(cell, **values):
    return SubElement(cell, 'mxGeometry', {**{k: str(v) for k, v in values.items()}, 'as': 'geometry'})


def text(parent, x, y, value, size=17, weight=400, align='middle', muted=False):
    attrs = {'x': str(x), 'y': str(y), 'font-size': str(size), 'font-weight': str(weight), 'text-anchor': align}
    if muted:
        attrs['class'] = 'muted'
    SubElement(parent, 'text', attrs).text = value


def caption(key, x, y, value, size=17, weight=400, muted=False):
    text(svg, x, y, value, size, weight, 'start', muted)
    cell = SubElement(root, 'mxCell', id=key, parent='1', vertex='1', value=value,
                      style=f'text;html=0;align=left;strokeColor=none;fillColor=none;fontSize={size};fontColor=#142b43;fontStyle={int(weight>500)};')
    geom(cell, x=x, y=y-size, width=W-x-34, height=size+6)


caption('title', 48, 62, '单井井眼轨迹控制流程', 36, 700)
caption('subtitle', 50, 100, '实测输入 → 预测与防碰 → 按需再规划 → 下步控制 → 现场复核与测斜反馈', 19, muted=True)
caption('legend', 50, 133, '圆角框：始末　平行四边形：输入／输出　矩形：处理　菱形：判断　虚线：测斜反馈或工程复核', 16, muted=True)

for i, (y, h, label) in enumerate([
    (157, 451, '01　数据接入与质量校验'), (620, 536, '02　轨迹预测、防碰与偏差评价'),
    (1168, 553, '03　触发判断、方案求解与发布'), (1733, 812, '04　下步控制、现场复核与完井'),
]):
    SubElement(svg, 'rect', x='34', y=str(y), width='1392', height=str(h), rx='14', fill='#f4f8fc' if i%2==0 else '#f7fbfa')
    band = SubElement(root, 'mxCell', id=f'band{i}', parent='1', vertex='1', value='', style=f'rounded=1;arcSize=4;strokeColor=none;fillColor={"#f4f8fc" if i%2==0 else "#f7fbfa"};')
    geom(band, x=34, y=y, width=1392, height=h)
    caption(f'bandLabel{i}', 58, y+33, label, 19, 700)

# (ID, centre X, top Y, width, height, shape, lines)
nodes = [
 ('start',730,198,290,44,'end',('开始：建立单井施工任务',)),
 ('input',730,264,660,94,'io',('接入单井与邻井工程数据','本井：井眼／在钻状态、设计与靶点、实钻测斜、坐标与工具参数','邻井：已确认关系、有效轨迹、误差模型及井径')),
 ('valid',730,380,626,112,'decision',('来源已确认、质量 READY？','测深／姿态有效且坐标基准可统一？')),
 ('repair',1260,393,300,86,'note',('等待补齐或校正资料','缺来源、基准或有效轨迹时暂停')),
 ('version',730,515,600,74,'process',('最小曲率归算并封存工程输入','发布实钻版本，记录设计、邻井及配置版本')),
 ('trigger',730,661,642,94,'decision',('自动阶段开启且满足更新门槛？','默认：新增测点 ≥ 1，进尺 ≥ 0 m，间隔 ≥ 0 s')),
 ('wait',1260,665,300,86,'note',('等待更新或处理条件','输入一致可复用；间隔未到则延后')),
 ('measured',322,788,480,88,'process',('实钻邻井防碰（与预测并行）','默认 1 m 扫描；统一坐标并应用误差模型','输出中心距、SF、风险井段与评价覆盖范围')),
 ('predict',1017,788,572,88,'process',('正钻井轨迹预测（默认 ATTITUDE_V1）','至少 4 个有效测点；默认传感器偏移 10 m','Nc：1 根 × 9 m；Np：3 根 × 9 m（距钻头）')),
 ('forecast',1017,903,572,86,'process',('预测区间防碰与设计偏差评价','扫描钻头至 Np；核对预测覆盖和有效邻井','比较各启用位置的平面偏差，保留最坏值')),
 ('notify',322,904,480,84,'io',('输出风险等级并按告警规则通知','红：中心距 ≤ 5 m 或 SF ≤ 1；橙：SF ≤ 1.5；黄：SF ≤ 2.5','默认初发／升级且 ≥ 黄色；Np SF < 1.5 至少橙色')),
 ('evidence',730,1025,652,101,'decision',('本轮所需评价是否有效、覆盖完整？','缺评、部分失败或旧结果不能作为安全结论')),
 ('incomplete',1260,1031,300,86,'note',('复核评价缺项','补测或核对邻井版本','无邻井可仅评偏差')),
 ('risk',730,1209,744,156,'decision',('是否达到再规划数值门槛？','实测末点 SF < 1.8 或中心距 ≤ 5 m；预测 Np SF ≤ 1.9','任一已评价位置误差椭球接触／重叠；或法平面偏差 > 5 m','法平面默认开启，水平面与垂直剖面默认关闭')),
 ('queue',730,1398,570,78,'process',('自动再规划：默认连续 1 次、首次跨线、冷却 30 s','按正钻状态与阶段配置调度；工程师也可发起')),
 ('old',1195,1400,320,72,'process',('继续采用当前生效设计','保留本轮预测、防碰与偏差结果')),
 ('solve',730,1505,600,88,'process',('选择场景并求解：碰撞／绕障优先，其次偏离纠偏','按场景应用靶点、姿态、分段与狗腿度约束','默认靶心误差 < 0.5 m；SF ≥ 1.5 且中心距 ≥ 5 m')),
 ('publish',730,1620,686,86,'decision',('方案通过约束审计且工程师确认发布？','发布前核对本井、邻井版本和配置仍有效')),
 ('hold',214,1618,282,90,'note',('不采用候选方案','保留失败／待审结果','处理约束后重新求解')),
 ('basis',730,1776,632,77,'process',('进入「下步控制」，绑定最新实钻与生效设计','有再规划时使用经复核并发布的新设计；校验同井眼、同坐标')),
 ('rollout',730,1880,632,102,'process',('深度域单根／立柱滚动求解：滑动、复合及滑动高边工具面','默认 9 m／根、3 根／立柱；默认 1 个立柱，可指定至 180 m','滑动造斜 6°／30 m、复合漂移 0°／30 m、连续滑动 ≤ 27 m')),
 ('sheet',730,2009,598,82,'io',('下步规划表：起止测深、进尺、钻进方式、工具面角','复合工具面留空；附模拟轨迹、导向约束摘要及版本')),
 ('review',730,2118,688,106,'decision',('工程师确认版本、导向约束、防碰及现场条件？','下步规划通过仅表示求解器约束通过；现场复核在系统外')),
 ('reject',1260,2127,300,87,'note',('暂不执行，刷新并重算','更新测斜、参考轨迹或钻具响应')),
 ('drill',730,2251,564,74,'process',('现场按获准井段执行并取得新测斜','设备操作由现场负责；系统输出规划建议')),
 ('finished',730,2351,554,86,'decision',('是否达到完钻条件？','按工程设计目标及井状态确认')),
 ('end',730,2463,592,58,'end',('完钻：输出最终实钻轨迹、评价记录、报告与版本履历',)),
 ('feedback',240,2355,316,76,'io',('新测点回传','刷新实钻版本，进入下一轮预测与控制')),
]
colors = {'end':('#e4f4eb','#277052'), 'io':('#e9f2fe','#315f98'), 'process':('#ffffff','#496c8b'),
          'decision':('#fff5d9','#986b20'), 'note':('#fff1ef','#a55a55')}
bounds={}
svg_paths = SubElement(svg, 'g', id='links')
svg_nodes = SubElement(svg, 'g', id='nodes')
for key,cx,y,w,h,kind,lines in nodes:
    x=cx-w/2; bounds[key]=(x,y,w,h)
    fill,stroke=colors[kind]
    attrs={'fill':fill,'stroke':stroke,'stroke-width':'1.8'}
    shape={'end':'rounded=1;absoluteArcSize=1;arcSize=36;', 'io':'shape=parallelogram;perimeter=parallelogramPerimeter;size=0.075;',
           'process':'rounded=0;', 'decision':'rhombus;', 'note':'rounded=0;dashed=1;'}[kind]
    group=SubElement(svg_nodes,'g',id=key)
    if kind=='decision': SubElement(group,'polygon',points=f'{cx},{y} {x+w},{y+h/2} {cx},{y+h} {x},{y+h/2}',**attrs)
    elif kind=='io': SubElement(group,'polygon',points=f'{x+25},{y} {x+w},{y} {x+w-25},{y+h} {x},{y+h}',**attrs)
    else:
        if kind=='note': attrs['stroke-dasharray']='6 4'
        SubElement(group,'rect',x=str(x),y=str(y),width=str(w),height=str(h),rx='22' if kind=='end' else '3',**attrs)
    row=21 if kind=='decision' else 22
    for n,line in enumerate(lines):
        text(group,cx,y+h/2-(len(lines)-1)*row/2+n*row+6,line,17 if n==0 else 15,700 if n==0 else 400)
    html='<b>'+escape(lines[0])+'</b>'+''.join('<br>'+escape(line) for line in lines[1:])
    cell=SubElement(root,'mxCell',id=key,value=html,vertex='1',parent='1',style=shape+f'whiteSpace=wrap;html=1;fontSize=15;strokeWidth=2;fillColor={fill};strokeColor={stroke};fontColor=#142b43;')
    geom(cell,x=x,y=y,width=w,height=h)


def anchor(key, side):
    x,y,w,h=bounds[key]
    q={'t':(.5,0),'b':(.5,1),'l':(0,.5),'r':(1,.5)}[side]
    return (x+w*q[0],y+h*q[1]),q


def edge(a,b,label='',s='b',t='t',via=(),at=None,dash=False):
    start,src=anchor(a,s); end,dst=anchor(b,t)
    points=[start,*via,end]; i=len(svg_paths)
    attrs={'d':'M'+' L'.join(f'{x:g},{y:g}' for x,y in points),'fill':'none','stroke':'#47657f','stroke-width':'1.8','marker-end':'url(#arr)'}
    if dash: attrs['stroke-dasharray']='7 5'
    SubElement(svg_paths,'path',attrs)
    if label:
        lx,ly=at or ((start[0]+end[0])/2+18,(start[1]+end[1])/2+4)
        text(svg_nodes,lx,ly,label,14,700,muted=True)
    cell=SubElement(root,'mxCell',id=f'link{i}',value=label,edge='1',parent='1',source=a,target=b,
        style=f'edgeStyle=orthogonalEdgeStyle;rounded=0;html=0;strokeColor=#47657f;strokeWidth=2;endArrow=block;exitX={src[0]};exitY={src[1]};entryX={dst[0]};entryY={dst[1]};labelBackgroundColor=#ffffff;'+('dashed=1;' if dash else ''))
    g=geom(cell,relative=1)
    if via:
        path=SubElement(g,'Array',{'as':'points'})
        for x,y in via: SubElement(path,'mxPoint',x=str(x),y=str(y))

edge('start','input'); edge('input','valid'); edge('valid','version','是'); edge('valid','repair','否','r','l',at=(1076,426))
edge('version','trigger'); edge('trigger','wait','否','r','l',at=(1080,696))
edge('trigger','measured','实钻扫描',via=[(730,770),(322,770)],at=(491,765))
edge('trigger','predict','正钻井预测',via=[(730,770),(1017,770)],at=(882,765))
edge('predict','forecast')
edge('measured','evidence',s='r',t='t',via=[(610,832),(610,1007),(730,1007)])
edge('forecast','evidence',via=[(1017,1007),(730,1007)])
edge('evidence','notify','发布风险','l','b',via=[(322,1075.5)],at=(322,1045),dash=True)
edge('evidence','incomplete','否','r','l',at=(1083,1064)); edge('evidence','risk','是')
edge('risk','queue','达到'); edge('risk','old','未达到','r','t',via=[(1195,1287)],at=(1160,1276))
edge('queue','solve'); edge('solve','publish'); edge('publish','hold','否','l','r',at=(371,1650)); edge('publish','basis','确认发布');
edge('hold','solve','调整后重算','t','l',via=[(214,1549)],at=(333,1539),dash=True)
edge('old','basis','设计版本保持','b','r',via=[(1195,1814.5)],at=(1137,1804));
edge('basis','rollout'); edge('rollout','sheet'); edge('sheet','review'); edge('review','reject','否','r','l',at=(1090,2160)); edge('review','drill','确认');
edge('reject','rollout','更新后重新计算','t','r',via=[(1260,1931)],at=(1150,1922),dash=True)
edge('drill','finished'); edge('finished','end','是'); edge('finished','feedback','否','l','r',at=(431,2381));
edge('feedback','input',s='l',t='l',via=[(61,2393),(61,311)],dash=True)
caption('foot1', 50, 2580, '数值为工程默认配置；实际以当前井组配置、求解摘要及人工复核为准。SF 为分离系数，MD 为测深。', 16, muted=True)
caption('foot2', 50, 2606, '实钻防碰与预测并行，任一有效证据可触发候选再规划方案；下步控制由工程师发起，使用最新实钻和生效设计。', 16, muted=True)
for document, suffix in [(svg,'svg'),(mx,'drawio')]:
    indent(document,space='  ')
    ElementTree(document).write(out.with_suffix('.'+suffix),encoding='utf-8',xml_declaration=True)
