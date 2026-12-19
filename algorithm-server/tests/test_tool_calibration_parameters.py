"""Explicit instrument calibration, scoped to the existing welleng budget."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import csv
import hashlib
from pathlib import Path

import numpy as np
import pytest
import welleng
from fastapi.testclient import TestClient
from wellpath.api import calculate_uncertainty
from wellpath.anticollision.error_models.registry import load_model_settings

from app.main import app
from app.tasks.anticollision.parameter_validation import validate_settings
from app.tasks.anticollision.tool_parameters import tool_definition,tool_model_parameters


def settings(name,speed=3000.):
    result=load_model_settings('iscwsa');result['error_model']=name
    # Explicit simulation constants. They are never production defaults.
    result['tool_model_parameters']={'gz_running_speed':speed,'xy_static_gyro_end_inc':15.}
    return result


def fixture():
    rows=[{k:float(v) for k,v in row.items()} for row in csv.DictReader((Path(__file__).parent/'fixtures/volve_15_9_f_1_a.csv').open())]
    # Model interface uses a true-north local frame; this test is a rotational
    # frame with zero convergence, not a field-reference configuration.
    return ([r['md']-rows[0]['md'] for r in rows],[r['inclination'] for r in rows],
            [r['azimuth'] for r in rows],[[r['north'],r['east'],r['tvd']] for r in rows])


@pytest.mark.parametrize('name',['CB_Film_GMS','CB_Film_GMS_Fl','CB_Film_GSS','CB_Film_GSS_Fl'])
def test_continuous_gyro_requires_explicit_missing_calibration_and_uses_it(name):
    original=load_model_settings('iscwsa');original['error_model']=name
    with pytest.raises(ValueError,match='缺少标定参数'):validate_settings(original)
    before=hashlib.sha256(Path(tool_definition(name)['path']).read_bytes()).hexdigest()
    slow=settings(name,1000.);fast=settings(name,4000.)
    validate_settings(slow);validate_settings(fast)
    a=calculate_uncertainty(*fixture(),slow)['covariance_nev_m2']
    b=calculate_uncertainty(*fixture(),fast)['covariance_nev_m2']
    assert np.isfinite(a).all() and np.linalg.eigvalsh(a).min()>=-1e-8
    assert not np.allclose(a,b)
    assert hashlib.sha256(Path(tool_definition(name)['path']).read_bytes()).hexdigest()==before
    assert next(p for p in tool_model_parameters(name) if p['key']=='gz_running_speed')['value'] is None


def test_existing_tool_parameters_endpoint_exposes_chinese_labels_and_no_invented_values():
    response=TestClient(app).get('/api/algorithm/engine/tool-parameters',params={'name':'CB_Film_GMS'})
    assert response.status_code==200
    parameters={p['key']:p for p in response.json()['tool_parameters']}
    assert parameters['gz_running_speed']['required'] and parameters['gz_running_speed']['value'] is None
    assert parameters['gz_running_speed']['label']=='轴向陀螺运行速度'
    assert parameters['xy_static_gyro_end_inc']['unit']=='°'


def test_tool_term_catalog_has_bilingual_names_and_error_categories_for_every_supported_model():
    from app.tasks.anticollision.tool_parameters import tool_terms
    for name in welleng.error.get_error_models():
        for term in tool_terms(name):
            assert term['code'] and term['name_zh'] and term['name_en']
            assert term['category'] in {'systematic','random','global','well','within_pad'}
            assert term['propagation']==term['category']


def test_parallel_instrument_budgets_do_not_leak_calibration():
    args=fixture()
    def run(speed):return calculate_uncertainty(*args,settings('CB_Film_GMS',speed))['covariance_nev_m2']
    expected={speed:run(speed) for speed in (1000.,4000.)}
    with ThreadPoolExecutor(2) as pool:actual=list(pool.map(run,[1000.,4000.]*3))
    for index,result in enumerate(actual):np.testing.assert_allclose(result,expected[(1000.,4000.)[index%2]])


@pytest.mark.parametrize('value',[0.,-1.,float('nan'),True,1e12])
def test_invalid_instrument_running_speed_is_rejected(value):
    with pytest.raises(ValueError,match='运行速度'):validate_settings(settings('CB_Film_GMS',value))


def test_all_62_upstream_models_are_exposed_and_validate_with_explicit_calibration():
    models=welleng.error.get_error_models();assert len(models)>=62
    for name in models:
        selected=load_model_settings('iscwsa');selected['error_model']=name
        fields=tool_model_parameters(name)
        missing={p['key'] for p in fields if p['required'] and p['value'] is None}
        selected['tool_model_parameters']={key:3000. if key.endswith('speed') else 15. for key in missing}
        validate_settings(selected)
