from types import SimpleNamespace
from app.tasks.replanning.scenarios import standard_obstacle_audit
from app.schemas import SurveyInput


def audit(points):
    survey=SurveyInput.model_validate({'stations':[dict(md=i*100,inclination=90,azimuth=0,north=n,east=e,tvd=100) for i,(n,e) in enumerate(points)],'canonical_coordinates':True})
    return standard_obstacle_audit(SimpleNamespace(history=None,start_north=0,start_east=0,target=SimpleNamespace(north=100,east=0),obstacles=[survey],centerline_min_distance_m=5))


def test_sparse_neighbor_crossing_is_detected_without_inflating_radius():
    result=audit([(50,-20),(50,20)])
    assert result['required']
    assert result['obstacles'][0]['radius_m']==5


def test_long_parallel_neighbor_is_not_a_false_obstacle():
    assert not audit([(1,30),(99,30)])['required']


def test_projection_outside_origin_target_interval_is_not_an_obstacle():
    assert not audit([(-100,0),(-1,0)])['required']
    assert not audit([(101,0),(200,0)])['required']
