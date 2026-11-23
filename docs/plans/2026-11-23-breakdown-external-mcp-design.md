# 爆款拆解外移：MCP 服务端契约设计

> 日期：2026-11-23
> 项目：`platform-api/`（分支 `main`，基线 `6c1926e`）
> 关联：`docs/known-issues.md`、`platform-api/docs/mcp-integration.md`、`2026-11-03-breakdown-quality-and-model-capabilities.md`
> 状态：P0–P6 已实施并验收（证据见 `docs/plans/evidence/2026-11-23-breakdown-external-mcp/report.md`）

## 1. 结论先行

爆款拆解不再由平台自己调 `text_analysis` 模型，改由**外部 agent 经 MCP 取料 → 分析 → 回传**。平台在内侧负责三件事：**给全输入**、**给全规则**、**校验结果并落库**。平台内部原有链路保留为可开关兜底，不删除。

三条边界必须先划清，否则这次改造会变成「把麻烦挪个位置」：

1. **视频理解不外移。** 它需要原生视频输入能力，外部 agent 拿不到素材文件，外移等于把前置条件变成无法满足。因此链路变成：`平台：采集 → 转录 → 视频理解` + `外部：拆解`。
2. **数字不在外部算。** `data_context`（中位数、倍数、互动率、分位）由平台确定性计算后作为**输入**下发，外部只准引用。这是全链路红线，不是建议。
3. **规则必须随料包一起下发，不能靠文档口头约定。** 现在的规则分布在 `breakdown_settings.py` 的提示词、`hook_criteria.py` 的判据表、`evidence_class.py` 的证据路由、`breakdown.py` 的截断/置信度约定里，外部拿不到就等于让模型即兴发挥。

## 2. 现状：要交出去的东西（已核对代码）

### 2.1 输入（`app/services/breakdown_service.py:310` `_assemble_payload`）

| 类别 | 字段 | 产出位置 | 能否外移 |
|---|---|---|---|
| 元数据 | platform / title / author / duration_sec / published_at | `ContentItem` (`models.py:265`) | 只读下发 |
| **确定性数字** | play、like、comment、favorite、share、median_play、median_like、play_vs_median、like_vs_median、engagement_rate、percentile | `_data_context` (`:107-152`) | **平台算，外部只引用** |
| 转录 | 带 `[m:ss-m:ss]` 的分段；无分段时退回 `full_text`；上限 `breakdown_transcript_limit`（默认 24000 字符） | `_transcript_text` (`:197-216`) | 下发 |
| 视频理解 L3 | summary / dimensions / timeline / category / confidence / low_confidence / evidence_class / chunk_count | `_understanding` (`:219-238`) | 下发（平台先跑完） |
| 视听信号 | moments：start/end/drivers/score，ffmpeg 实测 | `VideoUnderstanding.moments` (`models.py:644`) | 下发 |
| 评论 | Top-30 按赞，渲染为 `昵称（N赞）：正文` | `_comment_digest` (`:158-182`) | 下发 |
| 爆点判据 | `[{id,name,ask}]`，按影响力排序，可在线改 | `core/hook_criteria.py` | **规则，必须下发** |
| 证据路由 | words / reaction / visual + 对应话术 | `core/evidence_class.py` | **规则，必须下发** |
| 自定义提示词 | `breakdown_prompt`（设置页可改） | `core/breakdown_settings.py:47` | **规则，必须下发** |

### 2.2 隐性规则（不写进契约，外部必然跑歪）

逐条来自代码，不是我的推测：

| # | 规则 | 出处 |
|---|---|---|
| R1 | 数字**只引用、不重算**，更不许杜撰 | `DEFAULT_BREAKDOWN_PROMPT` 硬性要求第 2 条 |
| R2 | 材料缺失的字段一律 `null`/空数组，禁止编造看不到的细节 | 同上第 1 条 |
| R3 | 只输出 JSON，不要 Markdown 代码块 | 同上第 3 条 |
| R4 | 转录被截断时**必须显式告知**，否则模型把「没内容了」当「视频结束了」，仍自信填 structure/cta | `modules/breakdown.py:120-127` |
| R5 | L3 `confidence < 0.6` 时画面结论必须标注不确定，不能当事实 | `modules/breakdown.py:130-141` |
| R6 | 画面类素材「话少」**不代表没内容**，不许把结构字段填空 | `evidence_guidance()` visual 分支 |
| R7 | `hook_matches` 每条必须带 `criterion` + `evidence`，缺证据的命中直接丢弃；最多 12 条 | `_hook_matches` (`:375-401`) |
| R8 | `score` 收敛到 0-100，非法值记 0 | `_clamp_score` (`:348-358`) |
| R9 | 非 JSON 时让模型原地改写（`temperature=0`，喂回严格 schema），两轮都计入用量 | `_repair_json` (`:340-410`) |

R9 在外移后**没有等价物**：外部 agent 不守格式时平台无法代它重写，只能退回明确错误让它自己改。这一点必须在契约里说清。

### 2.3 会被打断的耦合

| 位置 | 现在的作用 | 外移后 |
|---|---|---|
| `workers/handlers.py:661` `handle_breakdown` | 跑 `run_breakdown`，捕获 `BreakdownInputError`/`ModelConfigError` 不重试 | 外部模式下不再入队 |
| `services/auto_breakdown.py:57` `enqueue_auto_breakdown` | 命中爆款阀门后自动入队 `breakdown` | 改为建 `pending` 行 + 等外部认领 |
| `services/workflow_engine.py:149` `_result_exists` | `status==done` 才算完成 | 不变（外部回传后同样是 done） |
| `services/run_reconciler.py:125` | 清理 breakdown 活动任务 | 需识别 claim 过期 |
| `Assets.vue:454-480` | 「生成爆款拆解」按钮 + 报告渲染 | 需新增「等待外部处理 / 已被 X 接管」 |
| `Pipeline.vue:217` | 步骤名 | 不变 |
| `Settings.vue:348-401` | 拆解设置（含 auto_breakdown 开关） | 新增执行器选择 |

**最大的行为变化**：拆解从「平台一定会跑完」变成「等外部来人做」。`pending/doing` 两个状态再也表达不了真实情况，且不再有自动重试。这是本次改造真正的成本所在。

## 3. 目标契约

### 3.1 料包（`GET /api/agent/breakdown/{asset_id}/packet`）

```jsonc
{
  "contract_version": "ext-v1",
  "asset_id": 123,
  "content": {
    "platform": "douyin", "title": "...", "author": "...", "author_id": "...",
    "url": "...", "duration_sec": 61, "published_at": "...", "category": "knowledge"
  },
  "metrics": {
    "play": 123456, "like": 8000, "comment": 320, "favorite": 900, "share": 210,
    "median_play": 20000, "median_like": 1500,
    "play_vs_median": 6.17, "like_vs_median": 5.33,
    "engagement_rate": 0.0764, "percentile": 0.98,
    "peer_sample_size": 42
  },
  "transcript": {
    "language": "zh", "segments": [{"start": 0.0, "end": 3.2, "text": "..."}],
    "truncated": true, "original_chars": 41000, "provided_chars": 24000
  },
  "understanding": {
    "summary": "...", "dimensions": {}, "timeline": [], "category": "knowledge",
    "confidence": 0.82, "low_confidence": false,
    "evidence_class": "words", "chunk_count": 1
  },
  "signals": { "moments": [{"start": 12, "end": 19, "drivers": {"loudness": 1}, "score": 0.77}] },
  "comments": [{"nickname": "张三", "like_count": 520, "content": "..."}],
  "rules": {
    "output_schema": { /* 见 3.3，单一真相生成 */ },
    "hook_criteria": [{"id": "hook", "name": "钩子时刻", "ask": "..."}],
    "evidence_class": "words",
    "evidence_guidance": "...",
    "hard_rules": ["R1", "R2", "R3", "R4", "R7"],
    "system_prompt": "..."
  },
  "existing_report": {"status": "done", "score": 88, "created_at": "..."}
}
```

要点：

- `transcript.truncated` + `original_chars/provided_chars` 把 R4 从「提示词里嘱咐」变成**结构化事实**，外部无需猜测。
- `metrics.peer_sample_size` 暴露中位数分母，否则外部无法解释「倍数」可信度。
- `rules` 内联而非让 agent 另取：一次调用拿全，避免 agent 漏读规则。
- `existing_report` 让 agent 知道这是重做还是首做。
- 支持 `?max_chars=` 覆盖截断上限；超出时 `truncated=true` 并给出真实原长。

### 3.2 队列与认领

不用 `viral_breakdown.status` 承载「已认领」——那会把 `pending/doing/done/error` 的状态机和外部租约搅在一起，`workflow_engine` / `run_reconciler` / UI 全部要跟着改。改用**独立认领表**：

```
breakdown_claim(
  asset_id UNIQUE FK->media_asset,
  agent_name, lease_token, claimed_at, lease_until, attempts
)
```

- `GET /api/agent/breakdown/pending?limit=10` — 未认领或租约已过期且可重试
- `POST /api/agent/breakdown/{asset_id}/claim` — 建/续租约，返回 `lease_token` + 完整料包；默认租约 30 分钟
- `POST /api/agent/breakdown/{asset_id}/report` — 必须带 `lease_token`，校验后落库并释放租约
- `POST /api/agent/breakdown/{asset_id}/release` — 主动放弃
- 回收：租约过期 → 可再次被认领，`attempts+1`；超过 `breakdown_max_attempts`（默认 3）→ `viral_breakdown.status='error'` 且 `error='外部认领超时，无人回传'`，**必须在 UI 可见**，不能静默卡在 pending。

用 `lease_token` 而不是只凭 `asset_id`，是为了防止 A 的料包过期后 B 回来后覆盖。回传时 token 不匹配 → `409`。

### 3.3 输出结构与校验（单一真相）

现状是**两份手写副本**：`DEFAULT_BREAKDOWN_PROMPT` 里的 JSON 字面量（`breakdown_settings.py:47-70`）和 `_REPAIR_SCHEMA`（`modules/breakdown.py:340-365`）。外移会变成第三份。**先收敛再外移**：

新建 `app/core/breakdown_contract.py`：

```
BREAKDOWN_CONTRACT_VERSION = "ext-v1"
OUTPUT_SCHEMA: dict            # 唯一真相：字段名 + 类型 + 说明
HARD_RULES: list[str]          # R1-R3、R7 的可下发文本
def render_prompt_schema() -> str      # 给内部提示词用
def render_repair_schema() -> str      # 给修复轮用
def render_agent_resource() -> str     # 给 MCP resource / 文档用
def validate_report(raw, *, criteria) -> tuple[dict, list[str]]
```

`validate_report` 把现有三个函数下沉复用：`_clamp_score`（`:348`）、`_hook_matches`（`:375`）、`_sections`（`:361`）。内部路径与回传路径**必须走同一个函数**，否则两条路径会各自漂移。

相对于现状，校验要**收紧一处**：`hook_matches.criterion` 必须是当前 `hook_criteria` 里的 id。现在内部只校验非空字符串，外部更容易编造不存在的判据 id。

校验失败返回 `422` + **逐条**错误（哪一项、期望什么、实际什么），而不是一句「格式错误」——外部 agent 只能看这个来改。

### 3.4 MCP 表面

`mcp_server/server.py` 保持「薄封装 + 全部转发到 HTTP」的现有原则（文件头已写明「改一边必须改另一边，有测试守着」）。新增 5 个工具：

| 工具 | scope | 用途 |
|---|---|---|
| `list_pending_breakdowns(limit)` | read | 有哪些素材等着拆 |
| `get_breakdown_packet(asset_id, max_chars)` | read | 不认领先看料 |
| `claim_breakdown(asset_id)` | breakdown | 认领 + 拿料 + 租约 |
| `submit_breakdown_report(asset_id, lease_token, report)` | breakdown | 回传 |
| `release_breakdown(asset_id, lease_token)` | breakdown | 放弃 |

规则额外做成 MCP **resource**（不占工具定义上下文）：`breakdown://contract`、`breakdown://rules/hook-criteria`、`breakdown://packet/{asset_id}`（全文料包，供料包过大时 agent 直接读文件而不是塞进上下文）。

新增 scope `breakdown`：能让只读 Key 拿料，但写不了报告。

## 4. 执行器开关与兜底

| 设置键 | 默认 | 含义 |
|---|---|---|
| `breakdown_executor` | `external` | `internal` / `external` |
| `breakdown_internal_fallback` | `true` | 外部租约打满仍无人回传时，平台自己跑一次 |
| `breakdown_claim_lease_min` | `30` | 租约时长 |
| `breakdown_max_attempts` | `3` | 认领重试上限 |

- `internal`：完全等价现在的行为，`enqueue_auto_breakdown` 照旧入队 `breakdown` job。
- `external`：入队改为建 `pending` 行，不入 job。`handle_breakdown` 不做任何事（防止手动触发时意外跑内部模型）。
- `breakdown_internal_fallback=true` 时，由回收 job 在 `attempts` 用尽后入队一次内部 `breakdown` job，并在 `routing.external = {"fallback": true}` 留痕，报告页显示「外部无人回传，本报告由平台兜底生成」。

默认值取 `external` 符合本次改造目的；`internal_fallback` 默认开，避免外部 agent 不在线时平台彻底没有报告。这是**可回退的默认**，不是单向切换。

## 5. 实施阶段

### P0 · 契约单一真相（无行为变化）
- 新建 `app/core/breakdown_contract.py`；`DEFAULT_BREAKDOWN_PROMPT` 与 `_REPAIR_SCHEMA` 改由它生成
- **通过标准**：`tests/test_breakdown_contract.py` 证明三处渲染同源；现有 `test_breakdown_criteria.py` / `test_breakdown_service.py` 全绿
- **停止条件**：任何现有拆解测试变红 → 停，不允许「顺手改期望值」

### P1 · 校验下沉
- `_clamp_score` / `_hook_matches` / `_sections` 移入 contract，内部路径改为调用
- 收紧 `criterion` 必须在当前判据表内
- **通过标准**：同一份输入经内部路径与回传路径得到**逐字节相同**的归一化结果；不存在的 criterion id 被丢弃并记入错误列表

### P2 · HTTP 接口
- 新建 `app/api/agent_breakdown.py`（`/api/agent/*`，不复用 `/api/skills` 前缀以免与 Agent Skills 概念撞名）
- 认领表 + 迁移 `0035_breakdown_claim.py`；`viral_breakdown` 增 `produced_by` / `contract_version`
- 沿用 `require_scope`、`ApiCallLog`、限流
- **通过标准**：scope 越权 403、无 lease 回传 409、重复认领返回同一租约、过期租约可被接管

### P3 · MCP 表面
- 5 个工具 + 3 个 resource；`--self-check` 覆盖新工具
- `AiAccess.vue` 的工具清单改为**从 `/api/agent/manifest` 读取**，删掉 `:381-396` 的手写数组和提示词里写死的「14 个工具」
- **通过标准**：`tests/test_skills_surface.py` 扩展后不 skip；真实临时后端 self-check 列出 19 个工具

### P4 · 执行器开关与回收
- 4 个设置键进 `breakdown_settings.py`；`auto_breakdown` / `handle_breakdown` 按开关分流
- 租约回收逻辑；`run_reconciler` 识别过期认领
- **通过标准**：`internal` 模式下现有 `test_breakdown_api.py` 全绿；`external` 模式下入队不产生 job；租约过期 N 次后状态变为可见的 error

### P5 · 前端状态
- `Assets.vue` 拆解页签：`等待外部 Agent 处理` / `已被 <agent> 接管，剩余 N 分钟` / `外部无人回传（已兜底）`，按钮在已认领时禁用并说明原因
- `Settings.vue` 新增执行器选择 + 兜底开关，文案写明「改为外部后，平台不再自动产出拆解报告」
- **通过标准**：真实 Chromium 覆盖三种状态，无 console/pageerror/5xx，390px 无横向溢出

### P6 · 验收
- 契约测试 + 全量回归
- 真实 API Key + 临时后端跑 `--self-check`
- **真实 agent 跑通一条素材全流程**：claim → packet → submit → `status=done`，报告页显示 `produced_by="external:<agent>"`
- 切回 `internal` 证明兜底路径仍可用
- 证据落 `docs/plans/evidence/2026-11-23-breakdown-external-mcp/`

## 6. 风险与对策

| 风险 | 后果 | 对策 |
|---|---|---|
| 料包把 24k 字符转录塞进 agent 上下文 | 上下文爆掉，分析质量反而下降 | `max_chars` 参数 + `truncated` 结构化标记；大料包走 resource 让 agent 读文件；默认上限维持 24000 不放大 |
| 外部不守 JSON 格式 | 没有修复轮，直接失败 | `validate_report` 返回逐条错误便于自纠；记录尝试次数；超过阈值可切兜底 |
| 外部 agent 认领后失联 | 素材永久卡住 | 租约 + 强制可见的 error 状态，不允许静默 pending |
| 两套执行路径语义漂移 | 同一素材内部/外部结论不可比 | P0/P1 强制同源 + 同一 `validate_report`；`contract_version` 落库，报告页可追溯 |
| 有人把「外移」理解成视频理解也能外移 | 前置条件缺失，链路断 | 本文档 §1 第 1 条为准；`run_breakdown` 的前置校验（转录 + L3 done）在外部路径**同样生效** |

## 7. 明确不做

- 不把转录、视频理解、采集外移
- 不开放任意路径 / 任意 URL / 任意 shell 给 MCP（沿用 `api/skills.py` 头部声明的安全边界）
- 不让外部回传覆盖 `data_context` 里的任何数字
- 不做多版本报告并存与对比（一条素材一份报告，重做即覆盖）
- 不改 `data_context` 的中位数/分位算法
