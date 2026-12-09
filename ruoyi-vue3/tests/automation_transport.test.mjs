import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import vm from 'node:vm'
async function load(file, globals, exports) {
  let source = await readFile(new URL(file, import.meta.url), 'utf8')
  source = source.replace(/^import .*$/gm, '').replaceAll('import.meta.env.VITE_APP_BASE_API', "'/dev-api'")
    .replace(/export default service/, '').replace(/export (?=(let|function|const))/g, '')
  return vm.runInNewContext(`${source}\n;({${exports}})`, globals)
}
test('concurrent repair calls share one request and retry after failure', async () => {
  const calls = []; let reject
  const { ensureCollision } = await load('../src/api/drillingAutomation.js', {
    request: options => { calls.push(options); return new Promise((_, fail) => { reject = fail }) }
  }, 'ensureCollision')
  const first = ensureCollision(13, 208)
  assert.equal(first, ensureCollision(13, 208)); assert.equal(calls.length, 1)
  assert.equal(calls[0].headers.repeatSubmit, false); assert.equal(calls[0].silentError, true)
  reject(new Error('outage')); await assert.rejects(first, /outage/)
  const retry = ensureCollision(13, 208); assert.equal(calls.length, 2)
  reject(new Error('outage')); await assert.rejects(retry)
})
test('submission guard distinguishes wellbore params and preserves silent errors', async () => {
  let requestHandler, errorHandler, saved, messages = 0
  const service = { interceptors: { request: { use: f => { requestHandler = f } }, response: { use: (_, f) => { errorHandler = f } } } }
  await load('../src/utils/request.js', {
    axios: { defaults: { headers: {} }, create: () => service, isCancel: () => false },
    getToken: () => '', cache: { session: { getJSON: () => saved, setJSON: (_, v) => { saved = v } } },
    ElMessage: () => { messages++ }, console: { warn() {} }
  }, 'service')
  const config = bore => ({ method: 'post', url: '/repair', params: { wellboreId: bore }, headers: {}, silentError: true })
  requestHandler(config(208)); assert.equal(requestHandler(config(209)).params.wellboreId, 209)
  let error
  try { await requestHandler(config(209)) } catch (e) { error = e }
  assert.equal(error.code, 'DUPLICATE_SUBMISSION'); assert.equal(error.config.silentError, true)
  await assert.rejects(errorHandler(error), /请勿重复提交/); assert.equal(messages, 0)
})
test('SSE backs off across outages and stops on lost permission', async () => {
  const delays = [], callbacks = [], errors = []; let calls = 0
  const { subscribeAutomation } = await load('../src/utils/automationStream.js', {
    getToken: () => '', localStorage: { getItem: () => null }, AbortController, TextDecoder,
    fetch: async () => ({ ok: false, status: ++calls === 3 ? 403 : 503 }),
    setTimeout: (fn, ms) => { callbacks.push(fn); delays.push(ms); return callbacks.length }, clearTimeout() {}
  }, 'subscribeAutomation')
  subscribeAutomation(13, { onError: e => errors.push(e.message), cursorKey: 'test' })
  await new Promise(resolve => setImmediate(resolve)); await callbacks.shift()(); await callbacks.shift()()
  assert.deepEqual(delays, [1000, 2000]); assert.equal(calls, 3); assert.equal(errors.length, 3)
})
test('SSE replays an unacknowledged alarm and releases the failed reader', async () => {
  let callback, stored = '40', cancelled = 0, failing = true
  const cursors = [], seen = []
  const { subscribeAutomation } = await load('../src/utils/automationStream.js', {
    getToken: () => '', localStorage: { getItem: () => stored, setItem: (_, id) => { stored = id } }, AbortController, TextDecoder,
    fetch: async url => {
      cursors.push(url); let done = false
      return { ok: true, body: { getReader: () => ({
        read: async () => { if (done) return { done: true }; done = true; return { value: new TextEncoder().encode('event: alarm\nid: 41\ndata: {"id":41}\n\n') } },
        cancel: async () => { cancelled++ }, releaseLock() {}
      }) } }
    }, setTimeout: fn => { callback = fn }, clearTimeout() {}
  }, 'subscribeAutomation')
  const stop = subscribeAutomation(13, { onAlarm: alarm => { if (failing) throw Error('unavailable'); seen.push(alarm.id) }, onError() {}, cursorKey: 'test' })
  await new Promise(resolve => setImmediate(resolve)); assert.equal(stored, '40')
  failing = false; await callback(); stop()
  assert(cursors[1].endsWith('afterId=40')); assert.equal(stored, '41'); assert.deepEqual(seen, [41]); assert.equal(cancelled, 2)
})
