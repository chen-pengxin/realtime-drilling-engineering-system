"""Alarm interval boundaries must survive a coarse scan step and MC interpolation."""
import math
import numpy as np
import pytest
from app.shared.trajectory.min_curvature import SurveyStation
from app.tasks.anticollision.evaluation import _checkpoint_arrays,_prepare,scan_network,ErrorModelConfig
from app.schemas import CollisionNetworkInput


def test_exact_alarm_boundaries_are_added_without_discarding_existing_scan_points():
 stations=[SurveyStation(0,45,0,0,0,0),SurveyStation(100,45,0,100/math.sqrt(2),0,100/math.sqrt(2))]
 model=ErrorModelConfig(model_version='constant_isotropic',settings={'uncertainty_model':{'type':'constant_isotropic','sigma_m':1}})
 prepared=_prepare(stations,17,model)
 enhanced=_checkpoint_arrays(prepared,stations,[10.3,28.3,55.3])
 assert set(prepared[0])<=set(enhanced[0])
 for value in (10.3,28.3,55.3):
  index=np.flatnonzero(np.isclose(enhanced[0],value,rtol=0,atol=1e-9))[0]
  assert enhanced[1][index]==pytest.approx([value/math.sqrt(2),0,value/math.sqrt(2)])
  assert np.isfinite(enhanced[4]['covariance_nev_m2'][index]).all()
 assert len(prepared[0])+3==len(enhanced[0])


def test_actual_network_profile_contains_bit_nc_np_even_with_a_long_scan_step(tmp_path,monkeypatch):
 monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'scan.sqlite3'))
 reference=[SurveyStation(0,0,0,0,0,0),SurveyStation(100,0,0,0,0,100)]
 neighbor=[SurveyStation(0,0,0,20,0,0),SurveyStation(100,0,0,20,0,100)]
 model=ErrorModelConfig(model_version='constant_isotropic',settings={'uncertainty_model':{'type':'constant_isotropic','sigma_m':1}})
 result=scan_network(reference,[(2,22,neighbor)],step=17,error_model=model,evaluation_from_md=10.3,evaluation_checkpoints_md=[10.3,28.3,55.3])
 assert result['status']=='COMPLETED'
 mds=[r['md'] for r in result['results'][0]['profile']]
 for value in (10.3,28.3,55.3):assert any(abs(v-value)<1e-6 for v in mds)


@pytest.mark.parametrize('checkpoint',[-1,101,float('nan'),float('inf')])
def test_network_rejects_out_of_coverage_alarm_checkpoints(checkpoint):
 payload={'reference_well_id':1,'reference_survey_version_id':11,'reference':{'stations':[{'md':0,'inclination':0,'azimuth':0},{'md':100,'inclination':0,'azimuth':0}]},'neighbors':[{'well_id':2,'survey_version_id':22,'stations':[{'md':0,'inclination':0,'azimuth':0},{'md':100,'inclination':0,'azimuth':0}]}],'evaluation_checkpoints_md':[checkpoint]}
 with pytest.raises(ValueError):CollisionNetworkInput.model_validate(payload)
