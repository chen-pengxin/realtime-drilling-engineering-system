import unittest
import numpy as np
from app.tasks.replanning.rate_constraints import rates,audit_result
from app.tasks.replanning.trajectory_planning import PlanningConstraints
from app.tasks.replanning.scenarios import resolve

class ReplanningScenesTest(unittest.TestCase):
    def payload(self,scene='NO_ADJUSTMENT'):
        from test_prediction_plane_assessment import context
        delta={'NO_ADJUSTMENT':(0,0,0),'BUILD':(-12,0,12),'DROP':(12,0,-12),'TURN':(0,12,0),'HOLD':(0,0,12)}[scene]
        c=context(delta)
        if scene=='HOLD':c['planes']['vertical']['enabled']=True
        return dict(start_md=1000,start_north=0,start_east=0,start_tvd=1000,start_inclination=45,start_azimuth=0,target={'north':100,'east':0,'tvd':1100},native_options={'trajectory_mode':'arc-straight','n_segments':3,'prediction_assessment':c})
    def test_five_independent_profiles(self):
        import json,pathlib
        defaults=json.loads((pathlib.Path(__file__).parents[2]/'ruoyi-java/ruoyi-admin/src/main/resources/drilling/native-defaults.json').read_text())['planning']
        d=defaults['scenarios']
        self.assertEqual(len(d),5)
        for profile in [defaults, *d.values()]:
            self.assertEqual(profile['solver'],'ALL')
            self.assertEqual(profile['nativeOptions']['trajectory_mode'],'straight-arc')
            self.assertEqual(profile['nativeOptions']['n_segments'],3)
            self.assertEqual(profile['nativeOptions']['arc_segment_model'],'minimum_curvature')
        self.assertEqual(d['OBSTACLE']['maxDoglegDegPer30m'],10)
        self.assertEqual(d['OBSTACLE']['maxInclinationRateDegPer30m'],8)
        for scene in ('BUILD','DROP','TURN','HOLD'):self.assertEqual(d[scene]['maxDoglegDegPer30m'],6)
        d['BUILD']['nativeOptions']['solver']['maxiter']=9
        self.assertNotIn('maxiter',d['DROP']['nativeOptions']['solver'])
    def test_design_adjustment_requires_no_measured_forecast_and_survives_worker_resolution(self):
        p=self.payload()
        p['native_options'].pop('prediction_assessment')
        p['native_options']['design_adjustment']=True
        selected,audit=resolve(p)
        self.assertTrue(audit['requires_adjustment'])
        self.assertEqual(audit['assessment_basis'],'DESIGN_ADJUSTMENT')
        self.assertEqual(audit['selected_scene'],'DEVIATION')
        again,worker_audit=resolve(selected.model_dump())
        self.assertEqual(again.model_dump(),selected.model_dump())
        self.assertEqual(worker_audit,audit)

    def test_recognition(self):
        for expected in ('NO_ADJUSTMENT','BUILD','DROP','TURN','HOLD'):
            _,audit=resolve(self.payload(expected));self.assertEqual(audit['selected_scene'],'NO_ADJUSTMENT' if expected=='NO_ADJUSTMENT' else 'DEVIATION')
    def test_rates_and_rejection(self):
        di,da=rates(np.array([0,30]),np.array([45,54]),np.array([359,1]));self.assertEqual(di[0],9);self.assertEqual(da[0],2)
        r={'trajectory':[dict(md=0,inclination=45,azimuth=0),dict(md=30,inclination=54,azimuth=0)],'status':'SUCCESS','feasible_solution':True}
        audit_result(r,PlanningConstraints(max_inclination_rate_deg_per_30m=8));self.assertFalse(r['feasible_solution'])
    def test_rate_range_is_applied_per_interval_with_azimuth_wrap_and_vertical_exclusion(self):
        rows=[dict(md=0,inclination=0,azimuth=180),dict(md=30,inclination=3,azimuth=359),
              dict(md=60,inclination=5,azimuth=1),dict(md=90,inclination=7,azimuth=5)]
        bounds=dict(min_inclination_rate_deg_per_30m=2,max_inclination_rate_deg_per_30m=3,
                    min_azimuth_rate_deg_per_30m=2,max_azimuth_rate_deg_per_30m=4)
        result=dict(trajectory=rows,feasible_solution=True)
        audit_result(result,PlanningConstraints(**bounds))
        self.assertTrue(result['rate_audit']['passed'])
        self.assertEqual(result['rate_audit']['minimum_azimuth_rate_deg_per_30m'],2)
        self.assertEqual(result['rate_audit']['maximum_azimuth_rate_deg_per_30m'],4)
        # The maximum remains inside the range even though one interval is too slow.
        rows[2]=dict(rows[2],inclination=4.5,azimuth=0.5)
        bounds.update(max_azimuth_rate_deg_per_30m=None)
        audit_result(result,PlanningConstraints(**bounds))
        self.assertFalse(result['feasible_solution'])
        self.assertEqual(len(result['constraint_violations']),2)
        self.assertTrue(all('低于场景下限' in reason for reason in result['constraint_violations']))

    def test_rate_bounds_are_validated_and_loaded_from_the_resolved_scene(self):
        from pydantic import ValidationError
        from app.schemas import PlanningInput
        p=self.payload('BUILD')
        p.update(min_azimuth_rate_deg_per_30m=3,max_azimuth_rate_deg_per_30m=2)
        with self.assertRaisesRegex(ValidationError,'方位角变化率下限不能大于上限'):
            PlanningInput.model_validate(p)
        p['target']={'north':200,'east':0,'tvd':1050}
        p['native_options'].update(scene_selection='AUTO',scenario_profiles={'BUILD':{
            'minInclinationRateDegPer30m':1.5,'maxInclinationRateDegPer30m':6,
            'minAzimuthRateDegPer30m':None,'maxAzimuthRateDegPer30m':8,
            'nativeOptions':{'trajectory_mode':'arc','n_segments':1}}})
        p['max_azimuth_rate_deg_per_30m']=5
        selected,_=resolve(p)
        self.assertEqual(selected.min_inclination_rate_deg_per_30m,1.5)
        self.assertIsNone(selected.min_azimuth_rate_deg_per_30m)
        self.assertEqual(selected.max_azimuth_rate_deg_per_30m,8)

    def test_obstacle_profile_background(self):
        p=self.payload();p['native_options'].update(planning_scene='OBSTACLE',known_collision_risk=True);q,a=resolve(p);self.assertEqual(a['selected_scene'],'COLLISION')

    def test_profile_target_bounds_and_worker_resolution_are_atomic(self):
        p=self.payload('BUILD')
        profile=dict(solver='SLSQP',maxDoglegDegPer30m=10,maxInclinationRateDegPer30m=8,maxAzimuthRateDegPer30m=8,constraintMode='PER_SEGMENT',segmentBounds=[dict(minLength=3,maxLength=600,minDls=0,maxDls=10)],target={'north':200,'east':50,'tvd':1400,'inclination':60,'azimuth':20},targetConstraints={'constrainAttitude':True,'inclinationToleranceDeg':.2,'azimuthToleranceDeg':.3},nativeOptions={'trajectory_mode':'arc','n_segments':1},realtimeBudgetSeconds=31)
        p['target']={'north':200,'east':0,'tvd':1050}
        p['native_options'].update(scenario_profiles={'BUILD':profile},scene_selection='AUTO')
        selected,audit=resolve(p)
        self.assertEqual(selected.segment_bounds,[{'length_m':[3,600],'dls_deg_per_30m':[0,10]}])
        self.assertEqual(selected.target.north,200);self.assertEqual(selected.target_inclination,60)
        self.assertEqual(selected.target_azimuth,20);self.assertEqual(selected.execution_timeout_seconds,31)
        again,second=resolve(selected.model_dump())
        self.assertEqual(again.model_dump(),selected.model_dump());self.assertEqual(second,audit)

    def test_scenario_resolution_preserves_gateway_remaining_deadline(self):
        p=self.payload('BUILD')
        p['execution_timeout_seconds']=17
        p['target']={'north':200,'east':0,'tvd':1050}
        p['native_options'].update(
            scene_selection='AUTO',realtime_mode=True,
            scenario_profiles={'BUILD':{'realtimeBudgetSeconds':30,
                'nativeOptions':{'realtime_mode':True,'trajectory_mode':'arc-straight',
                    'n_segments':3,'arc_segment_model':'minimum_curvature'}}})
        selected,_=resolve(p)
        self.assertEqual(selected.execution_timeout_seconds,17)
        self.assertEqual(selected.native_options['realtime_max_wait_seconds'],17)

    def test_scenario_resolution_uses_smaller_profile_budget(self):
        p=self.payload('BUILD')
        p['execution_timeout_seconds']=24
        p['target']={'north':200,'east':0,'tvd':1050}
        p['native_options'].update(
            scene_selection='AUTO',realtime_mode=True,
            scenario_profiles={'BUILD':{'realtimeBudgetSeconds':12,
                'nativeOptions':{'realtime_mode':True,'trajectory_mode':'arc-straight',
                    'n_segments':3,'arc_segment_model':'minimum_curvature'}}})
        selected,_=resolve(p)
        self.assertEqual(selected.execution_timeout_seconds,12)
        self.assertEqual(selected.native_options['realtime_max_wait_seconds'],12)
    def test_explicit_null_rate_is_not_replaced_by_scene_default(self):
        p=self.payload();p['max_inclination_rate_deg_per_30m']=None
        p['native_options'].update(planning_scene='OBSTACLE',scene_selection='OBSTACLE',scenario_profiles={'OBSTACLE':{'maxInclinationRateDegPer30m':8}})
        selected,_=resolve(p);self.assertIsNone(selected.max_inclination_rate_deg_per_30m)
    def test_legacy_final_review_retains_safety_and_uses_scene_geometry(self):
        from types import SimpleNamespace
        from app.tasks.replanning.planning_policy import install_native_policy
        from app.tasks.anticollision.evaluation import ErrorModelConfig
        for safe_geometry,sf,center,expected in [(True,2,10,True),(False,2,10,False),(True,1,10,False),(True,2,4,False)]:
            problem=SimpleNamespace(check=lambda z:{'feasible':safe_geometry},final_verify=lambda z:{'check':{'feasible':False,'minimum_sf':sf,'minimum_centerline_distance_m':center}},evaluate=lambda z:None,sf_threshold=1.5,settings={'centerline_min_distance_m':5})
            c=PlanningConstraints(max_dogleg_deg_per_30m=10,error_model=ErrorModelConfig(radius_method='legacy',distance_method='closest'))
            install_native_policy(problem,c,None,[],[])
            self.assertEqual(problem.final_verify(None)['check']['feasible'],expected)

    def test_auto_ui_scene_is_stable_after_its_target_override(self):
        p=self.payload('BUILD');p['target']={'north':200,'east':0,'tvd':1050}
        p['native_options'].update(planning_scene='BUILD',scene_selection='AUTO',scenario_profiles={'BUILD':{'maxDoglegDegPer30m':6}})
        selected,audit=resolve(p)
        self.assertEqual(audit['selected_scene'],'DEVIATION')
        again,second=resolve(selected.model_dump());self.assertEqual(second,audit)

    def test_no_adjustment_skips_all_solver_workers(self):
        from app.schemas import PlanningInput
        from app.tasks.replanning.execution import execute_planning
        from unittest.mock import patch
        with patch('app.tasks.replanning.execution._run_worker',side_effect=AssertionError('must not solve')),patch('app.tasks.replanning.execution._run_all_algorithms',side_effect=AssertionError('must not parallel solve')):
            for solver in ('SLSQP','ALL'):
                p=self.payload();p['solver']=solver
                result=execute_planning(PlanningInput.model_validate(p))
                self.assertEqual(result['status'],'NOT_REQUIRED');self.assertEqual(result['trajectory'],[])
    def test_collision_risk_overrides_a_target_hitting_trend(self):
        p=self.payload();p['native_options']['known_collision_risk']=True
        _,audit=resolve(p);self.assertEqual(audit['selected_scene'],'COLLISION')
    def test_legacy_trend_is_migrated_to_a_state_not_a_scene(self):
        p=self.payload();p['native_options']['planning_scene']='TREND'
        _,audit=resolve(p);self.assertEqual(audit['selected_scene'],'NO_ADJUSTMENT')

    def test_manual_selection_cannot_force_work_when_target_is_hittable(self):
        from app.tasks.replanning.execution import execute_planning
        for scene in ('DROP','BUILD','TURN','HOLD','OBSTACLE'):
            p=self.payload();p['native_options'].update(planning_scene=scene,scene_selection=scene)
            self.assertEqual(execute_planning(p)['status'],'NOT_REQUIRED')
    def test_target_region_does_not_replace_prediction_plane_limits(self):
        p=self.payload();p['target']['east']=10
        p['native_options']['target_zone']={'kind':'SPHERE','radius':70}
        self.assertEqual(resolve(p)[1]['selected_scene'],'NO_ADJUSTMENT')
        p['target'].update(kind='BOX',tolerance_north=15,tolerance_east=15,tolerance_tvd=15);p['native_options'].pop('target_zone')
        self.assertEqual(resolve(p)[1]['selected_scene'],'NO_ADJUSTMENT')
        p['native_options']['prediction_assessment']['predicted_stations'][-1]['east']=16
        self.assertNotEqual(resolve(p)[1]['selected_scene'],'NO_ADJUSTMENT')

    def test_sf_risk_is_not_ignored_when_center_distance_exceeds_five(self):
        import tempfile
        from unittest.mock import patch
        self.enterContext(patch.dict('os.environ', {'DRILLING_SCAN_CACHE': str(self.enterContext(tempfile.TemporaryDirectory()) + '/scan.sqlite3')}))
        p=self.payload();s=2**-.5
        p.update(start_north=1000*s,start_tvd=1000*s,target={'north':2000*s,'east':0,'tvd':2000*s})
        for key in ('design_stations','predicted_stations'):
            for row in p['native_options']['prediction_assessment'][key]:row['north']+=1000*s;row['tvd']+=1000*s-1000
        p['history']={'canonical_coordinates':True,'stations':[{'md':0,'inclination':45,'azimuth':0,'north':0,'east':0,'tvd':0},{'md':1000,'inclination':45,'azimuth':0,'north':1000*s,'east':0,'tvd':1000*s}]}
        p['obstacles']=[{'canonical_coordinates':True,'stations':[{'md':0,'inclination':45,'azimuth':0,'north':0,'east':6,'tvd':0},{'md':2200,'inclination':45,'azimuth':0,'north':2200*s,'east':6,'tvd':2200*s}]}]
        _,audit=resolve(p);self.assertFalse(audit['exceeded_planes']);self.assertEqual(audit['selected_scene'],'COLLISION')
        p['target']['east']=100
        p['native_options']['prediction_assessment']['predicted_stations'][-1]['east']=100
        p['native_options'].update(planning_scene='BUILD',scene_selection='AUTO',scenario_profiles={'OBSTACLE':{'maxDoglegDegPer30m':10,'nativeOptions':{'trajectory_mode':'arc-straight','n_segments':3}}})
        selected,audit=resolve(p);self.assertTrue(audit['exceeded_planes']);self.assertEqual(audit['selected_scene'],'COLLISION');self.assertEqual(selected.max_dogleg_deg_per_30m,10)

if __name__=='__main__':unittest.main()

import pytest
@pytest.mark.parametrize('radius_method',['auto','legacy'])
def test_native_history_honors_per_segment_curvature_and_rate_limit(tmp_path,monkeypatch,radius_method):
    from app.shared.trajectory.min_curvature import SurveyStation,minimum_curvature_increment
    from app.tasks.replanning.trajectory_planning import SteeringState,Target,plan_trajectory
    from app.tasks.anticollision.evaluation import ErrorModelConfig
    monkeypatch.setenv('DRILLING_SCAN_CACHE',str(tmp_path/'scan.sqlite3'))
    delta=minimum_curvature_increment(30,45,0,55,0)[0]
    start=SteeringState(100,0,0,100,45,0)
    history=[SurveyStation(0,45,0,-70.710678,0,29.289322),SurveyStation(100,45,0,0,0,100)]
    neighbors=[[SurveyStation(0,45,0,1000,1000,0),SurveyStation(200,45,0,1141.421356,1000,141.421356)]]
    for rate,feasible in [(10,True),(8,False)]:
        constraints=PlanningConstraints(sliding_curvature_deg_per_30m=10,composite_curvature_deg_per_30m=0,constraint_mode='PER_SEGMENT',max_dogleg_deg_per_30m=6,max_segment_length=31,min_segment_length=29,target_tolerance_m=.001,max_inclination_rate_deg_per_30m=rate,max_azimuth_rate_deg_per_30m=8,error_model=ErrorModelConfig(radius_method=radius_method))
        result=plan_trajectory(start,Target(north=delta[0],east=delta[1],tvd=100+delta[2]),constraints,'SLSQP',history=history,obstacles=neighbors,target_inclination=55,target_azimuth=0,segment_bounds=[{'length_m':[29,31],'dls_deg_per_30m':[0,10]}],native_options={'trajectory_mode':'arc','n_segments':1,'target_inclination_tolerance_deg':.001,'target_azimuth_tolerance_deg':.001,'solver':{'initial_search_attempts':2,'feasibility_max_nfev':100,'max_seconds_per_run':5}},max_iterations=50).to_dict()
        assert result['feasible_solution'] is feasible
        if feasible:assert result['rate_audit']['maximum_inclination_rate_deg_per_30m']<=10.00001
