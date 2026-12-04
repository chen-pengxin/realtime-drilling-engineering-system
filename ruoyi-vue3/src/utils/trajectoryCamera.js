const degrees = radians => ((radians * 180 / Math.PI) % 360 + 360) % 360

// Screen horizontal, projected onto N/E, defines the vertical section axis.
export function sectionAzimuth(camera, fallback = 0) {
  const e = camera?.eye, u = camera?.up || {x: 0, y: 0, z: 1}
  if (!e) return fallback
  const north = -e.y * u.z + e.z * u.y
  const east = -e.z * u.x + e.x * u.z
  return Math.hypot(north, east) > 1e-8 ? degrees(Math.atan2(east, north)) : fallback
}

export function cameraAtAzimuth(azimuth, previous) {
  const a = azimuth * Math.PI / 180, eye = previous?.eye
  const radius = eye ? Math.max(.01, Math.hypot(eye.x, eye.y)) : Math.sqrt(8)
  return {...previous, up: {x: 0, y: 0, z: 1}, eye: {x: radius * Math.sin(a), y: -radius * Math.cos(a), z: eye?.z ?? 1.2}}
}

export function sameAzimuth(a, b) {
  return Math.abs(((a - b + 540) % 360) - 180) < .001
}
