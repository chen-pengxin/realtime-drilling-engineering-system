const present = value => value !== null && value !== undefined && value !== ''

export function confirmedSurveyReference(confirmation = {}, extractionId) {
  const match=confirmation.associations?.find(a=>Number(a.selected_extraction_id)===Number(extractionId))
  return match?.reference || confirmation.reference || {}
}

/** Review values override parser defaults; absolute MD=0 coordinates are tie-on coordinates. */
export function surveyImportReference(defaultReference = {}, source = {}, confirmed = {}, first = {}) {
  const reviewed = Object.fromEntries(Object.entries(confirmed).filter(([, value]) => present(value)))
  const reference = {
    north_reference: 'GRID_NORTH', length_unit: 'm', angle_unit: 'deg',
    magnetic_declination: 0, meridian_convergence: 0,
    origin_north: 0, origin_east: 0, origin_tvd: 0,
    ...defaultReference, ...source, ...reviewed
  }
  const crsWasDeclared = present(source.crs) || present(reviewed.crs) || present(defaultReference.crs)
  if (!crsWasDeclared) {
    if (!present(reference.coordinate_system)) reference.coordinate_system = 'BEIJING54'
    const datum = String(reference.coordinate_system).trim().toUpperCase().replace(/[-_\s]/g, '')
    if (['BEIJING54','BEIJING1954'].includes(datum))
      reference.coordinate_frame_assumption = 'PROJECT_DEFAULT_BEIJING54_SHARED'
    else delete reference.coordinate_frame_assumption
  } else {
    delete reference.coordinate_frame_assumption
  }
  if (source.survey_source) {
    // A daily report does not imply grid north, or zero convergence.
    for (const key of ['north_reference','meridian_convergence','magnetic_declination']) {
      if (!present(source[key]) && !present(reviewed[key])) delete reference[key]
    }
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
