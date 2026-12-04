const degrees = radians => ((radians * 180 / Math.PI) % 360 + 360) % 360

// Screen horizontal, projected onto N/E, defines the vertical section axis.
export function sectionAzimuth(camera, fallback = 0) {
  const e = camera?.eye, u = camera?.up || {x: 0, y: 0, z: 1}
  if (!e) return fallback
  const c=camera.center||{x:0,y:0,z:0},d={x:e.x-c.x,y:e.y-c.y,z:e.z-c.z}
  const north = -d.y * u.z + d.z * u.y
  const east = -d.z * u.x + d.x * u.z
  return Math.hypot(north, east) > 1e-8 ? degrees(Math.atan2(east, north)) : fallback
}

export function cameraAtAzimuth(azimuth, previous) {
  const a = azimuth * Math.PI / 180, eye = previous?.eye,center=previous?.center||{x:0,y:0,z:0}
  const radius = eye ? Math.max(.01, Math.hypot(eye.x-center.x, eye.y-center.y)) : Math.sqrt(8)
  return {...previous, up: {x: 0, y: 0, z: 1}, eye: {x: center.x+radius * Math.sin(a), y: center.y-radius * Math.cos(a), z: eye?.z ?? 1.2}}
}

export function sameAzimuth(a, b) {
  return Math.abs(((a - b + 540) % 360) - 180) < .001
}
