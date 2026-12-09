import numpy as np
import pytest
from dataclasses import replace
from app.schemas import NeighborScreeningInput
from app.shared.trajectory.min_curvature import compute_minimum_curvature, interpolate_segment
from app.tasks.anticollision.evaluation import ErrorModelConfig, CollisionThresholds, _prepare, scan_network, scan_pair
from app.tasks.anticollision.neighbor_screening import describe_survey, candidates


def model(radius=0., epsilon=.01):
    return ErrorModelConfig(model_version='constant_covariance', curve_tolerance_m=epsilon,
        settings={'uncertainty_model': {'type': 'constant_covariance', 'cov_nev_m2': (np.eye(3)*radius**2).tolist()}})


def vertical(origin=(0,0,0), md0=0):
    return compute_minimum_curvature([(md0,0,0),(md0+100,0,0)], origin=origin)


def screen(a,b,method='aabb2d',error=None,margin=0,thresholds=None):
    error=error or model()
    cfg={'method':method,'range_m':margin,'segment_length_m':50}
    return candidates([describe_survey(a,error,cfg)],[{'id':7,'descriptor':describe_survey(b,error,cfg)}],cfg,error,
                      thresholds or CollisionThresholds())


@pytest.mark.parametrize('method',['aabb2d','aabb3d','obb3d','capsule3d'])
def test_each_method_retains_touching_wells_and_rejects_distant_wells(method):
    assert screen(vertical(),vertical((5,0,0)),method)['decisions'][0]['automatic']
    assert not screen(vertical(),vertical((5000,0,0)),method)['decisions'][0]['automatic']


def test_horizontal_method_deliberately_does_not_reject_different_depths():
    a,b=vertical(),vertical((0,0,1000))
    assert screen(a,b,'aabb2d')['decisions'][0]['automatic']
    for method in ['aabb3d','obb3d','capsule3d']:
        result=screen(a,b,method)
        assert not result['decisions'][0]['automatic']
        assert result['diagnostics']['interval_axis']=='common_frame_tvd'


@pytest.mark.parametrize('method',['aabb2d','aabb3d','obb3d','capsule3d'])
def test_overlapping_positions_cannot_be_rejected_by_unrelated_md_intervals(method):
    assert screen(vertical(md0=0),vertical(md0=5000),method)['decisions'][0]['automatic']


@pytest.mark.parametrize('method',['aabb2d','aabb3d','obb3d','capsule3d'])
def test_uncertainty_is_included_even_with_zero_user_range(method):
    assert not screen(vertical(),vertical((100,0,0)),method)['decisions'][0]['automatic']
    assert screen(vertical(),vertical((100,0,0)),method,error=model(40))['decisions'][0]['automatic']


def test_obb_and_capsule_are_distinct_from_axis_aligned_box():
    a=compute_minimum_curvature([(0,90,45),(141.421356,90,45)])
    b=compute_minimum_curvature([(0,90,45),(141.421356,90,45)],origin=(0,50,0))
    thresholds=CollisionThresholds(red_distance=0)
    assert screen(a,b,'aabb3d',thresholds=thresholds)['decisions'][0]['automatic']
    assert not screen(a,b,'obb3d',thresholds=thresholds)['decisions'][0]['automatic']
    assert not screen(a,b,'capsule3d',thresholds=thresholds)['decisions'][0]['automatic']


def test_chord_height_tolerance_is_used_and_encloses_curved_bulge():
    trajectory=compute_minimum_curvature([(0,90,30),(100,90,330)])
    coarse=_prepare(trajectory,1000,model(epsilon=.1))
    fine=_prepare(trajectory,1000,model(epsilon=.001))
    assert len(fine[0])>len(coarse[0])
    descriptor=describe_survey(trajectory,model(epsilon=.001),{'segment_length_m':1000})
    shape=descriptor['segments'][0]
    for md in np.linspace(0,100,1001):
        p=interpolate_segment(trajectory[0],trajectory[1],md)
        xyz=np.array([p.north,p.east,p.tvd])
        assert np.all(xyz>=np.array(shape['lo'])-1e-8) and np.all(xyz<=np.array(shape['hi'])+1e-8)
    assert descriptor['bounds'][3]>max(p.east for p in trajectory)+10


def test_appended_data_reuses_old_segments_but_changed_uncertainty_invalidates(monkeypatch):
    from collections import OrderedDict
    from app.tasks.anticollision import neighbor_screening as module
    monkeypatch.setattr(module,'_shapes',OrderedDict())
    error=model(1)
    before=describe_survey(vertical(),error,{'segment_length_m':50})
    extended=compute_minimum_curvature([(0,0,0),(100,0,0),(200,0,0)])
    after=describe_survey(extended,error,{'segment_length_m':50})
    assert before['incremental']['reused_segments']==0
    assert after['incremental']['reused_segments']>=2
    changed=describe_survey(extended,model(2),{'segment_length_m':50})
    assert changed['incremental']['reused_segments']==0


def test_ecou_unbounded_direction_is_retained_instead_of_assumed_safe():
    error=replace(model(1),radius_method='ecou')
    result=screen(vertical(),vertical((10000,0,0)),'aabb3d',error=error)
    assert result['decisions'][0]['automatic'] and result['decisions'][0]['retained_unbounded']


@pytest.mark.parametrize('method',['aabb2d','aabb3d','obb3d','capsule3d'])
def test_network_honors_policy_and_matches_detailed_minimum(tmp_path,monkeypatch,method):
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'isolated.sqlite3'))
    a,b=vertical(),vertical((10,0,0))
    error=model(2)
    detail=scan_pair(a,b,step=5,error_model=error).to_dict()
    result=scan_network(a,[(7,77,b)],step=5,error_model=error,screening={'method':method,'range_m':0})
    assert result['screening']['method']==method
    assert result['min_distance']==pytest.approx(detail['min_distance'])
    assert result['minimum_sf']==pytest.approx(detail['sf'])
    assert result['risk_level']==detail['risk_level']


@pytest.mark.parametrize('field,value',[('method','unknown'),('range_m',-1),('range_m',float('inf')),('segment_length_m',0),('segment_length_m',1001)])
def test_configuration_rejects_invalid_methods_and_limits(field,value):
    with pytest.raises(ValueError):NeighborScreeningInput(**{field:value})


def test_random_curved_tracks_have_no_false_negative_for_envelope_intersections():
    from scipy.spatial import cKDTree
    from app.tasks.anticollision.neighbor_screening import describe_prepared
    rng=np.random.default_rng(20261202)
    for _ in range(12):
        a=compute_minimum_curvature([(0,20,10),(100,50,60),(200,70,100)])
        b=compute_minimum_curvature([(0,25,15),(100,55,65),(200,65,105)],origin=tuple(rng.uniform(-40,40,3)))
        error=model(10)
        da,db=_prepare(a,1,error),_prepare(b,1,error)
        known_distance=float(cKDTree(db[1]).query(da[1])[0].min())
        if known_distance>50:continue
        ra,rb=describe_prepared(da,error,50),describe_prepared(db,error,50)
        for method in ['aabb2d','aabb3d','obb3d','capsule3d']:
            result=candidates([ra],[{'id':1,'descriptor':rb}],{'method':method,'range_m':0},error,CollisionThresholds())
            assert result['decisions'][0]['automatic'],(method,known_distance)
