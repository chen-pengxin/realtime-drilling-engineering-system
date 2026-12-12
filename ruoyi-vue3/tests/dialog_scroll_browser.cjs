// Run against Vite. Business components use memory fixtures; database requests are blocked.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright')
const base = process.env.DRILLING_FRONTEND_URL || 'http://127.0.0.1:5173'
const out = path.resolve(__dirname, '../../artifacts/dialog-scroll')
fs.mkdirSync(out, { recursive: true })
const checks = [], errors = [], businessRequests = []
const record = name => { checks.push(name); console.log('PASS', name) }

;(async () => {
  const browser = await chromium.launch({ headless: false })
  const context = await browser.newContext({ viewport: { width: 1280, height: 600 }, hasTouch: true })
  const page = await context.newPage()
  page.setDefaultTimeout(15000)
  page.on('pageerror', e => errors.push(String(e)))
  await context.route('**/*', route => {
    if (/^\/(dev-api|prod-api|api)\//.test(new URL(route.request().url()).pathname)) {
      businessRequests.push(route.request().url())
      return route.abort()
    }
    return route.continue()
  })
  const dialog = title => page.locator('.el-dialog').filter({
    has: page.locator('.el-dialog__header').getByText(title, { exact: true })
  })
  const metrics = d => d.evaluate(el => {
    const body = el.querySelector('.el-dialog__body')
    return {
      rect: el.getBoundingClientRect().toJSON(),
      header: el.querySelector('.el-dialog__header').getBoundingClientRect().toJSON(),
      footer: el.querySelector('.el-dialog__footer').getBoundingClientRect().toJSON(),
      bodyHeight: body.clientHeight, scrollHeight: body.scrollHeight, scrollTop: body.scrollTop,
      viewport: { width: innerWidth, height: innerHeight }
    }
  })
  async function open(name) {
    const title = { 增量更新设置: '自动增量更新设置', 原始设计选点: '从原始设计方案选点' }[name] || name
    await page.getByRole('button', { name, exact: true }).click()
    await dialog(title).waitFor()
    await page.waitForTimeout(350)
    return dialog(title)
  }
  async function close(d, name = '关闭') {
    await d.getByRole('button', { name, exact: true }).click()
    await d.waitFor({ state: 'hidden' })
  }
  async function scroll(d, name) {
    const body = d.locator(':scope > .el-dialog__body')
    await body.evaluate(el => { el.scrollTop = 0 })
    const before = await metrics(d)
    assert(before.rect.top >= -1 && before.rect.bottom <= before.viewport.height + 1, `${name}: viewport bounds`)
    assert(before.header.top >= -1 && before.footer.bottom <= before.viewport.height + 1, `${name}: actions visible`)
    assert(before.scrollHeight > before.bodyHeight + 10, `${name}: scrollable content`)
    const box = await body.boundingBox()
    // Keep the wheel over the body scrollbar, clear of nested scrollable tables.
    await page.mouse.move(box.x + box.width - 3, box.y + box.height / 2)
    await page.mouse.wheel(0, 400)
    await page.waitForTimeout(200)
    const down = await metrics(d)
    assert(down.scrollTop > before.scrollTop, `${name}: wheel down`)
    assert(Math.abs(down.header.top - before.header.top) < 1 && Math.abs(down.footer.top - before.footer.top) < 1, `${name}: fixed header/footer`)
    await page.mouse.wheel(0, -400)
    await page.waitForTimeout(200)
    assert((await metrics(d)).scrollTop < down.scrollTop, `${name}: wheel up`)
    record(name + '：上下滚动、标题和底部按钮可见')
  }
  try {
    await page.goto(base + '/tests/fixtures/dialog-scroll.html')
    for (const name of ['可缩放弹窗', '普通弹窗', '居中弹窗', '工程弹窗']) {
      const d = await open(name)
      await scroll(d, name)
      await d.locator('#field-0').fill('123.45')
      await d.getByRole('button', { name: '打开嵌套弹窗', exact: true }).click()
      const child = dialog('嵌套弹窗')
      await child.getByText('嵌套内容', { exact: true }).waitFor()
      await close(child, '取消')
      assert.equal(await d.locator('#field-0').inputValue(), '123.45')
      record(name + '：嵌套弹窗关闭后父表单保留')
      await d.locator('[data-testid="content-end"]').scrollIntoViewIfNeeded()
      const tableScroll = d.locator('.el-table__body-wrapper .el-scrollbar__wrap')
      await tableScroll.hover()
      await page.mouse.wheel(0, 400)
      await page.waitForTimeout(200)
      assert(await tableScroll.evaluate(el => el.scrollTop) > 0)
      record(name + '：内嵌表格仍可滚动至后续测点')
      await close(d)
    }
    const resized = await open('可缩放弹窗')
    const original = await metrics(resized)
    await page.mouse.move(original.rect.right - 3, original.rect.bottom - 3)
    await page.mouse.down()
    await page.mouse.move(original.rect.right - 83, original.rect.bottom - 163, { steps: 8 })
    await page.mouse.up()
    await page.waitForTimeout(200)
    assert((await metrics(resized)).rect.height < original.rect.height - 100)
    await scroll(resized, '缩小高度后')
    const size = await metrics(resized)
    await resized.getByRole('button', { name: '全屏显示', exact: true }).click()
    await page.waitForTimeout(150)
    await scroll(resized, '全屏后')
    assert.equal(Math.round((await metrics(resized)).rect.height), 600)
    await resized.getByRole('button', { name: '恢复窗口', exact: true }).click()
    await page.waitForTimeout(150)
    assert(Math.abs((await metrics(resized)).rect.height - size.rect.height) < 1)
    await scroll(resized, '恢复窗口后')
    await close(resized)

    const dragged = await open('可缩放弹窗')
    const header = await dragged.locator('.resizable-dialog-title').boundingBox()
    const beforeDrag = await metrics(dragged)
    await page.mouse.move(header.x + 30, header.y + header.height / 2)
    await page.mouse.down()
    await page.mouse.move(header.x + 90, header.y + header.height / 2, { steps: 8 })
    await page.mouse.up()
    assert((await metrics(dragged)).rect.x > beforeDrag.rect.x + 40)
    await scroll(dragged, '拖动后')
    await close(dragged)

    const short = await open('短弹窗')
    const shortMetrics = await metrics(short)
    assert(shortMetrics.rect.height < 300)
    assert(shortMetrics.scrollHeight <= shortMetrics.bodyHeight + 1)
    await close(short)
    record('短内容弹窗保持自然高度')

    const learning = await open('增量更新设置')
    assert.equal(await learning.locator('.pose-error').count(), 0)
    await scroll(learning, '自动增量更新设置')
    const threshold = learning.locator('.el-form-item').filter({ hasText: '触发阈值：新增实测点数' }).locator('input')
    await threshold.fill('1')
    await learning.getByRole('button', { name: '确 定', exact: true }).click()
    await learning.getByText('训练阈值必须是大于 1 的整数', { exact: true }).waitFor()
    await close(learning, '取消')
    record('增量更新表单校验和取消操作通过，未保存策略')

    const picker = await open('原始设计选点')
    await scroll(picker, '原始设计选点')
    await picker.getByRole('button', { name: '选为目标', exact: true }).first().click()
    await picker.getByRole('button', { name: '确定目标点', exact: true }).click()
    await picker.waitFor({ state: 'hidden' })
    assert.equal(JSON.parse(await page.getByTestId('selected-point').textContent()).md, 0)
    record('原始设计测点表选择和确认事件通过')

    for (const viewport of [{ width: 1280, height: 400 }, { width: 390, height: 844 }]) {
      await page.setViewportSize(viewport)
      for (const name of ['可缩放弹窗', '普通弹窗', '居中弹窗', '工程弹窗', '增量更新设置']) {
        const d = await open(name)
        await scroll(d, `${name} ${viewport.width}×${viewport.height}`)
        const m = await metrics(d)
        assert(m.rect.left >= -1 && m.rect.right <= viewport.width + 1)
        await page.screenshot({ path: path.join(out, `${viewport.width}-${name}.png`) })
        await close(d, name === '增量更新设置' ? '取消' : '关闭')
      }
    }
    const touchDialog = await open('可缩放弹窗')
    const touchBody = touchDialog.locator(':scope > .el-dialog__body')
    const touchBox = await touchBody.boundingBox()
    const cdp = await context.newCDPSession(page)
    async function swipe(from, to) {
      const x = touchBox.x + touchBox.width / 2
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x, y: from }] })
      for (let i = 1; i <= 10; i++) {
        await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x, y: from + (to - from) * i / 10 }] })
        await page.waitForTimeout(20)
      }
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] })
      await page.waitForTimeout(300)
    }
    await swipe(touchBox.y + 250, touchBox.y + 50)
    const afterTouch = await metrics(touchDialog)
    assert(afterTouch.scrollTop > 50)
    await swipe(touchBox.y + 50, touchBox.y + 250)
    assert((await metrics(touchDialog)).scrollTop < afterTouch.scrollTop)
    await close(touchDialog)
    await cdp.detach()
    record('手机尺寸触摸上下滑动通过')
    assert.deepEqual(errors, [])
    assert.deepEqual(businessRequests, [])
    record('无浏览器脚本异常，未向业务接口发送请求，未产生测试数据库记录')
    fs.writeFileSync(path.join(out, 'results.json'), JSON.stringify({ success: true, checks, errors, businessRequests }, null, 2))
  } catch (error) {
    await page.screenshot({ path: path.join(out, 'failure.png') }).catch(() => {})
    fs.writeFileSync(path.join(out, 'results.json'), JSON.stringify({ success: false, checks, errors, businessRequests, error: String(error) }, null, 2))
    throw error
  } finally {
    await browser.close()
  }
})().catch(error => { console.error(error); process.exitCode = 1 })
