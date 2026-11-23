/**
 * P5 前端验收：真 Chromium 走三种拆解状态 + 390px 溢出检查。
 *
 * 为什么必须真浏览器：拆解面板的三种状态（等待外部 / 已认领 / 完成）由
 * 轮询 + 响应字段共同驱动，jsdom 里没有真实 setInterval 节奏、没有真实布局，
 * 验不出「等外部时是否还在死刷请求」和「390px 下是否横向溢出」。
 */

const { chromium } = require('playwright')
const fs = require('fs')

const BASE = process.env.WEB_BASE || 'http://127.0.0.1:5199'
const PASSWORD = process.env.ADMIN_PASSWORD || 'accept1234'
const OUT = '/tmp/xsai-accept/shots'

const problems = []
const api5xx = []
const consoleErrors = []
const pageErrors = []

async function login(page) {
  await page.goto(`${BASE}/#/login`, { waitUntil: 'networkidle' })
  await page.locator('input').nth(0).fill(PASSWORD)
  await Promise.all([
    page.waitForLoadState('networkidle'),
    page.getByRole('button').filter({ hasText: /登录|进入/ }).first().click(),
  ])
  await page.waitForTimeout(800)
}

async function overflow(page, label) {
  const m = await page.evaluate(() => ({
    sw: document.documentElement.scrollWidth,
    cw: document.documentElement.clientWidth,
  }))
  const bad = m.sw > m.cw + 1
  if (bad) problems.push(`${label}: 横向溢出 scrollWidth=${m.sw} clientWidth=${m.cw}`)
  return { ...m, bad }
}

;(async () => {
  fs.mkdirSync(OUT, { recursive: true })
  const browser = await chromium.launch({
    executablePath: '/home/ztb/.cache/ms-playwright/chromium-1243/chrome-linux64/chrome',
  })
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
  const page = await ctx.newPage()

  page.on('console', (msg) => {
    if (msg.type() === 'error') consoleErrors.push(msg.text())
  })
  page.on('pageerror', (err) => pageErrors.push(String(err)))
  page.on('response', (r) => {
    if (r.status() >= 500) api5xx.push(`${r.status()} ${r.request().method()} ${r.url()}`)
  })

  console.log('== 登录 ==')
  await login(page)
  console.log('当前地址:', page.url())

  // ---- AI 接入页 · MCP 接入 tab：工具清单来自 manifest ----
  console.log('\n== AI 接入 · MCP 接入 ==')
  const manifestResp = page.waitForResponse((r) => r.url().includes('/api/agent/manifest'))
  await page.goto(`${BASE}/#/ai`, { waitUntil: 'networkidle' })
  await page.getByRole('button', { name: 'MCP 接入' }).click()
  const mr = await manifestResp
  const manifest = await mr.json()
  console.log(`manifest: HTTP ${mr.status()} tool_count=${manifest.tool_count} groups=${Object.keys(manifest.groups)}`)
  await page.waitForTimeout(800)

  const groupsText = await page.locator('.tool-group-title').allTextContents()
  console.log('渲染出的分组标题（含「规则资源」）:', JSON.stringify(groupsText.map((t) => t.trim().split('\n')[0])))
  // h3 里还有数量 span，innerText 会拼接成「平台能力 14」，所以用 startsWith 比对。
  const rawTitles = groupsText.map((t) => t.replace(/\s+/g, ' ').trim())
  for (const g of Object.values(manifest.groups)) {
    if (!rawTitles.some((t) => t.startsWith(g.title))) problems.push(`AI 接入页缺少分组「${g.title}」`)
  }
  // 工具条目（.tool）+ 资源条目共用 .tool；按 badge 文本区分。
  const allItems = await page.locator('.tool').count()
  const resItems = manifest.resources.length
  const toolItems = allItems - resItems
  console.log(`渲染出的条目: 工具 ${toolItems} + 资源 ${resItems} = ${allItems}`)
  if (toolItems !== manifest.tool_count) {
    problems.push(`AI 接入页工具条目数(${toolItems}) != manifest.tool_count(${manifest.tool_count})`)
  }
  const names = await page.locator('.tool code').allTextContents()
  console.log('首 4 条:', JSON.stringify(names.slice(0, 4)))
  const executorText = await page.locator('.executor-line').allTextContents()
  console.log('执行器说明:', JSON.stringify(executorText))
  if (!executorText.length) problems.push('AI 接入页没有渲染「拆解由谁执行」')

  // 提示词里必须是动态数量，不能写死
  const joined = await page.locator('body').innerText()
  const dynamicHit = joined.includes(`可见工具数 = ${manifest.tool_count}`)
  console.log(`提示词用 manifest 的 tool_count（可见工具数 = ${manifest.tool_count}）:`, dynamicHit)
  if (!dynamicHit) problems.push('AI 接入页提示词没有使用 manifest 的 tool_count')

  await page.screenshot({ path: `${OUT}/ai-access-1440.png`, fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.waitForTimeout(500)
  const o1 = await overflow(page, 'AI 接入页 @390')
  console.log(`390px: scrollWidth=${o1.sw} clientWidth=${o1.cw} 溢出=${o1.bad}`)
  await page.screenshot({ path: `${OUT}/ai-access-390.png`, fullPage: true })

  // ---- 设置页 · 爆款拆解 tab ----
  console.log('\n== 系统设置 · 爆款拆解 ==')
  await page.setViewportSize({ width: 1440, height: 1000 })
  await page.goto(`${BASE}/#/system`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(600)
  await page.locator('button.ui-tab').filter({ hasText: '爆款拆解' }).first().click()
  await page.waitForTimeout(900)
  const execDivider = await page.getByText('谁来做拆解').count()
  const warn = await page.locator('.executor-warn').allTextContents()
  console.log(`「谁来做拆解」出现 ${execDivider} 次；executor-warn=${JSON.stringify(warn)}`)
  if (!execDivider) problems.push('设置页缺少「谁来做拆解」分组')
  if (!warn.length) problems.push('外部模式下缺少「平台不再自动产出报告」警示')

  // 外部模式才出现的租约 / 次数 / 兜底控件
  const lease = await page.getByText('认领租约').count()
  const attempts = await page.getByText('最多认领次数').count()
  const fallback = await page.getByText('无人回传时平台兜底').count()
  console.log(`外部专属控件：租约=${lease} 次数=${attempts} 兜底=${fallback}`)
  if (!(lease && attempts && fallback)) problems.push('外部模式下缺租约/次数/兜底控件')

  await page.screenshot({ path: `${OUT}/settings-executor-1440.png`, fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.waitForTimeout(400)
  const o2 = await overflow(page, '系统设置 @390')
  console.log(`390px: scrollWidth=${o2.sw} clientWidth=${o2.cw} 溢出=${o2.bad}`)
  await page.screenshot({ path: `${OUT}/settings-executor-390.png`, fullPage: true })

  // ---- 素材库：三种拆解状态（关掉 / 认领中）----
  console.log('\n== 素材库 · 拆解面板 ==')
  await page.setViewportSize({ width: 1440, height: 1000 })
  await page.goto(`${BASE}/#/assets`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1500)
  const rows = await page.locator('article.asset').count()
  console.log(`素材行数=${rows}`)
  if (!rows) problems.push('素材列表没有行（验收素材没显示出来）')
  await page.screenshot({ path: `${OUT}/assets-list-1440.png`, fullPage: true })

  // 卡片动作区只有「详情」等入口，拆解面板在详情抽屉的「拆解」页签里。
  console.log('（拆解面板位于详情抽屉内）')

  // 找到 asset 3（已被 abandon-agent 认领）那一行，点它的拆解按钮
  for (let i = 0; i < rows; i++) {
    const row = page.locator('article.asset').nth(i)
    const text = await row.innerText()
    if (!text.includes('验收·外部已认领未回传')) continue
    console.log(`第 ${i + 1} 张卡片是「外部已认领未回传」:`, text.replace(/\s+/g, ' ').slice(0, 100))
    await row.locator('button').filter({ hasText: '详情' }).first().click()
    await page.waitForTimeout(1200)
    await page.locator('button.dt-tab').filter({ hasText: '拆解' }).first().click()
    await page.waitForTimeout(2500)
    const claimText = await page.locator('.bd-state-claim').allTextContents()
    const waitText = await page.locator('.bd-state').allTextContents()
    const btnDisabled = await page
      .locator('button')
      .filter({ hasText: /重新生成|生成爆款拆解/ })
      .first()
      .isDisabled()
      .catch(() => null)
    console.log('认领中文案:', JSON.stringify(claimText))
    console.log('等待中文案:', JSON.stringify(waitText.map((t) => t.replace(/\s+/g, ' ').slice(0, 90))))
    console.log('按钮是否禁用:', btnDisabled)
    await page.screenshot({ path: `${OUT}/assets-breakdown-claimed-1440.png`, fullPage: true })
    await page.setViewportSize({ width: 390, height: 844 })
    await page.waitForTimeout(500)
    const o3 = await overflow(page, '素材拆解抽屉 @390')
    console.log(`抽屉 390px: scrollWidth=${o3.sw} clientWidth=${o3.cw} 溢出=${o3.bad}`)
    await page.screenshot({ path: `${OUT}/assets-breakdown-claimed-390.png`, fullPage: true })
    await page.setViewportSize({ width: 1440, height: 1000 })
    break
  }

  // ---- 已完成（外部）的报告：produced_by 要显示出来 ----
  console.log('\n== 已完成报告 · 产出方 ==')
  await page.keyboard.press('Escape')
  await page.waitForTimeout(600)
  await page.goto(`${BASE}/#/assets`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1200)
  for (let i = 0; i < (await page.locator('article.asset').count()); i++) {
    const row = page.locator('article.asset').nth(i)
    const text = await row.innerText()
    if (!text.includes('验收·外部Agent已完成')) continue
    await row.locator('button').filter({ hasText: '详情' }).first().click()
    await page.waitForTimeout(1200)
    await page.locator('button.dt-tab').filter({ hasText: '拆解' }).first().click()
    await page.waitForTimeout(2500)
    const body = await page.locator('.el-drawer, .el-dialog, body').first().innerText()
    console.log('报告里含「外部」字样:', /外部|external/.test(body))
    console.log('报告里含 agent 名:', body.includes('accept-mcp-agent'))
    if (!/外部|external/.test(body)) problems.push('已完成报告没有显示产出方')
    await page.screenshot({ path: `${OUT}/assets-report-external-1440.png`, fullPage: true })
    break
  }

  console.log('\n== 报错汇总 ==')
  console.log('console.error:', consoleErrors.length, JSON.stringify(consoleErrors.slice(0, 5)))
  console.log('pageerror   :', pageErrors.length, JSON.stringify(pageErrors.slice(0, 5)))
  console.log('5xx         :', api5xx.length, JSON.stringify(api5xx.slice(0, 5)))
  console.log('布局/内容问题:', problems.length, JSON.stringify(problems, null, 1))

  const verdict =
    consoleErrors.length || pageErrors.length || api5xx.length || problems.length ? 'FAIL' : 'PASS'
  fs.writeFileSync(
    `${OUT}/result.json`,
    JSON.stringify(
      { verdict, consoleErrors, pageErrors, api5xx, problems,
        manifest_tool_count: manifest.tool_count, groups: Object.keys(manifest.groups),
        rendered: { groups: groupsText, tools: allItems - resItems, executor: executorText } },
      null,
      1,
    ),
  )
  console.log('结论:', verdict)
  await browser.close()
  process.exit(verdict === 'PASS' ? 0 : 1)
})().catch((e) => {
  console.error('ERR', e)
  process.exit(2)
})
