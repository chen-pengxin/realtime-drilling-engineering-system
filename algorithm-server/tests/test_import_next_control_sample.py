from tools.import_next_control_sample import load_tracks


def test_registered_reference_tracks_match_the_solver_case():
    request, actual, design = load_tracks()
    current = request['current_station']
    assert actual[-1]['md'] == current['md']
    assert all(actual[-1][axis] == current[axis] for axis in ('north', 'east', 'tvd'))
    assert len(actual) == 4
    assert len(design) == 9
    assert [row['md'] for row in actual] == sorted(row['md'] for row in actual)
    assert [row['md'] for row in design] == sorted(row['md'] for row in design)
    assert request['forecast_length_m'] == 81
    assert request['max_continuous_slide_m'] == 18
    assert any(row['md'] == current['md'] for row in design)
