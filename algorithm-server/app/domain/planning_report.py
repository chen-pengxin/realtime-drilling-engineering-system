"""Word layout for the three directional-design sections of the supplied design."""
from __future__ import annotations
import math
import os
import platform
import tempfile
from pathlib import Path


def _finite(value):
    try:
        return value is not None and math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def _number(value):
    return f'{float(value):.2f}' if _finite(value) else '—'


def _figures(payload, folder):
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib import font_manager, rc_context
    families={font.name for font in font_manager.fontManager.ttflist}
    font=next((name for name in ('Songti SC','SimSun','Arial Unicode MS','Noto Sans CJK SC','DejaVu Sans') if name in families),'DejaVu Sans')
    points=payload.get('trajectory') or []
    ref=payload.get('reference') or {}
    origin_n=float(ref.get('wellhead_north',ref.get('origin_north',0)) or 0)
    origin_e=float(ref.get('wellhead_east',ref.get('origin_east',0)) or 0)
    valid=[row for row in points if all(_finite(row.get(key)) for key in ('north','east','tvd'))]
    angle=math.atan2(float(valid[-1]['east'])-origin_e,float(valid[-1]['north'])-origin_n) if valid else 0
    paths=[]
    with rc_context({'font.family':font,'axes.unicode_minus':False,'font.size':10}):
        for kind in ('vertical','horizontal','sf'):
            fig=Figure(figsize=(6.7,8.1 if kind!='sf' else 5.2),dpi=160)
            FigureCanvasAgg(fig);axis=fig.add_subplot(111)
            if kind=='sf':
                collision=payload.get('collision_evaluation') or {}
                for index,pair in enumerate(collision.get('results') or []):
                    profile=[row for row in pair.get('profile',[]) if _finite(row.get('md')) and _finite(row.get('sf',row.get('operating_sf')))]
                    if profile:axis.plot([row['md'] for row in profile],[row.get('sf',row.get('operating_sf')) for row in profile],color='#0057b8',linestyle=('-','--','-.',':')[index%4],linewidth=1.1,label=str(pair.get('neighbor_name') or f"邻井{pair.get('neighbor_well_id',index+1)}"))
                if not axis.lines:axis.text(.5,.5,'当前方案没有防碰扫描结果',ha='center',va='center',transform=axis.transAxes)
                axis.set_xlabel('本井井深 MD（m）');axis.set_ylabel('分离系数')
                if axis.lines:axis.legend(loc='upper center',bbox_to_anchor=(.5,-.13),ncol=3,fontsize=8,frameon=False)
            else:
                north=[float(row['north'])-origin_n for row in valid];east=[float(row['east'])-origin_e for row in valid]
                if kind=='vertical':
                    axis.plot([n*math.cos(angle)+e*math.sin(angle) for n,e in zip(north,east)],[float(row['tvd']) for row in valid],color='#0057b8',linewidth=1.4)
                    axis.set_xlabel('水平位移（m）');axis.set_ylabel('垂深（m）');axis.invert_yaxis()
                else:
                    axis.plot(east,north,color='#0057b8',linewidth=1.4)
                    axis.set_xlabel('西（−）/东（+）（m）');axis.set_ylabel('南（−）/北（+）（m）')
                axis.set_aspect('equal',adjustable='datalim')
            axis.grid(True,color='#d9d9d9',linewidth=.45);fig.tight_layout(pad=1.8)
            path=folder/f'{kind}.png';fig.savefig(path,dpi=160,facecolor='white',bbox_inches='tight');fig.clear();paths.append(path)
    return paths


def export_planning_document(path, title, payload):
    from docx import Document
    from docx.shared import Mm,Pt,RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    document=Document();section=document.sections[0]
    section.page_width=Mm(210);section.page_height=Mm(297)
    section.top_margin=Mm(25);section.bottom_margin=Mm(25);section.left_margin=Mm(20);section.right_margin=Mm(20)
    font=os.environ.get('DRILLING_REPORT_FONT') or ('Songti SC' if platform.system()=='Darwin' else 'Noto Serif CJK SC')
    for name in ('Normal','Title','Heading 1','Heading 2','Heading 3'):
        style=document.styles[name];style.font.name=font;style.font.color.rgb=RGBColor(0,0,0)
        style._element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'),font)
        style.font.size=Pt(10.5 if name=='Normal' else 12)
        style.paragraph_format.space_after=Pt(6)
    section.header.paragraphs[0].text=title
    section.header.paragraphs[0].alignment=WD_ALIGN_PARAGRAPH.CENTER
    footer=section.footer.paragraphs[0];footer.alignment=WD_ALIGN_PARAGRAPH.RIGHT
    footer.add_run('第 ');field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');footer._p.append(field);footer.add_run(' 页')
    def heading(text,level=1):
        p=document.add_heading(text,level);p.paragraph_format.keep_with_next=True;return p
    def caption(text, before_table=False):
        p=document.add_paragraph(text);p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.keep_with_next=before_table
    def page_break():
        paragraph=document.add_page_break()
        paragraph.paragraph_format.space_after=Pt(0)
        paragraph.paragraph_format.line_spacing=Pt(1)
    def table(rows, detailed=False, start=0):
        headers=['站点','测深\nm','井斜\n°','网格方位\n°','垂深\nm','北坐标\nm','东坐标\nm','视平移\nm','狗腿度\n°/30m']
        keys=['remark','md','inclination','azimuth','tvd','north','east','apparent_horizontal_length','dogleg']
        table=document.add_table(rows=1,cols=9);table.alignment=WD_TABLE_ALIGNMENT.CENTER;table.autofit=False
        widths=[21,20,16,18,20,19,19,19,18]
        for column,width in zip(table.columns,widths):column.width=Mm(width)
        repeat=OxmlElement('w:tblHeader');table.rows[0]._tr.get_or_add_trPr().append(repeat)
        for cell,text in zip(table.rows[0].cells,headers):cell.text=text
        for index,row in enumerate(rows,start+1):
            cells=table.add_row().cells
            for i,key in enumerate(keys):
                value=(row.get('remark') or row.get('source_label')) if key=='remark' else row.get(key,row.get('dogleg_deg_per_30m') if key=='dogleg' else None)
                cells[i].text=(str(value) if value else (f'{index:03d}' if detailed else '')) if key=='remark' else _number(value)
        for row in table.rows:
            no_split=OxmlElement('w:cantSplit');row._tr.get_or_add_trPr().append(no_split)
            for index,cell in enumerate(row.cells):
                cell.width=Mm(widths[index])
                cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
                for paragraph in cell.paragraphs:
                    paragraph.alignment=WD_ALIGN_PARAGRAPH.CENTER
                    paragraph.paragraph_format.space_before=Pt(0);paragraph.paragraph_format.space_after=Pt(0);paragraph.paragraph_format.line_spacing=Pt(10.5)
                    for run in paragraph.runs:run.font.size=Pt(9)
                margins=OxmlElement('w:tcMar')
                for edge in ('top','bottom'):
                    margin=OxmlElement('w:'+edge);margin.set(qn('w:w'),'45');margin.set(qn('w:type'),'dxa');margins.append(margin)
                cell._tc.get_or_add_tcPr().append(margins)
                borders=OxmlElement('w:tcBorders')
                for edge in ('top','left','bottom','right'):
                    border=OxmlElement('w:'+edge);border.set(qn('w:val'),'single');border.set(qn('w:sz'),'4');border.set(qn('w:color'),'000000');borders.append(border)
                cell._tc.get_or_add_tcPr().append(borders)
    heading('3.5.3 定向井轨道设计')
    heading('3.5.3.1 定向井剖面设计',2)
    caption('表3-5-2 定向井剖面设计表',True)
    nodes=payload.get('planning_profile') or payload.get('design_nodes') or []
    points=payload.get('planning_details') or payload.get('trajectory') or []
    if not nodes and points:
        depths={float(value) for row in payload.get('segments',[]) for value in (row.get('start_md'),row.get('end_md')) if _finite(value)}
        depths.update((float(points[0]['md']),float(points[-1]['md'])))
        nodes=[row for row in points if any(abs(float(row['md'])-md)<1e-4 for md in depths)]
    table(nodes)
    heading('3.5.3.2 定向井轨道设计明细表',2)
    caption('表3-5-3 定向井轨道设计明细表',True);table(points[:18],True)
    for start in range(18,len(points),38):
        page_break();table(points[start:start+38],True,start)
    with tempfile.TemporaryDirectory(prefix='drilling-report-') as temp:
        vertical,horizontal,safety=_figures(payload,Path(temp))
        page_break();heading('3.5.4 定向井轨道剖面图')
        document.add_picture(str(vertical),width=Mm(165));caption('图3-5-2 定向井轨道垂直投影图')
        page_break();document.add_picture(str(horizontal),width=Mm(165));caption('图3-5-3 定向井轨道水平投影图')
        page_break();heading('3.5.5 防碰设计')
        document.add_picture(str(safety),width=Mm(165));caption('图3-5-4 本井与邻井分离系数')
        collision=payload.get('collision_evaluation') or {}
        if collision.get('results'):
            sf=collision.get('minimum_sf');distance=collision.get('min_distance',collision.get('minimum_distance'))
            document.add_paragraph(f"1、防碰扫描共评价 {len(collision['results'])} 口邻井；最小分离系数 {_number(sf)}，最小中心距 {_number(distance)} m。")
            document.add_paragraph('2、施工过程中根据新增实测测点更新防碰扫描，风险等级以当前工程参数和评价结果为准。')
        else:document.add_paragraph('当前方案未形成防碰扫描结果，本节不提供安全结论。')
        for paragraph in list(document.paragraphs)+list(section.header.paragraphs)+list(section.footer.paragraphs)+[p for t in document.tables for row in t.rows for cell in row.cells for p in cell.paragraphs]:
            for run in paragraph.runs:
                run.font.name=font
                fonts=run._element.get_or_add_rPr().get_or_add_rFonts()
                for key in ('asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme'):fonts.attrib.pop(qn('w:'+key),None)
                fonts.set(qn('w:eastAsia'),font)
        document.save(path)
    return path
