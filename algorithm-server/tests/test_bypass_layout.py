from copy import deepcopy
from unittest.mock import patch

import numpy as np
import pytest

from app.tasks.replanning.scenarios import resolve
from app.tasks.replanning.bypass_layout import line_distance


def payload(d2, curved):
    return dict(start_md=100, start_north=0, start_east=0, start_tvd=100,
                start_inclination=90, start_azimuth=0, max_segment_length=1800,
                target={'north':100, 'east':d2, 'tvd':200},
                target_inclination=90, target_azimuth=0,
                obstacles=[dict(well_id=2, canonical_coordinates=True, stations=[
                    dict(md=0, inclination=0, azimuth=0, north=30, east=0, tvd=0),
                    dict(md=400, inclination=20 if curved else 0, azimuth=0, north=30, east=0, tvd=400)])],
                native_options={'trajectory_mode':'arc', 'n_segments':3,
                    'bypass_layout_selection':'D2',
                    'trigger_scene_audit':{'scene':'COLLISION','requires_adjustment':True}})


@pytest.mark.parametrize('curved,d2,case,mode',[(False,25,'A','arc-straight'),(False,15,'B','arc'),(True,25,'C','arc-straight'),(True,15,'D','arc')])
def test_d2_selects_four_cases_once_and_preserves_constraints(curved,d2,case,mode):
    raw=payload(d2,curved);original=deepcopy(raw)
    parsed,audit=resolve(raw)
    assert audit['bypass_layout']['case_type']==case
    assert parsed.native_options['trajectory_mode']==mode
    assert parsed.native_options['n_segments']==3
    assert parsed.max_segment_length==raw.get('max_segment_length',1800)
    with patch('app.tasks.replanning.bypass_layout.select',side_effect=AssertionError('Repeated selection')):
        repeated,repeated_audit=resolve(parsed.model_dump())
    assert repeated_audit==audit
    assert repeated.model_dump()==parsed.model_dump()
    assert original==raw


def test_line_is_infinite_but_neighbor_is_finite():
    assert line_distance(np.array([0,0,0]),[1,0,0],[[100,25,0],[100,25,10]])[0]==25
    assert line_distance(np.array([0,0,0]),[1,0,0],[[100,25,10],[100,25,20]])[0]==pytest.approx(np.hypot(25,10))


def test_d2_requires_verified_terminal_direction():
    raw=payload(25,False);raw.pop('target_inclination')
    with pytest.raises(ValueError,match='首靶点'):
        resolve(raw)
