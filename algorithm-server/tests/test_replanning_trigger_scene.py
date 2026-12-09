from copy import deepcopy
from unittest.mock import patch

import pytest

from app.tasks.replanning.scenarios import resolve


def payload(scene='DEVIATION'):
    return dict(start_md=100, start_north=0, start_east=0, start_tvd=100,
                start_inclination=10, start_azimuth=0,
                target={'north':100, 'east':0, 'tvd':200},
                native_options={'trajectory_mode':'arc', 'n_segments':1,
                                'trigger_scene_audit':{'scene':scene, 'requires_adjustment':True,
                                                       'reason':'已保存的触发条件', 'planes':{'normal':{'exceeded':True}}}})


@pytest.mark.parametrize('scene', ['DEVIATION', 'COLLISION'])
def test_trigger_scene_is_reused_without_recognition_and_worker_does_not_repeat_it(scene):
    raw=payload(scene)
    original=deepcopy(raw)
    with patch('app.tasks.replanning.scenarios.recognize', side_effect=AssertionError('重复识别场景')):
        parsed,audit=resolve(raw)
        assert audit['selected_scene']==scene
        assert audit['selection']=='TRIGGER'
        assert audit['planes']['normal']['exceeded']
        _,worker_audit=resolve(parsed.model_dump())
        assert worker_audit==audit
    assert raw==original


def test_trigger_scene_still_loads_its_profile_and_preserves_engineering_limits():
    raw=payload('COLLISION')
    raw['native_options']['scenario_profiles']={'COLLISION':{'minimumSf':2.5,'maxDoglegDegPer30m':4,
        'nativeOptions':{'trajectory_mode':'arc','n_segments':1,'centerline_min_distance_m':8},
        'realtimeBudgetSeconds':30}}
    with patch('app.tasks.replanning.scenarios.recognize', side_effect=AssertionError('重复识别场景')):
        parsed,audit=resolve(raw)
    assert parsed.minimum_sf==2.5
    assert parsed.centerline_min_distance_m==8
    assert parsed.max_dogleg_deg_per_30m==4
    assert audit['selected_scene']=='COLLISION'


@pytest.mark.parametrize('audit',[{}, {'scene':'UNKNOWN','requires_adjustment':True}, {'scene':'COLLISION','requires_adjustment':False}])
def test_invalid_trigger_scene_is_rejected(audit):
    raw=payload()
    raw['native_options']['trigger_scene_audit']=audit
    with pytest.raises(ValueError,match='场景记录无效'):
        resolve(raw)
