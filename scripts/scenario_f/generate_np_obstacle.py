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
SF_THRESHOLD = 1.5
VERTICAL_END_MD = 300.
INCLINATION_DELTA_PER_M = -.05
AZIMUTH_DELTA_PER_M = .265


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
        continuation.append(dict(md=md,
                                 inclination=station['inclination'] + INCLINATION_DELTA_PER_M * length,
                                 azimuth=station['azimuth'] + AZIMUTH_DELTA_PER_M * length))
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
    # Exercise the last two safe/unsafe forecast positions around the trigger.
    # The entire actual path is scanned above to ensure the straight section
    # and measured trajectory remain safe.
    for md in (560., 570., 580.):
        history = [row for row in rows if row['md'] <= md]
        last = history[-1]
        assert last['md'] == md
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
        forecast_points = [point for item in result['pairs'] for point in item['profile']
                           if bit - 1e-7 <= point['md'] <= np + 1e-7]
        assert forecast_points and min(point['md'] for point in forecast_points) == bit
        hit = next((point for point in sorted(forecast_points, key=lambda row:row['md'])
                    if point['sf'] < SF_THRESHOLD), None)
        checks.append(dict(measured_md=md, bit_md=bit, nc_md=nc, alarm_end_md=np,
                           collision_risk_level=result['risk_level'],
                           minimum_sf=min(point['sf'] for point in forecast_points),
                           min_distance=min(point['center_distance'] for point in forecast_points),
                           first_sf_hit=None if hit is None else dict(md=hit['md'], sf=hit['sf'],
                                                                      center_distance=hit['center_distance'],
                                                                      neighbor_well_id=next(item['neighbor_well_id'] for item in result['pairs'] if hit in item['profile'])),
                           center_distance_crossed=any(point['center_distance'] <= 5. for point in forecast_points)))
    latest = checks[-1]
    assert checks[-2]['first_sf_hit'] is None, checks[-2]
    assert latest['first_sf_hit'] is not None and latest['first_sf_hit']['md'] <= latest['alarm_end_md'], latest
    assert nc < latest['first_sf_hit']['md'] <= np
    latest_deviation = deviation
    vertical_checks = []
    # Replay each available vertical-section survey checkpoint so the Np
    # threshold cannot become an early-warning source while the well is still
    # vertical. The last checked forecast remains before the 1-degree kickoff.
    for md in (100., 130., 160., 190., 220., 250., 280.):
        history = [row for row in rows if row['md'] <= md]
        assert history[-1]['md'] == md
        bit = md + WINDOWS['zero_length_m']
        nc = bit + WINDOWS['control_rods'] * WINDOWS['rod_length_m']
        np = bit + WINDOWS['trend_rods'] * WINDOWS['rod_length_m']
        prediction = runtime.infer(dict(stations=history, design_stations=design,
                                        prediction_windows=WINDOWS,
                                        sensor_offset_m=WINDOWS['zero_length_m'],
                                        auto_incremental_training=False))
        future = prediction['predicted_stations']
        assert future[-1]['md'] == np
        result = scan(history + future, md)
        forecast_points = [point for item in result['pairs'] for point in item['profile']
                           if bit - 1e-7 <= point['md'] <= np + 1e-7]
        assert forecast_points, md
        hit = next((point for point in sorted(forecast_points, key=lambda row:row['md'])
                    if point['sf'] < SF_THRESHOLD), None)
        assert hit is None, (md, hit)
        vertical_checks.append(dict(measured_md=md, collision_risk_level=result['risk_level'],
                                    minimum_sf=min(point['sf'] for point in forecast_points),
                                    minimum_center_distance=min(point['center_distance'] for point in forecast_points),
                                    first_sf_hit=None))
    measured_profile = [point for item in actual['pairs'] for point in item['profile']
                        if point['md'] <= rows[-1]['md']]
    assert not any(point['sf'] is not None and point['sf'] < SF_THRESHOLD for point in measured_profile)
    vertical_profile = [point for point in measured_profile if point['md'] <= VERTICAL_END_MD]
    assert vertical_profile and min(point['center_distance'] for point in vertical_profile) > 5.
    return dict(model=prediction['model_version'], windows=WINDOWS, neighbor_count=len(neighbors),
                actual_level=actual['risk_level'], actual_minimum_sf=actual['minimum_sf'],
                previous=checks[-2], latest=latest, forecast_count=len(checks),
                vertical_safe_through_md=VERTICAL_END_MD,
                vertical_forecast_no_trigger=True, vertical_forecast_checks=vertical_checks,
                neighbor_well_id=latest['first_sf_hit']['neighbor_well_id'],
                bit_md=latest['bit_md'], nc_md=latest['nc_md'], np_end_md=latest['alarm_end_md'],
                first_hit_md=latest['first_sf_hit']['md'], first_hit_sf=latest['first_sf_hit']['sf'],
                trigger='NP_FIRST_SF_BELOW', threshold_sf=SF_THRESHOLD,
                center_distance_is_diagnostic_only=True, deviation_planes=latest_deviation['planes'])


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
