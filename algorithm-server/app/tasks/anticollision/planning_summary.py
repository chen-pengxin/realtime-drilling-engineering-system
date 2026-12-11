"""Business result adaptation owned by the collision service."""
import math
import numpy as np
from scipy.spatial import cKDTree
from .evaluation import CollisionThresholds,risk_level


def native_summary(final, neighbors, obstacle_identities, thresholds=None):
    """Adapt the native 1 m final verification to the application result shape.

    The native verifier already evaluates every new planned point against every
    1 m neighbor point and performs the continuous centerline check. Re-running
    the application scanner here would duplicate the same O(n*m) work and make
    an otherwise fast plan appear to hang.
    """
    thresholds = thresholds or CollisionThresholds()
    check = final.get('check', {})
    reference_md = np.asarray(final.get('md', []), dtype=float)
    reference_points = np.asarray(final.get('positions', []), dtype=float)
    profiles = final.get('profiles') or []
    details = check.get('separation_details') or []
    centers = {str(row.get('neighbor')): row for row in check.get('centerline_details') or []}
    pairs = []
    all_risks = []
    for index, detail in enumerate(details):
        neighbor_index = next(
            (i for i, row in enumerate(profiles)
             if str(row.get('neighbor')) == str(detail.get('neighbor'))), index
        )
        profile = profiles[neighbor_index] if neighbor_index < len(profiles) else {}
        neighbor = neighbors[neighbor_index] if neighbor_index < len(neighbors) else {}
        neighbor_md = np.asarray(neighbor.get('scan', {}).get('md', []), dtype=float)
        neighbor_points = np.asarray(neighbor.get('scan', {}).get('positions', []), dtype=float)
        nearest_distance = np.full(len(reference_points), np.nan)
        nearest_index = np.full(len(reference_points), -1, dtype=int)
        if len(reference_points) and len(neighbor_points):
            nearest_distance, nearest_index = cKDTree(neighbor_points).query(reference_points)
        sf_values = np.asarray(profile.get('minimum_sf', []), dtype=float)
        matching = np.asarray(profile.get('matching_index', []), dtype=int)
        rows = []
        for row_index, md in enumerate(reference_md):
            sf = float(sf_values[row_index]) if row_index < len(sf_values) else None
            distance = float(nearest_distance[row_index]) if np.isfinite(nearest_distance[row_index]) else None
            level = risk_level(distance if distance is not None else math.inf,
                               sf if sf is not None else math.inf, thresholds)
            offset_index = int(matching[row_index]) if row_index < len(matching) else int(nearest_index[row_index])
            offset_md = float(neighbor_md[offset_index]) if 0 <= offset_index < len(neighbor_md) else None
            item = {
                'md': float(md), 'neighbor_md': offset_md,
                'reference_point': reference_points[row_index].tolist(),
                'neighbor_point': neighbor_points[offset_index].tolist()
                if 0 <= offset_index < len(neighbor_points) else None,
                'sf': sf, 'operating_sf': sf,
                'center_distance': distance,
                'horizontal_distance': None,
                'normal_distance': None,
                'risk_level': level, 'operating_risk_level': level,
                'spacing_risk_level': 'RED' if distance is not None and distance <= thresholds.red_distance else 'BLUE',
                'separation_factor_risk_level': risk_level(math.inf, sf if sf is not None else math.inf, thresholds),
            }
            rows.append(item)
            if level != 'BLUE':
                if (all_risks and all_risks[-1]['neighbor_well_id'] ==
                        (obstacle_identities[neighbor_index][0] if neighbor_index < len(obstacle_identities) else neighbor_index + 1)
                        and all_risks[-1]['risk_level'] == level
                        and md - all_risks[-1]['end_md'] <= 2.0):
                    all_risks[-1]['end_md'] = float(md)
                    sf_values_in_segment = [
                        value for value in (all_risks[-1]['min_sf'], sf)
                        if value is not None
                    ]
                    all_risks[-1]['min_sf'] = min(sf_values_in_segment) if sf_values_in_segment else None
                    distances_in_segment = [
                        value for value in (all_risks[-1]['min_center_distance'], distance)
                        if value is not None
                    ]
                    all_risks[-1]['min_center_distance'] = min(distances_in_segment) if distances_in_segment else None
                else:
                    all_risks.append({
                        'neighbor_well_id': obstacle_identities[neighbor_index][0]
                        if neighbor_index < len(obstacle_identities) else neighbor_index + 1,
                        'start_md': float(md), 'end_md': float(md),
                        'risk_level': level, 'min_sf': sf,
                        'min_center_distance': distance,
                    })
        center = centers.get(str(detail.get('neighbor')), {})
        center_distance = center.get('distance_lower_bound_m', detail.get('center_distance_at_sf_min_m'))
        identity = obstacle_identities[neighbor_index] if neighbor_index < len(obstacle_identities) else (neighbor_index + 1, None)
        detail_md = detail.get('reference_md_m')
        detail_row = int(np.argmin(np.abs(reference_md - float(detail_md)))) if len(reference_md) and detail_md is not None else -1
        detail_offset = int(matching[detail_row]) if 0 <= detail_row < len(matching) else -1
        pair_level = risk_level(
            float(center_distance) if center_distance is not None else math.inf,
            float(detail.get('minimum_sf')) if detail.get('minimum_sf') is not None else math.inf,
            thresholds,
        )
        pairs.append({
            'neighbor_well_id': identity[0],
            'neighbor_survey_version_id': identity[1],
            'sf': detail.get('minimum_sf'), 'operating_sf': detail.get('minimum_sf'),
            'min_distance': center_distance,
            'risk_level': pair_level, 'operating_risk_level': pair_level,
            'spacing_risk_level': 'RED' if center_distance is not None and center_distance <= thresholds.red_distance else 'BLUE',
            'separation_factor_risk_level': risk_level(math.inf, detail.get('minimum_sf') or math.inf, thresholds),
            'sf_reference_md': detail.get('reference_md_m'), 'sf_neighbor_md': detail.get('offset_md_m'),
            'reference_md': detail.get('reference_md_m'), 'neighbor_md': detail.get('offset_md_m'),
            'reference_point': reference_points[detail_row].tolist() if detail_row >= 0 else None,
            'neighbor_point': neighbor_points[detail_offset].tolist()
            if 0 <= detail_offset < len(neighbor_points) else None,
            'center_distance_at_sf_min_m': detail.get('center_distance_at_sf_min_m'),
            'error_envelope_radius': detail.get('combined_boundary_m'),
            'profile': rows,
            'risk_segments': [r for r in all_risks if r['neighbor_well_id'] == identity[0]],
            'native_verification': center,
        })
    rank = {'RED': 0, 'ORANGE': 1, 'YELLOW': 2, 'BLUE': 3, 'UNKNOWN': 4}
    nearest = min(pairs, key=lambda row: row['min_distance'] if row['min_distance'] is not None else math.inf, default=None)
    level = min((row['risk_level'] for row in pairs), key=rank.get, default='UNKNOWN')
    return {
        'status': 'COMPLETED', 'mode': 'BOTH', 'risk_level': level,
        'operating_risk_level': level, 'operational_risk_level': level,
        'pairs': pairs, 'results': pairs, 'candidate_count': len(pairs),
        'prefiltered_count': 0, 'neighbor_count': len(neighbors),
        'scanned_pair_count': len(pairs), 'screened_pair_count': 0,
        'failed_pairs': [], 'nearest_pair': nearest,
        'minimum_sf': min((p['sf'] for p in pairs if p['sf'] is not None), default=None),
        'min_distance': nearest.get('min_distance') if nearest else None,
        'risk_segments': all_risks,
        'incremental': {'reused_blocks': 0, 'recomputed_blocks': len(pairs),
                        'dependency': 'native 1m final verification'},
        'screening': {'method': 'native-final-1m-verification',
                      'note': '防碰服务已对新增规划段执行全部邻井 SF 与连续中心线复核'},
        'engine': 'well_control_iscwsa ReplanningProblem',
    }
