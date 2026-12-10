from pathlib import Path
from zipfile import ZipFile
import pytest
from docx import Document
from openpyxl import load_workbook
from app.domain.reports import export_report, _anticollision_snapshot, _structured_sections


def report_payload(scope='ANTI_COLLISION_NETWORK_REPORT'):
    neighbors=[{'well_id':7,'well_name':'模拟邻井','wellbore_id':i,'wellbore_name':f'井眼{i}','survey_version_id':100+i} for i in range(1,8)]
    pairs=[{'neighbor_well_id':7,'neighbor_survey_version_id':100+i,'profile':[
        {'md':md,'neighbor_md':md+1,'center_distance':20+i,'horizontal_distance':10,'normal_distance':12,'distance_d':9,'reference_radius':1,'neighbor_radius':1,'error_envelope_radius':2,'net_distance':18,'sf':2+i/10+md/1000,'risk_level':'BLUE','reference_point':[md,0,md],'neighbor_point':[md,20+i,md]}
        for md in (0,100,200)]} for i in range(1,8)]
    return {'report_scope':scope,'wellbore':{'well_name':'模拟测试井'},'neighbors':neighbors,'results':pairs,'trajectory':[{'md':0,'north':0,'east':0,'tvd':0},{'md':200,'north':200,'east':0,'tvd':200}]}


def test_same_well_multiple_bores_remain_distinct_in_reports():
    snapshot=_anticollision_snapshot(report_payload())
    pairs=snapshot['collision_evaluation']['pairs']
    assert len(pairs)==7
    assert len({pair['neighbor_name'] for pair in pairs})==7
    assert {pair['neighbor_survey_version_id'] for pair in pairs}==set(range(101,108))


@pytest.mark.parametrize('scope',['ANTI_COLLISION_NETWORK_REPORT','ANTI_COLLISION_DAILY_REPORT'])
@pytest.mark.parametrize('fmt',['docx','xlsx','pdf'])
def test_collision_report_formats_keep_center_distance_and_all_curves(scope,fmt):
    payload=report_payload(scope)
    path=export_report('模拟井防碰评价',payload,fmt)
    forbidden=('水平投影距','法面投影距','水平距','法面距','误差包络','净距','公式距离')
    try:
        if fmt=='docx':
            document=Document(path)
            assert len(document.inline_shapes)==2
            headings=[p.text for p in document.paragraphs if p.style.name.startswith('Heading')]
            assert len(headings)==4
            headers=[cell.text for cell in document.tables[1].rows[0].cells]
            assert len(headers)==7 and any('中心距' in h for h in headers)
            assert not any(word in ' '.join(headers) for word in forbidden)
        elif fmt=='xlsx':
            book=load_workbook(path)
            headers=[cell.value for cell in book['井轨道防碰扫描数据'][2]]
            assert len(headers)==7 and not any(word in ' '.join(headers) for word in forbidden)
            chart=book['邻井防碰安全系数示意图']._charts[0]
            assert chart.legend.position=='b' and len(chart.series)==7
            colors=[series.graphicalProperties.line.solidFill.srgbClr for series in chart.series]
            assert len(set(colors))==7
        else:
            import fitz
            with fitz.open(path) as document:
                text=''.join(page.get_text() for page in document)
                assert all(title in text for title in ['井眼基本信息','井轨道防碰扫描数据','邻井防碰安全系数示意图','防碰井网水平投影图'])
                assert not any(word in text for word in forbidden)
        sections=_structured_sections(_anticollision_snapshot(payload))
        headers=next(headers for name,headers,_ in sections if name=='anti_collision_scan')
        assert headers==['neighbor_name','neighbor_well_id','md','neighbor_md','center_distance','sf','risk_level']
    finally:
        Path(path).unlink(missing_ok=True)


def test_many_neighbor_chart_stays_within_word_page_and_uses_configured_thresholds():
    from app.domain.planning_report import _collision_report_rows
    payload=report_payload()
    payload['neighbors']=[{'well_id':i,'well_name':f'模拟区块F-邻井组-{i:02d}','wellbore_id':i,'wellbore_name':f'模拟长名称井眼-{i:02d}','survey_version_id':100+i} for i in range(1,56)]
    template=payload['results'][0]
    payload['results']=[{**template,'neighbor_well_id':i,'neighbor_survey_version_id':100+i} for i in range(1,56)]
    path=export_report('模拟井防碰评价',payload,'docx')
    try:
        document=Document(path)
        assert len(document.inline_shapes)==2
        assert document.inline_shapes[0].height<=8*914400+1
        assert len(_anticollision_snapshot(payload)['collision_evaluation']['pairs'])==55
    finally:Path(path).unlink(missing_ok=True)
    collision={'pairs':[{'neighbor_name':'A','profile':[{'md':0,'center_distance':6,'sf':2},{'md':1,'center_distance':7,'sf':2.2},{'md':2,'center_distance':20,'sf':3}]}]}
    assert {row['md'] for row in _collision_report_rows(collision,7.5,2.3)}=={0,1}


@pytest.mark.parametrize('count',[7,55])
def test_horizontal_projection_keeps_all_geometry_and_nonoverlapping_labels(count,tmp_path):
    from app.domain.planning_report import _collision_horizontal_plot
    from matplotlib.text import Text
    names=[f'模拟区块D-邻井组{i:02d}-同井多井眼-超长名称-井眼{i:02d}' for i in range(count)]
    payload={'collision_evaluation':{'pairs':[
        {'neighbor_name':name,'profile':[
            {'reference_point':[md,0,md],'neighbor_point':[md,20,md]} for md in (0,100,200)]}
        for name in names]}}
    fig=_collision_horizontal_plot(payload)
    try:
        fig.canvas.draw();renderer=fig.canvas.get_renderer()
        labels=fig.findobj(lambda artist:isinstance(artist,Text) and artist.get_gid()=='neighbor-name')
        callouts=fig.findobj(lambda artist:isinstance(artist,Text) and artist.get_gid()=='neighbor-callout')
        assert len(labels)==len(callouts)==count
        assert len(fig.axes[0].lines)==count*3
        assert [''.join(label.get_text().splitlines()) for label in labels]==[f'{i+1}. {name}' for i,name in enumerate(names)]
        boxes=[label.get_window_extent(renderer) for label in labels]
        boxes.extend(callout.get_bbox_patch().get_window_extent(renderer) for callout in callouts)
        for i,box in enumerate(boxes):
            assert fig.bbox.contains(box.x0,box.y0) and fig.bbox.contains(box.x1,box.y1)
            assert all(not box.overlaps(other) for other in boxes[i+1:])
        fig.savefig(tmp_path/'horizontal.png',dpi=160,bbox_inches='tight')
    finally:fig.clear()


def test_horizontal_projection_skips_invalid_coordinates_without_losing_valid_neighbor():
    from app.domain.planning_report import _collision_horizontal_plot
    fig=_collision_horizontal_plot({'collision_evaluation':{'pairs':[None,{'neighbor_name':'测试井','profile':[
        {'reference_point':['bad',0],'neighbor_point':[1,2]},
        {'reference_point':[0,0],'neighbor_point':[float('nan'),2]},
        {'reference_point':[0,0],'neighbor_point':[1,2]}]}]}})
    try:
        fig.canvas.draw()
        assert len(fig.axes[0].lines)==1
        assert len([text for text in fig.texts if text.get_gid()=='neighbor-name'])==1
    finally:fig.clear()
