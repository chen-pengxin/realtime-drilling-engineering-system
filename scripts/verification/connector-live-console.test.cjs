const assert = require('node:assert/strict');
const { test } = require('node:test');
const { readFileSync } = require('node:fs');
const vm = require('node:vm');

const source = readFileSync(__dirname + '/connector-live-console.js', 'utf8');
const runUrl = '/dev-api/api/drilling/centers/connectors/123/runs?wellGroupId=45';
const flush = () => new Promise(resolve => setImmediate(resolve));

function browser(reply) {
  const calls = [], output = [], timers = new Map();
  let nextTimer = 0;
  const context = {
    URL, URLSearchParams, AbortController,
    location: { origin: 'http://127.0.0.1:15174' },
    document: { cookie: 'Admin-Token=test-only-token' }, window: {},
    console: Object.fromEntries(['info', 'warn', 'error', 'table'].map(key =>
      [key, (...args) => output.push({ key, args })])),
    setTimeout: (callback, delay) => { const id = ++nextTimer; timers.set(id, { callback, delay, kind: 'timeout' }); return id; },
    setInterval: (callback, delay) => { const id = ++nextTimer; timers.set(id, { callback, delay, kind: 'interval' }); return id; },
    clearTimeout: id => timers.delete(id), clearInterval: id => timers.delete(id),
    fetch: async (url, options) => { calls.push({ url, options }); return reply(options); },
  };
  vm.runInNewContext(source, context);
  return { watch: context.window.rdesAcceptanceWatch, calls, output, timers };
}

const response = body => ({ ok: true, status: 200, headers: { get: () => 'application/json' }, json: async () => body });

test('rejects unrelated, external and unscoped URLs without a request', () => {
  const env = browser(() => response({ rows: [] }));
  for (const url of ['https://elsewhere.invalid' + runUrl, '/api/drilling/centers/connectors/send?wellGroupId=45',
    '/api/drilling/centers/connectors/123/runs', runUrl.replace('wellGroupId=45', 'wellGroupId=abc')]) {
    assert.throws(() => env.watch.start(url));
  }
  assert.equal(env.calls.length, 0);
});

test('reads actual rows with GET, preserves proxy/auth and leaves absent metrics unknown', async () => {
  const row = { run_id: 8, outcome: 'SUCCESS', received_count: 1, source_time_skew_ms: 500,
    timings_json: '{"direction":"RECEIVE","timestamp_alignment_samples":2}' };
  const env = browser(() => response({ code: 200, total: 1, rows: [row] }));
  env.watch.start(runUrl);
  await flush();
  assert.equal(env.calls.length, 1);
  const { url, options } = env.calls[0];
  assert.equal(new URL(url).pathname, '/dev-api/api/drilling/centers/connectors/123/runs');
  assert.equal(options.method, 'GET');
  assert.equal(options.credentials, 'same-origin');
  assert.equal(options.headers.Authorization, 'Bearer test-only-token');
  assert.equal(options.body, undefined);
  assert.equal(env.watch.rows()[0]['时间偏差ms'], 500);
  assert.equal(env.watch.rows()[0]['时间对齐样本数'], 2);
  assert.equal(env.watch.rows()[0]['隔离'], '未测');
  assert.equal(env.watch.rows()[0]['方向'], 'RECEIVE');
  assert.equal(JSON.stringify(env.output).includes('test-only-token'), false);
  // Polling the same run twice must not inflate the observed log count.
  await [...env.timers.values()].find(timer => timer.kind === 'interval').callback();
  assert.equal(env.watch.rows().length, 1);
  env.watch.stop();
  assert.equal(env.timers.size, 0);
});

test('authentication or malformed responses stop and never fabricate successful metrics', async () => {
  for (const reply of [
    { ok: false, status: 401, headers: { get: () => 'text/html' } },
    response({ code: 500, rows: [] }), response({ code: 200 }),
  ]) {
    const env = browser(() => reply);
    env.watch.start(runUrl);
    await flush();
    assert.equal(env.watch.rows().length, 0);
    assert.equal(env.timers.size, 0);
    assert.equal(env.output.some(item => item.key === 'error'), true);
  }
});

test('five minute deadline aborts a pending request and cancels polling', async () => {
  const env = browser(options => new Promise((resolve, reject) =>
    options.signal.addEventListener('abort', () => reject(Error('aborted')), { once: true })));
  env.watch.start(runUrl);
  assert.equal(env.calls[0].options.signal.aborted, false);
  [...env.timers.values()].find(timer => timer.delay === 300000).callback();
  await flush();
  assert.equal(env.calls[0].options.signal.aborted, true);
  assert.equal(env.timers.size, 0);
  assert.equal(env.watch.rows().length, 0);
});
