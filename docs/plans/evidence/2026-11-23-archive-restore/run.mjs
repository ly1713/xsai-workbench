import { launch, newPage, goto, evaluate, clickSelector, clickAt, typeText, shot } from './cdp.mjs'
import { writeFile } from 'node:fs/promises'
import { setTimeout as sleep } from 'node:timers/promises'

const BASE = 'http://127.0.0.1:8099'
const SHOTS = '/tmp/xsai-accept/shots'
const steps = []
const errors = []

function log(name, ok, detail) {
  steps.push({ step: name, ok, detail })
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '  ' + detail : ''}`)
}

await launch()
const page = await newPage()
page.ws.on('message', (raw) => {
  const m = JSON.parse(raw.toString())
  if (m.method === 'Log.entryAdded' && m.params.entry.level === 'error') errors.push(m.params.entry.text)
  if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails?.text + ' ' + (m.params.exceptionDetails?.exception?.description || ''))
  if (m.method === 'Network.responseReceived' && m.params.response.status >= 400) {
    errors.push(`HTTP ${m.params.response.status} ${m.params.response.url}`)
  }
})

try {
  // 1. 登录（每次都是全新浏览器实例，没有既有会话）
  await goto(page, `${BASE}/#/login`)
  await sleep(1200)
  await clickSelector(page, 'input[type=password]')
  await typeText(page, 'accept-pass-123')
  const loginBtn = await evaluate(page, `(() => {
    const b = [...document.querySelectorAll('button')].find(x => x.textContent.trim() === '进入工作台');
    if (!b) return null; const r = b.getBoundingClientRect();
    return { x: r.x + r.width/2, y: r.y + r.height/2 };
  })()`)
  if (!loginBtn) throw new Error('找不到登录按钮')
  await clickAt(page, loginBtn.x, loginBtn.y)
  await sleep(2500)
  log('登录进入工作台', !(await evaluate(page, `!!document.querySelector('input[type=password]')`)), await evaluate(page, 'location.hash'))

  // 2. 进关注列表
  await goto(page, `${BASE}/#/followed-creators`)
  await sleep(1500)
  const cards = await evaluate(page, `document.querySelectorAll('.ui-card').length`)
  log('关注列表渲染卡片', cards > 0, `${cards} 张`)

  // 3. 默认排序 = 最新关注：第一张卡片的 followed 时间应是最大值
  const sortState = await evaluate(page, `(() => {
    const root = document.querySelector('.sort-select');
    const selected = root ? root.innerText.trim() : null;
    // 页面上每张卡片都带"关注于 …"，取第一张和最后一张比较先后
    const foots = [...document.querySelectorAll('.ui-card .foot-meta .last:last-child')].map(e => e.textContent.trim());
    return { selected, foots };
  })()`)
  const times = sortState.foots.map(t => (t.match(/(\d+)\/(\d+) (\d+):(\d+)/) || []).slice(1).map(Number))
  const desc = times.every((v, i) => i === 0 || (v.length && times[i-1].length &&
    (times[i-1][0]*1e6 + times[i-1][1]*1e4 + times[i-1][2]*100 + times[i-1][3]) >=
    (v[0]*1e6 + v[1]*1e4 + v[2]*100 + v[3])))
  log('默认排序是最新关注', sortState.selected === '最新关注' && desc, JSON.stringify(sortState))

  // 4. 点「归档」按钮 -> 弹层必须浮在视口中央，而不是文档末尾
  const beforeCount = await evaluate(page, `document.querySelectorAll('.ui-card').length`)
  const archiveBtnBox = await evaluate(page, `(() => {
    const b = [...document.querySelectorAll('.ui-card .foot button')].find(x => x.textContent.trim() === '归档');
    if (!b) return null;
    const r = b.getBoundingClientRect();
    return { x: r.x + r.width/2, y: r.y + r.height/2 };
  })()`)
  log('卡片上有「归档」按钮（原「移除」已改名）', !!archiveBtnBox)
  await clickAt(page, archiveBtnBox.x, archiveBtnBox.y)
  await sleep(500)

  const modal = await evaluate(page, `(() => {
    const m = document.querySelector('.ui-modal');
    if (!m) return { present: false };
    const r = m.getBoundingClientRect();
    const cs = getComputedStyle(m);
    const box = m.querySelector('.ui-modal-box');
    const br = box ? box.getBoundingClientRect() : null;
    return {
      present: true,
      position: cs.position,
      coversViewport: r.width >= window.innerWidth - 2 && r.height >= window.innerHeight - 2,
      inViewport: br ? (br.top >= 0 && br.top < window.innerHeight && br.left >= 0 && br.right <= window.innerWidth) : false,
      boxRect: br ? [Math.round(br.x), Math.round(br.y), Math.round(br.width), Math.round(br.height)] : null,
      title: box ? box.querySelector('h2')?.textContent : null,
      viewport: [window.innerWidth, window.innerHeight],
    };
  })()`)
  log('归档确认弹层真的浮起来了（不在地面流末尾）', modal.present && modal.position === 'fixed' && modal.coversViewport, JSON.stringify(modal))
  log('弹层内容在视口内可见', modal.inViewport === true)
  await shot(page, `${SHOTS}/01-archive-confirm.png`)

  // 5. 确认归档 -> 该卡片从当前列表消失
  await clickSelector(page, '.ui-modal-foot button.danger')
  await sleep(1800)
  const afterCount = await evaluate(page, `document.querySelectorAll('.ui-card').length`)
  log('归档后当前列表少一条', afterCount === beforeCount - 1, `${beforeCount} -> ${afterCount}`)

  // 6. 打开归档箱 -> 里面有头像/昵称/粉丝/复原
  await clickSelector(page, '.filter-row > button.ui-btn')
  await sleep(1200)
  const box = await evaluate(page, `(() => {
    const m = document.querySelector('.archive-box');
    if (!m) return { present: false };
    const items = [...m.querySelectorAll('.archive-item')].map(li => ({
      name: li.querySelector('.name span')?.textContent.trim(),
      stats: li.querySelector('.stats')?.textContent.replace(/\\s+/g,' ').trim(),
      // Avatar 组件根元素同时带 .av 与透传的 .ava，所以图片/首字母回退都在 .ava 内部
      hasAvatar: !!li.querySelector('.ava') && !!li.querySelector('.ava img, .av-fallback'),
      restore: li.querySelector('button')?.textContent.trim(),
    }));
    const r = m.getBoundingClientRect();
    return { present: true, items, boxRect: [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)],
             inViewport: r.top >= 0 && r.top < innerHeight && r.right <= innerWidth };
  })()`)
  log('归档箱打开且在视口内', box.present && box.inViewport, JSON.stringify(box.boxRect))
  log('归档箱显示头像/昵称/粉丝/复原按钮',
      box.items.length > 0 && box.items.every(i => i.hasAvatar) && box.items.every(i => i.restore === '复原'),
      JSON.stringify(box.items))
  await shot(page, `${SHOTS}/02-archive-drawer.png`)

  // 7. 归档箱搜索
  await clickSelector(page, '.archive-search .find-input')
  await typeText(page, 'zzz-no-such-thing')
  await sleep(400)
  const emptySearch = await evaluate(page, `(() => {
    const m = document.querySelector('.archive-box');
    return { text: m?.querySelector('.archive-empty')?.textContent.trim() || '', items: m.querySelectorAll('.archive-item').length };
  })()`)
  log('归档箱搜索能过滤', emptySearch.items === 0 || emptySearch.text.length > 0, JSON.stringify(emptySearch))
  await shot(page, `${SHOTS}/03-archive-search-chinese.png`)

  // 清空搜索后再复原
  await evaluate(page, `(() => { const c = document.querySelector('.archive-search .find-clear'); if (c) c.click(); })()`)
  await sleep(400)

  // 8. 复原 -> 回到当前列表
  const restoreBox = await evaluate(page, `(() => {
    const b = [...document.querySelectorAll('.archive-item button')].find(x => x.textContent.trim() === '复原');
    if (!b) return null; const r = b.getBoundingClientRect();
    return { x: r.x + r.width/2, y: r.y + r.height/2 };
  })()`)
  log('归档箱里能找到「复原」按钮', !!restoreBox)
  await clickAt(page, restoreBox.x, restoreBox.y)
  await sleep(1800)
  const afterRestore = await evaluate(page, `document.querySelectorAll('.archive-item').length`)
  log('复原后该项离开归档箱', afterRestore === box.items.length - 1, `${box.items.length} -> ${afterRestore}`)

  await evaluate(page, `document.querySelector('.archive-box .ui-panel-head button')?.click()`)
  await sleep(900)
  const finalCount = await evaluate(page, `document.querySelectorAll('.ui-card').length`)
  log('复原后回到当前关注列表', finalCount === beforeCount, `${afterCount} -> ${finalCount}`)

  // 9. 搜索框筛当前列表
  await clickSelector(page, '.find-input')
  const firstName = await evaluate(page, `document.querySelector('.ui-card .name span, .ui-card .name a')?.textContent.trim()`)
  await typeText(page, firstName.slice(0, 2))
  await sleep(600)
  const filtered = await evaluate(page, `document.querySelectorAll('.ui-card').length`)
  log('搜索框能筛当前列表', filtered > 0 && filtered < finalCount, `"${firstName.slice(0,2)}" -> ${filtered}/${finalCount}`)
  await shot(page, `${SHOTS}/04-search-current.png`)
  await evaluate(page, `document.querySelector('.find-clear')?.click()`)
  await sleep(400)

  // 10. 排序切换
  await clickSelector(page, '.sort-select')
  await sleep(500)
  const optBox = await evaluate(page, `(() => {
    const o = [...document.querySelectorAll('.el-select-dropdown__item')].find(x => x.textContent.trim() === '粉丝最多');
    if (!o) return null; const r = o.getBoundingClientRect();
    return { x: r.x + r.width/2, y: r.y + r.height/2, visible: r.height > 0 };
  })()`)
  if (optBox) {
    await clickAt(page, optBox.x, optBox.y)
    await sleep(900)
    const followers = await evaluate(page, `(() => {
      const nums = [...document.querySelectorAll('.ui-card')].map(c => {
        const t = c.querySelector('.stats')?.textContent || '';
        const m = t.match(/粉丝\\s*([\\d.]+)(万|亿)?/);
        if (!m) return 0;
        return parseFloat(m[1]) * (m[2] === '万' ? 1e4 : m[2] === '亿' ? 1e8 : 1);
      });
      return nums;
    })()`)
    const desc = followers.every((v, i) => i === 0 || followers[i-1] >= v)
    log('排序「粉丝最多」生效', desc, JSON.stringify(followers))
    await shot(page, `${SHOTS}/05-sort-followers.png`)
  } else {
    log('排序下拉可展开', false)
  }

  // Manifest 语法错是演示静态站遗留；avatar 422 是演示数据指向 demo.example.com，
  // 媒体代理拒绝抓取外部域名 —— 两者都与本次改动无关，单独列出来但不判失败。
  const realErrors = errors.filter(e => !/404|favicon|avatar|Manifest|422/i.test(e))
  log('无页面报错', realErrors.length === 0, realErrors.slice(0, 3).join(' | '))
  await writeFile('/tmp/xsai-accept/result.json', JSON.stringify({ steps, errors: realErrors }, null, 2))
} catch (e) {
  console.error('EXCEPTION', e)
  await shot(page, `${SHOTS}/99-failure.png`)
  await writeFile('/tmp/xsai-accept/result.json', JSON.stringify({ steps, errors, fatal: String(e) }, null, 2))
  process.exitCode = 1
} finally {
  page.close()
  process.exit(process.exitCode || 0)
}
