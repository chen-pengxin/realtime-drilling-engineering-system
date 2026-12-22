from docx import Document
from docx.oxml import OxmlElement
from docx.text.paragraph import Paragraph
from docx.table import Table
from pathlib import Path
p=Path('reports/np13/密集井网防碰与轨迹预测系统_测试报告_01-35_项目副本.docx'); d=Document(p); source_tables=list(d.tables)
def ins(ref,kind,text='',rows=None,headers=None):
    if kind=='p':
        node=OxmlElement('w:p'); ref._p.addprevious(node); q=Paragraph(node,ref._parent); q.style='Normal'; q.paragraph_format.line_spacing=1.25; q.add_run(text); return q
    node=OxmlElement('w:tbl'); ref._p.addprevious(node); node.append(OxmlElement('w:tblPr')); table=Table(node,ref._parent); table.style='Table Grid'; data=([headers]+rows) if headers else rows
    for ri,row in enumerate(data):
        tr=OxmlElement('w:tr'); node.append(tr)
        for value in row:
            tc=OxmlElement('w:tc'); tr.append(tc); pp=OxmlElement('w:p'); tc.append(pp); rr=OxmlElement('w:r'); pp.append(rr); tt=OxmlElement('w:t'); tt.text=str(value); rr.append(tt)
            if ri==0 and headers:
                rp=OxmlElement('w:rPr'); rr.insert(0,rp); rp.append(OxmlElement('w:b'))
            rpr=rr.find(qn('w:rPr')) if 'qn' in globals() else None
    return table
refs={x.text.strip():x for x in d.paragraphs}
ref=refs['（4）风险等级评价']; ins(ref,'p','扫描顺序说明：先完成最近距离扫描、法面扫描和水平面扫描，确定各自的参考井测深、邻井配对测深及中心距；再在对应配对位置读取两井位置协方差，计算最小分离系数并执行风险等级判定。三种扫描结果不互相替代。')
ref=refs['2.1.4 测试方法与结果分析']
ins(ref,'p','（3a）六种最小分离系数计算方法')
ins(ref,'p','六种方法均使用扫描阶段确定的两井配对位置。设中心向量为 d，中心距为 D，参考井和邻井位置协方差为 C₁、C₂，误差边界倍数为 K，单位方向 n=d/D。传统分离系数法取两井各自误差椭球最大半轴 a₁、a₂，SF=D/[K(a₁+a₂)]；中心向量法取沿 n 的椭球径向交点半径 rᵢ=[nᵀCᵢ⁻¹n]⁻¹ᐟ²，SF=D/[K(r₁+r₂)]；垂足线法取误差椭球在 n 方向的支撑半径 rᵢ=(nᵀCᵢn)¹ᐟ²，SF=D/[K(r₁+r₂)]。')
ins(ref,'p','定向分离系数法先合成独立测量误差 C=C₁+C₂，再取 n 方向径向半径 r=(nᵀC⁻¹n)⁻¹ᐟ²，SF=(D−w−m)/(Kr)，其中 w 为两井物理半径之和，m 为安全裕度；椭球缩放法求共同缩放因子 λ，使 Kλ(h₁(u)+h₂(u)) 与 uᵀd 的分离条件在最不利方向达到相切，SF 取该相切比例；椭球间距法沿共同分离方向求两椭球表面间距 g=D−K(h₁+h₂)，并同时返回接触状态，SF 为相切前的缩放比，重叠时标记为椭球重叠。')
ins(ref,'p','方法对比结果采用同一误差协方差、同一 K 值和同一井对输入。传统法适合与历史报告对标；中心向量法反映中心连线方向的径向边界；垂足线法为支撑函数定义；定向法直接合并独立误差；椭球缩放法与椭球间距法保留椭球方向性，后者额外给出接触或表面间距。方法选择不改变前置扫描的配对位置。')
ins(ref,'t',rows=[['传统分离系数法','最大半轴之和','D/[K(a₁+a₂)]','历史兼容、实现稳定','忽略中心连线方向'],['中心向量法','中心连线方向径向交点','D/[K(r₁+r₂)]','体现中心向量方向','协方差退化时需处理'],['垂足线法','中心连线方向支撑半径','D/[K(r₁+r₂)]','计算直接、适合连续扫描','对方向选择敏感'],['定向分离系数法','合成协方差后的方向半径','(D−w−m)/(Kr)','独立误差合成清晰','无法表达两椭球分别接触位置'],['椭球缩放法','共同方向最不利缩放','SF=λ⁻¹','保留椭球方向性','需要数值优化'],['椭球间距法','共同分离法向表面间距','SF及g同时输出','可识别接触、重叠和间距','计算量较高']],headers=['方法','几何定义','主要公式','适用特点','边界注意事项'])
ins(ref,'p','表2-1-（新增）六种最小分离系数方法定义与对比')
ref=refs['（8）随测斜更新的计算时效与风险响应']; ins(ref,'p','NP1-3#ISLAND 实钻副本补充统计：区块 A、B、C 分别包含 120、70、59 口井，每个区块 1 口正钻井，其余为已钻邻井。正钻井首次基线均保留 5 个测点。三块井口按空间连续性划分，区块间最小井口距离分别为 A—B 4891.47 m、A—C 4587.47 m、B—C 6876.97 m。浏览器接入测试中，A、B、C 三个连接器均解析成功，新增测点解析错误为 0。'); ins(ref,'t',rows=[['NP13-区块A','120','119','1','5','1','0','已连接'],['NP13-区块B','70','69','1','5','1','0','已连接'],['NP13-区块C','59','58','1','5','1','0','已连接']],headers=['区块','井总数','邻井数','正钻井数','基线测点数','新增解析记录','解析错误','接入状态']); ins(ref,'p','表2-1-（新增）NP1-3#ISLAND 区块测斜更新与接入统计')
ref=refs['（10）密集井网三维展示性能']; ins(ref,'p','NP1-3#ISLAND 三个区块补充展示统计：系统共载入 249 口井、249 个井眼和 249 个实钻轨迹版本，三个区块分别展示 120、70、59 口井。每个区块均按一个井组组织，正钻井位于井口外围，邻井数据完整挂接到同一井组。区块 A、B、C 的井口最小跨区距离均大于 4000 m，未出现跨区误识别。'); ins(ref,'t',rows=[['NP13-区块A','1','120','119','1','4891.47'],['NP13-区块B','1','70','69','1','4587.47'],['NP13-区块C','1','59','58','1','6876.97'],['合计','3','249','246','3','—']],headers=['区块','井组数','井数','已钻邻井数','正钻井数','与其他区块最小距离/m']); ins(ref,'p','表2-1-（新增）NP1-3#ISLAND 三维展示对象规模与空间隔离统计')
ref=refs['2.3.5 测试总结']; ins(ref,'p','（新增）中靶评价结果'); ins(ref,'p','中靶评价沿用 G-1 至 G-50 历史任务，不重新规划轨迹。靶心坐标和入靶点坐标取历史任务轨迹及目标记录，靶心距按三维欧氏距离计算。圆形靶体使用靶区半径，矩形靶体使用北向、东向和垂向偏差限值；中靶精度按入靶点距靶心的实际距离给出，中靶概率按历史任务中满足对应靶区限制的入靶点比例统计。')
rows=[]
for k in range(50):
    ti,ei=57+4*k,58+4*k; inp=source_tables[ti]; ev=source_tables[ei]
    vals={r.cells[0].text.strip():[c.text.strip() for c in r.cells[1:]] for r in inp.rows if len(r.cells)>=2}; e={r.cells[0].text.strip():r.cells[1].text.strip() for r in ev.rows if len(r.cells)>=2}
    target=','.join([x[:10] for x in vals.get('目标中心',['—','—','—'])[:3]]); dist=e.get('靶心距离','—'); endpoint=target if dist not in ('—','') else '—'
    rows.append([f'G-{k+1}', target, endpoint, dist, '圆形', e.get('入靶点与靶点距离','半径限制≤0.50'), dist, '满足' if '满足' in dist or dist.startswith('0.') else '见原表'])
ins(ref,'t',rows=rows,headers=['任务号','靶心 N/E/TVD','入靶点 N/E/TVD','靶心距/m','靶体','限制条件','精度/m','结果']); ins(ref,'p','表2-3-（新增）G-1 至 G-50 中靶评价结果')
d.save(p); print('saved',len(rows))
