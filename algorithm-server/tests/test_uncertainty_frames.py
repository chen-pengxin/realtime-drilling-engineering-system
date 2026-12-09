"""Nonzero-convergence regression against the original numerical kernels."""
from copy import deepcopy
import csv
from pathlib import Path

import numpy as np
import pytest
from wellpath.api import calculate_uncertainty
from wellpath.anticollision import uncertainty as native
from wellpath.anticollision.error_models.iscwsa.model import make_survey as original_survey
from wellpath.anticollision.error_models.registry import load_model_settings
from wellpath.anticollision.error_models.propagation import rev0_covariance, wdw_covariance

from app.tasks.anticollision.evaluation import ErrorModelConfig, _prepare
from app.tasks.anticollision.uncertainty_frames import convergence, rotation, rotate_covariance
from app.tasks.replanning.trajectory_planning import _survey
from app.shared.trajectory.min_curvature import compute_minimum_curvature


def profile(kind='iscwsa', gamma=-.9480716836052889):
    settings=load_model_settings(kind)
    if kind=='iscwsa':
        settings['header'].update(latitude=58.441640888888884,longitude=1.88741875,
            b_total=50520.,dip=71.62,declination=-1.14)
    return {'model_version':kind,'settings':settings,
            'calculation_frame':{'north_reference':'GRID_NORTH','meridian_convergence':gamma}}


def bound(kind='iscwsa',gamma=-.9480716836052889):
    return ErrorModelConfig().for_survey(profile(kind,gamma)).resolved()


def geometry():
    return compute_minimum_curvature([(0,10,20),(30,20,30),(60,30,45),(90,35,60)],
                                    origin=(6478566.,435046.,100.))


def arrays(rows):
    return (np.asarray([s.md for s in rows]),np.asarray([s.inclination for s in rows]),
            np.asarray([s.azimuth for s in rows]),np.asarray([[s.north,s.east,s.tvd] for s in rows]))


def test_volve_grid_covariance_matches_true_north_welleng_and_preserves_geometry():
    path=Path(__file__).parent/'fixtures/volve_15_9_f_1_a.csv'
    records=list(csv.DictReader(path.open()))
    rows=compute_minimum_curvature([(float(r['md'])-float(records[0]['md']),float(r['inclination']),float(r['azimuth'])) for r in records],origin=(6478566.,435046.,145.9))
    md,inc,azi,pos=arrays(rows);settings=bound();before=deepcopy(settings)
    gamma=settings['_calculation_frame']['meridian_convergence']
    independent=deepcopy(settings);independent['header'].update(azi_reference='true',convergence=gamma)
    truth=original_survey(md,inc,(azi+gamma)%360.,pos,independent)
    expected=rotate_covariance(truth.cov_nev,rotation(-gamma))
    actual=calculate_uncertainty(md,inc,azi,pos,settings)['covariance_nev_m2']
    np.testing.assert_allclose(actual,expected,rtol=1e-11,atol=1e-10)
    assert settings==before and np.linalg.eigvalsh(actual).min()>-1e-8
    _,display_positions,_,_,prepared=_prepare(rows,30.,ErrorModelConfig(model_version='iscwsa',settings=settings))
    np.testing.assert_allclose(display_positions[0],pos[0])
    np.testing.assert_allclose(display_positions[-1],pos[-1])
    assert len(prepared['covariance_nev_m2'])==len(display_positions)


@pytest.mark.parametrize('kind',['iscwsa_rev0','wdw'])
def test_propagated_models_return_true_north_result_rotated_into_grid(kind):
    md,inc,azi,pos=arrays(geometry());gamma=23.;matrix=rotation(gamma)
    settings=bound(kind,gamma)
    settings['start_cov_nev_m2']=[[4.,.3,.2],[.3,1.,0.],[.2,0.,2.]]
    before=deepcopy(settings)
    parameters=settings['uncertainty_model'].get('parameters',{})
    if kind=='iscwsa_rev0':
        truth=rev0_covariance(md,inc,azi+gamma,(pos-pos[0])@matrix.T,parameters)['cov']
    else:
        truth=wdw_covariance(md,inc,azi+gamma,parameters)['cov']
    expected=rotate_covariance(truth,matrix.T)+settings['start_cov_nev_m2']
    actual=calculate_uncertainty(md,inc,azi,pos,settings)['covariance_nev_m2']
    np.testing.assert_allclose(actual,expected,atol=1e-10)
    assert settings==before


def test_native_planning_neighbor_keeps_grid_positions_and_uses_same_covariance():
    rows=geometry();settings=bound();md,inc,azi,pos=arrays(rows)
    result=native.load_neighbor({'name':'reference','survey':_survey(rows,settings)},'.')
    np.testing.assert_allclose(result['positions'],pos,atol=1e-9)
    np.testing.assert_allclose(result['azi'],azi,atol=1e-12)
    np.testing.assert_allclose(result['cov'],calculate_uncertainty(md,inc,azi,pos,settings)['covariance_nev_m2'])


def test_native_planned_covariance_honors_instrument_calibration_and_grid(monkeypatch):
    from types import SimpleNamespace
    rows=geometry();md,inc,azi,pos=arrays(rows)
    monkeypatch.setattr(native,'path_at',lambda problem,e,query:(pos,inc,azi))
    values=[]
    for speed in (1000.,4000.):
        settings=bound();settings['error_model']='CB_Film_GMS'
        settings['survey_interval_m']=30.
        settings['tool_model_parameters']={'gz_running_speed':speed,'xy_static_gyro_end_inc':15.}
        problem=SimpleNamespace(cfg={'iscwsa':{'planned':settings}},config_dir='.')
        actual=native.planned_covariance(problem,{'physical':np.asarray([[0.,0.,90.]])})['cov']
        expected=calculate_uncertainty(md,inc,azi,pos,settings)['covariance_nev_m2']
        np.testing.assert_allclose(actual,expected)
        values.append(actual)
    assert not np.allclose(*values)


def test_grid_empirical_covariance_is_not_reinterpreted_as_true_north():
    md,inc,azi,pos=arrays(geometry());settings=bound('constant_covariance',45.)
    covariance=[[4.,.3,0.],[.3,1.,0.],[0.,0.,2.]]
    settings['uncertainty_model']['cov_nev_m2']=covariance
    actual=calculate_uncertainty(md,inc,azi,pos,settings)['covariance_nev_m2']
    np.testing.assert_allclose(actual,np.broadcast_to(covariance,actual.shape))


def test_projection_convergence_is_derived_without_mutating_immutable_profile():
    selected=profile();selected['calculation_frame']={'north_reference':'GRID_NORTH',
        'crs':'EPSG:23031','origin_north':6478566.687,'origin_east':435046.488}
    old=deepcopy(selected)
    settings=ErrorModelConfig().for_survey(selected).resolved()
    assert settings['_calculation_frame']['meridian_convergence']==pytest.approx(-.9480716836052889)
    assert selected==old


@pytest.mark.parametrize('frame',[{'north_reference':'TRUE_NORTH'},
    {'north_reference':'GRID_NORTH','meridian_convergence':float('nan')},
    {'north_reference':'GRID_NORTH','crs':'EPSG:23031'}])
def test_invalid_calculation_frame_fails_instead_of_using_unrelated_header(frame):
    with pytest.raises(ValueError):convergence(frame)
