import numpy as np
import pytest
from pydantic import ValidationError
from app.schemas import ObstacleSurveyInput
from app.tasks.replanning.geometry_wire import compact_obstacles
from app.tasks.anticollision.geometry_cache import decode
from app.tasks.replanning.scenarios import _stations


def test_compact_planning_neighbors_preserve_every_coordinate_and_profile():
    rows=[dict(md=i,inclination=20.,azimuth=350.,north=i*.2,east=i*-.1,tvd=i*.9) for i in range(150)]
    source=dict(canonical_coordinates=True,stations=rows,well_id=1,survey_version_id=2,uncertainty={'model_version':'iscwsa_rev0','settings':{}})
    wire=compact_obstacles({'obstacles':[source]})['obstacles'][0]
    assert wire['stations']==[]
    assert source['stations']==rows
    actual=ObstacleSurveyInput.model_validate(wire)
    restored=_stations(actual)
    np.testing.assert_array_equal([[s.md,s.inclination,s.azimuth,s.north,s.east,s.tvd] for s in restored],[[r[k] for k in ('md','inclination','azimuth','north','east','tvd')] for r in rows])
    assert actual.survey_version_id==2
    assert actual.uncertainty.model_version=='iscwsa_rev0'
    with pytest.raises(ValidationError):ObstacleSurveyInput.model_validate({**wire,'stations':rows})
    with pytest.raises(ValidationError):ObstacleSurveyInput.model_validate({**wire,'canonical_coordinates':False})
    with pytest.raises(ValidationError):ObstacleSurveyInput(stations=[])


def test_untrusted_or_corrupt_compressed_geometry_cannot_reach_the_solver():
    with pytest.raises(Exception):decode('bm90IHpsaWI=')
    with pytest.raises(ValueError):compact_obstacles({'obstacles':[dict(canonical_coordinates=True,stations=[dict(md=0,inclination=0,azimuth=0,north=float('nan'),east=0,tvd=0)]*32)]})


def test_optimization_numeric_profile_matches_complete_profile():
    from app.tasks.anticollision.collision_policy import scan_policy
    from app.tasks.anticollision.evaluation import ErrorModelConfig
    md=np.array([0.,10.,20.]);p=np.array([[0.,0.,0.],[0.,0.,10.],[0.,0.,20.]])
    u={'model':'iscwsa_rev0','radius_m':np.ones(3),'covariance_nev_m2':np.repeat(np.diag([1.,2.,3.])[None],3,axis=0)}
    neighbor=(md,p+np.array([10.,0.,0.]),u)
    model=ErrorModelConfig(radius_method='major_axis')
    full=scan_policy(md,p,np.zeros(3),np.zeros(3),u,neighbor,model)
    compact=scan_policy(md,p,np.zeros(3),np.zeros(3),u,neighbor,model,metrics_only=True)
    # The default now evaluates all three scan planes. The numerical profile
    # retains their minimum at each MD; the detailed profile retains all rows.
    np.testing.assert_array_equal(compact['sf'],[min(r['sf'] for r in full if r['md']==value) for value in md])
