"""Selection rules shared by validation, model configuration and collision scans."""

RECOMMENDED_RADIUS = {
    'iscwsa': 'pedal_curve', 'wdw': 'pedal_curve',
    'iscwsa_rev0': 'major_axis', 'md_scalar_radius': 'major_axis',
}


def recommended_radius(kind):
    return RECOMMENDED_RADIUS.get(kind, 'pedal_curve')


# Project starting choices. The operator may explicitly select another method or equation.
SF_DEFAULTS = {
    'covariance_models': ['iscwsa', 'wdw', 'iscwsa_rev0', 'constant_covariance', 'tabulated_covariance'],
    'default_method': 'traditional',
    'method_by_model': {'iscwsa': 'pedal_curve', 'wdw': 'pedal_curve'},
    'formula_by_method': {'ellipsoid_scaling': 'sfs', 'ellipsoid_distance': 'sfs'},
    'covariance_formula': 'sfwpts',
    'default_formula': 'sfs',
}


def resolve_sf_defaults(kind, method, formula):
    if method == 'auto':
        method = SF_DEFAULTS['method_by_model'].get(kind, SF_DEFAULTS['default_method'])
    if formula == 'auto':
        formula = SF_DEFAULTS['formula_by_method'].get(method) or (
            SF_DEFAULTS['covariance_formula'] if kind in SF_DEFAULTS['covariance_models'] else SF_DEFAULTS['default_formula'])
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
    """Whether the vendor SF kernel exactly matches the selected policy.

    The legacy kernel implements major-axis radius summation with the
    uncorrected SFs equation. Newer method or formula selections must use the
    shared policy kernel so planning cannot silently ignore them.
    """
    return (
        policy.radius_method == 'legacy'
        and policy.sf_method == 'major_axis_sum'
        and policy.sf_calculation_method == 'traditional'
        and policy.sf_formula_model == 'sfs'
        and policy.distance_method == 'closest'
        and not any((
            policy.reference_diameter_m,
            policy.neighbor_diameter_m,
            policy.radii_margin_m,
            policy.sigma_pa_m,
        ))
    )
