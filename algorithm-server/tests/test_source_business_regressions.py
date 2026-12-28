"""Regressions from the actual Volve/米41-37 source audit."""
import json
import gzip
from pathlib import Path

import pytest

from app.adapters.source_documents import inspect_document, parse_statoil
from app.adapters.engineering_tables import engineering_tables
from app.adapters.business_fields import entity_basic, measurements
from app.adapters.survey_metadata import survey_metadata
from app.adapters.compass_documents import parse_compass
from app.shared.source_values import angle_degrees

FIXTURES=Path(__file__).parent/'fixtures/source_business'


def source_fixture(number):
    """Load only parser input records; no dependency on local audit documents."""
    with gzip.open(FIXTURES/f'{number:02d}.json.gz','rt',encoding='utf-8') as stream:
        return json.load(stream)


def test_http_upload_does_not_use_server_temp_directories_or_well_groups_as_wells(tmp_path):
    from docx import Document
    directory=tmp_path/'j597vbcv'
    directory.mkdir()
    path=directory/'tmp-source.docx'
    doc=Document()
    doc.add_paragraph('米脂地区 米脂井')
    doc.add_paragraph('（米41-37井组，共4口，该井为第3口）')
    doc.add_paragraph('钻井井史')
    doc.save(path)
    result=inspect_document(path,original_name='米41-37YH3井钻井井史.docx')
    assert result['engineering']['well']=='米41-37YH3'
    assert result['engineering']['well_group']=='米41-37'
    assert result['engineering']['directory_well']==''
    assert result['engineering']['identity_evidence']=='原始文件名'
    assert result['metadata']['engineering_tables']['basic']['well']=='米41-37YH3'


@pytest.mark.parametrize('text,expected',[("（西偏）-3°41＇",-3-41/60),("(西偏)3°41",-3-41/60),("-0°30′",-.5),("3°41′30″",3+41/60+30/3600)])
def test_source_dms_keeps_minutes_and_does_not_negate_west_twice(text,expected):
    assert angle_degrees(text)==pytest.approx(expected)


def test_surface_is_not_the_site_offset_origin_and_text_headers_are_matched(tmp_path):
    raw=source_fixture(2)
    text=next(b['text'] for b in raw['blocks'] if b['locator']=='text:original')
    extraction=parse_statoil(text)[0]
    assert extraction.reference['wellhead_north']==6478564.735
    assert extraction.reference['source_offset_origin_north']==pytest.approx(6478563.523)
    assert extraction.rows[0]['offset_north']==1.212
    path=tmp_path/'F-2_PLAN';path.write_text(text,encoding='cp1252')
    result=inspect_document(path)
    basic=result['metadata']['engineering_tables']['basic']
    assert basic['design_depth_m']==3709.15 and 'actual_depth_m' not in basic
    assert basic['well_bottom_east']==433600.922
    assert result['metadata']['business_measurements']['records']==[]
    assert result['engineering']['parent_wellbore']==''
    tool=next(b for b in result['document']['blocks'] if b.get('semantic_type')=='TOOL_PROGRAM')['records'][0]
    assert tool['survey'].startswith('F-2 INJECTOR MAX')
    assert tool['tool_name']=='MAGNETIC, IFR, NON-MAG'


def test_projection_tool_text_cannot_replace_map_zone():
    values=survey_metadata('Geo Datum: European 1950 - Mean\nMap-Zone: Zone 31N (0 E to 6 E)\nPROJECTION : BLIND DRILLING')
    assert values['projection_zone']=='Zone 31N (0 E to 6 E)'
    assert values['crs']=='EPSG:23031'


def test_actual_history_targets_do_not_turn_early_completion_into_target_d():
    raw=source_fixture(18)
    result=engineering_tables(raw,'',{})
    assert [p['name'] for p in result['targets']]==['靶点A','靶点B','靶点C','靶点D','靶点E','靶点E']
    assert [p['target_no'] for p in result['target_points']]==['靶点A','靶点B','靶点C']
    point=result['target_points'][0]
    assert point['lateral_offset']==12.86 and '左偏' in point['lateral_direction']
    assert point['longitudinal_offset']==5.34 and '推后' in point['longitudinal_direction']
    assert '上偏' in point['remark']
    assert result['targets'][-1]['md']==4241
    assert result['basic']['actual_tvd_m']==2434.9
    assert result['basic']['well_bottom_north']==4183170.135
    assert result['basic']['well_bottom_east']==19443791.87


def test_design_form_cleans_once_for_entity_and_wellbore():
    raw=source_fixture(20)
    basic=engineering_tables(raw,'',{'trajectory_kind':'DESIGN'})['basic']
    assert basic['design_depth_m']==4241 and 'actual_depth_m' not in basic
    assert basic['formation']=='8#煤' and basic['drilling_purpose'].startswith('探索深层')
    assert basic['elevation']==1135.927 and basic['kelly_bushing_elevation_m']==1145.527
    assert basic['magnetic_declination']==pytest.approx(-3-41/60)
    entity=entity_basic(raw,{'trajectory_kind':'DESIGN','well_type':'定向井'},basic)['values']['WELL']
    assert entity['well_type']=='定向井' and entity['design_depth_m']==4241
    assert 'actual_depth_m' not in entity
    assert entity['structural_position']=='鄂尔多斯盆地伊陕斜坡'
    assert 'BLOCK' not in entity_basic(raw,{'trajectory_kind':'DESIGN'},basic)['values']


def test_xls_design_auxiliary_curve_is_not_an_actual_measurement():
    raw=source_fixture(17)
    assert measurements(raw)['records']==[]
    survey=engineering_tables(raw,'',{})['survey']
    assert len(survey)==249


def test_mwd_keeps_real_channels_and_stops_at_embedded_target_table():
    raw={'blocks':[{'locator':'sheet:单点','semantic_type':'SURVEY_STATIONS','rows':[
        ['井深(m)','井斜(°)','方位(°)','泵压(MPa)'],[100,20,30,14],[110,21,30,None],
        ['靶点编号','井深(m)','井斜(°)','方位(°)','脱靶距(m)'],[1,112,22,31,1.4],
    ]}]}
    records=measurements(raw)['records']
    assert len(records)==1
    assert records[0]['values']['md']==100 and records[0]['values']['standpipe_pressure']==14


def test_horizontal_target_table_preserves_absolute_coordinates_and_unknown_tolerances():
    from app.adapters.document_structure import semantic_type
    title='表3-4-2  水平段靶点设计表'
    rows=[['靶点编号','北坐标(m)','东坐标(m)','海拔(m)','垂深(m)','砂厚(m)','距顶(m)'],
          ['A点（入靶点）',4163592,18682271,-2340,3851.36,8,2]]
    kind=semantic_type(title,rows,'DESIGN')
    assert kind=='TARGETS'
    tables=engineering_tables({'blocks':[{'type':'TABLE','title':title,'rows':rows,'semantic_type':kind,
                                         'locator':'page:16:table:1'}]},'',{'trajectory_kind':'DESIGN'})
    target,=tables['targets']
    assert (target['north'],target['east'],target['tvd'])==(4163592,18682271,3851.36)
    assert target['shape']=='RECTANGLE' and target['coordinate_type']=='ABSOLUTE'
    assert not set(target)&{'radius','lateral_tolerance_m','vertical_tolerance_m'}


def test_real_multi_report_pages_keep_bores_locales_and_sigma_separate():
    raw=source_fixture(15)
    pages=[{'page':p['page'],'text':p['text'],'lines':[{'text':line.strip()} for line in p['text'].splitlines() if line.strip()]} for p in raw]
    result=parse_compass(pages)
    assert {t['reference']['wellbore_name'] for t in result['trajectories']}=={'F-1','F-1 A','F-1 B'}
    geographic=[t for t in result['trajectories'] if any('纬度' in header for header in t['headers'])]
    assert sorted(len(t['rows']) for t in geographic)==[97,100,103]
    bore=next(t for t in geographic if t['reference']['wellbore_name']=='F-1 B')
    point=next(p for p in bore['rows'] if p['md']==198.5)
    assert point['north']==6478566.69 and point['source_page']==150
    errors=bore['reference']['source_position_uncertainty']
    assert len(errors)==97 and errors[0]['sigma_level']==2.45
    assert 'semi_major_error' in errors[0]


@pytest.mark.parametrize('number',(16,19))
def test_changed_design_keeps_depth_and_both_basis_sections(number):
    raw=source_fixture(number)
    basic=engineering_tables(raw,'',{'trajectory_kind':'DESIGN','change_reason':'提前完钻变更'})['basic']
    assert basic['design_depth_m']==3379
    assert 'actual_depth_m' not in basic


def test_pdf_basis_heading_before_its_subsection_number_keeps_both_sources():
    from app.domain.engineering_documents import describe_document
    result=describe_document('测试1井工程变更设计.pdf','测试1井工程变更设计\n变更依据\n1.2.1\n提前完钻申请。\n设计依据\n1.2.2\n《产能建设部署方案》、标准。')
    assert '提前完钻申请' in result['design_basis'] and '部署方案' in result['design_basis']
