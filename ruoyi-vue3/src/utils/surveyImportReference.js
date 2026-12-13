const present = value => value !== null && value !== undefined && value !== ''

/** Review values override parser defaults; absolute MD=0 coordinates are tie-on coordinates. */
export function surveyImportReference(defaultReference = {}, source = {}, confirmed = {}, first = {}) {
  const reviewed = Object.fromEntries(Object.entries(confirmed).filter(([, value]) => present(value)))
  const reference = {
    north_reference: 'GRID_NORTH', length_unit: 'm', angle_unit: 'deg',
    magnetic_declination: 0, meridian_convergence: 0,
    origin_north: 0, origin_east: 0, origin_tvd: 0,
    ...defaultReference, ...source, ...reviewed
  }
  if (Number(first.md) === 0 && source.coordinates_are_offsets !== true) {
    for (const axis of ['north', 'east']) {
      const key = `origin_${axis}`
      if (present(reviewed[key]) || (present(source[key]) && Number(source[key]) !== 0)) continue
      if (present(first[axis]) && !present(first[`offset_${axis}`])) reference[key] = Number(first[axis])
      else if (!present(first[`offset_${axis}`]) && present(source[`wellhead_${axis}`]))
        reference[key] = Number(source[`wellhead_${axis}`]) / (reference.length_unit === 'ft' ? 0.3048 : 1)
    }
  }
  return reference
}
