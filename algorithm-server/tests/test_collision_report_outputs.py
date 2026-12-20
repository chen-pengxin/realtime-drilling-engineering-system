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


def test_excel_native_scatter_series_cover_every_scan_and_track_point():
    import base64,io
    from PIL import Image

    payload=report_payload()
    payload['results']=payload['results'][:2]
    methods=('closest','normal_plane','horizontal_plane')
    for pair in payload['results']:
        pair['profile']=[{**point,'distance_method':method} for point in pair['profile'] for method in methods]
    payload['report_trajectories']=[{'label':'本井','points':payload['trajectory']}]
    png=io.BytesIO();Image.new('RGB',(8,8)).save(png,format='PNG')
    payload['report_images']={key:'data:image/png;base64,'+base64.b64encode(png.getvalue()).decode() for key in ('sf','horizontal')}
    path=export_report('模拟井散点图',payload,'xlsx')
    try:
        book=load_workbook(path)
        try:
            sf=book['邻井防碰安全系数示意图']._charts[0].series
            xy=book['防碰井网水平投影图']._charts[0].series
            assert book['SF曲线数据'].max_row==19
            assert len(sf)==6 and len(xy)==1
            for index,series in enumerate(sf):
                first=2+3*index
                assert series.xVal.numRef.f.split('!')[-1]==f'$C${first}:$C${first+2}'
                assert series.yVal.numRef.f.split('!')[-1]==f'$D${first}:$D${first+2}'
                assert series.marker.symbol=='circle'
            assert xy[0].xVal.numRef.f.split('!')[-1]=='$C$2:$C$3'
            assert xy[0].yVal.numRef.f.split('!')[-1]=='$B$2:$B$3'
        finally:book.close()
    finally:path.unlink(missing_ok=True)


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
            assert len(headings)==3
            assert not any('基本信息' in h for h in headings)
            headers=[cell.text for cell in document.tables[0].rows[0].cells]
            assert len(headers)==8 and any('中心距' in h for h in headers)
            assert not any(word in ' '.join(headers) for word in forbidden)
        elif fmt=='xlsx':
            book=load_workbook(path)
            headers=[cell.value for cell in book['井轨道防碰扫描数据'][2]]
            assert len(headers)==8 and not any(word in ' '.join(headers) for word in forbidden)
            assert '井眼基本信息' not in book.sheetnames
            assert len(book['邻井防碰安全系数示意图']._images)==1
            assert len(book['防碰井网水平投影图']._images)==1
            assert book['SF曲线数据'].max_row==22
            assert book['井网水平投影数据'].max_row>1
        else:
            import fitz
            with fitz.open(path) as document:
                text=''.join(page.get_text() for page in document)
                assert all(title in text for title in ['井轨道防碰扫描数据','邻井防碰安全系数示意图','防碰井网水平投影图'])
                assert '基本信息' not in text
                assert not any(word in text for word in forbidden)
        sections=_structured_sections(_anticollision_snapshot(payload))
        headers=next(headers for name,headers,_ in sections if name=='anti_collision_scan')
        assert headers==['sequence','neighbor_name','distance_method','md','neighbor_md','center_distance','sf','risk_level']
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


def test_selected_rows_keep_zero_md_each_method_and_threshold_order():
    from app.domain.reports import _anticollision_scan_rows
    payload=report_payload()
    pair=payload['results'][0]
    pair['profile']=[{**pair['profile'][0],'distance_method':method,'sf':2.4} for method in ('closest','normal_plane','horizontal_plane')]+[{**pair['profile'][1],'sf':3}]
    payload['results']=[pair];payload['neighbors']=payload['neighbors'][:1]
    rows=_anticollision_scan_rows(_anticollision_snapshot(payload))
    assert len(rows)==3
    assert [r['md'] for r in rows]==[0,0,0]
    assert [r['distance_method'] for r in rows]==['最近距离','法平面距离','水平面距离']
    assert [r['sequence'] for r in rows]==[1,2,3]
    assert all(r['risk_level']=='安全' for r in rows)


def test_browser_pngs_are_embedded_without_redrawing_and_table_matches_snapshot(monkeypatch):
    import base64,io
    from PIL import Image
    from app.domain import planning_report
    png=io.BytesIO();Image.new('RGB',(700,400),'#1576b9').save(png,format='PNG');data=png.getvalue()
    payload=report_payload();payload['report_images']={key:'data:image/png;base64,'+base64.b64encode(data).decode() for key in ('sf','horizontal')}
    payload['report_scan_rows']=[{'neighbor_name':'页面邻井 / 井眼1','distance_method':'normal_plane','md':0,'neighbor_md':0,'center_distance':12.3456,'sf':2.3,'risk_level':'YELLOW'}]
    def forbidden(*args,**kwargs):raise AssertionError('Browser images must not be redrawn')
    monkeypatch.setattr(planning_report,'_figures',forbidden)
    for fmt in ('xlsx','docx','pdf','bundle'):
        path=export_report('防碰页面一致性',payload,fmt)
        try:
            if fmt in ('xlsx','docx'):
                with ZipFile(path) as archive:
                    images=[archive.read(name) for name in archive.namelist() if '/media/' in name]
                    assert images and all(image==data for image in images)
                if fmt=='xlsx':
                    book=load_workbook(path);sheet=book['井轨道防碰扫描数据']
                    assert [c.value for c in sheet[2]]==['序号','井号 / 井眼','扫描方法','本井测深（m）','邻井测深（m）','两井间中心距离（m）','分离系数','风险等级']
                    assert [c.value for c in sheet[3]]==[1,'页面邻井 / 井眼1','法平面距离',0,0,12.3456,2.3,'关注']
                    assert sheet.max_row==3
            elif fmt=='pdf':
                import fitz
                with fitz.open(path) as document:
                    assert sum(len(page.get_images()) for page in document)==2
                    assert '页面邻井' in ''.join(page.get_text() for page in document)
            else:
                with ZipFile(path) as archive:
                    assert {'drilling-report.xlsx','drilling-report.docx','drilling-report.pdf','collision-sf.png','collision-horizontal.png'}<=set(archive.namelist())
                    assert archive.read('collision-sf.png')==data
                    assert 'network-results.svg' not in archive.namelist()
        finally:Path(path).unlink(missing_ok=True)


def test_summary_without_profile_never_fabricates_scan_station():
    from app.domain.reports import _anticollision_scan_rows
    payload=report_payload();payload['results'][0]['profile']=[];payload['results']=payload['results'][:1];payload['neighbors']=payload['neighbors'][:1]
    payload['results'][0].update(min_distance=3,sf=1)
    assert _anticollision_scan_rows(_anticollision_snapshot(payload))==[]


def test_report_column_units_follow_each_page_field():
    from app.domain.reports import _anticollision_headers
    headers=_anticollision_headers({'report_column_units':{'md':'ft','neighbor_md':'m','center_distance':'cm'}})
    assert headers[3:6]==['本井测深（ft）','邻井测深（m）','两井间中心距离（cm）']

@pytest.mark.parametrize('fmt',['xlsx','docx','pdf','bundle'])
def test_complete_collision_delivery_keeps_all_curves_figures_and_exact_daily_stations(fmt):
    import base64,io,json
    from PIL import Image
    from app.domain.reports import COLLISION_FIGURES
    images={}
    for index,key in enumerate(COLLISION_FIGURES):
        png=io.BytesIO();Image.new('RGB',(640,360),('#2563eb','#16a34a','#dc2626')[index]).save(png,format='PNG')
        images[key]='data:image/png;base64,'+base64.b64encode(png.getvalue()).decode()
    payload=report_payload('ANTI_COLLISION_DAILY_REPORT')
    payload.update(report_content_version=1,report_images=images,report_scope='ANTI_COLLISION_DAILY_REPORT',
        report_scan_rows=[{'sequence':i+1,'neighbor_name':f'页面邻井{i+1}','distance_method':'closest','md':i*10,'neighbor_md':i*10+1,'center_distance':12+i,'sf':2.2+i/10,'risk_level':'BLUE'} for i in range(3)],
        date='2026-12-15',daily_coverage='OBSERVED',point_count=2,from_md=10,to_md=20,
        trajectory=[{'md':10,'inclination':20,'azimuth':30,'tvd':9,'north':4,'east':5},{'md':20,'inclination':25,'azimuth':35,'tvd':18,'north':8,'east':9}],
        report_trajectories=[{'label':'模拟正钻井','points':[{'md':10,'north':4,'east':5},{'md':20,'north':8,'east':9}]}])
    expected_profile=sum(len(pair['profile']) for pair in payload['results'])
    path=export_report('2026-12-15 防碰日报',payload,fmt)
    try:
        if fmt=='bundle':
            with ZipFile(path) as archive:
                assert {'drilling-report.xlsx','drilling-report.docx','drilling-report.pdf','collision-sf.png','collision-cylinder.png','collision-horizontal.png'}<=set(archive.namelist())
                assert set(json.loads(archive.read('manifest.json'))['graphics']) >= {'collision-sf.png','collision-cylinder.png','collision-horizontal.png'}
                book=load_workbook(io.BytesIO(archive.read('drilling-report.xlsx')))
                doc=Document(io.BytesIO(archive.read('drilling-report.docx')))
                import fitz
                pdf=fitz.open(stream=archive.read('drilling-report.pdf'),filetype='pdf')
        else:
            book=load_workbook(path) if fmt=='xlsx' else None
            doc=Document(path) if fmt=='docx' else None
            pdf=__import__('fitz').open(path) if fmt=='pdf' else None
        if book:
            assert book['完整扫描数据'].max_row==expected_profile+1
            assert [book['完整扫描数据'].cell(1,c).value for c in range(1,9)]==['序号','井号 / 井眼','扫描方法','本井测深（m）','邻井测深（m）','两井间中心距离（m）','分离系数','风险等级']
            assert book['当日实钻测斜数据'].max_row==3
            assert [book['当日实钻测斜数据'].cell(2,c).value for c in range(1,7)]==[10,20,30,9,4,5]
            assert len(book['邻井防碰安全系数示意图']._images)==len(book['安全圆柱防碰扫描图']._images)==len(book['防碰井网水平投影图']._images)==1
            assert '日报日期' in [row[0].value for row in book['评价与报表范围'].iter_rows(min_row=2)]
        if doc:
            assert len(doc.inline_shapes)==3
            assert len(doc.tables)==4
            assert len(doc.tables[2].rows)==expected_profile+1
            assert len(doc.tables[3].rows)==3
            assert [cell.text for cell in doc.tables[2].rows[0].cells]==['序号','井号 / 井眼','扫描方法','本井测深（m）','邻井测深（m）','两井间中心距离（m）','分离系数','风险等级']
            assert '2026-12-15' in doc.paragraphs[0].text
        if pdf:
            assert sum(len(page.get_images()) for page in pdf)==3
            text=''.join(page.get_text() for page in pdf)
            assert all(title in text for title in ('井轨道防碰扫描数据','完整扫描数据','邻井防碰安全系数示意图','安全圆柱防碰扫描图','防碰井网水平投影图','当日实钻测斜数据'))
            assert '2026-12-15' in text and '25' in text and '35' in text
            pdf.close()
    finally:Path(path).unlink(missing_ok=True)
