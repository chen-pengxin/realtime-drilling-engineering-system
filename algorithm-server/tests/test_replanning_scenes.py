import unittest
import numpy as np
from app.tasks.replanning.rate_constraints import rates,audit_result
from app.tasks.replanning.trajectory_planning import PlanningConstraints
from app.tasks.replanning.scenarios import resolve

class ReplanningScenesTest(unittest.TestCase):
    def payload(self):
        return dict(start_md=1000,start_north=0,start_east=0,start_tvd=1000,start_inclination=45,start_azimuth=0,target={'north':100,'east':0,'tvd':1100},native_options={'trajectory_mode':'arc-straight','n_segments':3})
    def test_six_independent_profiles(self):
        import json,pathlib
        d=json.loads((pathlib.Path(__file__).parents[2]/'ruoyi-java/ruoyi-admin/src/main/resources/drilling/native-defaults.json').read_text())['planning']['scenarios']
        self.assertEqual(len(d),6)
        self.assertEqual(d['OBSTACLE']['maxDoglegDegPer30m'],10)
        self.assertEqual(d['OBSTACLE']['maxInclinationRateDegPer30m'],8)
        for scene in ('TREND','BUILD','DROP','TURN','HOLD'):self.assertEqual(d[scene]['maxDoglegDegPer30m'],6)
        d['BUILD']['nativeOptions']['solver']['maxiter']=9
        self.assertNotIn('maxiter',d['DROP']['nativeOptions']['solver'])
    def test_recognition(self):
        for expected,target in [('TREND',[100,0,1100]),('BUILD',[200,0,1050]),('DROP',[50,0,1200]),('TURN',[100,100,1100]),('HOLD',[100,0,1095])]:
            p=self.payload();p['target']=dict(zip(('north','east','tvd'),target));_,audit=resolve(p);self.assertEqual(audit['selected_scene'],expected)
    def test_rates_and_rejection(self):
        di,da=rates(np.array([0,30]),np.array([45,54]),np.array([359,1]));self.assertEqual(di[0],9);self.assertEqual(da[0],2)
        r={'trajectory':[dict(md=0,inclination=45,azimuth=0),dict(md=30,inclination=54,azimuth=0)],'status':'SUCCESS','feasible_solution':True}
        audit_result(r,PlanningConstraints(max_inclination_rate_deg_per_30m=8));self.assertFalse(r['feasible_solution'])
    def test_obstacle_profile_background(self):
        p=self.payload();p['native_options'].update(planning_scene='OBSTACLE');q,a=resolve(p);self.assertEqual(a['selected_scene'],'OBSTACLE')

    def test_profile_target_bounds_and_worker_resolution_are_atomic(self):
        p=self.payload()
        profile=dict(solver='SLSQP',maxDoglegDegPer30m=10,maxInclinationRateDegPer30m=8,maxAzimuthRateDegPer30m=8,constraintMode='PER_SEGMENT',segmentBounds=[dict(minLength=3,maxLength=600,minDls=0,maxDls=10)],target={'north':200,'east':50,'tvd':1400,'inclination':60,'azimuth':20},targetConstraints={'constrainAttitude':True,'inclinationToleranceDeg':.2,'azimuthToleranceDeg':.3},nativeOptions={'trajectory_mode':'arc','n_segments':1},realtimeBudgetSeconds=31)
        p['native_options'].update(scenario_profiles={'TREND':profile},scene_selection='AUTO')
        selected,audit=resolve(p)
        self.assertEqual(selected.segment_bounds,[{'length_m':[3,600],'dls_deg_per_30m':[0,10]}])
        self.assertEqual(selected.target.north,200);self.assertEqual(selected.target_inclination,60)
        self.assertEqual(selected.target_azimuth,20);self.assertEqual(selected.execution_timeout_seconds,31)
        again,second=resolve(selected.model_dump())
        self.assertEqual(again.model_dump(),selected.model_dump());self.assertEqual(second,audit)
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
            c=PlanningConstraints(max_dogleg_deg_per_30m=10,error_model=ErrorModelConfig(radius_method='legacy'))
            install_native_policy(problem,c,None,[],[])
            self.assertEqual(problem.final_verify(None)['check']['feasible'],expected)

    def test_auto_ui_scene_is_stable_after_its_target_override(self):
        p=self.payload();p['target']={'north':200,'east':0,'tvd':1050}
        p['native_options'].update(planning_scene='TREND',scene_selection='AUTO',scenario_profiles={'TREND':{'maxDoglegDegPer30m':6}})
        selected,audit=resolve(p)
        self.assertEqual(audit['selected_scene'],'TREND')
        again,second=resolve(selected.model_dump());self.assertEqual(second,audit)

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
        constraints=PlanningConstraints(constraint_mode='PER_SEGMENT',max_dogleg_deg_per_30m=6,max_segment_length=31,min_segment_length=29,target_tolerance_m=.001,max_inclination_rate_deg_per_30m=rate,max_azimuth_rate_deg_per_30m=8,error_model=ErrorModelConfig(radius_method=radius_method))
        result=plan_trajectory(start,Target(north=delta[0],east=delta[1],tvd=100+delta[2]),constraints,'SLSQP',history=history,obstacles=neighbors,target_inclination=55,target_azimuth=0,segment_bounds=[{'length_m':[29,31],'dls_deg_per_30m':[0,10]}],native_options={'trajectory_mode':'arc','n_segments':1,'target_inclination_tolerance_deg':.001,'target_azimuth_tolerance_deg':.001,'solver':{'initial_search_attempts':2,'feasibility_max_nfev':100,'max_seconds_per_run':5}},max_iterations=50).to_dict()
        assert result['feasible_solution'] is feasible
        if feasible:assert result['rate_audit']['maximum_inclination_rate_deg_per_30m']<=10.00001
