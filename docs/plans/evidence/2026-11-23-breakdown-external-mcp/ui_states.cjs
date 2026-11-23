/**
 * 拆解面板三状态取证：等待外部 / 已认领 / 已完成。
 *
 * 三种状态必须分别在真浏览器里各截一张，因为它们对应完全不同的用户预期：
 * 「平台在准备」「某个 Agent 在干活（别重复点）」「已经出报告」。
 * 只验其中一种，等于没验这套状态机。
 */

const { chromium } = require('playwright')
const fs = require('fs')

const BASE = 'http://127.0.0.1:5199'
const API = 'http://127.0.0.1:9188'
const OUT = '/tmp/xsai-accept/shots'
const TOKEN = fs.readFileSync('/tmp/xsai-accept/token.txt', 'utf8').trim()
const KEY = JSON.parse(fs.readFileSync('/tmp/xsai-accept/key.json', 'utf8')).api_key

const problems = []
const consoleErrors = []
const consoleWarns = []
const pageErrors = []
const api5xx = []

async function api(method, path, body) {
  const r = await fetch(`${API}${path}`, {
    method,
    headers: { Authorization: `Bearer ${TOKEN}`, 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  })
  return { status: r.status, json: await r.json().catch(() => null) }
}

async function openBreakdown(page, title) {
  await page.goto(`${BASE}/#/assets`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1200)
  const cards = page.locator('article.asset')
  const n = await cards.count()
  for (let i = 0; i < n; i++) {
    const text = await cards.nth(i).innerText()
    if (!text.includes(title)) continue
    await cards.nth(i).locator('button').filter({ hasText: '详情' }).first().click()
    await page.waitForTimeout(1000)
    await page.locator('button.dt-tab').filter({ hasText: '拆解' }).first().click()
    await page.waitForTimeout(2200)
    return true
  }
  return false
}

async function snap(page, name) {
  await page.screenshot({ path: `${OUT}/${name}-1440.png`, fullPage: true })
  const m = await page.evaluate(() => ({
    sw: document.documentElement.scrollWidth,
    cw: document.documentElement.clientWidth,
  }))
  if (m.sw > m.cw + 1) problems.push(`${name} @390 横向溢出 ${m.sw}>${m.cw}`)
  await page.screenshot({ path: `${OUT}/${name}-390.png`, fullPage: true })
  await page.setViewportSize({ width: 1440, height: 1000 })
  return m
}

;(async () => {
  const browser = await chromium.launch({
    executablePath: '/home/ztb/.cache/ms-playwright/chromium-1243/chrome-linux64/chrome',
  })
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 1000 } })
  const page = await ctx.newPage()
  page.on('console', (m) => {
    // warn 也要收：路由 404 只发 warn，滤掉 warn 等于放过「链接指向不存在的页面」。
    if (m.type() === 'error') consoleErrors.push(m.text())
    if (m.type() === 'warning') consoleWarns.push(m.text())
  })
  page.on('pageerror', (e) => pageErrors.push(String(e)))
  page.on('response', (r) => r.status() >= 500 && api5xx.push(`${r.status()} ${r.url()}`))

  await page.goto(`${BASE}/#/login`, { waitUntil: 'networkidle' })
  await page.locator('input').nth(0).fill('accept1234')
  await page.getByRole('button').filter({ hasText: /登录|进入/ }).first().click()
  await page.waitForTimeout(1200)

  const states = {}

  // 复位成「刚排进队列、无人认领」：次数清零，否则上一轮的 attempt 配额会让
  // claim 直接 409（那是正确行为，但取不到「已认领」这张图）。
  const reset = await api('PUT', '/api/system/breakdown-settings', { executor: 'external', claim_lease_min: 30, max_attempts: 5 })
  if (!reset.json?.ok) problems.push('无法设置 breakdown 配置')

  // ---- 状态 1：等待外部（无租约）----
  console.log('== 状态 1：等待外部认领 ==')
  const r1 = await api('GET', '/api/assets/1/breakdown')
  console.log('asset1 当前:', r1.json.status, '→ 先 force 重排成 pending')
  await api('PUT', '/api/system/breakdown-settings', { executor: 'external', claim_lease_min: 30, max_attempts: 3 })
  await api('POST', '/api/assets/1/breakdown', { force: true })
  const pending = await api('GET', '/api/assets/1/breakdown')
  console.log('GET →', pending.json.status, 'claim=', pending.json.claim, 'executor=', pending.json.executor)

  await openBreakdown(page, '验收·外部Agent已完成')
  states.waiting = (await page.locator('.bd-state').allTextContents()).map((t) => t.replace(/\s+/g, ' ').trim())
  const tagWaiting = await page.locator('.ui-badge, .bd-state').filter({ hasText: '等待外部' }).count()
  console.log('等待中文案:', JSON.stringify(states.waiting))
  console.log('「等待外部处理」标记:', tagWaiting)
  if (!states.waiting.length) problems.push('等待外部状态没有说明文案')
  await snap(page, 'state-1-waiting')

  // 等待态里那个「查看怎么接入 Agent」链接必须真的能跳到 AI 接入页。
  // 只读文本验不出死链——之前它指向 /ai-access，路由表里只有 /ai，点下去是空白页，
  // 而 Vue Router 对未匹配路径只发 warning 不发 error，所以只看 console.error 会漏。
  const link = page.locator('.bd-state a').first()
  if (await link.count()) {
    const href = await link.getAttribute('href')
    console.log('等待态链接 href:', href)
    await link.click()
    await page.waitForTimeout(1600)
    const landed = page.url()
    const hasMcpTab = await page.getByRole('button', { name: 'MCP 接入' }).count()
    console.log('点击后地址:', landed, '｜MCP 接入 tab:', hasMcpTab)
    if (!/\/#\/ai$/.test(landed)) problems.push(`等待态链接没跳到 AI 接入页，落在 ${landed}（href=${href}）`)
    if (!hasMcpTab) problems.push('等待态链接落到的页面没有 MCP 接入 tab')
    await page.goto(`${BASE}/#/assets`, { waitUntil: 'networkidle' })
    await page.waitForTimeout(800)
  } else {
    problems.push('等待态缺少「查看怎么接入 Agent」链接')
  }

  // ---- 状态 2：已认领（有活租约）----
  console.log('\n== 状态 2：已被 Agent 认领 ==')
  const claim = await fetch(`${API}/api/agent/breakdown/1/claim?agent_name=ui-proof-agent`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${KEY}` },
  }).then((r) => r.json())
  console.log('claim →', claim.agent_name, 'attempts=', claim.attempts, 'lease_until=', claim.lease_until)
  const claimed = await api('GET', '/api/assets/1/breakdown')
  console.log('GET →', claimed.json.status, 'claim=', claimed.json.claim)

  await page.keyboard.press('Escape')
  await page.waitForTimeout(500)
  await openBreakdown(page, '验收·外部Agent已完成')
  states.claimed = (await page.locator('.bd-state-claim').allTextContents()).map((t) => t.replace(/\s+/g, ' ').trim())
  // 角标是 el-tag（不是 .ui-badge）。选择器写窄了会一直数到 0，看起来像「没有角标」。
  const tagClaimed = await page.locator('.el-tag, .ui-badge').filter({ hasText: '已认领' }).count()
  const btn = page.locator('button').filter({ hasText: /生成爆款拆解|重新生成/ }).first()
  const btnDisabled = await btn.isDisabled().catch(() => null)
  console.log('认领文案:', JSON.stringify(states.claimed))
  console.log('「已认领」标记:', tagClaimed, '｜按钮禁用:', btnDisabled)
  if (!states.claimed.length) problems.push('已认领状态没有文案')
  if (!tagClaimed) problems.push('已认领状态没有「已认领」角标')
  if (btnDisabled !== true) problems.push(`已认领时按钮未禁用（实际 ${btnDisabled}）`)
  // 等外部时轮询应是 15s，不是 3s：统计 10 秒内的拆解 GET 次数
  const before = Date.now()
  let polls = 0
  const onReq = (req) => req.url().includes('/breakdown') && req.method() === 'GET' && polls++
  page.on('request', onReq)
  await page.waitForTimeout(10000)
  page.off('request', onReq)
  console.log(`10 秒内拆解 GET 次数=${polls}（外部模式应为 ~1 次/15s，不该是 3 次/3s）`)
  if (polls > 3) problems.push(`等外部时轮询过快：10 秒 ${polls} 次`)
  await snap(page, 'state-2-claimed')

  // ---- 状态 3：已完成（外部报告）----
  console.log('\n== 状态 3：外部回传完成 ==')
  const report = {
    verdict: '反常识开场 + 盲测悬念 + 配料表落点，42 秒完成钩子到 CTA。',
    score: 84,
    hook: { first_line: '最贵的那瓶不一定最好', first_frame: '三瓶并排近景', hook_type: '反常识', why: '否定了默认信念' },
    structure: [{ segment: '0-3s', role: '钩子', summary: '反常识提问' }],
    pacing: { pattern_interrupts: ['揭晓黑屏'], re_engagement_points: [3, 12], emotion_curve: '质疑→意外' },
    script: { reusable_phrases: ['最贵的不一定最好'], money_lines: ['别再为包装付钱'] },
    psych_triggers: ['好奇', '损失厌恶'],
    cta: { type: '记忆点', placement: '结尾' },
    comment_insights: { top_themes: ['该买哪瓶'], controversies: ['价位与品质'], questions: ['第二行看什么'] },
    blueprint: ['用可复现小实验否定默认信念'],
    replication_tips: ['前 3 秒说出被否定的信念'],
    hook_matches: [{ criterion: 'hook', segment: '0-3s', evidence: '最贵的那瓶不一定最好' }],
  }
  const submit = await fetch(`${API}/api/agent/breakdown/1/report`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${KEY}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({ lease_token: claim.lease_token, report, model: 'ui-proof-model' }),
  }).then((r) => r.json())
  console.log('submit →', submit.status, submit.produced_by, 'dropped=', submit.dropped_entries)

  await page.keyboard.press('Escape')
  await page.waitForTimeout(500)
  await openBreakdown(page, '验收·外部Agent已完成')
  const bodyText = await page.locator('.el-drawer').innerText()
  states.done = {
    hasExternal: /外部/.test(bodyText),
    hasAgent: bodyText.includes('ui-proof-agent'),
    hasScore: bodyText.includes('84'),
    hasContract: bodyText.includes('ext-v1'),
  }
  console.log('完成态:', JSON.stringify(states.done))
  if (!states.done.hasExternal) problems.push('完成态没显示产出方为外部')
  if (!states.done.hasAgent) problems.push('完成态没显示 agent 名')
  if (!states.done.hasContract) problems.push('完成态没显示契约版本')
  await snap(page, 'state-3-done')

  // ---- 状态 4：内部兜底完成 ----
  console.log('\n== 状态 4：平台兜底完成（internal:fallback）==')
  await page.keyboard.press('Escape')
  await page.waitForTimeout(500)
  const ok = await openBreakdown(page, '验收·外部已认领未回传')
  if (ok) {
    const t = await page.locator('.el-drawer').innerText()
    const hasFallback = /兜底|fallback/.test(t)
    console.log('含「兜底」字样:', hasFallback)
    if (!hasFallback) problems.push('兜底报告没有标注来源')
    await snap(page, 'state-4-fallback')
  } else {
    problems.push('找不到兜底完成的素材卡片')
  }

  console.log('\n== 汇总 ==')
  console.log('console.error:', consoleErrors.length, JSON.stringify(consoleErrors.slice(0, 3)))
  console.log('console.warn :', consoleWarns.length, JSON.stringify(consoleWarns.slice(0, 3)))
  console.log('pageerror   :', pageErrors.length, JSON.stringify(pageErrors.slice(0, 3)))
  console.log('5xx         :', api5xx.length, JSON.stringify(api5xx.slice(0, 3)))
  // 「路由未匹配」只发 warn，但它等于死链，按问题算——必须在打印「问题」之前归并，
  // 否则汇总行会漏报这一条。
  const deadLinks = consoleWarns.filter((t) => /No match found for location/.test(t))
  if (deadLinks.length) problems.push(`存在指向不存在路由的链接：${JSON.stringify(deadLinks.slice(0, 3))}`)
  console.log('问题        :', problems.length, JSON.stringify(problems, null, 1))
  fs.writeFileSync(`${OUT}/states.json`, JSON.stringify({ states, problems, consoleErrors, consoleWarns, pageErrors, api5xx, polls }, null, 1))
  const verdict = consoleErrors.length || pageErrors.length || api5xx.length || problems.length ? 'FAIL' : 'PASS'
  console.log('结论:', verdict)
  await browser.close()
  process.exit(verdict === 'PASS' ? 0 : 1)
})().catch((e) => {
  console.error('ERR', e)
  process.exit(2)
})
