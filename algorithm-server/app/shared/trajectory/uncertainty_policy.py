"""Selection rules shared by validation, model configuration and collision scans."""

RECOMMENDED_RADIUS = {
    'iscwsa': 'pedal_curve', 'wdw': 'pedal_curve',
    'iscwsa_rev0': 'major_axis', 'md_scalar_radius': 'major_axis',
}


def recommended_radius(kind):
    return RECOMMENDED_RADIUS.get(kind, 'pedal_curve')


# Project defaults and compatibility, also returned by the engine catalog.
SF_FORMULAS_BY_METHOD = {
    'traditional': ['sfs'],
    'center_vector': ['sfs', 'sfe', 'sfwpts'],
    'pedal_curve': ['sfs', 'sfe', 'sfwpts'],
    'oriented': ['sfe'],
    'ellipsoid_scaling': ['sfs'],
    'ellipsoid_distance': ['sfs'],
}
SF_DEFAULTS = {
    'covariance_models': ['iscwsa', 'wdw', 'iscwsa_rev0', 'constant_covariance', 'tabulated_covariance',
                          'constant_isotropic', 'linear_std', 'random_walk', 'simplified_mwd'],
    'scalar_models': ['md_scalar_radius'],
    'requires_covariance': ['oriented'],
    'default_method': 'traditional',
    'method_by_model': dict.fromkeys(('iscwsa', 'wdw', 'constant_covariance', 'tabulated_covariance',
                                    'constant_isotropic', 'linear_std', 'random_walk', 'simplified_mwd'), 'pedal_curve'),
    'formula_by_method': {'traditional': 'sfs', 'oriented': 'sfe', 'ellipsoid_scaling': 'sfs', 'ellipsoid_distance': 'sfs'},
    'formulas_by_method': SF_FORMULAS_BY_METHOD,
    'covariance_formula': 'sfwpts',
    'default_formula': 'sfs',
    'policy_version': 'sf-geometry-v1',
}


def resolve_sf_defaults(kind, method, formula):
    if method == 'auto':
        method = SF_DEFAULTS['method_by_model'].get(kind, SF_DEFAULTS['default_method'])
    if method not in SF_FORMULAS_BY_METHOD:
        raise ValueError('未知分离系数计算方法')
    if formula == 'auto':
        formula = SF_DEFAULTS['formula_by_method'].get(method) or (
            SF_DEFAULTS['covariance_formula'] if kind in SF_DEFAULTS['covariance_models'] else SF_DEFAULTS['default_formula'])
    if formula not in SF_FORMULAS_BY_METHOD[method]:
        raise ValueError(f'分离系数计算方法 {method} 不支持公式 {formula}，可选：{", ".join(SF_FORMULAS_BY_METHOD[method])}')
    if method in SF_DEFAULTS['requires_covariance'] and kind in SF_DEFAULTS['scalar_models']:
        raise ValueError(f'分离系数计算方法 {method} 要求正钻井和邻井均具有位置协方差')
    return method, formula


def effective_sf_method(sf_method, radius_method, model_version, settings=None):
    """Keep the SF combination rule independent from uncertainty propagation.

    ``radius_method`` and the trajectory error model determine how each well's
    position uncertainty is represented. They must not silently replace the
    explicitly selected SF combination. The unused arguments are retained for
    compatibility with older call sites and stored configurations.
    """
    return sf_method or 'major_axis_sum'


def supports_legacy_sf_shortcut(policy):
    # The vendor shortcut uses 3D major axes and different point pairing.
    # Even the traditional method now uses the explicit ellipse construction.
    return False
