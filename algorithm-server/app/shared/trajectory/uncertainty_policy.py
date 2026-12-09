"""Selection rules shared by validation, model configuration and collision scans."""

RECOMMENDED_RADIUS = {
    'iscwsa': 'pedal_curve', 'wdw': 'pedal_curve',
    'iscwsa_rev0': 'major_axis', 'md_scalar_radius': 'major_axis',
}


def recommended_radius(kind):
    return RECOMMENDED_RADIUS.get(kind, 'pedal_curve')


def effective_sf_method(sf_method, radius_method, model_version, settings=None):
    if radius_method != 'auto':
        return sf_method
    kind = ((settings or {}).get('uncertainty_model') or {}).get('type') or model_version
    return 'major_axis_sum' if recommended_radius(kind) == 'major_axis' else 'directional_sum'
