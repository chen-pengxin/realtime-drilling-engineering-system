from contextlib import contextmanager

from app.tasks.prediction.attitude_v1 import runtime as module
from app.tasks.prediction.attitude_v1.runtime import Runtime


def stations():
    return [
        {'md': 0.0, 'inclination': 10.0, 'azimuth': 20.0, 'north': 0.0, 'east': 0.0, 'tvd': 0.0},
        {'md': 10.0, 'inclination': 10.5, 'azimuth': 20.5, 'north': 9.8, 'east': 0.2, 'tvd': 9.8},
        {'md': 20.0, 'inclination': 11.0, 'azimuth': 21.0, 'north': 19.5, 'east': 0.5, 'tvd': 19.5},
        {'md': 30.0, 'inclination': 11.5, 'azimuth': 21.5, 'north': 29.0, 'east': 0.9, 'tvd': 28.9},
    ]


def payload():
    return {
        'wellbore_id': 77,
        'stations': stations(),
        'sensor_offset_m': 10,
        'prediction_step': 9,
        'drilling_parameters': [
            {'md': 10, 'wob': 20, 'rpm': 0, 'flow_rate': 30, 'toolface_deg': 45},
            {'md': 20, 'wob': 20, 'rpm': 60, 'flow_rate': 31, 'toolface_deg': 50},
        ],
        'daily_reports': [],
        'bha_runs': [
            {'bha_id': 'design-1', 'from_md': 0, 'to_md': 100, 'data_role': 'DESIGN'},
            {'bha_id': 'planned-1', 'from_md': 0, 'to_md': 100, 'data_role': 'PLANNED'},
            {'bha_id': 'actual-1', 'from_md': 0, 'to_md': 25, 'data_role': 'ACTUAL',
             'hole_diameter_mm': 311.15, 'sensor_offset_m': 10,
             'components': [{'name': 'PDC', 'outer_diameter_mm': 215.9, 'inner_diameter_mm': 100, 'length_m': 1.2}]},
        ],
        'formation_tops': [{'base_tvd': 1000, 'formation': '砂岩', 'dip_angle': 12}],
        'bha_bend_angle_deg': 1.25,
    }


def test_engineering_inputs_are_causal_and_design_bha_is_excluded():
    p = payload()
    assert module._segments(p, 40) == [(10.0, 20.0, 'slide', 45.0), (20.0, 40.0, 'rotary', 50.0)]
    runs, comps = module._bha_inputs(p, 10, 40)
    assert [r['id'] for r in runs] == ['actual-1']
    assert comps['actual-1'][0]['name'] == 'PDC'
    assert module._engineering_snapshot(p, 40)['bha_bend_angle_deg'] == 1.25


def test_parameter_aliases_and_daily_rows_are_merged_for_mode_detection():
    p = {'drilling_parameters': [{'md': 10, 'weight_on_bit': 20, 'rotary_speed': 0}],
         'daily_reports': [{'md': 10, 'wob': 20, 'rpm': 0, 'flow_rate': 30}], 'segs': []}
    assert module._segments(p, 20) == [(10.0, 20.0, 'slide', None)]


def test_online_runtime_passes_actual_bha_parameters_modes_and_formations(monkeypatch, tmp_path):
    captured = {}

    class FakeModel:
        def predict(self, **kwargs):
            captured.update(kwargs)
            return {h: {'inc': 12.0, 'azi': 22.0, 'sd_inc': 0.2, 'sd_azi': 0.3,
                        'azi_reliable': True, 'hit_prob_inc': 0.9} for h in kwargs['horizons']}

    runtime = Runtime(tmp_path / 'models')
    runtime.pool.shutdown(wait=True)

    @contextmanager
    def fake_checkout(version):
        yield FakeModel()

    monkeypatch.setattr(runtime, 'inference_model', fake_checkout)
    out = runtime.infer(payload())
    assert out['model_version'] == module.BASE_ID
    assert [r['id'] for r in captured['runs']] == ['actual-1']
    assert captured['comps']['actual-1'][0]['length'] == 1.2
    assert captured['segs'][0][2:] == ('slide', 45.0)
    assert captured['segs'][1][2:] == ('rotary', 50.0)
    assert captured['tops'] == [(1000.0, '砂岩')]
    assert captured['bend'] == 1.25
