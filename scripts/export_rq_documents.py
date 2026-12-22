"""Produce each new R/Q well's engineering DOCX and actual-survey XLSX input."""
import gzip
import json
from pathlib import Path
import sys

import numpy as np
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]

OUT = ROOT / 'outputs/rq-simulated-20261212'
HEADERS = ['MD（m）', '井斜（°）', '网格方位（°）', 'TVD（m）', '北坐标N（m）', '东坐标E（m）']
TARGET_HEADERS = ['靶点', '北坐标N（m）', '东坐标E（m）', 'TVD（m）', '井斜（°）', '网格方位（°）', '靶区形状', '尺寸（m）']


def tangents(rows):
    inc, azi = np.deg2rad(rows[:, 1]), np.deg2rad(rows[:, 2])
    return np.column_stack([np.sin(inc) * np.cos(azi), np.sin(inc) * np.sin(azi), np.cos(inc)])


def fmt(value):
    return f'{value:.6f}'.rstrip('0').rstrip('.') if isinstance(value, (float, np.floating)) else str(value)


def table(document, rows, widths=None, size=10):
    t = document.add_table(rows=0, cols=len(rows[0]))
    t.style = 'Table Grid'; t.autofit = False
    if widths:
        for column, width in zip(t.columns, widths):
            column.width = Inches(width)
    for i, values in enumerate(rows):
        cells = t.add_row().cells
        for cell, value in zip(cells, values):
            cell.text = fmt(value)
            for p in cell.paragraphs:
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.
                for run in p.runs:
                    run.font.size = Pt(size)
            if i == 0:
                for run in cell.paragraphs[0].runs:
                    run.font.bold = True
                shade = OxmlElement('w:shd'); shade.set(qn('w:fill'), 'E8EDF3')
                cell._tc.get_or_add_tcPr().append(shade)
        trpr = t.rows[-1]._tr.get_or_add_trPr()
        keep = OxmlElement('w:cantSplit'); trpr.append(keep)
        if i == 0:
            repeated = OxmlElement('w:tblHeader'); trpr.append(repeated)
    return t


def base_rows(w, design):
    return [['字段', '内容'], ['区块', w['block']], ['井组', w['group']], ['井名', w['name']],
            ['井眼名称', w['bore']], ['井型', '定向井' if np.max(design[:, 1]) > 0 else '直井'],
            ['施工状态', w['status']], ['井口纵坐标N（m）', float(design[0, 3])],
            ['井口横坐标E（m）', float(design[0, 4])], ['井口TVD（m）', 0],
            ['坐标基准', '模拟平面坐标 网格北 N/E为绝对坐标'], ['测深与垂深基准', '井口为0 向下为正'],
            ['设计模型', '直线-圆弧'], ['设计段数', len(w['segments'])]]


def targets(w, design):
    md = w.get('first_target_md', float(design[-1, 0]))
    row = design[np.argmin(abs(design[:, 0] - md))]
    tol = w.get('constrained_target_tolerance_m', 12.)
    rectangular = 88 <= design[-1, 1] <= 92
    shape = '矩形靶' if rectangular else '圆形靶'
    dimensions = f'纵向±{tol:g}；横向±{tol:g}；上下±{tol:g}' if rectangular else f'半径{tol:g}'
    def target_row(name, station):
        return [name, *map(float, station[[3, 4, 5, 1, 2]]), shape, dimensions]
    result = [target_row('T1', row)]
    if md < design[-1, 0] - 1e-6:
        result.append(target_row('T2', design[-1]))
    return result


def trajectory_rows(a):
    return [[float(v) for v in row[[0, 1, 2, 5, 3, 4]]] for row in a]


def main():
    meta = json.loads((OUT / 'manifest.json').read_text())
    arrays = np.load(OUT / 'trajectories.npz')
    exports = []
    previous={v['well']:v for v in json.loads((OUT/'export-manifest.json').read_text())} if (OUT/'export-manifest.json').exists() else {}
    for w in meta['wells']:
        design, actual = arrays[w['name'] + ':design'], arrays[w['name'] + ':actual']
        folder = OUT / '模拟数据集' / w['block'] / w['group'] / w['name']
        folder.mkdir(parents=True, exist_ok=True)
        d = Document()
        section = d.sections[0]; section.orientation = WD_ORIENT.LANDSCAPE
        section.page_width = Inches(11.7); section.page_height = Inches(8.3)
        section.top_margin = section.bottom_margin = Inches(.55)
        section.left_margin = section.right_margin = Inches(.55)
        for name, size in [('Normal', 11), ('Title', 17), ('Heading 1', 13)]:
            style = d.styles[name]; style.font.name = 'Arial Unicode MS'; style.font.size = Pt(size)
            style.font.color.rgb = RGBColor(0, 0, 0)
            fonts = style.element.get_or_add_rPr().rFonts
            fonts.set(qn('w:eastAsia'), 'Arial Unicode MS')
            for key in ('asciiTheme', 'hAnsiTheme', 'eastAsiaTheme', 'cstheme'):
                fonts.attrib.pop(qn('w:' + key), None)
            style.paragraph_format.space_after = Pt(4)
        for border in d.styles['Title'].element.xpath('./w:pPr/w:pBdr/w:bottom'):
            border.set(qn('w:val'), 'nil')
        d.add_paragraph(w['name'] + ' 钻井工程设计', 'Title')
        d.add_paragraph('1 井基本信息与设计靶点', 'Heading 1')
        info = base_rows(w, design)
        # Two field/value pairs per line keep the engineering cover compact.
        paired = [['字段', '内容', '字段', '内容']]
        fields = info[1:]
        for i in range(0, len(fields), 2):
            paired.append(fields[i] + (fields[i + 1] if i + 1 < len(fields) else ['', '']))
        table(d, paired, [1.4, 3.9, 1.4, 3.9])
        d.add_paragraph('设计靶点表')
        target_rows = targets(w, design)
        table(d, [TARGET_HEADERS] + target_rows, [.45, 1.45, 1.45, 1.15, .85, 1.05, 1.2, 3.0], 9)
        d.add_paragraph('2 定向井轨道设计', 'Heading 1')
        if w['role'] == 'BYPASS':
            d.add_paragraph('绕障类型' + w['case_type'].upper() + '。障碍为邻井' + ('稳斜段' if w['case_type'] in ('a','b') else '圆弧段') + '。原始设计待钻井段存在碰撞风险；实钻截止于首次d1小于20m的测点。首靶点方向线距离d2' + ('在10m至20m之间。' if w['case_type'] in ('b','d') else '不小于20m。'))
        elif w['role'] == 'SEVERE_SF':
            d.add_paragraph('严重防碰案例。正钻井最新测点分离系数SF≤0.5。')
        else:
            d.add_paragraph('设计轨迹与完整实钻轨迹一致。')
        d.add_paragraph('井剖面设计表')
        profile = [['井段', '起始MD（m）', '终止MD（m）', '末端井斜（°）', '末端方位（°）']]
        profile += [[s['label'], s['start_md'], s['end_md'], s['inclination_to'], s['azimuth_to'] % 360] for s in w['segments']]
        table(d, profile, [3., 1.9, 1.9, 1.9, 1.9], 10)
        d.add_page_break()
        d.add_paragraph('井轨道设计明细表', 'Heading 1')
        table(d, [HEADERS] + trajectory_rows(design), [1.7, 1.3, 1.5, 1.7, 2.2, 2.2], 10)
        footer = section.footer.paragraphs[0]
        footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
        field = OxmlElement('w:fldSimple'); field.set(qn('w:instr'), 'PAGE'); footer._p.append(field)
        docx = folder / '设计文档.docx'; d.save(docx)

        u = tangents(actual)
        beta = np.arctan2(np.linalg.norm(np.cross(u[:-1], u[1:]), axis=1), np.einsum('ij,ij->i', u[:-1], u[1:]))
        dls = np.r_[0., np.rad2deg(beta) * 30 / np.diff(actual[:, 0])]
        delta = actual[:, 3:5] - actual[0, 3:5]
        closure = np.linalg.norm(delta, axis=1)
        bearing = np.rad2deg(np.arctan2(delta[:, 1], delta[:, 0])) % 360
        lateral = np.r_[0., np.cumsum(np.linalg.norm(np.diff(actual[:, 3:5], axis=0), axis=1))]
        headings = HEADERS + ['水平位移（m）', '平移方位（°）', '水平长度（m）', '狗腿度（°/30m）', '备注']
        actual_rows = []
        for i, row in enumerate(trajectory_rows(actual)):
            remark = '当前测点' if i == len(actual) - 1 and w['status'] == '正钻井' else ''
            actual_rows.append(row + [float(closure[i]), float(bearing[i]), float(lateral[i]), float(dls[i]), remark])
        survey_rows = [headings] + actual_rows + [[]] + [['实钻靶点信息']] + [TARGET_HEADERS] + target_rows
        payload = {'name': w['name'], 'output': str(folder / '实钻轨迹.xlsx'), 'actual_count': len(actual),
                   'target_title_row': len(actual) + 3, 'target_header_row': len(actual) + 4,
                   'target_count': len(target_rows),
                   'sheets': [{'name': '基本信息', 'rows': info + [['实钻测斜版次', 'V1']]},
                              {'name': '实钻轨迹数据', 'rows': survey_rows}]}
        p = OUT / '表格输入' / (w['name'] + '.json.gz'); p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(gzip.compress(json.dumps(payload, ensure_ascii=False, allow_nan=False).encode()))
        exports.append({'well': w['name'], 'block': w['block'], 'group': w['group'],
                        'docx': str(docx), 'xlsx': payload['output'], 'payload': str(p)})
        print(w['name'], flush=True)
    (OUT / 'export-manifest.json').write_text(json.dumps(exports, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    main()
