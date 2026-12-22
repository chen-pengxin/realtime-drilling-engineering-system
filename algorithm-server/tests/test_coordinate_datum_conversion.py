import pytest

from app.shared.trajectory.reduction import reduce_trajectory


ROWS = [
    {'md': 0, 'inclination': 0, 'azimuth': 0},
    {'md': 100, 'inclination': 10, 'azimuth': 45},
]


def reference(crs, datum=None):
    value = {
        'crs': crs,
        'north_reference': 'GRID_NORTH',
        'meridian_convergence': 0,
        'origin_north': 4_000_000,
        'origin_east': 500_000,
        'origin_tvd': 0,
        'depth_datum': 'WELLHEAD',
        'depth_datum_elevation_m': 0,
    }
    if datum:
        value['coordinate_system'] = datum
    return value


def test_survey_reduction_rejects_geographic_crs_for_projected_origin_coordinates():
    with pytest.raises(ValueError, match='米制投影坐标系'):
        reduce_trajectory(ROWS, reference('EPSG:4490', 'CGCS2000'))


def test_survey_reduction_rejects_datum_name_that_conflicts_with_projected_crs():
    with pytest.raises(ValueError, match='坐标基准与 CRS 不一致'):
        reduce_trajectory(ROWS, reference('EPSG:21413', 'CGCS2000'))


def test_same_projected_crs_reduction_keeps_projected_origin_and_grid_heading():
    result = reduce_trajectory(ROWS, reference('EPSG:4547', 'CGCS2000'))
    assert result[0].north == pytest.approx(4_000_000)
    assert result[0].east == pytest.approx(500_000)
    assert result[-1].north != result[0].north
    assert result[-1].east != result[0].east


def test_legacy_chinese_datum_conversion_rejects_ballpark_operation():
    source = reference('EPSG:21413', 'BEIJING54')
    target = reference('EPSG:4547', 'CGCS2000')
    with pytest.raises(ValueError, match='没有可用的精确坐标基准转换参数'):
        reduce_trajectory(ROWS, source, target_reference=target)


@pytest.mark.parametrize(
    ('source_crs', 'source_datum', 'source_east', 'target_crs', 'target_datum'),
    [
        ('EPSG:21419', 'BEIJING54', 19_500_000, 'EPSG:2361', 'XIAN80'),
        ('EPSG:21419', 'BEIJING54', 19_500_000, 'EPSG:4508', 'CGCS2000'),
        ('EPSG:2361', 'XIAN80', 37_500_000, 'EPSG:21419', 'BEIJING54'),
        ('EPSG:2361', 'XIAN80', 37_500_000, 'EPSG:4508', 'CGCS2000'),
        ('EPSG:4508', 'CGCS2000', 500_000, 'EPSG:21419', 'BEIJING54'),
        ('EPSG:4508', 'CGCS2000', 500_000, 'EPSG:2361', 'XIAN80'),
    ],
)
def test_configured_helmert_supports_each_chinese_datum_direction(
    source_crs, source_datum, source_east, target_crs, target_datum,
):
    source = reference(source_crs, source_datum)
    source['origin_east'] = source_east
    source['datum_transform_to_target'] = {
        'from_datum': source_datum,
        'to_datum': target_datum,
        # Test configuration only; production values must come from the
        # authoritative control network for the relevant survey area.
        'x': 0, 'y': 0, 'z': 0, 'rx': 0, 'ry': 0, 'rz': 0, 'scale': 0,
        'convention': 'position_vector',
    }
    target = reference(target_crs, target_datum)
    result = reduce_trajectory(ROWS, source, target_reference=target)
    assert len(result) == len(ROWS)
    assert all(__import__('math').isfinite(station.east) and __import__('math').isfinite(station.north)
               for station in result)


def test_configured_helmert_rejects_datum_direction_mismatch():
    source = reference('EPSG:21419', 'BEIJING54')
    source['origin_east'] = 19_500_000
    source['datum_transform_to_target'] = {
        'from_datum': 'XIAN80', 'to_datum': 'CGCS2000',
        'x': 0, 'y': 0, 'z': 0, 'rx': 0, 'ry': 0, 'rz': 0, 'scale': 0,
    }
    with pytest.raises(ValueError, match='from_datum/to_datum'):
        reduce_trajectory(ROWS, source, target_reference=reference('EPSG:4508', 'CGCS2000'))


def test_configured_helmert_applies_translation_in_geocentric_frame():
    source = reference('EPSG:21419', 'BEIJING54')
    source['origin_east'] = 19_500_000
    source['datum_transform_to_target'] = {
        'from_datum': 'BEIJING54', 'to_datum': 'CGCS2000',
        'x': 1000, 'y': 0, 'z': 0, 'rx': 0, 'ry': 0, 'rz': 0, 'scale': 0,
    }
    target = reference('EPSG:4508', 'CGCS2000')
    shifted = reduce_trajectory(ROWS, source, target_reference=target)
    source['datum_transform_to_target']['x'] = 0
    unshifted = reduce_trajectory(ROWS, source, target_reference=target)
    assert abs(shifted[0].east - unshifted[0].east) > 500


def test_local_and_geodetic_coordinates_cannot_be_mixed():
    source = {
        'coordinate_system': 'LOCAL_ENU', 'local_frame_id': 'field-a',
        'north_reference': 'GRID_NORTH', 'meridian_convergence': 0,
    }
    target = reference('EPSG:4547', 'CGCS2000')
    with pytest.raises(ValueError, match='局部坐标不能与大地坐标混用'):
        reduce_trajectory(ROWS, source, target_reference=target)


def test_local_coordinates_require_an_explicit_matching_frame_id():
    source = {'coordinate_system': 'LOCAL_ENU', 'local_frame_id': 'field-a'}
    target = {'coordinate_system': 'LOCAL_ENU'}
    with pytest.raises(ValueError, match='都提供明确的 local_frame_id'):
        reduce_trajectory(ROWS, source, target_reference=target)

    target['local_frame_id'] = 'field-b'
    with pytest.raises(ValueError, match='不同的局部坐标基准'):
        reduce_trajectory(ROWS, source, target_reference=target)


def test_matching_explicit_local_frame_can_be_reduced_without_inventing_a_crs():
    local = {
        'coordinate_system': 'LOCAL_ENU', 'local_frame_id': 'field-a',
        'north_reference': 'GRID_NORTH', 'origin_north': 100,
        'origin_east': 200, 'origin_tvd': 0,
    }
    result = reduce_trajectory(ROWS, local, target_reference=dict(local))
    assert result[0].north == pytest.approx(100)
    assert result[0].east == pytest.approx(200)
    assert result[0].tvd == pytest.approx(0)


def test_project_default_beijing54_shared_frame_needs_no_datum_conversion():
    assumed = {
        'coordinate_system': 'BEIJING54',
        'coordinate_frame_assumption': 'PROJECT_DEFAULT_BEIJING54_SHARED',
        'north_reference': 'GRID_NORTH', 'origin_north': 4_000_000,
        'origin_east': 500_000, 'origin_tvd': 0,
    }
    result = reduce_trajectory(ROWS, assumed, target_reference=dict(assumed))
    assert result[0].north == pytest.approx(4_000_000)
    assert result[0].east == pytest.approx(500_000)


def test_project_default_beijing54_does_not_relabel_explicit_xian80():
    assumed = {
        'coordinate_system': 'BEIJING54',
        'coordinate_frame_assumption': 'PROJECT_DEFAULT_BEIJING54_SHARED',
        'north_reference': 'GRID_NORTH', 'origin_north': 4_000_000,
        'origin_east': 500_000, 'origin_tvd': 0,
    }
    explicit = {'coordinate_system': 'XIAN80', 'origin_north': 4_000_000,
                'origin_east': 500_000, 'origin_tvd': 0}
    with pytest.raises(ValueError, match='缺少投影 CRS'):
        reduce_trajectory(ROWS, explicit, target_reference=assumed)


def test_beijing54_to_wgs84_uses_area_specific_epsg_operation():
    source = reference('EPSG:21419', 'BEIJING54')
    source['origin_east'] = 19_500_000
    target = reference('EPSG:32649', 'WGS84')
    result = reduce_trajectory(ROWS, source, target_reference=target)
    assert result[0].north == pytest.approx(3_998_354.77, abs=0.1)
    assert result[0].east == pytest.approx(500_044.35, abs=0.1)
    assert all(__import__('math').isfinite(station.east) for station in result)


@pytest.mark.parametrize(
    ('source_crs', 'source_datum', 'source_east', 'target_crs', 'target_datum'),
    [
        ('EPSG:21419', 'BEIJING54', 19_500_000, 'EPSG:2361', 'XIAN80'),
        ('EPSG:2361', 'XIAN80', 37_500_000, 'EPSG:4508', 'CGCS2000'),
    ],
)
def test_chinese_datum_pair_requires_available_non_ballpark_operation(
    source_crs, source_datum, source_east, target_crs, target_datum,
):
    source = reference(source_crs, source_datum)
    source['origin_east'] = source_east
    target = reference(target_crs, target_datum)
    with pytest.raises(ValueError, match='没有可用的精确坐标基准转换参数'):
        reduce_trajectory(ROWS, source, target_reference=target)
