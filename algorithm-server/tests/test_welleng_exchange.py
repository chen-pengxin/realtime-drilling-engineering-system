import csv
from pathlib import Path
import numpy as np
from app.adapters.standard_exchange import export_data, import_data
from app.adapters.welleng_reference import geomagnetic
from app.shared.trajectory.min_curvature import compute_minimum_curvature
from fastapi.testclient import TestClient
from app.main import app


def test_selected_f1a_wbp_is_readable_by_upstream_welleng():
    rows=[{k:float(v) for k,v in r.items()} for r in csv.DictReader((Path(__file__).parent/'fixtures/volve_15_9_f_1_a.csv').open())]
    points=compute_minimum_curvature(rows)
    raw,suffix,_=export_data(points,'wbp',metadata={'wellbore_name':'F-1 A','north_reference':'grid north'})
    restored=import_data(raw,suffix)
    assert len(restored)==103
    np.testing.assert_allclose([[s.md,s.inclination,s.azimuth] for s in restored],[[s.md,s.inclination,s.azimuth] for s in points],atol=.00051,rtol=0)
    np.testing.assert_allclose([[s.north,s.east,s.tvd] for s in restored],[[s.north,s.east,s.tvd] for s in points],atol=.0051,rtol=0)


def test_historic_field_matches_independent_ppigrf_2_1_run():
    # Independent ppigrf 2.1.0 / Python 3.13 reference, returned east/north/up.
    # This avoids the host Python3.15 pandas date conversion crash while still
    # checking an independent IGRF14 synthesis to better than 0.1 nT.
    result=geomagnetic({'latitude':58.441640888888884,'longitude':1.88741875,'date':'2013-08-18','source':'local'})
    fields=result['reference']['field-value']
    expected={'east-intensity':-336.03167827,'north-intensity':15930.40941776,'vertical-intensity':47901.8083454}
    for key,value in expected.items():assert abs(fields[key]['value']-value)<.1
    assert result['local_validity']==[1900,2030]


def test_existing_download_accepts_numeric_well_position_metadata():
    result=TestClient(app).post('/api/algorithm/survey/export',json={
        'stations':[{'md':0,'inclination':0,'azimuth':0,'north':6478566.687,'east':435046.488,'tvd':0}],
        'canonical_coordinates':True,'format':'witsml20',
        'metadata':{'crs':'EPSG:23031','wellhead_north':6478566.687,'wellhead_east':435046.488,'north_reference':'grid north'}})
    assert result.status_code==200,result.text
    restored=import_data(result.content,'xml')
    assert abs(restored[0].north-6478566.687)<1e-6


def test_generic_las_curves_use_existing_document_parser(tmp_path):
    from app.adapters.las_exchange import write_log
    from app.adapters.source_documents import inspect_document
    raw=write_log({'well':[{'mnemonic':'WELL','value':'F-1 A'}], 'curves':[
        {'mnemonic':'DEPT','unit':'M','data':[100,101,102]},
        {'mnemonic':'GR','unit':'GAPI','data':[25,None,28]}]})
    path=tmp_path/'F-1_A.las';path.write_bytes(raw)
    result=inspect_document(path)
    assert not result['trajectories']
    block=next(b for b in result['document']['blocks'] if b['type']=='TABLE')
    assert block['rows'][0]==['DEPT','GR']
    assert block['rows'][2]==[101.,None] and block['columns'][1]['unit']=='GAPI'


def test_projected_ed50_well_position_is_transformed_before_geomagnetic_lookup():
    from pyproj import Transformer
    longitude,latitude=Transformer.from_crs(23031,4326,always_xy=True).transform(435046.488,6478566.687)
    result=geomagnetic({'latitude':58.441640888888884,'longitude':1.88741875,
        'crs':'EPSG:23031','wellhead_east':435046.488,'wellhead_north':6478566.687,
        'date':'2013-08-18','source':'local'})
    assert abs(result['latitude']-latitude)<1e-12
    assert abs(result['longitude']-longitude)<1e-12
    assert abs(result['latitude']-58.441640888888884)>1e-5


def test_grid_bearing_export_derives_convergence_from_source_crs():
    from app.adapters.standard_exchange import _wits_true_bearings
    from pyproj import Proj,Transformer
    north,east=6478566.687,435046.488
    lon,lat=Transformer.from_crs(23031,4230,always_xy=True).transform(east,north)
    convergence=Proj(23031).get_factors(lon,lat).meridian_convergence
    row={'md':145.9,'inclination':0.,'azimuth':10.}
    result=_wits_true_bearings([row],{'north_reference':'grid north','crs':'EPSG:23031','wellhead_north':north,'wellhead_east':east})
    assert abs(result[0]['azimuth']-(10+convergence)%360)<1e-9
    assert row['azimuth']==10.
