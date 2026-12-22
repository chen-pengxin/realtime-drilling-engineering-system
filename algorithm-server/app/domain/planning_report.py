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


def _collision_pairs(collision):
    if not isinstance(collision, dict):
        return []
    pairs = collision.get('pairs')
    if isinstance(pairs, list):
        return pairs
    results = collision.get('results')
    return results if isinstance(results, list) else []


def _collision_report_rows(collision, center_limit=5.0, sf_limit=1.5):
    """Select only the points required in the engineering report.

    Keep every point that meets either requested threshold. If one threshold
    has no point, keep the corresponding minimum so the report still gives a
    useful, traceable result without dumping the full scan.
    """
    pairs = _collision_pairs(collision)
    rows = []
    for pair_index, pair in enumerate(pairs):
        if not isinstance(pair, dict):
            continue
        neighbor = pair.get('neighbor_name') or pair.get('neighbor_well_id') or f'邻井{pair_index + 1}'
        for point in pair.get('profile') or []:
            if not isinstance(point, dict):
                continue
            row = dict(point)
            row['neighbor_name'] = neighbor
            row['neighbor_well_id'] = pair.get('neighbor_well_id')
            rows.append(row)
    center_rows = [row for row in rows if _finite(row.get('center_distance')) and float(row['center_distance']) <= center_limit]
    sf_rows = [row for row in rows if _finite(row.get('sf', row.get('operating_sf'))) and float(row.get('sf', row.get('operating_sf'))) <= sf_limit]
    selected = center_rows + [row for row in sf_rows if row not in center_rows]
    if not center_rows and rows:
        selected.append(min(rows, key=lambda row: float(row.get('center_distance')) if _finite(row.get('center_distance')) else math.inf))
    if not sf_rows and rows:
        selected.append(min(rows, key=lambda row: float(row.get('sf', row.get('operating_sf'))) if _finite(row.get('sf', row.get('operating_sf'))) else math.inf))
    unique = {}
    for row in selected:
        key = (row.get('neighbor_well_id'), row.get('neighbor_name'), row.get('md'), row.get('neighbor_md'))
        unique.setdefault(key, row)
    return sorted(unique.values(), key=lambda row: (str(row.get('neighbor_name', '')), float(row.get('md')) if _finite(row.get('md')) else math.inf))


def _neighbor_color(index):
    import colorsys
    return colorsys.hls_to_rgb(((index*137.508+210)%360)/360,.42,.65)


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
                for index,pair in enumerate(_collision_pairs(collision)):
                    profile=[row for row in pair.get('profile',[]) if _finite(row.get('md')) and _finite(row.get('sf',row.get('operating_sf')))]
                    if profile:axis.plot([row['md'] for row in profile],[row.get('sf',row.get('operating_sf')) for row in profile],color=_neighbor_color(index),linestyle='-',marker='o' if len(profile)==1 else None,markersize=4,linewidth=1.1,label=str(pair.get('neighbor_name') or f"邻井{pair.get('neighbor_well_id',index+1)}"))
                if not axis.lines:axis.text(.5,.5,'当前方案没有防碰扫描结果',ha='center',va='center',transform=axis.transAxes)
                axis.set_xlabel('本井井深 MD（m）');axis.set_ylabel('分离系数')
                if axis.lines:
                    import textwrap
                    handles,labels=axis.get_legend_handles_labels()
                    labels=['\n'.join(textwrap.wrap(label,26)) for label in labels]
                    columns=2 if len(labels)>1 else 1
                    legend_height=.3*sum(max(label.count('\n')+1 for label in labels[i:i+columns]) for i in range(0,len(labels),columns))+.35
                    height=5.0+legend_height
                    fig.set_size_inches(6.7,height)
                    fig.subplots_adjust(left=.13,right=.97,top=.95,bottom=(legend_height+.65)/height)
                    fig.legend(handles,labels,loc='lower center',bbox_to_anchor=(.5,.015),ncol=columns,fontsize=8,frameon=False)

            else:
                north=[float(row['north'])-origin_n for row in valid];east=[float(row['east'])-origin_e for row in valid]
                if kind=='vertical':
                    axis.plot([n*math.cos(angle)+e*math.sin(angle) for n,e in zip(north,east)],[float(row['tvd']) for row in valid],color='#0057b8',linewidth=1.4)
                    axis.set_xlabel('水平位移（m）');axis.set_ylabel('垂深（m）');axis.invert_yaxis()
                else:
                    axis.plot(east,north,color='#0057b8',linewidth=1.4)
                    axis.set_xlabel('西（−）/东（+）（m）');axis.set_ylabel('南（−）/北（+）（m）')
                axis.set_aspect('equal',adjustable='datalim')
            axis.grid(True,color='#d9d9d9',linewidth=.45)
            if kind!='sf' or not axis.lines:fig.tight_layout(pad=1.8)
            path=folder/f'{kind}.png';fig.savefig(path,dpi=160,facecolor='white',bbox_inches='tight');fig.clear();paths.append(path)
    return paths


def _collision_horizontal_plot(payload):
    """Keep one callout per neighbour, with full names in a measured legend."""
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib import font_manager, rc_context
    from matplotlib.font_manager import FontProperties
    families={font.name for font in font_manager.fontManager.ttflist}
    font=next((name for name in ('Songti SC','SimSun','Arial Unicode MS','Noto Sans CJK SC','DejaVu Sans') if name in families),'DejaVu Sans')
    collision=payload.get('collision_evaluation') or {}
    with rc_context({'font.family':font,'axes.unicode_minus':False,'font.size':10}):
        fig=Figure(figsize=(6.7,5.2),dpi=160);FigureCanvasAgg(fig);axis=fig.add_subplot(111)
        entries=[]
        for index,pair in enumerate(_collision_pairs(collision)):
            if not isinstance(pair,dict):continue
            candidates=[pair]
            candidates.extend(pair.get('profile') or [])
            endpoint=None
            color=_neighbor_color(index)
            for candidate in candidates:
                reference=candidate.get('reference_point') if isinstance(candidate,dict) else None
                neighbor=candidate.get('neighbor_point') if isinstance(candidate,dict) else None
                if not (isinstance(reference,(list,tuple)) and isinstance(neighbor,(list,tuple)) and len(reference)>=2 and len(neighbor)>=2):
                    continue
                if not all(_finite(v) for v in (*reference[:2],*neighbor[:2])):continue
                x=[float(reference[1]),float(neighbor[1])];y=[float(reference[0]),float(neighbor[0])]
                axis.plot(x,y,color=color,linewidth=1.0,alpha=.65)
                axis.scatter(x,y,s=14,color=['#0057b8',color])
                endpoint=(x[-1],y[-1])
            if endpoint is not None:
                entries.append((str(len(entries)+1),str(pair.get('neighbor_name') or pair.get('neighbor_well_id') or f'邻井{index+1}'),endpoint,color))
        if not entries:
            axis.text(.5,.5,'当前方案没有邻井防碰水平投影结果',ha='center',va='center',transform=axis.transAxes)
        axis.set_xlabel('西（−）/东（+）（m）');axis.set_ylabel('南（−）/北（+）（m）');axis.set_title('邻井防碰水平投影图')
        axis.grid(True,color='#d9d9d9',linewidth=.45);axis.set_aspect('equal',adjustable='datalim')
        if entries:
            # Measure CJK and Latin text in pixels, rather than assuming a
            # character count has a fixed width. Full names are never elided.
            renderer=fig.canvas.get_renderer();properties=FontProperties(family=font,size=8)
            def wrap(text):
                lines=[];line=''
                for char in text:
                    if char=='\n':lines.append(line);line='';continue
                    if line and renderer.get_text_width_height_descent(line+char,properties,False)[0]>fig.dpi*2.64:
                        lines.append(line);line=''
                    line+=char
                return '\n'.join(lines+[line])
            labels=[wrap(f'{number}. {name}') for number,name,_,_ in entries]
            rows=[labels[i:i+2] for i in range(0,len(labels),2)]
            row_heights=[max(label.count('\n')+1 for label in row)*.155+.10 for row in rows]
            legend_height=sum(row_heights)+.12
            plot_height=max(3.6,math.ceil(len(entries)/2)*.16)
            height=plot_height+legend_height+1.2
            fig.set_size_inches(6.7,height)
            fig.subplots_adjust(left=.14,right=.86,top=1-.45/height,bottom=(legend_height+.75)/height)
            y=legend_height-.04
            for row_index,row in enumerate(rows):
                for col,label in enumerate(row):
                    entry_index=row_index*2+col;color=entries[entry_index][3]
                    artist=fig.text(.065+col*.475,y/height,label,fontsize=8,va='top',color=color,linespacing=1.15)
                    artist.set_gid('neighbor-name')
                y-=row_heights[row_index]
            # Split the endpoint callouts into two ordered lanes. Coincident
            # points still get separate, non-overlapping numbers and leaders.
            ordered=sorted(entries,key=lambda entry:(entry[2][1],entry[2][0],int(entry[0])))
            for side,lane in enumerate((ordered[::2],ordered[1::2])):
                for rank,(number,_name,endpoint,color) in enumerate(lane):
                    artist=axis.annotate(number,xy=endpoint,xycoords='data',xytext=(.025 if side==0 else .975,(rank+.5)/len(lane)),textcoords='axes fraction',ha='center',va='center',fontsize=8,color=color,annotation_clip=False,bbox={'boxstyle':'round,pad=.15','fc':'white','ec':color,'lw':.6},arrowprops={'arrowstyle':'-','color':color,'lw':.55})
                    artist.set_gid('neighbor-callout')
        else:fig.tight_layout(pad=1.8)
    return fig


def _collision_horizontal_figure(payload, path):
    fig=_collision_horizontal_plot(payload)
    try:fig.savefig(path,dpi=160,facecolor='white',bbox_inches='tight')
    finally:fig.clear()
    return path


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
        headers += ["工具面角（°）", "滑动比例", "复合比例"]
        keys += ["toolface", "sliding_ratio", "composite_ratio"]
        table=document.add_table(rows=1,cols=len(keys));table.alignment=WD_TABLE_ALIGNMENT.CENTER;table.autofit=False
        widths=[17,15,12,15,15,15,15,15,15,15,15,15]
        for column,width in zip(table.columns,widths):column.width=Mm(width)
        repeat=OxmlElement('w:tblHeader');table.rows[0]._tr.get_or_add_trPr().append(repeat)
        for cell,text in zip(table.rows[0].cells,headers):cell.text=text
        for index,row in enumerate(rows,start+1):
            cells=table.add_row().cells
            for i,key in enumerate(keys):
                value=(row.get('remark') or row.get('source_label')) if key=='remark' else row.get(key,row.get('dogleg_deg_per_30m') if key=='dogleg' else None)
                cells[i].text=(str(value) if value else (f'{index:03d}' if detailed else '')) if key=='remark' else (f"{float(value):.1%}" if _finite(value) else "—") if key in ("sliding_ratio", "composite_ratio") else _number(value)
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
    def collision_table(rows):
        headers=['邻井','本井 MD\nm','邻井 MD\nm','井眼中心距\nm','分离系数 SF','风险等级']
        keys=['neighbor_name','md','neighbor_md','center_distance','sf','risk_level']
        grid=document.add_table(rows=1,cols=len(headers));grid.alignment=WD_TABLE_ALIGNMENT.CENTER;grid.autofit=False
        widths=[34,25,25,32,28,25]
        for column,width in zip(grid.columns,widths):column.width=Mm(width)
        repeat=OxmlElement('w:tblHeader');grid.rows[0]._tr.get_or_add_trPr().append(repeat)
        for cell,text in zip(grid.rows[0].cells,headers):cell.text=text
        data=rows or [{'neighbor_name':'无符合筛选条件的扫描点'}]
        for row in data:
            cells=grid.add_row().cells
            for index,key in enumerate(keys):
                value=row.get(key,row.get('operating_sf') if key=='sf' else None) if isinstance(row,dict) else None
                cells[index].text=str(value) if key in ('neighbor_name','risk_level') and value not in (None,'') else _number(value)
        for row in grid.rows:
            no_split=OxmlElement('w:cantSplit');row._tr.get_or_add_trPr().append(no_split)
            for index,cell in enumerate(row.cells):
                cell.width=Mm(widths[index]);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
                for paragraph in cell.paragraphs:
                    paragraph.alignment=WD_ALIGN_PARAGRAPH.CENTER;paragraph.paragraph_format.space_before=Pt(0);paragraph.paragraph_format.space_after=Pt(0);paragraph.paragraph_format.line_spacing=Pt(10.5)
                    for run in paragraph.runs:run.font.size=Pt(9)
                borders=OxmlElement('w:tcBorders')
                for edge in ('top','left','bottom','right'):
                    border=OxmlElement('w:'+edge);border.set(qn('w:val'),'single');border.set(qn('w:sz'),'4');border.set(qn('w:color'),'000000');borders.append(border)
                cell._tc.get_or_add_tcPr().append(borders)
    selected = payload.get('report_sections')
    selected = set(selected) if isinstance(selected, (list, tuple)) else {'trajectory', 'constraints', 'collision', 'sources'}
    show_trajectory = 'trajectory' in selected
    show_collision = 'collision' in selected
    nodes=payload.get('planning_profile') or payload.get('design_nodes') or []
    points=payload.get('planning_details') or payload.get('trajectory') or []
    if show_trajectory:
        heading('1. 定向井轨道设计')
        heading('1.1 井剖面设计表',2)
        caption('表1-1 井剖面设计表',True)
        if not nodes and points:
            depths={float(value) for row in payload.get('segments',[]) for value in (row.get('start_md'),row.get('end_md')) if _finite(value)}
            depths.update((float(points[0]['md']),float(points[-1]['md'])))
            nodes=[row for row in points if any(abs(float(row['md'])-md)<1e-4 for md in depths)]
        table(nodes)
        heading('1.2 井轨道设计明细表',2)
        caption('表1-2 井轨道设计明细表',True);table(points[:18],True)
        for start in range(18,len(points),38):
            page_break();table(points[start:start+38],True,start)
    if show_trajectory or show_collision:
      with tempfile.TemporaryDirectory(prefix='drilling-report-') as temp:
        if show_trajectory:
            vertical,horizontal,_=_figures(payload,Path(temp))
            page_break();heading('2. 定向井轨道剖面图')
            document.add_picture(str(vertical),width=Mm(165));caption('图2-1 定向井轨道垂直投影图')
            page_break();document.add_picture(str(horizontal),width=Mm(165));caption('图2-2 定向井轨道水平投影图')
        if show_collision:
            page_break();heading('3. 防碰设计')
            collision=payload.get('collision_evaluation') or {}
            constraints=payload.get('constraints') or {}
            center_limit=float(constraints.get('centerline_min_distance_m',5.0))
            sf_limit=float(constraints.get('minimum_sf',1.5))
            rows=_collision_report_rows(collision,center_limit,sf_limit)
            caption('表3-1 井轨道防碰扫描数据',True);collision_table(rows)
            def add_safety_figure(path):
                from PIL import Image
                with Image.open(path) as source:w,h=source.size
                scale=min(165/w,215/h)
                document.add_picture(str(path),width=Mm(w*scale),height=Mm(h*scale))
            sf_figure=_figures({**payload,'trajectory':[]},Path(temp))[-1]
            page_break();add_safety_figure(sf_figure);caption('图3-1 邻井防碰安全系数示意图')
            horizontal_figure=_collision_horizontal_figure(payload,Path(temp)/'collision_horizontal.png')
            page_break();add_safety_figure(horizontal_figure);caption('图3-2 邻井防碰水平投影图')
            if rows:
                sf=collision.get('minimum_sf');distance=collision.get('min_distance',collision.get('minimum_distance'))
                document.add_paragraph(f"1、报告仅保留井眼中心距小于等于 {center_limit:.2f} m 或分离系数小于等于 {sf_limit:.2f} 的点；若某一条件没有命中，则保留该指标的最小点。当前筛选后保留 {len(rows)} 个点。")
                document.add_paragraph(f"2、防碰扫描共评价 {len(_collision_pairs(collision))} 口邻井；全局最小分离系数 {_number(sf)}，最小井眼中心距 {_number(distance)} m。")
            else:document.add_paragraph('当前方案未形成防碰扫描结果，本节不提供安全结论。')
    for paragraph in list(document.paragraphs)+list(section.header.paragraphs)+list(section.footer.paragraphs)+[p for t in document.tables for row in t.rows for cell in row.cells for p in cell.paragraphs]:
        for run in paragraph.runs:
            run.font.name=font
            fonts=run._element.get_or_add_rPr().get_or_add_rFonts()
            for key in ('asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme'):fonts.attrib.pop(qn('w:'+key),None)
            fonts.set(qn('w:eastAsia'),font)
    document.save(path)
    return path
