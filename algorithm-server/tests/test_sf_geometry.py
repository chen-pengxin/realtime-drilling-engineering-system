import math

import numpy as np
import pytest

from app.tasks.anticollision.collision_policy import ellipsoid_metrics, scan_policy
from app.tasks.anticollision.evaluation import ErrorModelConfig, scan_pair
from app.shared.trajectory.min_curvature import compute_minimum_curvature


def test_exact_contact_of_two_differently_oriented_ellipsoids():
    a = np.diag([9., 1., 4.])
    b = np.array([[5., 4., 0.], [4., 5., 0.], [0., 0., 1.]])
    n = np.array([1., 2., 3.])/math.sqrt(14.)
    pa, pb = (c@n/math.sqrt(n@c@n) for c in (a,b))
    # Construct a boundary point and its known normal independently of the
    # root solver. Uniform doubling gives exactly 2 and halving gives .5.
    for scale in (.5, 1., 2.):
        sf, _, _, ra, rb, meta = ellipsoid_metrics(scale*(pa+pb), a, b, 1.)
        assert sf == pytest.approx(scale)
        assert meta['sf_direction_nev'] == pytest.approx(n)
        assert ra == pytest.approx(n@pa)
        assert rb == pytest.approx(n@pb)
    # Distinct test for actual minimum clearance: move the contact point
    # 7 m along its normal. The original support points certify the gap.
    sf, _, _, _, _, meta = ellipsoid_metrics(pa+pb+7*n,a,b,1.,measure_clearance=True)
    assert sf > 1
    assert meta['sf_ellipsoid_clearance_m'] == pytest.approx(7.)
    assert meta['sf_clearance_direction_nev'] == pytest.approx(n)


@pytest.mark.parametrize('distance,status,expected_sf,gap',[
    (3.,'ELLIPSOIDS_OVERLAP',None,0.), (4.,'ELLIPSOIDS_TOUCH',1.,0.), (8.,None,2.,4.),
])
def test_sphere_distance_distinguishes_overlap_tangency_and_clearance(distance,status,expected_sf,gap):
    a=np.eye(3)*4.
    sf,_,_,_,_,info=ellipsoid_metrics([0.,distance,0.],a,a,1.,measure_clearance=True)
    assert sf == (pytest.approx(expected_sf) if expected_sf is not None else None)
    assert info.get('sf_status') == status
    assert info['sf_ellipsoid_clearance_m'] == pytest.approx(gap)


def test_rank_deficient_contact_and_clearance():
    zero=np.zeros((3,3)); a=np.diag([0.,4.,0.]); b=np.diag([0.,0.,9.]);
    assert ellipsoid_metrics([3.,0.,0.],zero,zero,1.)[0] == math.inf
    assert ellipsoid_metrics([3.,0.,0.],a,b,1.,measure_clearance=True)[-1]['sf_ellipsoid_clearance_m'] == pytest.approx(3.)
    assert ellipsoid_metrics([0.,3.,3.],a,b,1.)[0] == pytest.approx(1.5)
    assert ellipsoid_metrics([0.,3.,0.],a,zero,1.)[0] == pytest.approx(1.5)
    assert ellipsoid_metrics([0.,0.,0.],zero,zero,1.)[0] == 0.


def test_minimum_gap_of_rank_one_envelopes_is_normal_to_both_interior_segments():
    u=np.array([1.,2.,0.]);v=np.array([3.,1.,1.])
    normal=np.cross(u,v);normal=normal/np.linalg.norm(normal)
    delta=.96*u+.83*v+.02*normal
    sf,_,_,_,_,result=ellipsoid_metrics(delta,np.outer(u,u),np.outer(v,v),1.,measure_clearance=True)
    assert sf==math.inf  # Separation has a component outside the combined span.
    assert result['sf_ellipsoid_clearance_m']==pytest.approx(.02)
    assert result['sf_clearance_direction_nev']==pytest.approx(normal)


def test_inapplicable_rows_dominate_cached_summary_and_cannot_certify_planning(tmp_path,monkeypatch):
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'scan.sqlite'))
    reference=compute_minimum_curvature([(0.,0.,0.),(120.,0.,0.),(240.,0.,0.)])
    neighbor=compute_minimum_curvature([(0.,0.,0.),(120.,0.,0.),(240.,0.,0.)],origin=(3.,0.,0.))
    model=ErrorModelConfig(settings={'uncertainty_model':{'type':'constant_covariance','cov_nev_m2':(4*np.eye(3)).tolist()}},
                           sf_calculation_method='ellipsoid_distance')
    for _ in range(2):
        result=scan_pair(reference,neighbor,step=20.,error_model=model,thresholds=None).to_dict()
        assert result['sf'] is None and result['sf_status']=='ELLIPSOIDS_OVERLAP'
        assert result['sf_ellipsoid_clearance_m']==0.
        assert result['separation_factor_risk_level']=='RED'
        assert all(r['sf'] is None and r['risk_level']=='RED' for r in result['profile'])
    md=np.array([0.,10.]); coords=np.array([[0.,0.,0.],[0.,0.,10.]])
    uncertainty={'model':'constant_covariance','covariance_nev_m2':np.repeat((4*np.eye(3))[None],2,axis=0),'radius_m':np.full(2,2.)}
    metrics=scan_policy(md,coords,np.zeros(2),np.zeros(2),uncertainty,(md,coords+[3,0,0],uncertainty),model,metrics_only=True)
    assert np.all(metrics['sf']<0.)
    tangent=scan_policy(md,coords,np.zeros(2),np.zeros(2),uncertainty,(md,coords+[4,0,0],uncertainty),model,metrics_only=True)
    assert np.all(tangent['sf']==0.)
