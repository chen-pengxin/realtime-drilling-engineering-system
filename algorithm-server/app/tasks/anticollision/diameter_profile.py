"""Measured hole diameter as a function of each well's own MD."""
from bisect import bisect_left
import math


def profile_points(rows):
    points = tuple(sorted((float(row['md']), float(row['hole_diameter_m'])) for row in rows))
    if any(not math.isfinite(md) or md < 0 or not math.isfinite(value) or value <= 0 for md, value in points):
        raise ValueError('井径测深须非负，井径须为正的有限数值')
    if any(a[0] >= b[0] for a, b in zip(points, points[1:])):
        raise ValueError('井径测深不能重复')
    return points


def diameter_at(profile, md, fallback):
    if profile is None or not len(profile):
        return float(fallback), 'FALLBACK'
    if md < profile[0, 0] - 1e-8 or md > profile[-1, 0] + 1e-8:
        return float(fallback), 'FALLBACK'
    # Bisect the sampled depths without copying the entire column per pair.
    index=bisect_left(profile[:,0],md)
    if index==0:return float(profile[0,1]), 'MEASURED_PROFILE'
    if index==len(profile):return float(profile[-1,1]), 'MEASURED_PROFILE'
    left, right=profile[index-1],profile[index]
    fraction=(md-left[0])/(right[0]-left[0])
    return float(left[1]+fraction*(right[1]-left[1])), 'MEASURED_PROFILE'
