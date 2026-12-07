import request from '@/utils/request'

// All views share the same idempotent server-side repair request.
const pending = new Map()
export function ensureCollision(wellGroupId, wellboreId) {
  const key = `${wellGroupId}:${wellboreId}`
  if (!pending.has(key)) {
    const operation = request({
      url: `/api/drilling/well-groups/${wellGroupId}/automation/ensure-collision`,
      method: 'post', params: { wellboreId },
      headers: { repeatSubmit: false }, silentError: true
    }).finally(() => { if (pending.get(key) === operation) pending.delete(key) })
    pending.set(key, operation)
  }
  return pending.get(key)
}
