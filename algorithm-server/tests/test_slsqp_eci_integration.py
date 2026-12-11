"""Supplied ECI runs through the same native geometry and final safety oracle."""
import pytest
from app.main import engine_catalog
from app.schemas import PlanningInput
from app.shared.trajectory.min_curvature import minimum_curvature_increment
from app.tasks.replanning.algorithms import ALGORITHMS
from app.tasks.replanning.execution import _ALL_SOLVERS
from app.tasks.replanning.trajectory_planning import plan_trajectory,SteeringState,Target


def test_public_defaults_and_parallel_catalog_share_all_registered_algorithms():
    request=PlanningInput(start_md=0,start_north=0,start_east=0,start_tvd=0,start_inclination=10,start_azimuth=0,target={'north':10,'east':0,'tvd':30})
    assert request.solver=='ALL'
    assert request.native_options=={'trajectory_mode':'arc-straight','n_segments':3,'arc_segment_model':'minimum_curvature'}
    assert 'SLSQP_ECI' in ALGORITHMS
    assert 'SLSQP_D2ECI' in ALGORITHMS
    assert tuple(_ALL_SOLVERS)==ALGORITHMS
    assert set(engine_catalog()['algorithms'])==set(ALGORITHMS)


@pytest.mark.parametrize('mode',['arc','arc-straight','straight-arc'])
@pytest.mark.parametrize('count',[1,2,3,4,5])
@pytest.mark.parametrize('model',['minimum_curvature','constant_toolface'])
@pytest.mark.parametrize('solver',['SLSQP_ECI','SLSQP_D2ECI'])
def test_eci_validates_every_supported_geometry_and_segment_count(mode,count,model,solver):
    # Build a nondegenerate, known-feasible endpoint with the same selected
    # segment layout. A 30m straight tie-on is singular for a multi-arc chart.
    import numpy as np
    kinds=['arc' if mode=='arc' or (i%2==0)==(mode=='arc-straight') else 'straight' for i in range(count)]
    position=np.zeros(3);inclination=10.
    for kind in kinds:
        end=inclination+(2. if kind=='arc' else 0.)
        position+=minimum_curvature_increment(20,inclination,0,end,0)[0]
        inclination=end
    result=plan_trajectory(SteeringState(0,0,0,0,10,0),Target(north=position[0],east=position[1],tvd=position[2]),solver=solver,target_inclination=inclination,target_azimuth=0,max_iterations=50,native_options={'trajectory_mode':mode,'n_segments':count,'arc_segment_model':model,'solver':{'max_seconds_per_run':2,'initial_search_attempts':3,'feasibility_max_nfev':150}}).to_dict()
    assert result['status'] in ('SUCCESS','FEASIBLE_NOT_CONVERGED'),result.get('constraint_violations')
    assert result['solver_metadata']['actual_solver']==solver
    assert result['solver_metadata']['constraint_audit']['feasible']
    assert len(result['segments'])==count
    assert result['target_error']<=.5001
