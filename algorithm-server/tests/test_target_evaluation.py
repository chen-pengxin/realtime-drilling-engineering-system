import math

from app.tasks.target_evaluation import evaluate_target


def vertical_stations():
    return [
        {'md': 0.0, 'north': 0.0, 'east': 0.0, 'tvd': 0.0, 'inclination': 0.0, 'azimuth': 0.0},
        {'md': 10.0, 'north': 0.0, 'east': 0.0, 'tvd': 10.0, 'inclination': 0.0, 'azimuth': 0.0},
    ]


def horizontal_stations(east=0.0, tvd=5.0):
    return [
        {'md': 0.0, 'north': 0.0, 'east': east, 'tvd': tvd, 'inclination': 90.0, 'azimuth': 0.0},
        {'md': 10.0, 'north': 10.0, 'east': east, 'tvd': tvd, 'inclination': 90.0, 'azimuth': 0.0},
    ]


def test_circle_entry_and_accuracy_use_interpolated_target_plane_point():
    result = evaluate_target({
        'stations': vertical_stations(),
        'target': {'target_type': 'CIRCLE', 'north': 0.0, 'east': 0.0, 'tvd': 5.0,
                   'radius': 2.0, 'dip_angle': 0.0, 'dip_direction': 0.0},
    })
    assert result['status'] == 'EVALUATED'
    assert math.isclose(result['entry']['md'], 5.0)
    assert math.isclose(result['target_center_distance_m'], 0.0)
    assert math.isclose(result['circle_accuracy_percent'], 100.0)
    assert result['entered'] is True


def test_rectangle_checks_lateral_and_vertical_offsets_at_center_cross_section():
    result = evaluate_target({
        'stations': horizontal_stations(east=1.1),
        'target': {'target_type': 'RECTANGLE', 'north': 5.0, 'east': 0.0, 'tvd': 5.0,
                   'axis_azimuth_deg': 0.0, 'longitudinal_tolerance_m': 0.1,
                   'lateral_tolerance_m': 1.0, 'vertical_tolerance_m': 1.0},
    })
    assert math.isclose(result['entry']['local_x_m'], 0.0, abs_tol=1e-8)
    assert math.isclose(result['target_lateral_offset_m'], 1.1, abs_tol=1e-8)
    assert result['entered'] is False


def test_rectangle_rejects_vertical_offset_even_when_lateral_is_inside():
    result = evaluate_target({
        'stations': horizontal_stations(tvd=6.1),
        'target': {'target_type': 'BOX', 'north': 5.0, 'east': 0.0, 'tvd': 5.0,
                   'axis_azimuth_deg': 0.0, 'longitudinal_tolerance_m': 0.1,
                   'lateral_tolerance_m': 1.0, 'vertical_tolerance_m': 1.0},
    })
    assert math.isclose(result['target_lateral_offset_m'], 0.0, abs_tol=1e-8)
    assert math.isclose(result['target_vertical_offset_m'], 1.1, abs_tol=1e-8)
    assert result['entered'] is False


def test_box_probability_is_paper_vertical_normal_integral_using_trajectory_covariance():
    result = evaluate_target({
        'stations': horizontal_stations(),
        'target': {'target_type': 'BOX', 'north': 5.0, 'east': 0.0, 'tvd': 5.0,
                   'longitudinal_tolerance_m': 2.0, 'lateral_tolerance_m': 2.0,
                   'vertical_tolerance_m': 1.0},
        'entry_covariance_nev_m2': [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 0.25]],
    })
    assert result['probability_scope'] == 'TRAJECTORY_UNCERTAINTY_ONLY'
    assert result['probability_status'] == 'CALCULATED'
    assert math.isclose(result['target_box_probability'], 0.9544997361, rel_tol=1e-7)


def test_dipping_circle_uses_same_target_plane_normal_as_planner():
    result = evaluate_target({
        'stations': vertical_stations(),
        'target': {'target_type': 'CIRCLE', 'north': 1.0, 'east': 0.0, 'tvd': 5.0,
                   'radius': 2.0, 'dip_angle': 30.0, 'dip_direction': 0.0},
    })
    assert result['status'] == 'EVALUATED'
    assert math.isclose(result['entry']['tvd'], 5.0 - math.tan(math.radians(30.0)), abs_tol=1e-7)
    assert math.isclose(result['entry']['local_z_m'], 0.0, abs_tol=1e-7)


def test_circle_entry_uses_forward_terminal_tangent_when_path_ends_before_plane():
    result = evaluate_target({
        'stations': vertical_stations(),
        'target': {'target_type': 'CIRCLE', 'north': 0.0, 'east': 0.0, 'tvd': 12.0,
                   'radius': 2.0, 'dip_angle': 0.0, 'dip_direction': 0.0},
    })
    assert result['status'] == 'EVALUATED'
    assert math.isclose(result['entry']['md'], 12.0, abs_tol=1e-7)
    assert math.isclose(result['entry']['tangent_extension_m'], 2.0, abs_tol=1e-7)
    assert result['entered'] is True


def test_box_entry_accepts_terminal_station_on_center_cross_section():
    result = evaluate_target({
        'stations': horizontal_stations(east=0.0, tvd=5.0),
        'target': {'target_type': 'BOX', 'north': 5.0, 'east': 0.0, 'tvd': 5.0,
                   'longitudinal_tolerance_m': 2.0, 'lateral_tolerance_m': 2.0,
                   'vertical_tolerance_m': 1.0},
        'entry_covariance_nev_m2': [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 0.25]],
    })
    assert result['status'] == 'EVALUATED'
    assert result['entered'] is True
    assert math.isclose(result['target_lateral_offset_m'], 0.0, abs_tol=1e-8)
    assert math.isclose(result['target_vertical_offset_m'], 0.0, abs_tol=1e-8)
    assert math.isclose(result['target_box_probability'], 0.9544997361, rel_tol=1e-7)


def test_rectangle_entry_solves_the_declared_target_plane_and_checks_both_in_plane_offsets():
    result = evaluate_target({
        'stations': horizontal_stations(east=0.4, tvd=5.0),
        'target': {'target_type': 'RECTANGLE', 'north': 5.0, 'east': 0.0, 'tvd': 5.0,
                   'target_plane_inclination_deg': 90.0, 'target_plane_azimuth_deg': 0.0,
                   'lateral_tolerance_m': 0.5, 'vertical_tolerance_m': 1.0},
    })
    assert result['status'] == 'EVALUATED'
    assert result['target_type'] == 'RECTANGLE'
    assert math.isclose(result['entry']['md'], 5.0, abs_tol=1e-8)
    assert math.isclose(result['entry']['local_z_m'], 0.0, abs_tol=1e-8)
    assert math.isclose(result['target_lateral_offset_m'], 0.4, abs_tol=1e-8)
    assert math.isclose(result['target_vertical_offset_m'], 0.0, abs_tol=1e-8)
    assert result['entered'] is True


def test_rectangle_entry_rejects_lateral_or_vertical_boundary_overrun():
    lateral = evaluate_target({
        'stations': horizontal_stations(east=0.6, tvd=5.0),
        'target': {'target_type': 'RECTANGLE', 'north': 5.0, 'east': 0.0, 'tvd': 5.0,
                   'target_plane_inclination_deg': 90.0, 'target_plane_azimuth_deg': 0.0,
                   'lateral_tolerance_m': 0.5, 'vertical_tolerance_m': 1.0},
    })
    vertical = evaluate_target({
        'stations': horizontal_stations(east=0.0, tvd=6.1),
        'target': {'target_type': 'RECTANGLE', 'north': 5.0, 'east': 0.0, 'tvd': 5.0,
                   'target_plane_inclination_deg': 90.0, 'target_plane_azimuth_deg': 0.0,
                   'lateral_tolerance_m': 0.5, 'vertical_tolerance_m': 1.0},
    })
    assert lateral['entered'] is False
    assert math.isclose(lateral['target_lateral_offset_m'], 0.6, abs_tol=1e-8)
    assert vertical['entered'] is False
    assert math.isclose(abs(vertical['target_vertical_offset_m']), 1.1, abs_tol=1e-8)


def test_rectangle_entry_intersection_obeys_paper_plane_equation_for_tilted_plane():
    result = evaluate_target({
        'stations': vertical_stations(),
        'target': {'target_type': 'RECTANGLE', 'north': 1.0, 'east': 0.0, 'tvd': 5.0,
                   'target_plane_inclination_deg': 30.0, 'target_plane_azimuth_deg': 0.0,
                   'lateral_tolerance_m': 2.0, 'vertical_tolerance_m': 2.0},
    })
    expected_tvd = 5.0 + math.tan(math.radians(30.0))
    assert math.isclose(result['entry']['tvd'], expected_tvd, abs_tol=1e-7)
    assert math.isclose(result['entry']['local_z_m'], 0.0, abs_tol=1e-8)


def test_rectangle_without_a_real_trajectory_plane_intersection_has_no_entry():
    result = evaluate_target({
        'stations': horizontal_stations(east=0.0, tvd=5.0),
        'target': {'target_type': 'RECTANGLE', 'north': 20.0, 'east': 0.0, 'tvd': 5.0,
                   'target_plane_inclination_deg': 90.0, 'target_plane_azimuth_deg': 0.0,
                   'lateral_tolerance_m': 2.0, 'vertical_tolerance_m': 2.0},
    })
    assert result['status'] == 'NO_ENTRY'
    assert result['entry'] is None


def test_planned_box_reaches_center_plane_by_short_forward_tangent_only():
    from app.tasks.target_evaluation import evaluate_planned_target
    from app.tasks.anticollision.evaluation import ErrorModelConfig
    plan = {'trajectory': horizontal_stations(), 'status': 'SUCCESS', 'feasible_solution': True,
            'target_position_audit': {'passed': True, 'maximum_distance_m': 0.5}}
    box = {'kind': 'BOX', 'target_id': 2851, 'north': 10.001, 'east': 0.0, 'tvd': 5.0,
           'longitudinal_tolerance_m': 3.0, 'lateral_tolerance_m': 2.0, 'vertical_tolerance_m': 1.0}
    result, = evaluate_planned_target(plan, box, [], ErrorModelConfig(), None)
    assert result['entered'] is True and result['target_id'] == 2851
    assert math.isclose(result['entry']['tangent_extension_m'], 0.001)
    far, = evaluate_planned_target(plan, {**box, 'north': 11.0}, [], ErrorModelConfig(), None)
    assert far['status'] == 'NO_ENTRY'
    assert evaluate_planned_target(plan, None, [], ErrorModelConfig(), None) == []


def test_sphere_uses_circular_entry_and_accuracy():
    result = evaluate_target({'stations': vertical_stations(), 'target': {
        'kind': 'SPHERE', 'north': 1.0, 'east': 0.0, 'tvd': 5.0, 'radius_m': 2.0}})
    assert result['entered'] is True
    assert result['circle_accuracy_percent'] == 50.0
    assert result['target_box_probability'] is None


def test_unconstrained_terminal_point_is_rejected_as_a_target_type():
    import pytest
    with pytest.raises(ValueError, match='靶区类型仅支持'):
        evaluate_target({'stations': vertical_stations(), 'target': {
            'kind': 'POINT', 'north': 0.0, 'east': 0.0, 'tvd': 10.0}})


def test_box_probability_projects_covariance_onto_high_side_at_entry():
    sin_inc = math.sin(math.radians(60))
    stations = [{**row, 'inclination': 60.0, 'north': row['md']*sin_inc, 'tvd': row['md']/2} for row in vertical_stations()]
    result = evaluate_target({'stations': stations, 'target': {
        'kind': 'BOX', 'north': 5*sin_inc, 'east': 0.0, 'tvd': 2.5,
        'longitudinal_tolerance_m': 2., 'lateral_tolerance_m': 2., 'vertical_tolerance_m': 1.},
        'entry_covariance_nev_m2': [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 0.0]]})
    assert math.isclose(result['probability_sigma_high_side_m'], 0.5)
    assert math.isclose(result['target_box_probability'], 0.9544997361, rel_tol=1e-7)



def test_planned_box_uses_selected_survey_error_model():
    from types import SimpleNamespace
    from app.tasks.target_evaluation import evaluate_planned_target
    from app.tasks.anticollision.evaluation import ErrorModelConfig
    from wellpath.anticollision.error_models.registry import load_model_settings

    stations = [{**row, 'md': 100.0 + 5*row['md'], 'north': 60.0 + 5*row['north'], 'tvd': 50.0}
                for row in horizontal_stations()]
    prefix = [SimpleNamespace(md=0.0, inclination=0.0, azimuth=0.0, north=0.0, east=0.0, tvd=0.0)]
    plan = {'trajectory': stations, 'segments': [{'end_md': 150.0}], 'status': 'SUCCESS'}
    box = {'kind': 'BOX', 'north': 110.0, 'east': 0.0, 'tvd': 50.0, 'vertical_tolerance_m': 0.1}
    results = [evaluate_planned_target(plan, box, prefix, ErrorModelConfig(),
               {'model_version': kind, 'settings': load_model_settings(kind)})[0] for kind in ('iscwsa_rev0', 'wdw')]
    assert [row['uncertainty_model_version'] for row in results] == ['iscwsa_rev0', 'wdw']
    assert all(row['entered'] and 0.0 < row['target_box_probability'] < 1.0 for row in results)
    assert results[0]['target_box_probability'] > results[1]['target_box_probability']
