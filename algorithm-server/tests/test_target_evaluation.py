import math

from app.tasks.target_evaluation import evaluate_target


def stations_at_plane_crossing():
    return [
        {'md': 0.0, 'north': 0.0, 'east': 0.0, 'tvd': 0.0, 'inclination': 0.0, 'azimuth': 0.0},
        {'md': 10.0, 'north': 0.0, 'east': 0.0, 'tvd': 10.0, 'inclination': 0.0, 'azimuth': 0.0},
    ]


def test_circle_entry_and_accuracy_use_interpolated_target_plane_point():
    result = evaluate_target({
        'stations': stations_at_plane_crossing(),
        'target': {'target_type': 'CIRCLE', 'north': 0.0, 'east': 0.0, 'tvd': 5.0,
                   'radius': 2.0, 'dip_angle': 0.0, 'dip_direction': 0.0},
    })
    assert result['status'] == 'EVALUATED'
    assert math.isclose(result['entry']['md'], 5.0)
    assert math.isclose(result['target_center_distance_m'], 0.0)
    assert math.isclose(result['circle_accuracy_percent'], 100.0)
    assert result['entered'] is True


def test_rectangle_entry_uses_rotated_target_plane_coordinates():
    result = evaluate_target({
        'stations': stations_at_plane_crossing(),
        'target': {'target_type': 'RECTANGLE', 'north': 0.0, 'east': 0.0, 'tvd': 5.0,
                   'axis_azimuth_deg': 45.0, 'longitudinal_tolerance_m': 1.0,
                   'lateral_tolerance_m': 1.0, 'vertical_tolerance_m': 1.0},
    })
    assert result['entered'] is True
    assert result['entry']['local_z_m'] == 0.0


def test_box_probability_uses_only_trajectory_position_covariance():
    result = evaluate_target({
        'stations': stations_at_plane_crossing(),
        'target': {'target_type': 'BOX', 'north': 0.0, 'east': 0.0, 'tvd': 5.0,
                   'longitudinal_tolerance_m': 2.0, 'lateral_tolerance_m': 2.0,
                   'vertical_tolerance_m': 1.0},
        'entry_covariance_nev_m2': [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 0.25]],
    })
    assert result['probability_scope'] == 'TRAJECTORY_UNCERTAINTY_ONLY'
    assert result['probability_status'] == 'CALCULATED'
    assert math.isclose(result['target_box_probability'], 0.8696158323, rel_tol=1e-7)
