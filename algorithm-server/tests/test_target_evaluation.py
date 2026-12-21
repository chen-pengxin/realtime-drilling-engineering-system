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
