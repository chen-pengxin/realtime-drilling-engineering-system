const finite = value => value !== null && value !== undefined && value !== '' && Number.isFinite(Number(value))
const kindOf = trajectory => String(trajectory.trajectory_kind || trajectory.kind || '').toUpperCase()

export function targetSource(kind) {
  return ['DESIGN', 'PLANNED'].includes(String(kind).toUpperCase()) ? 'TARGET_AREA' : String(kind).toUpperCase() === 'ACTUAL' ? 'ACTUAL_TARGET_POINT' : null
}

export function bindTrajectoryTargets(kind, rows = []) {
  const source = targetSource(kind)
  return source ? rows.map(row => ({ ...row, target_source: source })) : []
}

// Each curve owns its records. A missing design target never falls back to
// measured hitting data, and an explicit empty list stays empty.
export function trajectoryTargets(trajectory, fallback = []) {
  const source = targetSource(kindOf(trajectory))
  const rows = Array.isArray(trajectory.targetPoints) ? trajectory.targetPoints : fallback
  return source ? rows.filter(row => row.target_source === source || (!row.target_source && source === 'ACTUAL_TARGET_POINT')) : []
}

export function targetPosition(target, trajectory) {
  const source = targetSource(kindOf(trajectory))
  const points = (trajectory.points || []).filter(point => finite(point.md)).slice().sort((a, b) => Number(a.md) - Number(b.md))
  // Target-area coordinates are independent of a design curve. Do not move a
  // target to the nearest design station, even if the curve misses the target.
  if (source === 'TARGET_AREA') {
    return ['north', 'east', 'tvd'].every(key => finite(target[key])) ? { north: Number(target.north), east: Number(target.east), tvd: Number(target.tvd), md: finite(target.md) ? Number(target.md) : null } : null
  }
  if (source !== 'ACTUAL_TARGET_POINT' || !finite(target.md)) return null
  const md = Number(target.md)
  if (!points.length || md < Number(points[0].md) || md > Number(points.at(-1).md)) return null
  let hi = points.findIndex(point => Number(point.md) >= md)
  const lo = Math.max(0, hi - 1), start = points[lo], end = points[hi]
  const fraction = Number(end.md) === Number(start.md) ? 0 : (md - Number(start.md)) / (Number(end.md) - Number(start.md))
  const position = { md }
  for (const key of ['north', 'east', 'tvd']) {
    if (finite(target[key])) position[key] = Number(target[key])
    else if (finite(start[key]) && finite(end[key])) position[key] = Number(start[key]) + (Number(end[key]) - Number(start[key])) * fraction
    else return null
  }
  return position
}

export function projectTarget(position, origin, view, azimuth = 0) {
  const north = position.north - Number(origin.north || 0), east = position.east - Number(origin.east || 0)
  if (view === 'horizontal') return [east, north]
  if (view === 'vertical') {
    const angle = azimuth * Math.PI / 180
    return [north * Math.cos(angle) + east * Math.sin(angle), position.tvd]
  }
  return [north, east, position.tvd]
}

// Plotly annotations do not support dashed arrows. Draw a real pixel-sized
// shape anchored to the target, then put the unboxed label at its far end.
export function targetCallout(xy, label, index = 0, options = {}) {
  // Alternate the callout side and use a repeating vertical rhythm. This
  // keeps adjacent targets readable when several targets share one section.
  const side = index % 2 === 0 ? 1 : -1
  const row = Math.floor(index / 2)
  const dx = options.dx ?? side * (58 + row * 12)
  const dy = options.dy ?? (28 + index * 22)
  const text = options.text ?? `${label} 靶心`
  return {
    shape: { type: 'line', xref: 'x', yref: 'y', xsizemode: 'pixel', ysizemode: 'pixel', xanchor: xy[0], yanchor: xy[1], x0: 0, y0: 0, x1: dx, y1: dy, line: { color: '#606266', width: 1, dash: 'dash' } },
    annotation: { x: xy[0], y: xy[1], xref: 'x', yref: 'y', xshift: dx + side * 5, yshift: dy, xanchor: side > 0 ? 'left' : 'right', yanchor: 'middle', text, showarrow: false, font: { size: 11, color: '#303133' } }
  }
}
