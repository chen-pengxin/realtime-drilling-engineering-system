import pytest
import numpy as np
from app.main import _compute_collision_network, _stations
from app.schemas import CollisionNetworkInput
from app.shared.trajectory.min_curvature import compute_minimum_curvature
from app.tasks.anticollision.evaluation import _prepare, ErrorModelConfig


def fixture():
    profile={'model_version':'constant_isotropic','settings':{'uncertainty_model':{'type':'constant_isotropic','sigma_m':1}}}
    def survey(angles,name,parent,cutoff,version):
        stations=compute_minimum_curvature([{'md':md,'inclination':inc,'azimuth':azi} for md,inc,azi in angles])
        return {'canonical_coordinates':True,'stations':[s.to_dict() for s in stations],'uncertainty':profile,
                'branch_topology':{'well_id':7,'bore_id':version,'bore_name':name,'parent_name':parent,'kickoff_md':cutoff,'source_version_id':version}}
    a=survey([(0,0,0),(100,0,0),(200,45,0)],'A','SR',100,101)
    b=survey([(0,0,0),(100,0,0),(200,0,0)],'SR',None,None,102)
    return {'reference_well_id':7,'reference_survey_version_id':101,'reference':a,'neighbors':[dict(b,well_id=7,survey_version_id=102)],'step':5}


@pytest.fixture(autouse=True)
def isolated_cache(tmp_path,monkeypatch):
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'scan.sqlite3'))


def test_verified_common_segment_is_not_self_scanned_and_junction_risk_is_retained():
    payload=fixture();result=_compute_collision_network(CollisionNetworkInput(**payload));pair=result['results'][0]
    assert result['status']=='COMPLETED' and not result['failed_pairs']
    assert pair['branch_evaluation']['through_md']==100
    assert pair['profile'][0]['center_distance']==pytest.approx(100)
    assert pair['profile'][0]['risk_level']=='BLUE'
    assert pair['min_distance']==pytest.approx(0)  # no arbitrary junction safety buffer
    assert not any(s['start_md']<90 for s in pair['risk_segments'])
    assert pair['uncertainty_origin_md']=={'reference':0,'neighbor':0}


@pytest.mark.parametrize('relationship',['siblings','reverse_parent_child'])
def test_sibling_and_reversed_parent_child_keep_the_same_documented_cutoff(relationship):
    payload=fixture()
    if relationship=='siblings':
        payload['reference']['branch_topology']['parent_name']='ROOT'
        payload['neighbors'][0]['branch_topology'].update(parent_name='ROOT',kickoff_md=150)
    else:
        old=payload['reference'];other=payload['neighbors'][0]
        payload['reference']={k:v for k,v in other.items() if k not in ('well_id','survey_version_id')}
        payload['reference_survey_version_id']=102
        payload['neighbors']=[dict(old,well_id=7,survey_version_id=101)]
    result=_compute_collision_network(CollisionNetworkInput(**payload))
    assert not result['failed_pairs']
    assert result['results'][0]['branch_evaluation']['through_md']==100
    assert result['results'][0]['profile'][0]['risk_level']=='BLUE'


@pytest.mark.parametrize('change',['missing_parent','other_well','inconsistent_geometry','missing_kickoff'])
def test_overlap_without_document_and_geometry_evidence_is_never_exempt(change):
    payload=fixture();a=payload['reference']
    if change=='missing_parent':a['branch_topology']['parent_name']='MISSING'
    if change=='other_well':a['branch_topology']['well_id']=8
    if change=='inconsistent_geometry':a['stations'][1]['east']+=.1
    if change=='missing_kickoff':a['branch_topology']['kickoff_md']=None
    result=_compute_collision_network(CollisionNetworkInput(**payload));pair=result['results'][0]
    assert pair['branch_evaluation']['status']!='VERIFIED_SHARED_PREFIX'
    assert pair['profile'][0]['center_distance']==0 and pair['risk_level']=='RED'


def test_shared_prefix_can_still_collide_with_returning_independent_neighbor():
    payload=fixture()
    # Mother trajectory returns to the physical common prefix beyond kickoff.
    b=payload['neighbors'][0];b['stations'][-1].update(north=0,east=0,tvd=40)
    result=_compute_collision_network(CollisionNetworkInput(**payload));pair=result['results'][0]
    assert pair['branch_evaluation']['status']=='VERIFIED_SHARED_PREFIX'
    assert any(row['md']<60 and row['risk_level']=='RED' for row in pair['profile'])


def copied_history_fixture():
    payload=fixture()
    a=payload['reference']['branch_topology'];b=payload['neighbors'][0]['branch_topology']
    b.update(bore_name='BT2',parent_name='B',kickoff_md=150)
    for topology in (a,b):
        topology.update(trajectory_kind='ACTUAL',document_well_name='WELL-7',document_bore_name=topology['bore_name'])
    return payload


def test_missing_intermediate_parent_does_not_make_identical_confirmed_history_a_collision():
    payload=copied_history_fixture()
    result=_compute_collision_network(CollisionNetworkInput(**payload));pair=result['results'][0]
    assert result['status']=='COMPLETED' and not result['topology_warnings']
    assert pair['branch_evaluation']['evidence_kind']=='IDENTICAL_CONFIRMED_SURVEY_HISTORY'
    assert pair['branch_evaluation']['through_md']==100
    assert pair['profile'][0]['risk_level']=='BLUE'
    assert pair['profile'][0]['center_distance']==pytest.approx(100)
    # Departure/junction risks remain real results, rather than being hidden.
    assert any(s['risk_level']=='RED' and s['end_md']>=100 for s in pair['risk_segments'])


@pytest.mark.parametrize('change',['wrong_well_document','wrong_bore_document','design','missing_branch_document','different_station_history'])
def test_coincident_geometry_without_confirmed_copied_history_stays_conservative(change):
    payload=copied_history_fixture();a=payload['reference']['branch_topology']
    if change=='wrong_well_document':a['document_well_name']='OTHER'
    if change=='wrong_bore_document':a['document_bore_name']='OTHER'
    if change=='design':a['trajectory_kind']='DESIGN'
    if change=='missing_branch_document':a['kickoff_md']=None
    if change=='different_station_history':payload['reference']['stations'][1]['east']=.001
    pair=_compute_collision_network(CollisionNetworkInput(**payload))['results'][0]
    assert pair['branch_evaluation']['status']=='UNCONFIRMED_SHARED_PREFIX'
    assert pair['profile'][0]['risk_level']=='RED'


def test_block_transport_and_full_scan_have_identical_risk_and_uncertainty():
    payload=fixture();payload['reference']['uncertainty']={'model_version':'iscwsa_rev0','settings':ErrorModelConfig().resolved()}
    full=_compute_collision_network(CollisionNetworkInput(**payload))
    compact=_compute_collision_network(CollisionNetworkInput(**payload,profile_mode='blocks'))
    pair=compact['results'][0];blocks={b['key']:b['payload'] for b in compact['profile_block_data']}
    restored={(row['md'],row.get('distance_method','closest')):row for block in pair['profile_blocks'] for row in blocks[block['key']]}
    assert sorted(restored.values(),key=lambda r:(r['md'],r.get('distance_method','closest')))==full['results'][0]['profile']
    assert compact['minimum_sf']==full['minimum_sf'] and compact['risk_segments']==full['risk_segments']
    assert pair['uncertainty_origin_md']['reference']==0
    survey=CollisionNetworkInput(**payload).reference
    prepared=_prepare(_stations(survey),5,ErrorModelConfig().for_survey(survey.uncertainty.model_dump()))
    covariance=prepared[4]['covariance_nev_m2'][-1]
    expected_radius=np.sqrt(np.linalg.eigvalsh(covariance)[-1])
    assert expected_radius>0
    assert full['results'][0]['profile'][-1]['reference_radius']==pytest.approx(expected_radius)
