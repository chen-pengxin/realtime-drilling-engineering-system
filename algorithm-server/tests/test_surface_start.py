import unittest
import numpy as np
import pytest
from app.tasks.replanning.surface_start import surface_bounds,build_surface_problem
from app.tasks.replanning.trajectory_planning import SteeringState,PlanningConstraints

class SurfaceStartTest(unittest.TestCase):
    def test_exact_vertical_target_passes_contract_and_native_plan(self):
        from app.schemas import PlanningInput
        from app.tasks.replanning.trajectory_planning import plan_trajectory,Target
        p=PlanningInput(start_md=0,start_north=0,start_east=0,start_tvd=0,
            start_inclination=0,start_azimuth=0,target={'north':0,'east':0,'tvd':600},target_inclination=0)
        self.assertEqual(p.target_inclination,0)
        result=plan_trajectory(SteeringState(0,9510000,9510000,0,0,0),Target(north=9510000,east=9510000,tvd=600),
            PlanningConstraints(max_segment_length=3000,scan_step=20,constraint_mode='PER_SEGMENT'),
            segment_bounds=[{'length_m':[300,1800],'dls_deg_per_30m':[0,0]},
                            {'length_m':[10,2200],'dls_deg_per_30m':[0,5.999]},
                            {'length_m':[10,1800],'dls_deg_per_30m':[0,0]}],
            native_options={'surface_start':True,'initial_vertical_minimum_m':300,
                'trajectory_mode':'straight-arc','n_segments':3,'inclination_bounds_deg':[.1,95]},
            target_inclination=0,target_azimuth=0,max_iterations=200).to_dict()
        self.assertTrue(result['feasible_solution'],result.get('constraint_violations'))
        self.assertLess(result['terminal_error'],.5)
        self.assertGreaterEqual(result['segments'][0]['length_m'],300-1e-6)

    def test_only_initial_vertical_straight_gets_300_m_minimum(self):
        start=SteeringState(0,0,0,0,0,0)
        options={'surface_start':True,'initial_vertical_minimum_m':300,'trajectory_mode':'straight-arc','n_segments':5}
        c,rows=surface_bounds(start,PlanningConstraints(max_segment_length=3000),[],options)
        self.assertEqual(rows[0]['length_m'],[300,3000])
        self.assertEqual(rows[2]['length_m'],[3,3000]);self.assertEqual(rows[4]['length_m'],[3,3000])
        self.assertEqual(rows[0]['dls_deg_per_30m'],[0,0])
        options['initial_vertical_minimum_m']=450
        self.assertEqual(surface_bounds(start,c,rows,options)[1][0]['length_m'][0],450)
        options['surface_start']=False
        self.assertEqual(surface_bounds(start,c,rows,options),(c,rows))

    def test_explicit_short_upper_bound_is_not_silently_overridden(self):
        with pytest.raises(ValueError,match='上限'):
            surface_bounds(SteeringState(0,0,0,0,0,0),PlanningConstraints(max_segment_length=30),[],
                           {'surface_start':True,'initial_vertical_minimum_m':300,'trajectory_mode':'straight-arc','n_segments':3})

    def test_native_geometry_uses_exact_vertical_tangent_before_any_evaluation(self):
        from wellpath.planning.geometry_problem import WellControlProblem
        cfg={'trajectory_mode':'straight-arc','n_segments':3,'arc_segment_model':'minimum_curvature',
             'start':{'position_m':[0,0,0],'inclination_deg':0,'azimuth_deg':0},
             'target':{'position_m':[500,0,800],'inclination_deg':60,'azimuth_deg':0,'position_mode':'sphere','position_tolerance_m':1,'inclination_tolerance_deg':180,'azimuth_tolerance_deg':180},
             'default_segment_bounds':{'dls_deg_per_30m':[0,6],'length_m':[3,3000],'start_toolface_deg':[-180,180]},
             'segment_bounds':[{'length_m':[300,3000]}, {}, {}], 'inclination_bounds_deg':[1e-6,179.999999],'max_segment_bend_deg':150,'max_dls_deg_per_30m':6}
        p=build_surface_problem(WellControlProblem,cfg,True)
        self.assertTrue(np.array_equal(p.t0,[0,0,1]));self.assertEqual(p.amin,0)
        self.assertEqual(p.cfg['start']['inclination_deg'],0)
        z=np.full(p.dim,.5)
        # Inspect the engine's exact straight segment, independent of solver choice.
        e=p.evaluate(z)
        self.assertEqual(float(e['records'][0][2][0]),0)
        self.assertEqual(float(e['records'][0][2][1]),0)

    def test_surface_three_segment_plan_solves_with_normal_search_budget(self):
        import math
        from app.tasks.replanning.trajectory_planning import plan_trajectory,Target
        # Independent planar construction: 400 m vertical, 600 m build at
        # 3 deg/30 m, then 500 m hold at 60 degrees.
        radius=30/math.radians(3);angle=math.radians(60)
        target=Target(north=radius*(1-math.cos(angle))+500*math.sin(angle),
                      tvd=400+radius*math.sin(angle)+500*math.cos(angle))
        result=plan_trajectory(SteeringState(0,0,0,0,0,0),target,
            PlanningConstraints(max_segment_length=3000,target_tolerance_m=1,scan_step=20),
            native_options={'surface_start':True,'initial_vertical_minimum_m':300,
                            'trajectory_mode':'straight-arc','n_segments':3},
            target_inclination=60,target_azimuth=0,max_iterations=200).to_dict()
        self.assertEqual(result['status'],'SUCCESS')
        self.assertTrue(result['feasible_solution'])
        self.assertLessEqual(result['terminal_error'],1.00001)
        self.assertEqual([s['type'] for s in result['segments']],['直线','圆弧','直线'])
        self.assertGreaterEqual(result['segments'][0]['length_m'],300-1e-6)
        for row in result['trajectory']:
            if row['md']<=result['segments'][0]['end_md']:
                self.assertEqual(row['inclination'],0)
                self.assertEqual(row['north'],0)
                self.assertEqual(row['east'],0)
