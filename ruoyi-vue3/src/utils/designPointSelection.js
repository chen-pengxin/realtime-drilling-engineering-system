const fields = ['md', 'north', 'east', 'tvd', 'inclination', 'azimuth']
const finite = value => value !== null && value !== undefined && value !== '' && Number.isFinite(Number(value))

export function designPointAt(stations = [], md) {
  if (!finite(md)) return null
  const station = stations.find(row => finite(row.md) && Number(row.md) === Number(md))
  if (!station || !fields.every(key => finite(station[key]))) return null
  return { ...station, ...Object.fromEntries(fields.map(key => [key, Number(station[key])])) }
}

export function nearestDesignPoint(stations = [], md) {
  if (!finite(md)) return null
  const valid = stations.filter(row => fields.every(key => finite(row[key])))
  const closest = valid.reduce((best, row) => !best || Math.abs(row.md - md) < Math.abs(best.md - md) ? row : best, null)
  return closest ? designPointAt(valid, closest.md) : null
}

export function upcomingDesignPoint(stations,md,progressMd) {
  return finite(progressMd)&&finite(md)&&Number(md)>Number(progressMd)+1e-6?designPointAt(stations,md):null
}

export function upcomingDesignStations(stations,progressMd) {
  if(!finite(progressMd))return []
  return stations.filter(row=>fields.every(key=>finite(row[key]))&&Number(row.md)>Number(progressMd)+1e-6)
}
