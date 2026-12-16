const fs = require('node:fs')
const path = require('node:path')
const crypto = require('node:crypto')
const net = require('node:net')
const assert = require('node:assert/strict')
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || '/Users/ermoon/.npm/_npx/fd3bca3c548369c0/node_modules/playwright')

const root = path.resolve(__dirname, '../..')
const simulator = '/Users/ermoon/study/bupt/项目/模拟钻头'
const base = process.env.DRILL_SIM_URL || 'http://127.0.0.1:18800'
const browserPath = process.env.DRILL_SIM_BROWSER || path.join(root, '.local-runtime/browsers/chromium-1234/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing')
const output = path.join(root, 'outputs/f51-np-solvable-20261217')
const source = path.join(simulator, 'data/scenario-f-six/06-绕障.json')
const manifestPath = path.join(simulator, 'data/scenario-f-six/manifest.json')
const checks = []
const labels = [
  { key: 'replanning_measured_md', label: 'Np SF≤1.9 再规划（K=3.5）' },
  { key: 'alarm_measured_md', label: 'Np SF<1.5 首次报警（K=3.5）' },
  { key: 'risk_upgrade_measured_md', label: 'Np SF<1.0 风险跃迁（K=3.5）' },
]
function check(name, detail) { checks.push({ name, detail }); console.log('PASS ' + name) }
function digest(bytes) { return crypto.createHash('sha256').update(bytes).digest('hex') }
function parseWits(buffer) {
  const text = buffer.toString('ascii')
  const rows = []
  for (const chunk of text.split('!!')) {
    const start = chunk.lastIndexOf('&&')
    if (start < 0) continue
    const values = {}
    for (const line of chunk.slice(start + 2).split(/\r?\n/)) {
      const match = line.match(/^(\d{4})(.+)$/)
      if (match) values[match[1]] = Number(match[2])
    }
    if (values['0708'] !== undefined) rows.push({ md: values['0708'], inclination: values['0713'], azimuth: values['0715'] })
  }
  return rows
}
async function main() {
  const sourceBytes = fs.readFileSync(source)
  const hash = digest(sourceBytes)
  const stations = JSON.parse(sourceBytes)
  const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8'))
  const manifestRow = manifest.find(row => row.scenario === '绕障')
  assert.equal(manifestRow.sha256, hash)
  assert.equal(manifestRow.stations, stations.length)
  const audit = JSON.parse(fs.readFileSync(path.join(output, '场景核验.json'), 'utf8'))
  assert.equal(hash, audit.measured_data_sha256)
  assert.equal(stations.length, 135)
  check('模拟钻头场景文件与构造数据逐字节一致', { sha256: hash, station_count: stations.length, md_range: [stations[0].md, stations.at(-1).md] })

  const browser = await chromium.launch({ headless: true, executablePath: browserPath, args: ['--no-sandbox', '--disable-dev-shm-usage'] })
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } })
  const page = await context.newPage()
  page.setDefaultTimeout(10000)
  const pageErrors = []
  page.on('pageerror', error => pageErrors.push(String(error)))
  const screenshot = async name => page.screenshot({ path: path.join(output, name), fullPage: true })
  const request = async (method, url, payload) => page.evaluate(async ({ method, url, payload }) => {
    const response = await fetch(url, { method, headers: payload ? { 'content-type': 'application/json' } : {}, body: payload ? JSON.stringify(payload) : undefined })
    const body = await response.json()
    if (!response.ok) throw new Error(method + ' ' + url + ' returned ' + response.status + ': ' + JSON.stringify(body))
    return body
  }, { method, url, payload })
  const call = async (method, url, payload) => request(method, base + url, payload)
  let bit = null
  let socket = null
  let directSocket = null
  try {
    await page.goto(base + '/acceptance', { waitUntil: 'domcontentloaded' })
    await page.getByRole('heading', { name: /接口验收与/ }).waitFor({ state: 'visible' }).catch(async () => {
      await page.waitForSelector('main')
    })
    await screenshot('simulator-browser-page.png')
    check('模拟钻头管理服务页面通过浏览器加载', { url: page.url(), title: await page.title(), heading: await page.locator('h1').first().innerText() })

    let list = await call('GET', '/api/bits')
    bit = list.bits.find(row => row.well === manifestRow.well)
    assert.ok(bit, 'F51绕障钻头未配置')
    assert.equal(bit.state, 'STOPPED', '测试之前要求F51发送器停止')
    const triggerStops = labels.map(({ key, label }) => ({ label, trigger_md: manifestRow[key], steps_before: 1 }))
    assert.deepEqual(triggerStops.map(row => row.trigger_md), [510, 540, 560])
    const configFields = ['name','well','source','send_port','command_port','bind_host','interval','after_md','source_north','grid_convergence','sheet','bit_id','transport','wire_format','witsml_protocol','playback','depth_step','trigger_stops','length_unit','angle_unit','well_uid','wellbore_uid','trajectory_uid','trajectory_uuid','sqlserver_env','sql_table','faults','fault_sequence']
    const config = Object.fromEntries(configFields.map(key => [key, bit[key]]))
    Object.assign(config, { source, name: 'F51：绕障', well: manifestRow.well, interval: 0.001, after_md: -1,
      source_north: 'GRID_NORTH', grid_convergence: 0, playback: 'CONTINUOUS', trigger_stops: triggerStops,
      transport: 'WITS_TCP', wire_format: 'WITS0', faults: { enabled: false, disconnect_every: 0, disconnect_seconds: 1,
        duplicate_every: 0, reorder_every: 0, invalid_every: 0, invalid_kind: 'NON_NUMERIC', fragment_bytes: 0, delay_every: 0, delay_seconds: 0 }, fault_sequence: [] })
    bit = await call('PUT', '/api/bits/' + encodeURIComponent(bit.bit_id), config)
    assert.equal(bit.source, source)
    assert.deepEqual(bit.trigger_stops.map(row => row.trigger_md), [510, 540, 560])
    await call('POST', '/api/bits/' + bit.bit_id + '/actions', { action: 'reset' })
    bit = await call('GET', '/api/bits/' + bit.bit_id)
    assert.equal(bit.cursor, 0)
    assert.equal(bit.source, source)
    check('浏览器已将F51预设更新为新数据和三个独立触发点', { bit_id: bit.bit_id, source_sha256: hash, trigger_stops: bit.trigger_stops.map(row => ({ label: row.label, trigger_md: row.trigger_md, steps_before: row.steps_before })) })

    const waitState = async predicate => {
      const end = Date.now() + 30000
      while (Date.now() < end) {
        const state = await call('GET', '/api/bits/' + bit.bit_id)
        if (predicate(state)) return state
        if (state.error) throw new Error(state.error)
        await new Promise(resolve => setTimeout(resolve, 30))
      }
      throw new Error('等待钻头状态超时')
    }

    const directTargetMd = triggerStops[0].trigger_md
    const directIndex = stations.findIndex(row => row.md === directTargetMd)
    const directBuffers = []
    const directStarted = await call('POST', '/api/bits/' + bit.bit_id + '/actions', { action: 'start_paused' })
    assert.ok(['WAITING_CLIENT', 'PAUSED'].includes(directStarted.state))
    directSocket = net.createConnection({ host: '127.0.0.1', port: bit.send_port })
    directSocket.on('data', data => directBuffers.push(Buffer.from(data)))
    const directConnected = new Promise((resolve, reject) => { directSocket.once('connect', resolve); directSocket.once('error', reject) })
    await directConnected
    await waitState(state => state.connections > 0)
    const directAction = await call('POST', '/api/bits/' + bit.bit_id + '/actions', { action: 'send_to_md', target_md: directTargetMd, label: triggerStops[0].label })
    const directFinal = await waitState(state => state.state === 'PAUSED' && state.cursor === directIndex + 1)
    const directReceived = parseWits(Buffer.concat(directBuffers))
    assert.equal(directFinal.last_md, directTargetMd)
    assert.equal(directReceived.length, directIndex + 1)
    assert.equal(directReceived.at(-1).md, directTargetMd)
    assert.ok(directReceived.every(row => row.md <= directTargetMd))
    for (let i = 0; i < directReceived.length; i++) {
      assert.equal(directReceived[i].md, stations[i].md)
      assert.ok(Math.abs(directReceived[i].inclination - stations[i].inclination) < 1e-8)
      assert.ok(Math.abs(directReceived[i].azimuth - stations[i].azimuth) < 1e-8)
    }
    assert.equal(directAction.direct_target_md, directTargetMd)
    const directCheck = { target_md: directTargetMd, last_md: directFinal.last_md, received_rows: directReceived.length,
      cursor: directFinal.cursor, state: directFinal.state, no_later_measurements_sent: true }
    check('浏览器直达操作发送到指定MD后自动暂停', directCheck)
    await call('POST', '/api/bits/' + bit.bit_id + '/actions', { action: 'stop' })
    await call('POST', '/api/bits/' + bit.bit_id + '/actions', { action: 'reset' })
    directSocket.destroy()

    const buffers = []
    const started = await call('POST', '/api/bits/' + bit.bit_id + '/actions', { action: 'start_paused' })
    assert.ok(['WAITING_CLIENT', 'PAUSED'].includes(started.state))
    socket = net.createConnection({ host: '127.0.0.1', port: bit.send_port })
    socket.on('data', data => buffers.push(Buffer.from(data)))
    const connected = new Promise((resolve, reject) => { socket.once('connect', resolve); socket.once('error', reject) })
    await connected
    await waitState(state => state.connections > 0)
    await call('POST', '/api/bits/' + bit.bit_id + '/actions', { action: 'resume' })
    const eventChecks = []
    for (const event of triggerStops) {
      const expected = stations.findIndex(row => row.md === event.trigger_md)
      assert.ok(expected > 0)
      const paused = await waitState(state => state.state === 'PAUSED' && state.cursor === expected)
      assert.equal(paused.last_md, stations[expected - 1].md)
      let received = parseWits(Buffer.concat(buffers))
      assert.equal(received.length, expected)
      assert.equal(received.at(-1).md, stations[expected - 1].md)
      assert.ok(!received.some(row => row.md === event.trigger_md), '触发点在单步前不应提前发送')
      const step = await call('POST', '/api/bits/' + bit.bit_id + '/actions', { action: 'step' })
      const sent = await waitState(state => state.cursor === expected + 1 && state.state === 'PAUSED')
      assert.equal(sent.last_md, event.trigger_md)
      received = parseWits(Buffer.concat(buffers))
      assert.equal(received.length, expected + 1)
      assert.equal(received.at(-1).md, event.trigger_md)
      assert.ok(Math.abs(received.at(-1).inclination - stations[expected].inclination) < 1e-8)
      assert.ok(Math.abs(received.at(-1).azimuth - stations[expected].azimuth) < 1e-8)
      const progress = paused.trigger_progress.find(row => row.trigger_md === event.trigger_md)
      const afterProgress = sent.trigger_progress.find(row => row.trigger_md === event.trigger_md)
      assert.equal(progress.status, '已暂停，待单步触发')
      assert.equal(afterProgress.status, '已触发')
      eventChecks.push({ label: event.label, trigger_md: event.trigger_md, before_step_last_md: stations[expected - 1].md,
        after_step_last_md: sent.last_md, received_rows: received.length, status_before_single_step: progress.status, status_after_single_step: afterProgress.status, step_action_accepted: step.cursor === expected + 1 })
      check('连续发送在触发点前一步暂停并经单步准确发送MD ' + event.trigger_md, eventChecks.at(-1))
      if (event.trigger_md !== triggerStops.at(-1).trigger_md) await call('POST', '/api/bits/' + bit.bit_id + '/actions', { action: 'resume' })
    }
    const final = await call('GET', '/api/bits/' + bit.bit_id)
    assert.equal(final.cursor, stations.findIndex(row => row.md === 560) + 1)
    const received = parseWits(Buffer.concat(buffers))
    assert.equal(received.length, final.cursor)
    for (let i = 0; i < received.length; i++) {
      assert.equal(received[i].md, stations[i].md)
      assert.ok(Math.abs(received[i].inclination - stations[i].inclination) < 1e-8)
      assert.ok(Math.abs(received[i].azimuth - stations[i].azimuth) < 1e-8)
    }
    assert.deepEqual(pageErrors, [])
    const report = { project: 'realtime-drilling-engineering-system', simulator_project_modified: true,
      scope: '浏览器加载模拟钻头管理页，浏览器API控制源端并验证直达及连续触发单步，WITS TCP逐条核对实发测点。未连接工程系统，不创建业务库数据。',
      success: true, source_sha256: hash, source_rows: stations.length, sent_rows: directReceived.length + received.length,
      direct_send: directCheck, actual_measurements: eventChecks, predicted_crossing_audit: {
        replanning: { measured_md: audit.first_trigger.measured_md, first_np_sf: audit.first_trigger.first_hit.sf, first_np_md: audit.first_trigger.first_hit.md, np_minimum_center_distance_m: audit.first_trigger.minimum_center_distance_m },
        first_alarm: { measured_md: audit.first_alarm.measured_md, first_np_sf: audit.first_alarm.alarm_hit.sf, first_np_md: audit.first_alarm.alarm_hit.md },
        risk_upgrade: { measured_md: audit.first_risk_upgrade.measured_md, first_np_sf: audit.first_risk_upgrade.upgrade_hit.sf, first_np_md: audit.first_risk_upgrade.upgrade_hit.md },
      }, final_state: { cursor: final.cursor, state: final.state, last_md: final.last_md }, browser_errors: pageErrors, checks }
    await call('POST', '/api/bits/' + bit.bit_id + '/actions', { action: 'stop' })
    await call('POST', '/api/bits/' + bit.bit_id + '/actions', { action: 'reset' })
    const postTest = await call('GET', '/api/bits/' + bit.bit_id)
    assert.equal(postTest.state, 'STOPPED')
    assert.equal(postTest.cursor, 0)
    report.post_test_state = { state: postTest.state, cursor: postTest.cursor, source: postTest.source, trigger_stops: postTest.trigger_stops }
    report.cleanup = { status: '完成', details: '发送器已停止并复位到MD0，临时TCP接收端已关闭，未写入工程系统业务数据。' }
    fs.writeFileSync(path.join(output, '模拟钻头浏览器回归.json'), JSON.stringify(report, null, 2) + '\n')
    console.log(JSON.stringify(report, null, 2))
    socket.end()
  } catch (error) {
    try { await call('POST', '/api/bits/' + bit.bit_id + '/actions', { action: 'stop' }) } catch {}
    socket?.destroy()
    directSocket?.destroy()
    throw error
  } finally {
    await browser.close()
  }
}
main().catch(error => { console.error(error); process.exitCode = 1 })
