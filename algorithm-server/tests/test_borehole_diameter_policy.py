import math

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.adapters.source_documents import inspect_document
from app.main import app
from app.shared.trajectory.uncertainty_policy import resolve_sf_defaults


@pytest.mark.parametrize('suffix', ['csv', 'xlsx'])
def test_source_file_extracts_bit_and_caliper_as_distinct_quantities(tmp_path, suffix):
    path = tmp_path / f'井径.{suffix}'
    rows = [('序号', '井深', '钻头（cm）', '井径（cm）'), (1, 1700, 16.51, 18.475), (2, 1725, 16.51, 18.777)]
    if suffix == 'xlsx':
        book = Workbook()
        for row in rows:
            book.active.append(row)
        book.save(path)
    else:
        path.write_text('\n'.join(','.join(map(str, row)) for row in rows), encoding='utf-8-sig')
    report = inspect_document(path)
    assert report['status'] == 'PARSED'
    values = report['metadata']['engineering_tables']['borehole_diameters']
    assert [row['md'] for row in values] == [1700., 1725.]
    assert values[0]['bit_diameter_m'] == pytest.approx(.1651)
    assert values[0]['hole_diameter_m'] == pytest.approx(.18475)
    assert values[1]['source_row'] == 3


def test_unknown_caliper_unit_is_kept_for_review(tmp_path):
    path = tmp_path / '井径.csv'
    path.write_text('井深,井径\n1700,18.475\n', encoding='utf-8-sig')
    report = inspect_document(path)
    row = report['metadata']['engineering_tables']['borehole_diameters'][0]
    assert report['status'] == 'REVIEW_REQUIRED'
    assert 'hole_diameter_m' not in row
    assert row['source_values']['hole_diameter_m'] == '18.475'


def test_auto_method_formula_and_explicit_override():
    assert resolve_sf_defaults('wdw', 'auto', 'auto') == ('pedal_curve', 'sfwpts')
    assert resolve_sf_defaults('md_scalar_radius', 'auto', 'auto') == ('traditional', 'sfs')
    assert resolve_sf_defaults('wdw', 'ellipsoid_scaling', 'auto') == ('ellipsoid_scaling', 'sfs')
    assert resolve_sf_defaults('md_scalar_radius', 'center_vector', 'sfe') == ('center_vector', 'sfe')


def test_scan_uses_each_wells_own_depth_interpolation_and_marks_fallback(tmp_path, monkeypatch):
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'diameter.sqlite'))
    monkeypatch.delenv('DRILLING_SERVICE_TOKEN',raising=False)
    client=TestClient(app)
    def survey(md0, north, profile):
        return {'canonical_coordinates': True, 'stations': [
            dict(north=north,east=0.,tvd=tvd,md=md0+tvd,inclination=0.,azimuth=0.) for tvd in (0.,5.,10.,15.)],
            'uncertainty': {'model_version':'constant_covariance','settings': {'uncertainty_model': {
                'type':'constant_covariance','cov_nev_m2':[[1,0,0],[0,1,0],[0,0,1]]}},
                'diameter_profile':[dict(md=md,hole_diameter_m=diameter) for md,diameter in profile]}}
    payload=dict(reference_well_id=1,reference_survey_version_id=11,reference=survey(0.,0.,[(0.,.2),(10.,.4)]),
        neighbors=[dict(well_id=2,survey_version_id=22,**survey(100.,10.,[(100.,.4),(110.,.8)]))],step=5.,
        error_model=dict(sf_calculation_method='auto',sf_formula_model='auto',distance_method='horizontal_plane',
                         reference_diameter_m=.6,neighbor_diameter_m=1.,model_version='md_scalar_radius'))
    path='/api/algorithm/anti-collision/network-scan'
    response=client.post(path,json=payload)
    assert response.status_code==200,response.text
    result=response.json()
    assert result['sf_formula_model']=='sfwpts'  # reference well covariance model beats the field's scalar recommendation
    profile={r['md']:r for r in result['results'][0]['profile']}
    assert profile[5]['neighbor_md']==105
    assert profile[5]['reference_diameter_m']==pytest.approx(.3)
    assert profile[5]['neighbor_diameter_m']==pytest.approx(.6)
    assert profile[5]['neighbor_diameter_source']=='MEASURED_PROFILE'
    assert profile[5]['sf']==pytest.approx((10-.45)/math.sqrt(2.))
    assert profile[15]['reference_diameter_source']==profile[15]['neighbor_diameter_source']=='FALLBACK'
    assert profile[15]['sf']==pytest.approx((10-.8)/math.sqrt(2.))
    payload['neighbors'][0]['uncertainty']['diameter_profile'][1]['hole_diameter_m']=2.
    edited=client.post(path,json=payload).json()
    assert next(r for r in edited['results'][0]['profile'] if r['md']==5)['neighbor_diameter_m']==pytest.approx(1.2)
