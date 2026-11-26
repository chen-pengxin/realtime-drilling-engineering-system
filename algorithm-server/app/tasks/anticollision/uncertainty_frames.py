"""Keep canonical project-grid geometry and true-north error propagation aligned.

The wellpath scene stays in the application's common grid frame. Only physical
error propagation crosses the boundary; empirical N/E covariance budgets are
already grid-frame quantities. No source stations or stored budgets are changed.
"""
from copy import deepcopy
import math

import numpy as np


def convergence(frame):
    if not frame:
        return 0.0
    if frame.get('north_reference') != 'GRID_NORTH':
        raise ValueError('误差计算基准必须与归算后的网格北轨迹一致')
    value = frame.get('meridian_convergence')
    if value is None:
        crs = frame.get('crs')
        if not crs:
            # An explicit local grid has no projection convergence.
            return 0.0
        from pyproj import CRS, Proj, Transformer
        projection = CRS.from_user_input(crs)
        if not projection.is_projected:
            raise ValueError('误差计算的米制轨迹需要投影或局部坐标基准')
        n, e = frame.get('origin_north'), frame.get('origin_east')
        if n is None or e is None:
            raise ValueError('缺少计算基准的收敛角或投影坐标')
        lon, lat = Transformer.from_crs(projection, projection.geodetic_crs, always_xy=True).transform(float(e), float(n))
        value = Proj(projection).get_factors(lon, lat).meridian_convergence
    if isinstance(value, bool) or not math.isfinite(float(value)) or abs(float(value)) > 180:
        raise ValueError('计算基准的子午线收敛角无效')
    return float(value)


def rotation(degrees):
    a = math.radians(degrees)
    return np.asarray([[math.cos(a), -math.sin(a), 0.],
                       [math.sin(a), math.cos(a), 0.], [0., 0., 1.]])


def rotate_covariance(cov, matrix):
    return np.einsum('ij,...jk,lk->...il', matrix, np.asarray(cov), matrix)


def grid_rev0_parameters(settings):
    """Rev.0 is equivariant when magnetic declination is relative to the grid.

    This also covers the optimized ReplanningProblem path, which calls the
    Rev.0 kernel directly instead of calculate_uncertainty().
    """
    from wellpath.anticollision.error_models.propagation import REV0_DEFAULTS
    params = dict(settings.get('uncertainty_model', {}).get('parameters', {}))
    if settings.get('_calculation_frame'):
        params['declination_deg'] = float(params.get('declination_deg', REV0_DEFAULTS['declination_deg'])) - convergence(settings['_calculation_frame'])
    return params


class GridSurveyUncertainty:
    """Internal covariance view; retain the original welleng survey unchanged."""
    def __init__(self, survey, covariance):
        self.native_survey = survey
        self.cov_nev = covariance


def grid_survey(original, md, inc, azi, positions, settings):
    frame = settings.get('_calculation_frame')
    if not frame:
        return original(md, inc, azi, positions, settings)
    gamma = convergence(frame)
    native = deepcopy(settings)
    # welleng receives true azimuths, retains grid nominal positions internally,
    # and builds the error Jacobian/covariance using TRUE azimuths.
    native['header']['azi_reference'] = 'true'
    native['header']['convergence'] = gamma
    native['start_cov_nev_m2'] = rotate_covariance(settings['start_cov_nev_m2'], rotation(gamma)).tolist()
    survey = original(md, inc, (np.asarray(azi) + gamma) % 360., positions, native)
    return GridSurveyUncertainty(survey, rotate_covariance(survey.cov_nev, rotation(-gamma)))


def install_frame_adapter():
    import wellpath.api as api
    from wellpath.anticollision import uncertainty as native
    if getattr(native, '_drilling_frame_adapter', False):
        return
    original_propagated = native.propagated_uncertainty
    original_normalize = native.normalize_survey

    def propagated(md, inc, azi, positions, settings):
        frame = settings.get('_calculation_frame')
        if not frame:
            return original_propagated(md, inc, azi, positions, settings)
        gamma = convergence(frame)
        from wellpath.anticollision.error_models.schema import _model_type
        if _model_type(settings) == 'iscwsa_rev0':
            adjusted = deepcopy(settings)
            adjusted['uncertainty_model']['parameters'] = grid_rev0_parameters(settings)
            return original_propagated(md, inc, azi, positions, adjusted)
        # WdW includes a north-dependent magnetization weighting. Transform the
        # physical propagation, then return its covariance in the scene frame.
        matrix = rotation(gamma)
        adjusted = deepcopy(settings)
        if 'start_cov_nev_m2' in adjusted:
            adjusted['start_cov_nev_m2'] = rotate_covariance(adjusted['start_cov_nev_m2'], matrix).tolist()
        p = np.asarray(positions)
        result = original_propagated(md, inc, (np.asarray(azi) + gamma) % 360., (p - p[0]) @ matrix.T, adjusted)
        result['cov'] = rotate_covariance(result['cov'], matrix.T)
        # These kernel diagnostics carry the same vector/matrix frame.
        for key in ('start_cov_nev_m2',):
            if key in result:
                result[key] = rotate_covariance(result[key], matrix.T)
        for key in ('center_offset_m', 'nominal_positions_m'):
            if key in result:
                result[key] = np.asarray(result[key]) @ matrix
        for key in ('cov_terms', 'terms'):
            if isinstance(result.get(key), dict):
                result[key] = {k: rotate_covariance(v, matrix.T) for k, v in result[key].items()}
        for key in ('coefficients', 'coeff', 'source_vectors'):
            if isinstance(result.get(key), dict):
                result[key] = {k: np.asarray(v) @ matrix for k, v in result[key].items()}
        return result

    def normalize(records, settings=None):
        if not (settings or {}).get('_calculation_frame'):
            return original_normalize(records, settings)
        # Java has already normalized every neighbor to the SAME scene grid.
        # Prevent the native true-north loader from rotating it a second time.
        passthrough = dict(settings, azimuth_reference='true', coordinate_reference='true')
        result = original_normalize(records, passthrough)
        result.update(azimuth_reference='grid', coordinate_reference='grid')
        return result

    native.propagated_uncertainty = api.propagated_uncertainty = propagated
    native.normalize_survey = normalize
    native._drilling_frame_adapter = True
