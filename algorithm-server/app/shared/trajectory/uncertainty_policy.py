"""Selection rules shared by validation, model configuration and collision scans."""

RECOMMENDED_RADIUS = {
    'iscwsa': 'pedal_curve', 'wdw': 'pedal_curve',
    'iscwsa_rev0': 'major_axis', 'md_scalar_radius': 'major_axis',
}


def recommended_radius(kind):
    return RECOMMENDED_RADIUS.get(kind, 'pedal_curve')


def effective_sf_method(sf_method, radius_method, model_version, settings=None):
    """Keep the SF combination rule independent from uncertainty propagation.

    ``radius_method`` and the trajectory error model determine how each well's
    position uncertainty is represented. They must not silently replace the
    explicitly selected SF combination. The unused arguments are retained for
    compatibility with older call sites and stored configurations.
    """
    return sf_method or 'major_axis_sum'
