import { getToken } from '@/utils/auth'

/** Resumable authenticated SSE. Cursor advances only after the caller accepts an event. */
export function subscribeAutomation(wellGroupId, { onAlarm, onSnapshot, onError, cursorKey, allFields=false }) {
  let closed = false, controller, retry, failures = 0
  async function connect() {
    if (closed) return
    controller = new AbortController()
    let reader
    try {
      const cursor = Number(localStorage.getItem(cursorKey) || 0)
      const token = getToken(), headers = { Accept: 'text/event-stream', 'X-Requested-With': 'XMLHttpRequest' }
      if (token && token !== 'shiro-session') headers.Authorization = `Bearer ${token}`
      const response = await fetch(`${import.meta.env.VITE_APP_BASE_API}/api/drilling/well-groups/${wellGroupId}/automation/events?allFields=${allFields}&afterId=${cursor}`, { headers, credentials: 'include', signal: controller.signal })
      if (!response.ok || !response.body) {
        if ([401, 403, 404].includes(response.status)) closed = true
        throw Error(`报警连接失败（${response.status}）`)
      }
      reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      while (!closed) {
        const { value, done } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        buffer = buffer.replace(/\r\n/g, '\n')
        let boundary
        while ((boundary = buffer.indexOf('\n\n')) >= 0) {
          const frame = buffer.slice(0, boundary); buffer = buffer.slice(boundary + 2)
          let type = 'message', id = '', data = []
          for (const line of frame.split('\n')) {
            if (line.startsWith('event:')) type = line.slice(6).trim()
            if (line.startsWith('id:')) id = line.slice(3).trim()
            if (line.startsWith('data:')) data.push(line.slice(5).trimStart())
          }
          if (type === 'alarm' && data.length) {
            await onAlarm?.(JSON.parse(data.join('\n')))
            if (id) localStorage.setItem(cursorKey, id)
          } else if (type === 'snapshot' && data.length) await onSnapshot?.(JSON.parse(data.join('\n')))
          failures = 0
        }
        if (buffer.length > 1024 * 1024) throw Error('报警消息超过允许长度')
      }
    } catch (error) { if (error.name !== 'AbortError') onError?.(error) }
    finally { await reader?.cancel().catch(() => {}); reader?.releaseLock() }
    if (!closed) retry = setTimeout(connect, Math.min(30000, 1000 * 2 ** Math.min(failures++, 5)))
  }
  connect()
  return () => { closed = true; clearTimeout(retry); controller?.abort() }
}
