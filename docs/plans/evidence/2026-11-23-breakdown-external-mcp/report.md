# 爆款拆解外移：P5 前端状态 + P6 验收证据（2026-11-23）

对应设计与通过标准：`docs/plans/2026-11-23-breakdown-external-mcp-design.md` §5 的 P5 / P6。
验收环境全部是临时搭建、与开发库隔离，收工已清理（见第八节）。

## 结论

| 通过标准（原文） | 结果 | 证据 |
|---|---|---|
| 真实 API Key + 临时后端跑 `--self-check`，列出 19 个工具 | **通过**：19 个，含 5 个拆解工具 | `selfcheck.txt` |
| **真实 agent 跑通一条素材全流程**：claim → packet → submit → `status=done`，报告页显示 `produced_by="external:<agent>"` | **通过**：真实 MCP stdio 会话，`produced_by=external:accept-mcp-agent` | `mcp_loop.txt`、`report_view.txt`、`shots/state-3-done-1440.png` |
| 切回 `internal` 证明兜底路径仍可用 | **通过**：`produced_by=internal`，真实模型真实 token 用量 | `internal_switchback.txt`、`worker_log.txt` |
| 真实 Chromium 覆盖三种状态，无 console/pageerror/5xx，390px 无横向溢出 | **通过**：0/0/0，溢出 0，等外部时 10 秒 0 次请求 | `result.json`、`states.json`、`shots/*.png` |
| 契约测试 + 全量回归 | **通过**：1439 passed / 2 skipped / 0 failed；两个 skip 显式提供 PG 后 3 passed | `pytest-summary.txt`、`pytest-pg.txt` |
| （补充）关闭兜底后耗尽成可见 error | **通过**：`exhausted=1`，行落 `status=error` | `exhausted_branch.txt` |

## 一、什么被验了，为什么必须这样验

三条链路各自证明不同的东西，缺一条结论就不成立：

1. **MCP 会话**（不是 curl）证明外部 agent 真的能用这层封装：工具名、参数名、返回值能被打包成客户端可解析的结构。curl 只能证明 HTTP 路由还活着。
2. **真浏览器**证明状态机在真实 `setInterval` 节奏和真实布局下是对的。jsdom 里没有真定时器、没有布局，验不出「等第三方干活时页面在死刷接口」这类问题——而这恰好是本次发现的真缺陷之一。
3. **真模型**证明兜底不是空壳。截断的 mock 不消耗 token，也就暴露不出「没有可用模型」这类配置层面的断点。

## 二、料包：交出去的东西是不是齐的

`GET /api/agent/breakdown/1/packet`（只读 Key，未认领）返回 11 个顶层键：

```
contract_version, asset_id, content, transcript, understanding,
metrics, comments, rules, signals, existing_report, claim
```

规则随包下发，不靠口头约定：

```
[4] get_breakdown_packet(不认领) → contract=ext-v1 评论=3 判据=8 claim=...
```

判据表的原文一并留档在 `criteria.txt`：8 条判据的 `id` / `name` / `ask`，末尾明确写出
「`hook_matches` 里的 `criterion` 必须是上面方括号中的 id，其余会被丢弃」。这条约束在
第七步被真实验证过（下面）。

`metrics` 是平台算好的确定性数字，外部只准引用：

```
data_context : {"play":12000,"like":880,"comment":96,"favorite":210,"share":64,
                "median_play":650.0,"median_like":30.0,"play_vs_median":18.46,
                "like_vs_median":29.33,"engagement_rate":0.1042,"percentile":0.875}
```

## 三、真实 MCP 全流程（`mcp_loop.txt`）

启动方式：真 `mcp` 2.x 客户端，`stdio_client` 拉起 `python -m mcp_server.server`，
环境里只给 `PLATFORM_API_BASE` 和 `PLATFORM_API_KEY`（就是外部 agent 的接入方式）。

```
[1] initialize → xsai-platform
[2] list_tools → 19 个
[3] list_pending_breakdowns → count=1 assets=[1]
[4] get_breakdown_packet(不认领) → contract=ext-v1 评论=3 判据=8 claim={...}
[5] claim_breakdown → agent=accept-mcp-agent attempts=3 lease_until=2026-11-23T20:01:11 token=660a5d76…
    料包键=['asset_id','claim','comments','content','contract_version','existing_report',
            'metrics','rules','signals','transcript','understanding']
[6] submit（顶层非对象）→ is_error=True
    report  Input should be a valid dictionary [type=dict_type, input_value=['不是对象'], input_type=list]
[7] submit → status=done score=86.0 produced_by=external:accept-mcp-agent contract=ext-v1
    dropped=["hook_matches[2]: criterion 'made_up_id' 不在当前判据表内（可用: conflict, emotion_peak,
             hook, opinion_bomb, practical, quotable, revelation, story_peak）",
             "hook_matches[3] (quotable): 缺少 evidence"]
[8] 再查队列 → count=0
```

四点值得单独说：

**不认领也能读料。** 第 4 步说明「先看一眼再决定接不接」是可行的，不会因为看一眼就占掉别人的配额。

**第 6 步的拒绝发生在 MCP 层，不在后端。** 工具声明 `report: dict`，客户端在把参数序列化时就挡下了，返回的是 pydantic 校验错误而不是后端的 422。这是对的——外部 agent 拿到的是能自纠的字段名（`report`），而不是一个语焉不详的 500。**后端 422 那条路因此无法从 MCP 侧触发**，这是本次验收的一个已知盲区，如实记在这里。

**部分非法不入库失败，而是逐条丢弃并回报。** 第 7 步那份报告夹了一条不存在的判据 id 和一条缺 `evidence` 的，两者都被丢掉，其余照常入库，且丢弃原因带上了当前可用 id 列表。外部执行方只有这一份反馈能自纠，理由必须具体到「哪个 id 不存在、可用的是哪些」。

**`model` 留空时自动落到 `external:<agent>`。** 第 7 步没传 `model`，`produced_by` 仍是 `external:accept-mcp-agent`。产出方可追溯，不依赖外部自报。

落库后的报告（`report_view.txt`）：

```
status       : done
produced_by  : external:accept-mcp-agent
contract     : ext-v1
score        : 86.0
understanding_available: True
hook_matches : [{"criterion":"hook",...},{"criterion":"revelation",...}]   ← 只剩 2 条，非法 2 条已丢
```

## 四、scope 分离（`scope_check.txt`）

只读 Key 能读料，不能改状态：

```
GET    /api/agent/manifest                       → 200
GET    /api/agent/breakdown/1/packet             → 200 (contract_version=ext-v1, 11 个键)
POST   /api/agent/breakdown/1/claim              → 403 权限不足，需要 scope: breakdown, operate, admin
POST   /api/agent/breakdown/1/report             → 403 权限不足，需要 scope: breakdown, operate, admin
GET    /api/system/breakdown-settings (API Key)  → 401 未登录或会话已过期
GET    /api/assets (API Key, 管理面)             → 401
```

API Key 走不进管理面（`/api/assets`、`/api/system/*` 仍要会话），只读 Key 走不进写状态。
两把锁各自独立，没有「拿到 Key 就等于管理员」的捷径。

## 五、外部失联 → 平台兜底（`worker_log.txt`）

这是整条链里最容易写成「看起来能用」的一段，所以用真实时间跑了一遍：agent 认领、不回传、等到租约过期。

```
19:18:52  agent.claim_breakdown | asset=3 agent=abandon-agent
19:21:31  WARNING platform.breakdown 拆解改由平台兜底 asset=3
          原因=外部 agent「abandon-agent」认领 1 次均未回传
19:21:31  INFO platform.worker 拆解租约回收 released=0 exhausted=0 fallback=1
19:21:37  httpx POST http://192.0.2.11:4180/v1/chat/completions 200 OK
```

最终行状态：`status=done produced_by=internal:fallback model=deepseek-v4.1-flash-free score=88.0`。
报告页把来源标成「平台兜底（外部无人回传）」，不是伪装成正常产出。

回收的三个计数（`released` / `exhausted` / `fallback`）分开报，是为了区分「租约还活着不用管」「次数用尽转了 error」「已经兜底补跑」三种结局——混成一个数字就没法判断是哪种。

### 5.1 另一条分支：关闭兜底 + 次数用尽 → 可见 error

上面走的是 `fallback=1`。把 `internal_fallback` 关掉、`max_attempts=1`，再让 agent 认领后失联，
验的是「宁可报错也不假装有结果」这条（`exhausted_branch.txt`）：

```
PUT /api/system/breakdown-settings {"executor":"external","internal_fallback":false,"max_attempts":1}
  → executor=external internal_fallback=False max_attempts=1

POST /api/agent/breakdown/2/claim?agent_name=exhaust-probe
  → 409 {"detail":"素材 2 已被认领 1 次仍无人回传，不再外放"}
  ← 配额用尽后 claim 直接拒绝，不再放给新 agent 白试一次

worker: 拆解租约回收 released=0 exhausted=1 fallback=0
行结果: 2 | error | 外部认领 1 次仍无人回传（可重新触发或改回内部分析）
```

这条比兜底那条更重要：兜底路径写错会「悄悄出报告」，而耗尽路径写错会让素材**永远停在 pending**——
用户看到的是一句「等待外部 Agent 处理」，等一整天也不会有变化，也不知道该做什么。现在它落成一条
带原因和下一步动作的 error，`claim` 也提前拒绝而不是让人白等一轮。

## 六、切回 `internal`：兜底路径仍然完整（`internal_switchback.txt`）

```
PUT /api/system/breakdown-settings {"executor":"internal"} → executor=internal
POST /api/assets/2/breakdown {"force":true} → {"job_id":4,"status":"queued","executor":"internal"}
GET  /api/assets/2/breakdown →
  status=done produced_by=internal model=deepseek-v4.1-flash-free
  prompt_version=v2 contract=ext-v1 score=86.0 claim=None
  usage={'completion_tokens':2268,'prompt_tokens':1334,'total_tokens':3602,
         'completion_tokens_details':{'reasoning_tokens':504}}
```

真实模型、真实 token 用量、非零 reasoning tokens——不是被 mock 顶掉的假通过。内部路径同样落
`contract_version=ext-v1`，说明两条路径共用同一套校验和归一化，不是各写一份。

## 七、前端 P5：三种状态 + 真浏览器

（注：本节标题的「三种状态」是设计文档 P5 的原话；实际取证覆盖了四种——多一个兜底态，因为兜底态是外部模式独有的失败路径，不验等于把最容易出错的那段留给运气。）

### 7.1 首次跑出来的四个真缺陷

这四个都只有真浏览器能暴露（或只能靠「真的点一下」暴露），jsdom 与单元测试全绿：

**(a) 「等待外部」文案是死代码。** 原判定用 `isBdActive()`，而页面重新打开时 `bdRequested=false`、
状态是 `pending`，`isBdActive()` 恰好为 `false`——最需要说明「为什么没动」的时刻反而一句话都没有。
改为按「执行器 + 状态 + 无租约」判定：

```
等待外部 Agent 认领。平台已经把料准备好（转录、视频理解、指标、评论），外部认领后按契约
回传报告。没人认领时到点会自动回收，不需要你处理。 查看怎么接入 Agent
```

**(b) 已被认领时仍在 3 秒轮询。** 认领后 `bdStatus=doing`，`isBdActive()` 为 true，但它表示「某个外部
Agent 在做」，不是「本机在跑」。按 3 秒刷等于在等别人干活时每个 3 秒打一次接口——白耗请求，更糟的是
让「等待」在体感上像「正在忙」。改为按 `waitingOnAgent` 降到 15 秒：

```
10 秒内拆解 GET 次数=0（外部模式应为 ~1 次/15s，不该是 3 次/3s）
```

**(c) 报告头看不出这份报告是谁产的。** 外部回传、内部兜底、内部模型三种来源在页面上长得一样，
而它们的可信度和可复现性完全不同。补上产出方徽标 + 契约版本：

```
producer = 外部 Agent · accept-mcp-agent   ← 高亮
         / 平台兜底（外部无人回传）
         / 平台模型
报告头：… · 模型 <model> · 提示词 <prompt_version> · 契约 ext-v1
```

**(d) 等待态里的「查看怎么接入 Agent」是死链。** 链接写的是 `to="/ai-access"`，而路由表里只有 `/ai`。
点下去落在空白页，地址栏停在 `#/ai-access`。这个缺陷躲过了前几轮所有检查，原因有两层：

- 之前的脚本只**读文本**、从不点链接——文案对、DOM 对，就是跳不过去；
- Vue Router 对未匹配路径只发 `console.warning`（`No match found for location with path "/ai-access"`），
  不发 `error`。汇总只统计 `console.error`，所以「0 错误」是真的，死链也是真的。

改为 `to="/ai"`，并把检查方式一起改掉——加了两道，否则下次还会漏：

```js
// 1) 真的点一下，落点必须是 AI 接入页且有 MCP 接入 tab
等待态链接 href: #/ai
点击后地址: http://127.0.0.1:5199/#/ai ｜MCP 接入 tab: 1

// 2) 把「路由未匹配」的 warning 并入问题清单，不再只看 console.error
const deadLinks = consoleWarns.filter((t) => /No match found for location/.test(t))
if (deadLinks.length) problems.push(`存在指向不存在路由的链接：…`)
```

修复前后的对照原始输出在 `dead-link-before-fix.txt`。

### 7.2 四状态取证（`states.json`）

```
状态 1 等待外部认领   GET → pending claim=null executor=external   截图 state-1-waiting-{1440,390}.png
状态 2 已被认领       GET → doing claim={agent,lease_until,remaining_minutes:29,attempts:2}
                     按钮禁用=true   el-tag「已认领」  截图 state-2-claimed-{1440,390}.png
状态 3 外部回传完成   submit → done external:ui-proof-agent contract=ext-v1
                     页面含 外部/agent 名/分数/契约 截图 state-3-done-{1440,390}.png
状态 4 平台兜底完成   含「兜底」字样=true          截图 state-4-fallback-{1440,390}.png
等待态链接点一下 → http://127.0.0.1:5199/#/ai ｜MCP 接入 tab: 1
汇总：console.error 0  console.warn 0  pageerror 0  5xx 0  问题 0  → PASS
```

完整运行输出留档在 `states_run.txt`。`console.warn` 现在是单独一行——它的作用不是「噪音少一点好看」，
而是让「死链」「弃用 API」这类只发 warning 的问题没法藏在「0 error」后面。

`state-2b-claimed-tag.png` 是专门复核「已认领」角标的：`.bd-actions` 下的 `el-tag` 文本为 `["已认领"]`，
认领块文案为 `tag-check 已接管这条素材，租约剩余 29 分钟…`。

### 7.3 页面级检查（`result.json`）

```
manifest: HTTP 200 tool_count=19 groups=platform,breakdown
渲染分组: 平台能力 14 / 爆款拆解（外部 Agent 执行） 5 / 规则资源 3
渲染条目: 工具 19 + 资源 3 = 22   （与 manifest.tool_count 一致）
执行器说明: 外部 Agent 素材会排队等 Agent 认领。认领后 30 分钟内没回传就算失联，可被接管；
            连续 5 次无人回传后由平台兜底补跑一次。
提示词用 manifest 的 tool_count（可见工具数 = 19）: true   ← 不是写死 14
390px: scrollWidth=390 clientWidth=390 溢出=false（AI 接入 / 系统设置 / 素材拆解抽屉，三处）
结论: PASS
```

「可见工具数」读的是 `/api/agent/manifest` 的实时值而不是写死的数字，这条单独验是因为写死数字会在
下次增删工具时静默说谎——提示词说得头头是道，agent 照着做却发现工具根本不存在。

## 八、现场清理

临时环境与开发库隔离：独立数据库 `accept_bd_mcp`、独立后端 `127.0.0.1:9188`、独立 worker、
独立 vite `127.0.0.1:5199`。收工清理：

- 停 uvicorn(9188) / worker / vite(5199)
- 删数据库 `accept_bd_mcp`
- 删 `/tmp/xsai-accept`（含料包、Key、加密密钥、截图源）

`shots/` 下 22 张截图、各 `*.txt` / `*.json` / `*.log` 原始输出，以及五个验收脚本
（`seed.py`、`seed_model.py`、`agent_drive.py`、`ui_check.cjs`、`ui_states.cjs`）都已复制进本目录，
是本次验收的唯一留档。脚本是留档的一部分：没有它们，「这些数字是怎么跑出来的」就无从复核。

## 九、本次没验到的（不粉饰）

1. **后端 422 契约路径无法从 MCP 侧触发**：工具声明 `report: dict`，客户端在参数序列化阶段就挡下了，
   走不到后端。该路径目前只有 HTTP 直调能覆盖，本次未单独取证。
2. **多 agent 并发抢占同一素材**：本次是串行单 agent。`claim` 在同 agent 租约内幂等有单测覆盖，
   跨 agent 并发只依赖数据库唯一约束，未做真并发压测。
3. **长料包截断**（`transcript_limit` 触发 `truncated` 标记）本次素材转录较短，未触发截断分支。
4. **两处验收脚本自身的盲区（已修，但值得记）**：一是「已认领」角标选择器写成 `.ui-badge` 而实际是
   `el-tag`，曾把存在的角标数成 0；二是只统计 `console.error` 放过了路由死链。两处都不是产品缺陷，
   是「验收脚本假装通过」——这类失败比产品 bug 更危险，所以修完都在脚本里留了注释说明为什么这样写。
