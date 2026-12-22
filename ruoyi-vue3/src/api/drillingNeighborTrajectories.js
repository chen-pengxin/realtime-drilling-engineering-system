import {trajectoryVersion} from './drillingRegistry'
import {retryDrillingRead} from '@/utils/retryDrillingRead'

const pending = new Map(), queue = []
const maxActive = 4
let active = 0

function drain() {
  while (active < maxActive && queue.length) {
    active++
    queue.shift()().finally(() => { active--; drain() })
  }
}

// The workspace and live monitor can request the same aligned track together.
export function readNeighborTrajectory(field, version, reference, stillNeeded) {
  const key = `${field}:${version}:${reference}`
  const existing = pending.get(key)
  if (existing) { existing.users.push(stillNeeded); return existing.promise }
  const users = [stillNeeded], needed = () => users.some(valid => valid())
  const promise = new Promise((resolve, reject) => {
    queue.push(async () => {
      try {
        if (!needed()) throw new Error('邻井轨迹读取已取消')
        resolve(await retryDrillingRead(() => trajectoryVersion(field, version, reference, {silentError:true}), needed))
      } catch (error) {
        reject(error)
      } finally {
        pending.delete(key)
      }
    })
  })
  pending.set(key, {users, promise})
  drain()
  return promise
}
