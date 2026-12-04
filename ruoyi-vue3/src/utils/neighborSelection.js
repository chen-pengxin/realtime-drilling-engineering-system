export function setNeighborIncluded(row, included) {
  const value = !!included
  // An unavailable saved selection is deliberately returned unchecked. It
  // still needs an explicit exclusion to replace the persisted relationship.
  if (!!row.included === value && !(row.requested_included && !value) && !row.reset_automatic) return
  row.reset_automatic = false
  row.included = value
  if (!value) row.requested_included = false
  row.selection_dirty = true
}

export function restoreAutomaticNeighbors(rows) {
  for (const row of rows) {
    row.included = !!row.auto_candidate && row.usable !== false
    row.reset_automatic = true
    row.selection_dirty = true
  }
}

export function hasIncompatibleNeighborSelection(rows) {
  return rows.some(row => row.coordinate_compatible === false && row.requested_included)
}

export function isEvaluationNeighbor(row) {
  return !!row.included && !!row.relationship_confirmed && !row.selection_dirty &&
    row.usable !== false && row.coordinate_compatible !== false &&
    !!row.survey_version_id && row.quality_status === 'READY' && row.source_review_status === 'CONFIRMED'
}

export function neighborChanges(rows) {
  return rows.filter(row => row.selection_dirty).map(row => ({
    wellboreId: row.wellbore_id, included: !!row.included,
    versionPolicy: row.version_policy,
    pinnedVersionId: row.version_policy === 'PINNED' ? row.survey_version_id : null,
    ...(row.reset_automatic?{resetAutomatic:true}:{})
  }))
}


export function neighborForScan(neighbors, scan={}) {
  const same=(a,b)=>a!=null&&b!=null&&String(a)===String(b)
  const version=neighbors.find(row=>same(row.survey_version_id,scan.neighbor_survey_version_id))
  if(version)return version
  const bore=neighbors.find(row=>same(row.wellbore_id,scan.neighbor_wellbore_id??scan.wellbore_id))
  if(bore)return bore
  const wells=neighbors.filter(row=>same(row.well_id,scan.neighbor_well_id))
  return wells.length===1?wells[0]:undefined
}
