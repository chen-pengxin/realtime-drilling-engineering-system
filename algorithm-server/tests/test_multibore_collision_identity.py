from app.main import anti_collision_network
from app.schemas import CollisionNetworkInput

def test_two_bores_of_one_well_keep_independent_versions_and_geometry(tmp_path,monkeypatch):
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'scan.sqlite3'))
    profile={'model_version':'constant_isotropic','settings':{'uncertainty_model':{'type':'constant_isotropic','sigma_m':1}},'parameter_source':'VERSION_CONFIRMED'}
    survey={'stations':[{'md':0,'inclination':90,'azimuth':0},{'md':30,'inclination':90,'azimuth':0}],'uncertainty':profile}
    request=CollisionNetworkInput(reference_well_id=7,reference_survey_version_id=101,reference=survey,neighbors=[{**survey,'well_id':7,'survey_version_id':102,'origin_east':8},{**survey,'well_id':7,'survey_version_id':103,'origin_east':-8}],step=5)
    result=anti_collision_network(request)
    assert not result['failed_pairs']
    pairs={p['neighbor_survey_version_id']:p for p in result['results']}
    assert set(pairs)=={102,103}
    assert all(p['neighbor_well_id']==7 for p in pairs.values())
    assert pairs[102]['neighbor_point'][1]>0 and pairs[103]['neighbor_point'][1]<0
