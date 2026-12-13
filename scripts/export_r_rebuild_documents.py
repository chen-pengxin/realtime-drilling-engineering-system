#!/usr/bin/env python3
"""Export the verified R01-R10 replacement package in the system's import layout."""
import json, gzip, sys
from pathlib import Path
import numpy as np
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs/r-rebuild-20261213'
PACKAGE=OUT/'模拟数据集'
FIELDS=('md','inclination','azimuth','north','east','tvd')
HEADERS=['MD（m）','井斜（°）','网格方位（°）','TVD（m）','北坐标N（m）','东坐标E（m）']

def fmt(v): return f'{float(v):.6f}'.rstrip('0').rstrip('.') if isinstance(v,(float,np.floating)) else str(v)
def table(d, rows, widths=None, size=9):
    t=d.add_table(rows=0, cols=len(rows[0])); t.style='Table Grid'; t.autofit=False
    if widths:
        for c,w in zip(t.columns,widths): c.width=Inches(w)
    for i,row in enumerate(rows):
        cells=t.add_row().cells
        for cell,val in zip(cells,row):
            cell.text=fmt(val)
            for p in cell.paragraphs:
                p.paragraph_format.space_before=Pt(0);p.paragraph_format.space_after=Pt(0);p.paragraph_format.line_spacing=1
                for run in p.runs: run.font.size=Pt(size)
            if i==0:
                for run in cell.paragraphs[0].runs: run.font.bold=True
                shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'E8EDF3');cell._tc.get_or_add_tcPr().append(shade)
        trpr=t.rows[-1]._tr.get_or_add_trPr();trpr.append(OxmlElement('w:cantSplit'))
        if i==0: trpr.append(OxmlElement('w:tblHeader'))
    return t

def rowdict(a): return [{k:float(v) for k,v in zip(FIELDS,r)} for r in a]
def tangent(r):
    i=np.deg2rad(r[1]);a=np.deg2rad(r[2]);return np.array([np.sin(i)*np.cos(a),np.sin(i)*np.sin(a),np.cos(i)])
def project(w, final, solve):
    design=np.asarray([[r[k] for k in FIELDS] for r in final['design']],float)
    actual=np.asarray([[r[k] for k in FIELDS] for r in final['actual']],float)
    first=design[np.argmin(abs(design[:,0]-float(final['first_target_md'])))]
    end=design[-1]
    group=f"模拟区块R-井组{int(final['identity']['well_group_id'])-125:02d}"
    # The immutable identity carries the exact engineering names; derive the folder from it.
    name=final['identity']['well_name']; bore=final['identity']['wellbore_name']
    folder=PACKAGE/'模拟区块R'/group/name;folder.mkdir(parents=True,exist_ok=True)
    d=Document();sec=d.sections[0];sec.orientation=WD_ORIENT.LANDSCAPE;sec.page_width=Inches(11.7);sec.page_height=Inches(8.3);sec.top_margin=sec.bottom_margin=Inches(.55);sec.left_margin=sec.right_margin=Inches(.55)
    for sty,sz in [('Normal',10),('Title',17),('Heading 1',13)]:
        s=d.styles[sty];s.font.name='Arial Unicode MS';s.font.size=Pt(sz);s.font.color.rgb=RGBColor(0,0,0);s.element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'Arial Unicode MS');s.paragraph_format.space_after=Pt(4)
    d.add_paragraph(name+' 钻井工程设计','Title')
    d.add_paragraph('1 井基本信息与设计靶点','Heading 1')
    info=[['字段','内容'],['区块','模拟区块R'],['井组',group],['井名',name],['井眼名称',bore],['井型','定向井'],['施工状态','正钻井'],['井口纵坐标N（m）',actual[0,3]],['井口横坐标E（m）',actual[0,4]],['井口TVD（m）',0],['坐标基准','模拟平面坐标 网格北 N/E为绝对坐标'],['测深与垂深基准','井口为0 向下为正'],['设计模型','圆弧-直线-圆弧' if solve['scene_audit']['bypass_layout']['layout']=='ALA' else '圆弧-圆弧-圆弧'],['设计段数',3],['NP触发阈值',f"首次NP预测SF<{final['threshold']:.1f}"]]
    paired=[['字段','内容','字段','内容']]
    for i in range(1,len(info),2): paired.append(info[i]+(info[i+1] if i+1<len(info) else ['','']))
    table(d,paired,[1.45,3.9,1.45,3.9],9)
    d.add_paragraph('设计靶点表')
    targetrows=[['T1',first[3],first[4],first[5],first[1],first[2],'圆','半径12'],['T2',end[3],end[4],end[5],end[1],end[2],'无约束终止点','无约束']]
    table(d,[['靶点','北坐标N（m）','东坐标E（m）','TVD（m）','井斜（°）','网格方位（°）','靶区形状','尺寸（m）']]+targetrows,[.5,1.45,1.45,1.15,.85,1.05,1.35,1.4],8)
    d.add_paragraph('2 定向井轨道设计','Heading 1')
    layout=solve['scene_audit']['bypass_layout'];d.add_paragraph(f"绕障类型{final['case_type'].upper()}；d₁={layout['d1_m']:.3f}m，d₂={layout['d2_m']:.3f}m，按d₂自动选择{layout['layout']}。设计求解约束：SF>1.5、中心距>5m、段长10–1800m、井斜/方位变化率<8°/30m、狗腿度<10°/30m。")
    d.add_paragraph('井剖面设计表')
    prof=[['井段','起始MD（m）','终止MD（m）','末端井斜（°）','末端方位（°）'],['实钻保留段',actual[0,0],actual[-1,0],actual[-1,1],actual[-1,2]]]
    for s in solve['segments']: prof.append([s.get('type','圆弧'),s['start_md'],s['end_md'],s['inclination'],s['azimuth']%360])
    prof.append(['T1-T2直线延伸',first[0],end[0],end[1],end[2]])
    table(d,prof,[2.8,1.9,1.9,1.9,1.9],9)
    d.add_page_break();d.add_paragraph('井轨道设计明细表','Heading 1');table(d,[HEADERS]+[[r[k] for k in ('md','inclination','azimuth','tvd','north','east')] for r in rowdict(design)],[1.55,1.2,1.35,1.55,2.1,2.1],8)
    d.sections[0].footer.paragraphs[0].alignment=WD_ALIGN_PARAGRAPH.CENTER
    d.save(folder/'设计方案.docx')
    # The actual workbook keeps the historical prefix and its current station as the latest point.
    rows=[HEADERS]+[[r['md'],r['inclination'],r['azimuth'],r['tvd'],r['north'],r['east']] for r in rowdict(actual)]
    rows += [[''],['实钻测斜版次','V1'],['触发条件',f"最新测点NP预测SF首次<{final['threshold']:.1f}"],['最新点到T1空间距离（m）',final['target_gap_m']],['最新点与T1垂深差（m）',final['target_depth_gap_m']]]
    payload={'name':name,'block':'模拟区块R','group':group,'wellbore':bore,'status':'正钻井','trajectory_kind':'ACTUAL','output':str(folder/'实钻轨迹.xlsx'),'sheets':[{'name':'基本信息','rows':info},{'name':'实钻轨迹数据','rows':rows}]}
    (folder/'实钻轨迹.json.gz').write_bytes(gzip.compress(json.dumps(payload,ensure_ascii=False,allow_nan=False).encode()))
    return {'well':name,'bore':bore,'group':group,'docx':str(folder/'设计方案.docx'),'actual_payload':str(folder/'实钻轨迹.json.gz'),'actual_xlsx':str(folder/'实钻轨迹.xlsx'),'design_rows':len(design),'actual_rows':len(actual),'case_type':final['case_type'],'layout':layout['layout']}

def main():
    items=[]
    for n in range(1,11):
        final=json.loads((OUT/f'R{n:02d}-final.json').read_text());solve=json.loads((OUT/f'R{n:02d}-solve-result.json').read_text());assert final['latest_is_first_np_crossing'];assert solve['feasible_solution'];items.append(project(None,final,solve));print(items[-1]['well'],flush=True)
    (OUT/'replacement-manifest.json').write_text(json.dumps(items,ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':main()
