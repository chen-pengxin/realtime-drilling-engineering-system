from docx import Document
from app.domain.reports import export_report
from app.domain.planning_report import _collision_report_rows

def test_directional_word_report_has_reference_order_tables_and_three_figures():
    points=[{'md':i*30,'inclination':i,'azimuth':45,'north':i*2,'east':i*2,'tvd':i*29,'remark':'井口' if i==0 else '井底' if i==6 else '', 'dogleg':1,'toolface':0,'sliding_ratio':0.25,'composite_ratio':0.75} for i in range(7)]
    payload={'segments':[],'trajectory':points,'planning_profile':[points[0],points[-1]],'planning_details':points,
             'collision_evaluation':{'minimum_sf':2,'min_distance':20,'results':[{'neighbor_well_id':9,'profile':[{'md':0,'sf':2},{'md':180,'sf':3}]}]}}
    path=export_report('定向井轨道设计',payload,'docx')
    try:
        document=Document(path);text='\n'.join(p.text for p in document.paragraphs)
        assert text.index('1. 定向井轨道设计')<text.index('2. 定向井轨道剖面图')<text.index('3. 防碰设计')
        assert len(document.tables)==3
        assert len(document.tables[0].rows)==3
        assert len(document.tables[1].rows)==8
        assert [c.text for c in document.tables[0].rows[0].cells]==['站点','测深\nm','井斜\n°','网格方位\n°','垂深\nm','北坐标\nm','东坐标\nm','视平移\nm','狗腿度\n°/30m','工具面角（°）','滑动比例','复合比例']
        assert [c.text for c in document.tables[1].rows[1].cells[-3:]]==['0.00','25.0%','75.0%']
        assert len(document.inline_shapes)==4
        assert document.tables[2].rows[0].cells[3].text=='井眼中心距\nm'
        assert round(document.sections[0].page_width.mm)==210
        assert document.tables[0].rows[1].cells[0].text=='井口'
        assert '最小分离系数 2.00' in text
    finally:
        path.unlink(missing_ok=True)


def test_collision_report_keeps_threshold_hits_and_fallback_minima():
    rows = _collision_report_rows({'pairs': [{'neighbor_well_id': 1, 'profile': [
        {'md': 10, 'neighbor_md': 11, 'center_distance': 8, 'sf': 2.0},
        {'md': 20, 'neighbor_md': 21, 'center_distance': 4.0, 'sf': 1.8},
        {'md': 30, 'neighbor_md': 31, 'center_distance': 9.0, 'sf': 1.2},
    ]}]})
    assert {(row['md'], row['center_distance'], row['sf']) for row in rows} == {(20, 4.0, 1.8), (30, 9.0, 1.2)}


def test_circle_audit_labels_distinguish_entry_and_finite_endpoint():
    from app.domain.reports import FIELD_LABELS
    assert FIELD_LABELS['intersection_distance_m']=='入靶点与靶点距离 (m)'
    assert FIELD_LABELS['terminal_distance_m']=='轨迹终点与靶点距离 (m)'
    assert FIELD_LABELS['entry']=='入靶点'


def test_replanning_txt_exports_word_design_tables_without_summary_or_dense_solver_trajectory():
    payload={
        'report_scope':'TRAJECTORY_PLANNING_REPORT',
        'design_name':'模拟再规划方案',
        'status':'SUCCESS',
        'solver':'SLSQP_ECI',
        'planning_profile':[
            {'remark':'规划起点','md':0,'inclination':0,'azimuth':0,'tvd':0,'north':0,'east':0},
            {'remark':'靶点','md':100,'inclination':30,'azimuth':90,'tvd':90,'north':60,'east':20},
        ],
        'planning_details':[{'remark':'全轨迹明细','md':50,'inclination':15,'azimuth':90,'tvd':49,'north':30,'east':10}],
        'trajectory':[{'md':index,'inclination':0,'azimuth':0,'north':0,'east':0,'tvd':index} for index in range(17000)],
        'report_sections':['trajectory','constraints','sources'],
    }
    path=export_report('模拟再规划方案',payload,'txt')
    try:
        raw=path.read_bytes()
        text=raw.decode('utf-8-sig')
        assert '规划结果摘要' not in text
        assert '1.1 井剖面设计表' in text
        assert '1.2 井轨道设计明细表' in text
        assert '站点\t测深（m）\t井斜（°）\t网格方位（°）' in text
        assert text.count('站点\t测深（m）') == 2
        assert '靶点\t100.00\t30.00\t90.00\t90.00\t60.00\t20.00' in text
        assert '全轨迹明细' in text
        assert '16999.00' not in text
        assert len(text.splitlines()) < 15
        assert '求解器\tSLSQP_ECI' not in text
        assert b'\x89PNG' not in raw and b'data:image' not in raw
    finally:
        path.unlink(missing_ok=True)


def test_next_control_txt_uses_single_instruction_rows_not_substep_trajectory():
    payload={
        'report_scope':'TRAJECTORY_PLANNING_REPORT',
        'wellbore':{'well_name':'模拟井','wellbore_name':'主井眼'},
        'trajectory':[{'md':index,'inclination':12,'azimuth':30,'north':index,'east':2,'tvd':index-1} for index in range(6000)],
        'planning_profile':[{'md':index,'inclination':12,'azimuth':30,'north':index,'east':2,'tvd':index-1} for index in range(300)],
        'planning_details':[{'step':1,'end_md':9,'end_inclination':12,'end_azimuth':30,'end_tvd':8,'end_north':9,'end_east':2,'drilling_mode':'滑动','toolface_deg':45,'sliding_ratio':1,'composite_ratio':0}],
    }
    path=export_report('下步规划方案',payload,'txt')
    try:
        text=path.read_text(encoding='utf-8-sig')
        assert '规划结果摘要' not in text
        assert '单根导向控制表' in text
        assert '单根终点测深（m）' in text
        assert '井号	模拟井' not in text and '井眼	主井眼' not in text
        assert '滑动' in text
        assert len(text.splitlines()) < 15
    finally:
        path.unlink(missing_ok=True)


def test_replanning_bundle_includes_txt_export(tmp_path):
    from zipfile import ZipFile
    payload={'report_scope':'TRAJECTORY_PLANNING_REPORT','segments':[],
        'trajectory':[{'md':0,'north':0,'east':0,'tvd':0}],
        'report_sections':['trajectory']}
    path=export_report('模拟再规划方案',payload,'bundle')
    try:
        with ZipFile(path) as archive:
            assert 'drilling-report.txt' in archive.namelist()
            text=archive.read('drilling-report.txt').decode('utf-8-sig')
            assert '1.1 井剖面设计表' in text
            assert '1.2 井轨道设计明细表' in text
            assert '测深（m）' in text
    finally:
        path.unlink(missing_ok=True)


def test_planning_docx_honors_selected_sections_without_generating_unselected_figures(tmp_path, monkeypatch):
    from app.domain import planning_report

    def reject_unselected_figure(*args, **kwargs):
        raise AssertionError('未选中的轨道图和防碰图不应参与 Word 导出')

    monkeypatch.setattr(planning_report, '_figures', reject_unselected_figure)
    monkeypatch.setattr(planning_report, '_collision_horizontal_figure', reject_unselected_figure)
    output = planning_report.export_planning_document(
        tmp_path / 'f51-report.docx',
        'F-51 轨迹再规划报告',
        {
            'report_scope': 'TRAJECTORY_PLANNING_REPORT',
            'report_sections': ['constraints', 'sources'],
            'planning_profile': [],
            'planning_details': [],
            'trajectory': [],
            'collision_evaluation': {},
        },
    )
    assert output.is_file()
    assert output.stat().st_size > 0
