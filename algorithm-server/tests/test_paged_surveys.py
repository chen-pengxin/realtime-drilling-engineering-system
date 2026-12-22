import io

from docx import Document
from app.adapters.source_documents import inspect_document, export_source_document
from app.shared.trajectory.revisions import preview_revision


def add(doc, rows):
    table = doc.add_table(rows=len(rows), cols=len(rows[0]))
    for row, values in zip(table.rows, rows):
        for cell, value in zip(row.cells, values):
            cell.text = str(value)


def test_paged_history_and_daily_survey_are_independent_and_round_trip(tmp_path):
    doc = Document()
    doc.add_paragraph('测斜方式：无线随钻')
    header = ['测斜日期', '井深(m)', '井斜角(°)', '真方位(°)']
    add(doc, [header, ['01',10,1,5], ['02',20,2,6]])
    doc.add_paragraph('续表')
    add(doc, [header, ['02',20,2,6], ['03',30,3,7], ['03',30,3,7]])
    doc.add_paragraph('钻井日志')
    head = ['日期','井深','日进尺','钻压','转速','本日主要工作','测斜点井深(m)','井斜角(°)','方位角(°)']
    add(doc, [head, ['01',12,12,1,2,'钻进',10,1,5], ['02',14,2,1,2,'循环',10,1,5]])
    add(doc, [head[:6]+['监理']+head[6:], ['03',32,18,1,2,'钻进','甲',30,4,8]])
    path = tmp_path/'测试井钻井工程井史.docx'
    doc.save(path)
    result = inspect_document(path)
    measured, daily = result['trajectories']
    assert [r['md'] for r in measured['rows']] == [10,20,30]
    assert [r['md'] for r in daily['rows']] == [10,30]
    assert measured['reference']['north_reference'] == 'TRUE_NORTH'
    assert measured['label'] == '测斜记录 · 无线随钻'
    assert daily['reference']['survey_source'] == 'DRILLING_LOG'
    assert daily['rows'][1]['source_mapping']['md'] == 7
    assert len(result['metadata']['engineering_tables']['survey']) == 3
    assert len(result['metadata']['engineering_tables']['drilling_logs']) == 3
    for table in (measured,daily):
        preview = preview_revision({**table, 'reference':{**table['reference'], 'meridian_convergence':0}})
        assert not preview['has_error'] and preview['count'] == len(table['rows'])
        edited = [{**r,'inclination':12} for r in table['rows']]
        patched = export_source_document(path.read_bytes(),path.name,edited,table)[0]
        tables = Document(io.BytesIO(patched)).tables
        assert tables[0].cell(2,2).text == tables[1].cell(1,2).text == ('12' if table is measured else '2')
        assert tables[1].cell(2,2).text == tables[1].cell(3,2).text
        assert tables[2].cell(1,7).text == tables[2].cell(2,7).text == ('12' if table is daily else '1')
        assert tables[3].cell(1,8).text == ('12' if table is daily else '4')
        assert tables[3].cell(1,1).text == '32'


def test_headings_units_and_depth_restarts_separate_versions(tmp_path):
    doc = Document()
    header = ['MD (m)', 'Inc (deg)', 'Azi (deg)']
    add(doc, [header,[0,0,0],[10,1,5]])
    add(doc, [header,[0,0,0],[10,1,5]])
    doc.add_paragraph('测斜方式：陀螺')
    add(doc, [header,[20,2,6],[30,3,7]])
    add(doc, [['MD (ft)',*header[1:]],[100,2,6],[110,3,7]])
    path = tmp_path/'测斜.docx'
    doc.save(path)
    result = inspect_document(path)
    assert [len(t['rows']) for t in result['trajectories']] == [2,2,2,2]


def test_pdf_numeric_continuations_keep_page_rows_and_end_before_unrelated_table(tmp_path):
    from reportlab.pdfgen.canvas import Canvas
    import pymupdf
    path = tmp_path/'design.pdf'
    canvas = Canvas(str(path))
    for page, data in enumerate([[['MD (m)','Inc (deg)','Azi (deg)'],[0,0,0],[10,1,5]],
                                 [[20,2,6],[30,3,7]],[[40,4,8]],[[50,5,9]]],1):
        left = 20 if page != 4 else 120
        canvas.grid([left+i*80 for i in range(4)], [700-i*20 for i in range(len(data)+1)])
        for i,row in enumerate(data):
            for j,value in enumerate(row):
                canvas.drawString(left+5+j*80,685-i*20,str(value))
        canvas.drawString(20,760,'Trajectory continuation test report')
        canvas.showPage()
    canvas.save()
    result = inspect_document(path,default_kind='DESIGN')
    tables = result['metadata']['engineering_tables']
    assert [r['md'] for r in tables['design_details']] == [0,10,20,30,40]
    table, = result['trajectories']
    assert [(r['source_page'],r['source_row']) for r in table['rows']] == [(1,2),(1,3),(2,1),(2,2),(3,1)]
    edited = [{**r,'inclination':12} for r in table['rows']]
    data = export_source_document(path.read_bytes(),path.name,edited,table)[0]
    with pymupdf.open(stream=data,filetype='pdf') as pdf:
        assert all('12.00' in pdf[i].get_text() for i in range(3))
        assert '12.00' not in pdf[3].get_text()


def test_repeated_headers_in_a_table_and_conflicts_are_not_silently_discarded(tmp_path):
    doc = Document()
    header = ['测深(m)','井斜(°)','方位(°)']
    add(doc,[header,[1,1,1],[2,2,2],header,[2,3,2],[4,4,4]])
    path = tmp_path/'测斜.docx'
    doc.save(path)
    result = inspect_document(path)
    table, = result['trajectories']
    assert [r['source_row'] for r in table['rows']] == [2,3,5,6]
    preview = preview_revision(table)
    assert preview['has_error'] and any(i['type']=='MD_CONFLICT' for i in preview['issues'])


def test_separate_methods_stay_separate_when_depth_is_continuous(tmp_path):
    doc = Document()
    for i, method in enumerate(['无线随钻','陀螺']):
        doc.add_paragraph('井筒名：主井筒\n测斜方式：'+method)
        add(doc,[['井深(m)','井斜(°)','方位(°)'],[1+2*i,1,1],[2+2*i,2,2]])
    path = tmp_path/'测斜.docx'
    doc.save(path)
    result = inspect_document(path)
    assert [r['label'] for r in result['trajectories']] == ['测斜记录 · 无线随钻','测斜记录 · 陀螺']
    assert all(t['reference']['wellbore_name']=='主井筒' for t in result['trajectories'])


def test_full_snapshot_flag_is_explicit_and_needs_a_wellhead():
    from pathlib import Path
    from json import loads
    folder = Path(__file__).resolve().parent / 'fixtures' / 'f51_snapshot'
    table, = inspect_document(folder/'实钻轨迹.xlsx')['trajectories']
    assert table['reference']['complete_simulation']
    assert table['reference']['coordinates_are_offsets'] is False
    source = loads((folder/'实测数据.json').read_text())
    for original, parsed in zip(source, table['rows'], strict=True):
        assert all(abs(original[field]-parsed[field])<1e-6 for field in ('md','inclination','azimuth','north','east','tvd'))
    assert len(source)==135 and source[-1]['md']==580
