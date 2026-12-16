"""Build the standalone F51 replay against the existing F-platform wells."""
import gzip
import json
import os
import tempfile
from pathlib import Path

from generate_six_states import KEYS, ROOT, Runtime, compute_minimum_curvature, dump
from app.shared.trajectory.min_curvature import SurveyStation
from app.tasks.anticollision.evaluation import CollisionThresholds, ErrorModelConfig, scan_network
from app.tasks.replanning.prediction_assessment import evaluate

INPUT = ROOT / 'outputs/scenario-f-six-20261205'
OUTPUT = ROOT / 'outputs/f51-np-20261216'
WINDOWS = dict(zero_length_m=10., rod_length_m=9., control_rods=1, trend_rods=3)
PLANES = {key:dict(enabled=True, threshold_m=20.) for key in ('normal','horizontal','vertical')}


def surveys(design, prefix):
    # F43 is an existing offset well. Turn toward it after the first build.
    continuation = [prefix[-1]]
    for station in design:
        md = station['md']
        # After the retained 0–100 m prefix, survey every stand in the
        # vertical section and every single in the directional section.
        interval = 30 if md <= 310 else 10
        if not 100 < md <= 580 or (md - 100) % interval:
            continue
        length = max(0., md - 500)
        continuation.append(dict(md=md, inclination=station['inclination'] - .03 * length,
                                 azimuth=station['azimuth'] + .22 * length))
    anchor = tuple(prefix[-1][k] for k in ('north','east','tvd'))
    reduced = compute_minimum_curvature(continuation, anchor)
    return prefix + [{k:getattr(row,k) for k in KEYS} for row in reduced[1:]]


def stations(rows):
    return [SurveyStation(**{k:r[k] for k in KEYS}) for r in rows]


def verify(rows, design, snapshot, runtime):
    offsets = snapshot['neighbors']
    neighbors = [(n['well_id'], n['survey_version_id'], stations(n['stations'])) for n in offsets]
    model = ErrorModelConfig(**{**snapshot['error_model'], 'distance_method':'all'})
    thresholds = CollisionThresholds(**snapshot['thresholds'])
    assert len(neighbors) == 55

    def scan(path, start=None):
        result = scan_network(stations(path), neighbors, step=1., error_model=model, thresholds=thresholds,
                              reference_uncertainty=snapshot['reference']['uncertainty'],
                              neighbor_uncertainties=[n['uncertainty'] for n in offsets],
                              reference_topology=snapshot['reference']['branch_topology'],
                              neighbor_topologies=[n['branch_topology'] for n in offsets],
                              screening=snapshot['screening'], evaluation_from_md=start,
                              evaluation_checkpoints_md=[] if start is None else [start, bit, nc, np])
        assert result['status'] == 'COMPLETED' and not result.get('failed_pairs')
        return result

    actual = scan(rows)
    assert actual['risk_level'] == 'BLUE'
    checks = []
    for count in range(4, len(rows)+1):
        history = rows[:count]
        last = history[-1]
        md = last['md']
        bit = md + WINDOWS['zero_length_m']
        nc = bit + WINDOWS['control_rods'] * WINDOWS['rod_length_m']
        np = bit + WINDOWS['trend_rods'] * WINDOWS['rod_length_m']
        prediction = runtime.infer(dict(stations=history, design_stations=design, prediction_windows=WINDOWS,
                                        sensor_offset_m=WINDOWS['zero_length_m'], auto_incremental_training=False))
        future = prediction['predicted_stations']
        assert future[-1]['md'] == np
        deviation = evaluate(dict(last_measured_md=md, last_measured_station=last, windows=WINDOWS,
                                  planes=PLANES, design_stations=design, predicted_stations=future), md)
        assert not deviation['exceeded_planes'], (md, deviation['planes'])
        result = scan(history + future, md)
        checks.append(dict(measured_md=md, alarm_end_md=np, level=result['risk_level'],
                           minimum_sf=result['minimum_sf'], min_distance=result['min_distance']))
        if count < len(rows):
            assert result['risk_level'] == 'BLUE', checks[-1]
    pair = min(result['pairs'], key=lambda item:item['min_distance'])
    hit = min(point['md'] for point in pair['profile'] if point['center_distance'] <= 5.)
    assert nc < hit <= np and result['risk_level'] == 'RED'
    assert all(point['risk_level'] == 'BLUE' for item in result['pairs']
               for point in item['profile'] if point['md'] <= nc)
    return dict(model=prediction['model_version'], windows=WINDOWS, neighbor_count=len(neighbors),
                actual_level=actual['risk_level'], previous=checks[-2], latest=checks[-1],
                forecast_count=len(checks), neighbor_well_id=pair['neighbor_well_id'],
                bit_md=bit, nc_md=nc, first_hit_md=hit,
                trigger='CENTER_DISTANCE', threshold_m=5., deviation_planes=deviation['planes'])


def main():
    design = json.loads((INPUT/'原始设计轨迹.json').read_text())
    prefix = json.loads((INPUT/'原始100m实测点.json').read_text())
    with gzip.open(INPUT/'防碰邻井快照.json.gz') as stream:
        snapshot = json.load(stream)
    rows = surveys(design, prefix)
    OUTPUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT/'outputs') as scratch:
        os.environ['DRILLING_SCAN_CACHE'] = str(Path(scratch)/'scan.sqlite3')
        summary = verify(rows, design, snapshot, Runtime(Path(scratch)/'model'))
    dump(OUTPUT/'实测数据.json', rows)
    dump(OUTPUT/'绕障核验.json', summary)
    print(summary)


if __name__ == '__main__':
    main()
