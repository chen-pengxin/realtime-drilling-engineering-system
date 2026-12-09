"""Regressions for the November import/recovery/configuration corrections."""
from pathlib import Path
from copy import deepcopy
import io
import json
import threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import numpy as np
import pytest
from app.adapters.source_documents import inspect_document,export_source_document
from app.adapters.workbook_preview import workbook_view
from app.adapters.welleng_reference import geomagnetic,service_config
from app.domain.engineering_documents import describe_document

ROOT=Path(__file__).resolve().parents[2]


def test_statoil_all_nine_fields_are_restored_without_changing_notes(tmp_path):
    path=tmp_path/'F-1 A_ACTUAL';path.write_text('Well Name: F-1\nSURVEY LIST\nMD Inc Azim TVD Eoffset Noffset East North DLS\n100 0 0 100 2 3 435002 6478003 0\n200 10 20 199 4 5 435004 6478005 3\nFooter kept\n')
    extraction=inspect_document(path)['trajectories'][0]
    changed=deepcopy(extraction['rows']);changed[1].update(inclination=11,azimuth=22,tvd=198,north=6478009,east=435008,dogleg=4)
    output,_,_=export_source_document(path.read_bytes(),path.name,changed,extraction)
    q=tmp_path/'roundtrip';q.write_bytes(output);parsed=inspect_document(q)['trajectories'][0]['rows'][1]
    assert (parsed['inclination'],parsed['azimuth'],parsed['tvd'],parsed['offset_n'],parsed['offset_e'],parsed['north'],parsed['east'],parsed['dogleg'])==(11,22,198,9,8,6478009,435008,4)
    assert output.endswith(b'Footer kept\n')


def test_real_geographic_pdf_313_points_survive_restoration(tmp_path):
    path=ROOT/'docs/evidence/phase1/input/19a_actual_pdf.pdf'
    if not path.exists():pytest.skip('真实Volve原件未随测试环境提供')
    before=path.read_bytes();extraction=inspect_document(path)['trajectories'][0]
    rows=deepcopy(extraction['rows']);rows[5]['inclination']+=.01
    output,_,_=export_source_document(before,path.name,rows,extraction)
    q=tmp_path/'restored.pdf';q.write_bytes(output);result=inspect_document(q)['trajectories'][0]
    assert len(result['rows'])==len(rows)==313
    assert result['rows'][5]['inclination']==rows[5]['inclination']
    assert result['rows'][0]['latitude']==extraction['rows'][0]['latitude']
    for expected,actual in zip(rows,result['rows']):
        for key in ('north','east','offset_north','offset_east'):
            assert actual[key]==pytest.approx(expected[key],abs=.0051)
    assert path.read_bytes()==before


@pytest.mark.parametrize('name',['19a_actual_pdf.pdf','f1a_actual_pdf.pdf'])
def test_compass_pdf_gateway_offset_hint_keeps_absolute_and_site_coordinates(tmp_path,name):
    path=ROOT/'docs/evidence/phase1/input'/name
    if not path.exists():pytest.skip('真实Volve原件未随测试环境提供')
    extraction=inspect_document(path)['trajectories'][0]
    rows=deepcopy(extraction['rows'])
    # SourceRegistry's bilingual column hint also matches COMPASS PDF labels;
    # this must not turn its separate absolute N/E columns into wellhead offsets.
    reference={**extraction['reference'],'coordinates_are_offsets':True}
    output,_,_=export_source_document(path.read_bytes(),path.name,rows,extraction,source_reference=reference)
    q=tmp_path/'restored.pdf';q.write_bytes(output)
    result=inspect_document(q)['trajectories'][0]
    assert len(result['rows'])==len(rows)
    for expected,actual in zip(rows,result['rows']):
        for key in ('md','inclination','azimuth','north','east','tvd','offset_north','offset_east'):
            assert actual[key]==pytest.approx(expected[key],abs=.0051)


def test_engineering_xlsx_cell_boundaries_do_not_become_asset_names():
    result=describe_document('F-1 C design.xlsx','well: | | 15/9-F-1 C | | |\nWellbore: | 15/9-F-1 C |\nDesign: rev7 PLAN')
    assert result['well']=='15/9-F-1' and result['wellbore']=='15/9-F-1 C'
    assert result['wellbore']!='rev7 PLAN'


def test_original_workbook_view_preserves_sheets_formula_style_and_merges():
    from openpyxl import Workbook
    from openpyxl.styles import Font,PatternFill
    w=Workbook();s=w.active;s.title='测斜';s.append(['标题']);s.merge_cells('A1:C1');s['B2']=.125;s['B2'].number_format='0.0%';s['B2'].font=Font(bold=True,color='123456');s['B2'].fill=PatternFill('solid',fgColor='ABCDEF');s['C3']='=B2*2';s.column_dimensions['B'].width=23;w.create_sheet('原件备注')['A1']='原始备注'
    data=io.BytesIO();w.save(data)
    result=workbook_view(data.getvalue(),'source.xlsx');cells={(c['row'],c['column']):c for c in result['cells']}
    assert result['merges']==[{'row':0,'column':0,'rowspan':1,'colspan':3}]
    assert [s['name'] for s in result['sheets']]==['测斜','原件备注']
    assert cells[(1,1)]['text']=='12.5%' and cells[(1,1)]['style']['fontWeight']=='bold'
    assert cells[(1,1)]['style']['color']=='#123456' and cells[(1,1)]['style']['background']=='#ABCDEF'
    assert cells[(2,2)]['formula']=='=B2*2'
    assert workbook_view(data.getvalue(),'source.xlsx',{'sheet':'原件备注'})['cells'][0]['text']=='原始备注'


def test_business_cleaning_retains_mwd_discards_casing_and_bad_values(tmp_path):
    p=tmp_path/'MWD.csv';p.write_text('MD,INC,AZI,WOB,RPM,GR,CasingDiameter\n100,1,2,10,80,25,9.625\n130,2,3,NaN,90,-999.25,9.625\n')
    result=inspect_document(p);records=result['metadata']['business_measurements']['records']
    assert len(records)==2 and records[0]['values']['rpm']==80
    assert 'CasingDiameter' not in json.dumps(records) and 'gamma' not in records[1]['values']
    assert set(result['timings'])>={'decode_and_structure_ms','trajectory_extract_ms','business_clean_and_identity_ms','parse_total_ms'}


def test_native_witsml_logs_keep_source_units_and_separate_bores(tmp_path):
    import zipfile
    def raw(bore):
        return f'''<logs xmlns="http://www.witsml.org/schemas/1series" version="1.4.1.1"><log uid="l"><nameWell>井1</nameWell><nameWellbore>{bore}</nameWellbore><name>随钻记录</name><indexType>measured depth</indexType><nullValue>-999.25</nullValue><logData><mnemonicList>MD,INC,AZI,SPP,CasingDiameter</mnemonicList><unitList>ft,rad,dega,bar,in</unitList><data>100,0.1,20,100,9.625</data><data>200,0.2,30,-999.25,9.625</data></logData></log></logs>'''.encode()
    path=tmp_path/'two.zip'
    with zipfile.ZipFile(path,'w') as z:
        for bore in ('井眼A','井眼B'):z.writestr(f'井1/{bore}/log/data.xml',raw(bore))
    result=inspect_document(path,selection={'wellbore':'井眼B'})
    assert result['status']=='PARSED',result['diagnostics']
    table=result['trajectories'][0];assert table['reference']['wellbore_name']=='井眼B'
    assert table['rows'][0]['md']==pytest.approx(30.48)
    assert table['rows'][0]['inclination']==pytest.approx(np.degrees(.1))
    assert table['rows'][0]['azimuth']==20
    assert 'business_measurements' not in table['reference']
    records=result['metadata']['business_measurements']['records']
    assert len(records)==1 and records[0]['values']['standpipe_pressure']==10
    assert records[0]['units']['md']=='m' and records[0]['units']['inclination']=='deg'
    assert 'CasingDiameter' not in json.dumps(result['document'])
    assert len(result['metadata']['witsml_log_catalogue'])==1


def test_relative_time_mwd_keeps_pressure_and_distinct_resistivity_channels():
    from app.adapters.business_fields import measurements
    d={'blocks':[{'locator':'curve','semantic_type':'LOG_CURVES','rows':[['TIME','DD_PRESS','RD','RM'],[10,200,20,30]],'columns':[{'unit':u} for u in ('s','bar','ohm.m','ohm.m')]}]}
    result=measurements(d);record=result['records'][0]
    assert record['values']['elapsed_time_s']==10 and record['values']['pressure']==20
    assert record['values']['channels']['RD']==20 and record['values']['channels']['RM']==30
    assert 'timestamp' not in record['values']


def test_completion_card_never_substitutes_a_design_depth_for_missing_actual():
    from app.adapters.engineering_tables import engineering_tables
    d={'blocks':[{'type':'TABLE','semantic_type':'SURVEY_STATIONS','locator':'card','rows':[['靶点A','井深','2000',''],['','坐标','E:1 N:2',''],['靶点B','井深','2100','2110'],['','坐标','E:3 N:4','E:5 N:6']]}]}
    points=engineering_tables(d,'',{})['target_points']
    assert len(points)==1 and {key:points[0][key] for key in ('target_no','md','east','north')}=={'target_no':'靶点B','md':2110.,'east':5.,'north':6.}
    assert points[0]['source_locator']=='card' and points[0]['source_row']==3
    d['blocks'][0]['rows'][-1][-1]='E：5\t6'
    assert engineering_tables(d,'',{})['target_points'][0]['north']==6


def test_real_engineering_xlsx_metafile_is_present_in_original_workbook_preview():
    import shutil
    path=ROOT/'docs/evidence/phase1/input/f1c_engineering_xlsx.xlsx'
    if not path.exists() or not (shutil.which('soffice') or shutil.which('libreoffice')):pytest.skip('真实工程原件或Office绘图转换器未安装')
    for sheet in ('table','..'):
        table=workbook_view(path.read_bytes(),path.name,{'sheet':sheet})
        assert table['row_count']>=1 and table['column_count']>=1
        if sheet=='table':
            source={(c['row'],c['column']):c for c in table['cells']}
            assert source[(2,0)]['style']['background']=='#d9d9d9'
    result=workbook_view(path.read_bytes(),path.name,{'sheet':'figure'})
    assert result['row_count']>=66 and result['column_count']>=68
    assert result['images'] and result['images'][0]['source_member'].endswith('.emf')
    assert result['images'][0]['data'].startswith('data:image/png;base64,')


def test_offline_geomagnetic_never_opens_network_and_cache_is_used(monkeypatch):
    import socket
    def deny(*args,**kwargs):raise AssertionError('地磁计算不能连接网络')
    monkeypatch.setattr(socket.socket,'connect',deny)
    for model,day in [('wmm','2026-11-25'),('igrf','2005-10-13')]:
        payload={'latitude':58.123,'longitude':2.123,'date':day,'service':{'source':'local','model':model,'cacheTtlSeconds':60}}
        first=geomagnetic(payload);second=geomagnetic(payload)
        assert first['source'].startswith('local') and second['cache_hit']
        assert first['total_intensity_nt']>0
    with pytest.raises(ValueError):geomagnetic({'latitude':58,'longitude':2,'date':'2026-11-25','source':'bgs'})


@pytest.mark.parametrize('config',[{'source':'bgs'},{'source':'bogus'},{'endpoint':'https://example.com'},{'cacheTtlSeconds':float('inf')}])
def test_geomagnetic_configuration_rejects_external_services_and_invalid_values(config):
    with pytest.raises(ValueError):service_config(config)


def test_uncertainty_view_returns_consistent_covariance_and_principal_axes():
    from app.adapters.uncertainty_view import uncertainty_view
    from app.shared.trajectory.min_curvature import compute_minimum_curvature
    from wellpath.anticollision.error_models.registry import load_model_settings
    rows=[r.to_dict() for r in compute_minimum_curvature([(100,0,0),(130,2,20),(160,4,30)])]
    result=uncertainty_view({'stations':rows,'error_model':{'model_version':'iscwsa_rev0','settings':load_model_settings('iscwsa_rev0'),'k':2}})
    assert result['tie_on_md']==100 and len(result['records'])==3
    for r in result['records']:
        values=np.linalg.eigvalsh(r['covariance_nev_m2']);assert values.min()>-1e-9
        assert r['radius_m']==pytest.approx(np.sqrt(values.max()))
        assert r['expanded_radius_m']==pytest.approx(r['radius_m']*2)
