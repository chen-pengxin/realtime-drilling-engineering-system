"""Source form, elevations, targets and profile/detail separation regressions."""
import hashlib
import os
from pathlib import Path

import pytest

from app.adapters.document_structure import semantic_type
from app.adapters.engineering_forms import subject_basic_form
from app.adapters.engineering_tables import engineering_tables
from app.adapters.source_documents import inspect_document
from app.domain.engineering_documents import describe_document


def form(well='测试20-24'):
    return {'type': 'TABLE', 'locator': 'page:5:table:1', 'rows': [
        ['井 号', well, '井 别', '开发井', '井 型', '定向井'],
        ['井口坐标\n（复测，m）', '纵坐标（X）', '4164039.31', '靶点位移（m）', '506.89'],
        ['', '横坐标（Y）', '18676004.94', '靶点方位（º）', '38.86'],
        ['地面海拔（m）', '1470.50（复测）', '', '补心海拔（m）', '1478.50'],
        ['靶心坐标（m）', '纵坐标（X）', '4164434', '大门方向（º）', '305.56'],
        ['', '横坐标（Y）', '18676323', '靶区半径（m）', '≤50'],
        ['中靶垂深（m）', '3767.00', '', '磁 偏 角（º）', '-4.10'],
        ['靶心海拔（m）', '-2288.50', '', '设计垂深（m）', '3916'],
        ['完钻层位', '拉什仲组'],
    ]}


def test_subject_form_excludes_neighbour_and_does_not_conflate_elevation_and_height():
    neighbour = form('邻20-10')
    neighbour['rows'][3] = ['地面海拔（m）', '999', '', '补心海拔（m）', '1007']
    result = subject_basic_form({'blocks': [neighbour, form()]}, '测试20-24')
    assert result['engineering']['ground_elevation_m'] == 1470.5
    assert result['engineering']['kelly_bushing_elevation_m'] == 1478.5
    assert result['basic']['elevation'] == 1470.5
    assert result['basic']['kelly_bushing_elevation_m'] == 1478.5
    assert 'kelly_height' not in result['basic']  # Do not silently invent an 8 m offset.
    assert result['engineering']['design_tvd_m'] == 3916
    assert 'design_depth_m' not in result['engineering']
    target = result['targets'][0]
    assert (target['north'], target['east']) == (4164434, 18676323)
    assert (target['radius'], target['radius_operator']) == (50, '≤')
    assert target['elevation'] == -2288.5 and target['tvd'] == 3767
    assert target['closure_distance'] == 506.89 and target['closure_azimuth'] == 38.86
    assert any(e['raw_value'] == '≤50' for e in result['evidence'])
    result_tables = engineering_tables({'blocks': []}, '', {'subject_basic_form': result})
    # Coordinates rounded in the form yield slightly different geometry. Keep the printed values.
    from tools.backfill_engineering_tables import target_type
    assert target_type(result_tables['targets'][0]) == 'CIRCLE'
    assert result_tables['targets'][0]['closure_distance'] == 506.89
    assert result_tables['targets'][0]['closure_azimuth'] == 38.86
    assert result_tables['basic']['kelly_bushing_elevation_m'] == 1478.5


def test_well_site_is_extracted_from_relationship_with_spaced_well_code():
    text = '井号：测试20-24\n测试 20-24 井属于测试 21-23 井场位实施第 2 口井。'
    descriptor = describe_document('测试20-24井钻井工程设计.pdf', text)
    assert descriptor['well'] == '测试20-24'
    assert descriptor['well_group'] == '测试21-23'
    # A project organisation alone is not a field/site.
    descriptor = describe_document('测试20-24井史.doc', '宁榆天然气评价项目组\n测试20-24井史')
    assert descriptor['well_group'] == ''


def test_design_nodes_keep_all_named_rows_and_details_join_without_node_duplicates():
    header = ['站点', '测深\nm', '井斜\n°', '网格方位\n°', '垂深\nm', '北坐标\nm', '东坐标\nm', '视平移\nm', '狗腿度\n°/30m']
    nodes = [header, ['井口', 0, 0, 0, 0, 0, 0, 0, 0],
             ['调整完', 460, 0, 0, 459.96, 2.41, -2.41, .36, 1.5],
             ['井底', 3986.77, 14.91, 39.25, 3916, 425.41, 343.15, 546.56, 0]]
    first = [header, nodes[1], nodes[2]]
    second = [header, ['129', 3960, 14.91, 39.25, 3890.13, 420.07, 338.8, 539.67, 0], nodes[3]]
    blocks = []
    for locator, title, rows in [('nodes', '表3-5-2 定向井剖面设计表', nodes),
                                 ('detail1', '表3-5-3 定向井轨道设计明细表', first),
                                 ('detail2', '表3-5-3 定向井轨道设计明细表', second)]:
        blocks.append({'type': 'TABLE', 'locator': locator, 'title': title, 'rows': rows,
                       'semantic_type': semantic_type(title, rows, 'DESIGN')})
    result = engineering_tables({'blocks': blocks}, '', {})
    assert [r['remark'] for r in result['design_nodes']] == ['井口', '调整完', '井底']
    assert len(result['design_details']) == 4
    assert len({r['md'] for r in result['design_details']}) == 4
    assert result['locators']['design_nodes'] == 'nodes:header:1'
    assert result['locators']['design_details'] == 'detail1:header:1'
    assert result['design_nodes'][1]['apparent_horizontal_length'] == .36


@pytest.mark.skipif(not os.environ.get('DRILLING_REAL_DESIGN_PDF'), reason='Set DRILLING_REAL_DESIGN_PDF to a local source PDF')
def test_real_design_pdf_source_values_and_complete_profile():
    path = Path(os.environ['DRILLING_REAL_DESIGN_PDF'])
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    parsed = inspect_document(path)
    assert parsed['status'] == 'PARSED'
    assert parsed['engineering']['well_group'] == '李21-23'
    assert parsed['engineering']['actual_depth_m'] is None
    tables = parsed['metadata']['engineering_tables']
    assert tables['basic']['elevation'] == 1470.5
    assert tables['basic']['kelly_bushing_elevation_m'] == 1478.5
    assert tables['basic']['design_tvd_m'] == 3916
    assert 'kelly_height' not in tables['basic']
    assert len(tables['targets']) == 1
    assert tables['targets'][0]['closure_distance'] == 506.89
    assert tables['targets'][0]['north'] == 4164434
    assert tables['targets'][0]['east'] == 18676323
    assert len(tables['design_nodes']) == 9
    assert tables['design_nodes'][4]['remark'] == '调整完'
    assert tables['design_nodes'][5]['md'] == 1800
    assert len(tables['design_details']) == 129
    assert len({r['md'] for r in tables['design_details']}) == 129
    assert tables['design_details'][-1]['md'] == 3986.77
    assert before == hashlib.sha256(path.read_bytes()).hexdigest()
