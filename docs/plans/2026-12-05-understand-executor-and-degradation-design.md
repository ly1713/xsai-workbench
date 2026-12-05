# 视频理解执行器与优雅降级：架构设计

> **状态**：设计稿（2026-12-05）。**P0–P6 已实施**（分支 `feat/understand-executor`，
> 提交 `f055b6b`…`c17706d`），本机全量回归 1664 passed / 2 skipped、真实 Chromium
> 验收 18 项全过（`docs/plans/evidence/2026-12-05-understand-executor-ui/`）。
> **P7（NAS 真实数据验收）未执行**，因此总账 `EXEC-11` 保持 `[ ]`。
> **触发**：NAS 上 `understand_video` 失败任务堆积（2026-12-05 实测 **292** 条）。
> 用户要求：「没配置的时候这个功能就不运行，或者用户自己想通过 MCP 去完成也可以」，
> 并且「必须先有完整架构设计，不要出现代码冲突」。
> **同类先例**：[`2026-11-23-breakdown-external-mcp-design.md`](2026-11-23-breakdown-external-mcp-design.md)
> （拆解外移）。本设计**刻意复用**它的形状，不另造一套。

---

## 1. 结论先行

三句话：

1. **「没配置就不跑」不能靠运行时失败来表达。** 现在的做法是照常入队 → worker 抛
   `ModelConfigError` → 落成一条失败任务 + 一条告警。于是「用户还没配置」这件**正常状态**
   被记成了故障。正确的位置是**入队前**的闸门：不建 job、不写失败行，只把这一步标成
   `skipped` 并附一句人话原因。
2. **「谁来做视频理解」必须和「拆解谁来做」用同一个形状**：一个 `system_setting` 开关 +
   一个 `*_dispatch.py` 单一判定点 + 租约表 + 外部 HTTP/MCP 通道 + 回收兜底。
   不要发明第二种机制。
3. **收口的位置只有一个：`workflow_engine._queue_ready_steps()`。** 它是全库唯一把
   `ready` 变成 `queued` 的地方，五个入队入口（自动门控、下载完成、手动理解、重新判类、
   拆解前置）全部经过它。闸门放在这里，新增入口**不可能**绕过。

**必须如实说清的边界（2026-12-05 在 NAS 实测修正）**：那 292 条失败**不是一个病**，是三个：

| 失败原因（`job_queue.error`） | 条数 | 性质 | 本设计能治 |
|---|---|---|---|
| 封面判类没有配置可用模型 | 158 | 缺配置（且是**第二个**槽位，见 §7.1） | ✅ 跳过，不再产生失败 |
| 未配置大模型 Base URL（在系统设置里填） | 119 | 缺配置（最早期的历史遗留） | ✅ 同上 |
| 视频理解调用失败，且没有可用备用模型 | 15 | **已配置，上游不通** | ❌ 见 §9 熔断 |

前两类共 277 条（95%）。时序上「缺配置」那一类在 **2026-12-02 之后已经不再新增**
（`cover_classify` 槽位现为模型 4）——但这只是当前这台机器的状态：缺配置**仍然会**在任何
新装实例、任何删掉槽位的实例上原样复现，所以闸门该做。第三类**每天都在发生**（近 6 天
每天约 9 条），其 `model_call_attempt` 错误 100% 是
`上游 HTTP 502：... 120-second Proxy Read Timeout`（38 条）+ 网关 502 HTML（6 条）。
它属于「配了模型但上游 120 秒不返回」，跳过闸门对它无效，必须靠熔断（§9）。
**把这两件事混成一件，就是又写一个只说一半的结论。**

---

## 2. 现状核对（行号是 2026-12-05 快照，以函数名为准）

### 2.1 五个入队入口，目前各自为政

| # | 入口 | 代码位置 | 现状 |
|---|---|---|---|
| 1 | 热度门控自动入队 | `app/services/process_gate.py:274` | `register_workflow(db, asset.id, ["understand_video"])` |
| 2 | 下载完成后自动加工 | `app/services/auto_breakdown.py:93` | `register_workflow(db, asset.id, steps)` |
| 3 | 手动「视频理解」 | `app/api/assets.py:1069` | `register_workflow(..., force=["understand_video"])` |
| 4 | 手动「重新判类」 | `app/api/assets.py:1106` | 同上 |
| 5 | 拆解前置补齐 | `app/services/breakdown_dispatch.py:98` | `register_workflow(db, asset_id, ["understand_video"])` |

五个入口都**不判断「有没有可用模型」**。这是 277 条缺配置失败的结构性原因：配置状态只在
worker 里、只在调用那一刻才被检查。

### 2.2 失败是怎么变成 292 条的

```
每次同步（约 6h）→ process_gate 判定 advanced → 入队 understand_video
  → handle_understand_video → run_understand → ModelAccessService
    → 无可指派模型 → ModelConfigError
    → handlers.py:657 转成 NonRetryableJobError（不重试，但仍然是一条 error job）
  → 每次同步每素材再来一条，直到用户去配置为止
```

`NonRetryableJobError` 只保证**不重试三次**，没有保证**不产生失败**。素材产品侧「配置缺失」
这一正常态，被写成了运维故障。

另一条支路是同一个病的变体：`run_understand` 除了主链路 `video_understanding`，还有一步
`cover_classify`（`understand_service.py:848`，受 `classify_enabled` 控制，**默认开启**）。
两个槽位任一为空，任务一样失败 —— 158 条「封面判类没有配置可用模型」就是这么来的。
这一点直接决定 `decide()` 必须检查**两个**槽位，而不是一个（见 §7.1）。

### 2.3 已有的、必须复用的三块基石（不要重写）

| 基石 | 位置 | 复用方式 |
|---|---|---|
| 执行器开关 + 读取侧兜底 | `app/core/breakdown_settings.py:85-91` | 复制形状为 `understand_*` 键 |
| 单一判定点 | `app/services/breakdown_dispatch.py` | 新建 `understand_dispatch.py`，**同样只有一个决定处** |
| 认领租约算法 | `app/services/breakdown_claim.py:71-215` | 抽成共用的 `claim_lease.py`（见 §6） |

### 2.4 已有的、必须承认的边界

- `VideoUnderstanding` **没有** `produced_by` / `contract_version`（`ViralBreakdown` 有，
  见 `alembic/versions/0035_breakdown_claim.py`）。外部回传的结论与内部跑出来的结论
  将来无法区分，必须补。
- 外部 agent **拿不到视频文件**：`GET /api/assets/{id}/media` 是 admin-only
  （`app/api/assets.py:514`），`/api/skills` 与 `/api/agent` 都没有镜像它。
  视频理解必须看视频，这是外部通道的硬前提（§7.3）。
- `pipeline_step` 有 `skipped` 状态且前端**已认识**（`Assets.vue:886` → 「已跳过」），
  但后端从未产生过这个状态。也就是说「跳过」的表达形式已经存在，只是没人用过。
- `understand_status` 的取值现在只有 `""/pending/doing/done/error`；前端
  `procStatusText`（`Assets.vue:875`）不认识新值 → 需要 UI 改动（见 §10）。

---

## 3. 非目标

- **不改**`breakdown` 的任何对外行为。拆解的执行器开关、租约、MCP 工具保持逐字节一致；
  唯一允许的变化是它内部的租约算法改为调用共用实现，且必须由它现有的测试证明行为不变。
- **不改**转录 / 分析（`transcribe` / `analyze`）的降级语义，本次只做 `understand_video`。
- **不做**「没配置也自动装模型」这类隐式动作。
- **不做**外部 agent 的上传/推流协议（只做「给它一个能下载的地址」）。
- **不重打版本、不发布**。

---

## 4. 核心概念：三种「不做」

必须把三件常被混为一谈的事拆开，否则文案和状态一定继续糊在一起：

| 概念 | 谁决定 | 落地表现 |
|---|---|---|
| **跳过**（skipped） | 平台自动判定：没有可用模型 / 用户关掉了 | 步骤 `skipped` + 原因码；**不建 job**；素材 `understand_status="skipped"` |
| **外派**（external） | 用户显式选 `understand_executor=external` | 步骤 `external`（等外部）；建一条待认领记录；**不跑模型** |
| **失败**（error） | 配了模型、调了、没成功 | 步骤 `error` + 真实错误；现有行为不变 |

**优先级**：`off` 与「无可用模型」优先于 `external`。用户把执行器设成 external 但平台里
一个 agent 都没配，也应当照常外派（外派不需要平台有模型）。反过来，执行器 internal 且无
模型 → 跳过，不降级成外派（默默把活扔到没人接的地方，比不跑更糟）。

---

## 5. 数据模型

### 5.1 新迁移 `0037`（head 现为 `0036_sqlite_indexes.py`，`0037` 空闲）

```
video_understanding
  + produced_by        VARCHAR(64)  NOT NULL DEFAULT ''   # internal / external:<agent> / internal:fallback
  + contract_version   VARCHAR(32)  NOT NULL DEFAULT ''   # 空 = 本改造之前的结论

understanding_claim                                    # 与 breakdown_claim 同构
  id            PK
  asset_id      FK media_asset(id) ON DELETE CASCADE, UNIQUE
  agent_name    VARCHAR(120) NOT NULL DEFAULT ''
  lease_token   VARCHAR(64)  NOT NULL DEFAULT ''
  claimed_at    DATETIME     NOT NULL
  lease_until   DATETIME     NOT NULL
  attempts      INTEGER      NOT NULL DEFAULT 0
  created_at    DATETIME     NOT NULL

pipeline_step
  + skip_reason VARCHAR(64)  NOT NULL DEFAULT ''        # 只在 status=skipped 时非空
```

三条设计理由：

1. **`skip_reason` 独立成列，不塞进 `error`。** `error` 在前端读作「失败原因」，把「用户还没
   配置」写进去，会让跳过在 UI 上仍然是红色。分列才能让「跳过」用中性色。
2. **跳过不建 `VideoUnderstanding` 行。** 那 277 条缺配置错误行的存在本身就是噪声；跳过若也
   造行，只是把噪声换一种存法。跳过原因的统计走 `pipeline_step.skip_reason` 聚合。
3. **`understanding_claim` 不与 `breakdown_claim` 合表。** 合表要加 `work_type` 判别列并迁移
   存量数据，而两者「一素材一租约」的唯一约束语义完全相同、各自独立更安全（同一素材可能同时被
   外派拆解与外派理解，两个 agent 各持有各的租约）。**算法**共用（§6），**存储**分开。

### 5.2 设置键（`system_setting` KV，沿用 `breakdown_*` 的形状）

| 键 | 取值 | 默认 | 读侧兜底 |
|---|---|---|---|
| `understand_executor` | `internal` / `external` / `off` | `internal` | 非法值 → `internal` |
| `understand_internal_fallback` | bool | `false` | 非法 → `false` |
| `understand_claim_lease_min` | int | `30` | `<1` → 默认 |
| `understand_max_attempts` | int | `3` | `<1` → 默认 |

与拆解的两个刻意差异，都有理由：

- **默认 `internal`（拆解默认 `external`）**：拆解只需要转录文本，外派零成本；视频理解需要
  视频文件，外派要求外部能连回平台，不能默认把新用户的主要加工路径指到一个可能不通的地方。
- **兜底默认 `false`（拆解默认 `true`）**：拆解兜底只是花一次文本调用；视频理解兜底要再压一次
  视频（实测 18 分钟视频压到 15MB 要 313 秒），无人认领通常是「外部没接上」而不是「平台想兜」，
  默认兜底等于悄悄烧算力。用户要兜底就显式开。

`off` 是第三个值的意义：用户明确说「我不用这个功能」。它与「没配置」走同一条跳过路径，
但原因码不同（`executor_off` vs `not_configured`），因为两者给用户的下一步动作不一样。

---

## 6. 认领租约：抽成共用算法，不改拆解行为

`breakdown_claim.py` 里 200 行算法（幂等续租、`ClaimConflict`、`ClaimExhausted`、过期回收、
次数打满）对理解完全适用，逐行复制就是制造第二份真相。做法：

**新建 `app/services/claim_lease.py`**，只放纯算法，存储细节由调用方注入：

```python
class ClaimStore(Protocol):
    claim_cls: type          # BreakdownClaim / UnderstandingClaim
    def get(self, db, asset_id) -> Any | None: ...
    def new(self, asset_id: int) -> Any: ...
    def ensure_record(self, db, asset_id) -> Any: ...      # 待处理产物行（各自不同）
    def on_claimed(self, db, asset_id, name, lease_until) -> None: ...   # 状态机 + 事件
    def on_released(self, db, asset_id, reason) -> None: ...

def acquire(db, store, asset_id, *, agent_name, lease_min, max_attempts, now=None) -> tuple[Any, bool]
def verify(db, store, asset_id, lease_token, *, now=None) -> Any
def release(db, store, asset_id, lease_token, *, reason="", now=None) -> None
def expired(db, store, *, now=None) -> list[Any]
```

`breakdown_claim` 的四个公开函数（`claim_breakdown` / `verify_lease` / `release_claim` /
`reconcile_claims`）**签名不变**，内部改为调用 `claim_lease` + 一个 `_BREAKDOWN_STORE`。

**防回归的硬门槛**：这一阶段唯一的验收标准是拆解的既有测试全绿并且**行为逐字一致** ——
`tests/test_agent_breakdown_api.py`、`tests/test_breakdown_api.py`、
`tests/test_breakdown_service.py`、`tests/test_execution_plane.py`。任何一条需要改断言，
都说明抽象漏了语义，回退到「先复制、再收敛」，不允许为了让测试过而放松断言。

---

## 7. 判定与执行

### 7.1 单一判定点：`app/services/understand_dispatch.py`

```python
EXECUTOR_INTERNAL, EXECUTOR_EXTERNAL, EXECUTOR_OFF = "internal", "external", "off"

RUN, SKIP, EXTERNAL = "run", "skip", "external"

# 视频理解实际要用的槽位：主链路 + 封面判类（默认开启）。
# 少了第二个，就会留下「主模型配了却因为封面判类没配而失败」这一类 —— NAS 上 158 条。
REQUIRED_SLOTS = ("video_understanding", "cover_classify")

@dataclass(frozen=True)
class Decision:
    kind: str          # RUN / SKIP / EXTERNAL
    reason: str = ""   # 稳定原因码，用户可见文案由前端映射
    slot: str = ""     # 缺的是哪个槽位，便于 UI 直接跳到对的分配处

def decide(db, asset_id: int) -> Decision:
    """唯一决定「这条素材的视频理解现在怎么办」的地方。

    顺序即优先级：
      1. executor == off                         -> SKIP(executor_off)
      2. executor == external                    -> EXTERNAL
      3. 两个必需槽位任一不可用                    -> SKIP(<setup stage>, slot=...)
      4. 熔断打开（§9，可选阶段）                  -> SKIP(breaker_open)
      5. 否则                                     -> RUN
    """
```

原因码与 `model_access_setup_state()` 的 stage **同名复用**（`no_provider` /
`provider_disabled` / `no_models` / `no_assignment` / `assignment_invalid`），
不另造一套词汇。判定模型可用性复用 `model_access_service._assignment_usable()`。

**为什么是 `REQUIRED_SLOTS` 而不是只看 `video_understanding`**：`run_understand` 是先判类
再理解（`understand_service.py:848` 起），判类走 `cover_classify`，且
`process_classify_enabled` 默认就是 `True`。只看主槽位会让「主模型已配」被判成 RUN，
然后在判类那一步失败 —— 正是那 158 条的实际形态，跳过闸门等于没装上。两个细节：

- `classify_enabled=false` 时 `cover_classify` 不参与，`decide()` 必须读该设置动态收缩
  `REQUIRED_SLOTS`，否则会误跳过一批本来能跑的任务；
- 外派（EXTERNAL）不需要平台侧槽位：外部 agent 自带判类与理解能力。这是「外派优先于
  缺口检查」的唯一理由，也是它排在顺序 2 而不是 3 之后的原因。

### 7.2 闸门装在 `_queue_ready_steps()`：为什么是这里

`workflow_engine._queue_ready_steps()`（`app/services/workflow_engine.py:244`）是**唯一**
把 `ready` 变成 `queued` 的函数，被 `register_workflow()` 与 `complete_step()` 两条路径调用，
因此覆盖：

- §2.1 的五个入口（全部经 `register_workflow`）；
- 未来任何新入口（只要它走工作流，就必然经过这里）；
- **前置完成后自动放行**这一路径（转录完成 → 理解变 `ready` → 再次经过这里）。这一条尤其关键：
  只在 `register_workflow` 入口处加判断，会漏掉「下载完成时没配置、后来配置好了但前置刚跑完」
  这类时序。

改法（约 20 行）：

```python
def _queue_ready_steps(db, run):
    rows = ...
    for row in rows:
        if row.status != StepState.READY.value:
            continue
        if row.step == "understand_video":
            # 延迟 import：understand_dispatch 会 import 本模块，顶层会成环。
            from app.services.understand_dispatch import EXTERNAL, SKIP, decide
            decision = decide(db, run.asset_id)
            if decision.kind == SKIP:
                _mark_step_skipped(db, row, decision.reason)   # 不建 job
                continue
            if decision.kind == EXTERNAL:
                row.status = StepState.EXTERNAL.value          # 不建 job，等外部
                row.skip_reason = ""
                row.error = ""
                continue
        ... 原有入队逻辑 ...
    # 跳过/外派之后要重算下游：被跳过的前置不能把下游永远留在 waiting
    _refresh_waiting_states(db, run)
```

`_mark_step_skipped()` 是新增的小函数：置 `SKIPPED` + `skip_reason`，`job_id=None`，
不写 `error`。**`register_workflow` 签名不动**（1300+ 测试依赖它）。

**一处必须先说清的冲突**：`_refresh_waiting_states()`（`workflow_engine.py:202-220`）只对
五个已知终态/在途态 `continue`，**其余状态一律重算**成 `ready` 或 `waiting_prerequisite`。
新增的 `StepState.EXTERNAL` 若不加进这个跳过名单，每次刷新都会把「等外部」打回「待入队」
——表现为外派素材在列表里反复闪、且每次刷新都重新触发一次判定。因此：

- `_refresh_waiting_states` 的跳过名单**必须**加入 `EXTERNAL`（本设计唯一的「新增状态」代价）；
- `active_understand_reservations()`（`workflow_engine.py:499-508`）也必须加入 `EXTERNAL`，
  否则同一素材会被重复外派/重复预留。

### 7.3 跳过必须沿 DAG 向下传播（最容易埋雷的一处）

`breakdown` 的硬前置是「转录 + 视频理解都 `done`」（`breakdown_packet.build_packet:219`
直接拒绝没有 L3 的素材）。所以：

- 若理解被跳过，拆解**不可能**执行（材料不全）；
- 若拆解的步骤停在 `waiting_prerequisite`，这条素材会永远显示「等待前置」，run 永不结束
  —— 这正是用户抱怨的「卡住」。

因此 `_refresh_waiting_states` 增加一条通用规则：**任一依赖为 `skipped` → 本步骤也 `skipped`，
原因码带前缀 `blocked_by:<前置步骤>`**。这条规则本身对所有步骤成立（跳过的前置不可能满足
下游），且只影响「本来就已经在跳过语义里」的 run。

配套：`_refresh_run_status` 已把 `{done, skipped}` 视为完成（`workflow_engine.py:230`），
所以整条 run 会正常收尾，不需要改运行状态机。

### 7.4 `external` 这一段沿用拆解已验证的形状

拆解外派的落地方式不是「不发 job」，而是「**发 job，但 handler 立刻短路**
不跑模型」（`handlers.py` 的 `handle_breakdown`）。视频理解采用同一形状，理由是不必让
`workflow_engine` 认识一套新的调度语义：

```python
async def handle_understand_video(db, payload, job=None):
    from app.services.understand_dispatch import EXTERNAL, decide
    decision = decide(db, payload["asset_id"])
    if decision.kind == EXTERNAL:
        prepare_external(db, payload["asset_id"])   # 建/刷新待认领行，不调模型
        db.commit()
        return
    ... 原有内部链路 ...
```

同时保留执行器在「入队后、执行前」被改过的兼容：handler 里重新 `decide()`，
即拆解那句注释的同一策略（「用户以为交给了外部，平台却偷偷花了一次大模型钱」）。

**但外派这一段与拆解有一处必须不同，理由是实测过的**：AI 时间窗的闸门不在 handler 里，
在 `queue.claim()`（`app/core/queue.py:145-160`）—— 当 `is_ai_allowed()` 为假时，
`understand_video` 作为 `AI_JOB_TYPES` 成员**根本不会被领取**，handler 也就永远不会被调用。
拆解的外派 job 同样受这条约束（今天靠 `PLATFORM` 默认全天开放才没暴露）。结果是：
用户把执行器设成 external、又把 AI 时间窗设成夜间，那么一条外派任务会一直躺在队列里
等到时间窗打开才「短路」，而外部 agent 明明随时可以接活 —— 这是纯粹的、无意义的延迟，
且用户看到的是「排队中」，理由完全指不到时间窗。

因此本设计的结论是：**外派在 `_queue_ready_steps` 处就落成 `EXTERNAL` 状态、不建 job**
（即 §7.2 那段代码），handler 里的 `decide()` 只作为「入队后被改过」的兜底，不作为外派主路径。
这与拆解的形状不同，需要在实现时于 `handle_breakdown` 旁写清差异原因，避免后来者
把两者「统一」回去。

### 7.5 用户配好模型之后如何恢复

被跳过的步骤是终态（`skipped`），必须有一条明确的复活路径，否则「先跳过、后配置」
永远修不回来。`register_workflow` 的既有分支里，显式请求的步骤做一次重开：

```python
if name in existing:
    if name in requested and existing[name].status == StepState.SKIPPED.value:
        existing[name].status = StepState.WAITING_PREREQUISITE.value
        existing[name].skip_reason = ""
        existing[name].job_id = None
    if name in requested:
        _merge_step_options(existing[name], name, options)
    continue
```

于是三条恢复路径都通：

- 自动门控再跑一次（`process_gate` 每批都会请求，`_RANK` 判档不会降级）；
- 用户点「视频理解」（`force=["understand_video"]`，本来就走 `_reset_for_force`）；
- 用户点「重新判类」。

**注意**：这条只对 `requested` 里的步骤生效，不会顺手复活别人请求的步骤。

### 7.6 `process_gate` 的一处连带修正

`process_gate.enqueue_process_jobs` 现在按 `"understand_video" in result.created_steps`
就把 `asset.understand_status = "pending"`（`:277-282`）。步骤被跳过时它仍然为真，
会把素材显示成「待处理」——又一次说了谎。改为看**是否真的排了 job**：

```python
if any(job for job in result.queued_jobs) and "understand_video" in result.created_steps:
    asset.understand_status = "pending"
```

`WorkflowRegistration` 增加一个带默认值的字段 `skipped: tuple[str, ...] = ()`（向后兼容），
让调用方能如实回报「跳过了，原因是 X」。

---

## 8. 外部通道（HTTP + MCP）

### 8.1 新增端点 `app/api/agent_understanding.py`（`prefix="/api/agent"`）

| 方法 | 路径 | scope | 说明 |
|---|---|---|---|
| GET | `/understanding/pending` | read | 待处理列表（未认领 / 租约过期 / 次数未用尽） |
| GET | `/understanding/{asset_id}/packet` | read | 料包（不认领） |
| POST | `/understanding/{asset_id}/claim` | understand | 认领：返回 `lease_token` + 料包 |
| POST | `/understanding/{asset_id}/report` | understand | 回传结论（422 逐条说明） |
| POST | `/understanding/{asset_id}/release` | understand | 放弃 |
| GET | `/understanding/{asset_id}/media` | understand | **签名下载地址**（§8.3） |
| GET | `/understanding/contract` | read | 契约自描述（版本 + 字段 + 硬规则） |

scope 新增 `understand`（`app/core/agent_manifest.py:289` 一带）：
`understand = "认领视频理解任务并回传结论"`。写作用域 `("understand", "operate", "admin")`，
与拆解的 `("breakdown", "operate", "admin")` 完全同构。**不复用 `breakdown` scope**：
让一把只该做拆解的 Key 顺带获得理解写权，是一次静默扩权。

### 8.2 料包内容与「内部看到的一致」

`app/services/understanding_packet.py::build_packet()`，字段与内部链路对齐：

```
contract_version, asset_id, content{title,url,platform,author,duration}, 
transcript{segments,text}, media{download_url,expires_at,size_hint}, 
dimensions[{key,name,ask}], taxonomy{...}, rules{output_schema,hard_rules,system_prompt,evidence_guidance},
existing_understanding, claim{agent_name,lease_until,attempts}
```

`dimensions` 与 `taxonomy` **必须**取自内部同一份来源（`get_taxonomy()` /
`process_settings`），不允许在这里写第二份清单。这是拆解那次最贵的教训：
提示词、修复轮 schema、对外契约三份产物各改一半（`breakdown_contract.py` 的注释明确记着）。

### 8.3 视频本体：签名下载，而不是把 admin 路由放开

外部 agent 必须拿到视频。三条硬约束：

1. 不能把 `GET /api/assets/{id}/media`（admin-only）改成公开；
2. 不能把 API Key 塞进 URL（会进日志、进代理缓存）；
3. 不能剥夺「只读 Key 只看料」的边界。

做法：`GET /understanding/{asset_id}/media`（需 `understand` scope）返回一个**短时签名 URL**：

```
GET /api/agent/media/{asset_id}?exp=<unix>&sig=<hmac>
sig = HMAC-SHA256(secret, f"{asset_id}:{key_id}:{exp}")
```

- 签名密钥复用 `data/secret.key`（`crypto` 已有加载路径），TTL 15 分钟；
- 该 URL 走**独立路由、只认签名不认会话**，但签名里绑死 `asset_id` 与 `key_id`，
  所以拿到 URL 也换不到别的素材；
- 响应支持 `Range`（复用 `_range_file_response`），大文件可断点续；
- 体积上限沿用 `process_video_max_mb`，超限直接 413 + 一句话说明，不静默截断。

诚实记录一条限制：外派要求外部能连回平台。走公网网关时这是成立的前提（已有 `mcp-gw` 链路），
纯内网部署且 agent 在外网时不可用 —— 文案要说清，而不是让 agent 在超时里猜。

### 8.4 MCP 工具（`mcp_server/server.py` + `app/core/agent_manifest.py`）

新增 5 个工具，与拆解那 5 个一一对应：

```
list_pending_understandings(limit)
get_understanding_packet(asset_id)
claim_understanding(asset_id, agent_name)
submit_understanding(asset_id, lease_token, understanding, model, usage)
release_understanding(asset_id, lease_token, reason)
```

远程写开关**不新增环境变量**。`mcp_server/server.py:222-242` 的 `_post(..., remote_ok="理由")`
就是既有机制：远程通道默认拦写，只有显式传 `remote_ok`（且必须写清爆炸半径）才放行。
拆解用的 `_BREAKDOWN_REMOTE_OK`（`server.py:722`）是这个机制的实例。理解通道照抄：

```python
_UNDERSTAND_REMOTE_OK = (
    "外部视频理解认领/回传属于 understand scope 的协议本体，不涉及账号登录态与采集任务"
)
```

也就是说：**新工具传 `remote_ok=_UNDERSTAND_REMOTE_OK`，不再加第三个总闸。**
真正的护栏仍是上游 Key 的 scope —— 与拆解那轮在 `mcp-oauth-gateway` 公网验收里实测的结论一致
（九个危险写端点全部 403，只剩该 scope 允许的两件事）。另加一条保险：`understand` scope 只挂在
本模块的五个端点上，不给它任何账号/Cookie/采集/删除类权限。

设计的幂等与并发语义**逐条照搬**拆解（同一 agent 租约内重复认领返回同一 token；
别人持有时 409 带剩余分钟；次数打满 409 且不再外放），因为这些语义已经在
`mcp-oauth-gateway` 的公网验收里被真实跑过。

### 8.5 回收（worker 循环）

`app/workers/runner.py` 已经在跑 `reconcile_claims(db)`。新增一行并列调用：

```python
from app.services.understanding_claim import reconcile_claims as reconcile_understand_claims
u = reconcile_understand_claims(db)
```

行为与拆解一致：租约过期 → 释放回待认领；次数用尽 → `internal_fallback` 为真则转
`internal:fallback` 跑一次，否则落**可见** `error`（不允许静默卡在「等外部」）。

---

## 9. 可选阶段：连续失败熔断（治那 15 条上游 502，且它还在每天新增）

不属于「没配置」这条需求，但它是**唯一仍在持续**的失败来源（近 6 天每天约 9 条，
`model_call_attempt` 里 44 次失败中 38 次是 `上游 HTTP 502：... 120-second Proxy Read Timeout`，
6 次是网关 502 HTML）。跳过闸门对它无效 —— 模型是配好的，是上游 120 秒不返回。
设计成 `decide()` 的第四个分支，不引入第二个机制：

- 新键：`understand_breaker_threshold`（默认 5）、`understand_breaker_cooldown_min`（默认 180）；
- 计数来源：`model_call_attempt` 里 `operation="understand_video"` 的**连续**失败（同一 `model_id`），
  遇到任一成功即清零；`error_class="config"`（缺配置）不计入 —— 那是 §7 的领域，不该
  叠加两次惩罚；
- 打开后 `decide()` 返回 `SKIP(breaker_open)`，不再产生任务，原因码带解冻时间；
- 冷却到期自动闭合，或用户在页面上点「立即重试」显式闭合。

**它解决的是什么、不解决什么**（不许含糊）：它止住「每天 9 条无意义失败 + 9 次 120 秒
上游等待」的血，不解决上游为什么 120 秒不返回（换模型 / 调网关超时 / 降视频体积，
属于配置侧决策，不在本设计范围）。**为什么算可选**：`decide()` 的分支位置已经留好，
加上去不需要动别的模块；但它会改变「配了模型但正在失败」时的入队节奏，需单独一轮 NAS
验收，不宜与主改动挤在一个版本。

---

## 10. 与既有机制的不冲突清单（逐项交代）

| 既有机制 | 会不会被影响 | 结论与理由 |
|---|---|---|
| `_queue_ready_steps`（所有入队的唯一出口） | **改** | 唯一收口点；只新增 `understand_video` 分支，其它步骤路径逐字不变 |
| `_refresh_waiting_states` | **改两处** | ①「依赖被跳过 → 自己跳过」；②跳过名单加入 `EXTERNAL`（否则新状态每次刷新被打回 `ready`，见 §7.2） |
| `_refresh_run_status` | 不改 | 已把 `{done, skipped}` 视为完成 |
| `register_workflow` 签名 | 不改 | 重开 `skipped` 的逻辑在既有 `if name in existing` 分支内 |
| `WorkflowRegistration` | 兼容扩展 | 新增带默认值字段 `skipped=()` |
| `run_reconciler.reconcile_runs` | 不改 | 它按 job 与 `ModelCallAttempt` 对账；跳过与外派都不产生 job，天然不在其管辖内 |
| `asset_state._IN_PROGRESS` | 不改 | `understand_status` 本来就不在该表；`skipped`/`external` 都不是「进行中」 |
| `asset_state.refresh_asset_after_step` | **改一行** | 它在 `failed=False` 时统一置 `done`。外派主路径不建 job，因此不会被它碰到；只有「入队后被改成外派」的兜底分支需要按 `decide()` 置 `external`，否则那次短路会被记成 `done`（没做过的理解被记成做过） |
| `analytics.py:305`（理解完成率） | 不改 | 它数 `== "done"`；跳过与外派**本就不该计入完成**，这正是想要的语义 |
| `process_gate` 在途预算 `_budget_counts` | 不改 | 它数 `queued/running` 的 `understand_video` job；跳过不建 job 因而**不占预算**（跳过不该吃掉高级档额度） |
| `active_understand_reservations` | **改** | 它认 `waiting_prerequisite/ready/queued/running`；`EXTERNAL` 必须加进去，否则同一素材会被重复外派、并重复占用高级档预算 |
| `ai_schedule` + `queue.claim()` 时间窗闸门 | 不改 | 闸门在**领取**时按 `AI_JOB_TYPES` 整类拦截（`queue.py:145-160`），外派若不建 job 则完全不受它影响 —— 这正是 §7.4 让外派不建 job 的主要理由。内部执行仍照旧受时间窗约束，行为不变 |
| `breakdown_dispatch` 外派前置（`:98`） | **改一行** | 它直接请求 `understand_video`；理解被跳过时拆解应同时被跳过而不是等一个永不到来的前置（由 §7.3 的传播规则自动覆盖，此处在注释中显式标注） |
| `breakdown_claim` | **重构但不改行为** | 改为调用 `claim_lease`，以既有测试为门槛（§6） |
| `mcp_server` 既有 43 个工具 | 不改 | 仅新增 5 个；`tool()` 装饰器的错误翻译自动覆盖新工具 |
| `PLATFORM_MCP_REMOTE_ALLOW_OPERATE` | 不改 | 新开关独立，避免理解外派与其它写操作被同一个总闸捆绑 |
| `docs/known-issues.md` | **必须更新** | 按维护规则 6，本缺陷登记为 `EXEC-11`（见 §12） |

### 10.1 三个必须避免的「看起来更简单」的错解

1. **在 `handle_understand_video` 里把 `ModelConfigError` 改成 `return`。**
   任务会被判成功、步骤 `done`、`understand_status=done` —— 没做过的理解被记成做过，
   比失败更糟。失败必须可见，跳过必须显式。
2. **只在 `process_gate` 前加判断。**
   手动入口与「前置完成后放行」两条路径照样会入队，用户点一下还是多一条同样的失败。
3. **把外派实现成「不发 job」。**
   那样 `workflow_engine` 必须认识一套新的调度语义，`active_run` / 下游放行 / 回收全部要改；
   拆解已经在「发 job + handler 短路」上跑过公网验收，没有理由分叉。

---

## 11. 实施阶段（每阶段可独立验收、可独立回退）

| 阶段 | 内容 | 验收门槛 |
|---|---|---|
| **P0** | `understand_dispatch.decide()` + 闸门接入 `_queue_ready_steps` + `skip_reason` 列（迁移 0037 的第一半）+ 跳过传播 + 重开逻辑 + `process_gate` 连带修正 | 无模型时点「视频理解」→ API 200、**0 个 job**、步骤 `skipped`、`skip_reason=no_assignment`；配好模型后同一个请求真的跑起来；全量 pytest 全绿 |
| **P1** | `claim_lease.py` 抽取，`breakdown_claim` 改为委托 | 拆解既有测试全绿且**无需修改任何断言** |
| **P2** | `understanding_claim.py` + `video_understanding` 两个溯源列 + `understanding_contract.py`（契约单一真相） | 单元测试覆盖：幂等续租、冲突 409、次数打满、过期回收、回传校验逐条原因 |
| **P3** | HTTP 通道（料包 / 认领 / 回传 / 释放）+ 签名 media + `understand` scope | 用真实 API Key 走完整条链；越权 Key 403；坏契约 422 带逐条原因；签名过期 403 |
| **P4** | handler 外派短路 + `StepState.EXTERNAL` + 回收接入 worker + 兜底 | 外派素材不产生 `ModelCallAttempt`（证明没偷偷烧模型）；worker 回收后状态可见 |
| **P5** | MCP 5 个工具 + manifest + `_UNDERSTAND_REMOTE_OK` | 真 MCP 客户端握手、工具清单、一次完整认领→回传；不带 `remote_ok` 的写工具在远程通道仍被拦 |
| **P6** | 前端：`understand_status` 新值 + 跳过原因 + 外派状态 + 执行器开关。**必须先调用 `frontend-design` skill** | 真实浏览器事件验收；跳过用中性色而非红色；无 console/pageerror/5xx |
| **P7** | NAS 验收（发布后按既有硬规则） | 真实数据上重复执行两次确认净变化为零 |

P0 单独就值得先落地：它是「没配置就不跑」的全部，且不碰任何外派语义，回退成本最低。
P1 与 P2 有先后依赖（P2 用 P1 的算法）；P3 依赖 P2；P4 依赖 P0+P2；P5 依赖 P3。

---

## 12. 验收标准

结构性（可断言，不靠肉眼）：

1. 两个必需槽位全空时，对一条已下载素材请求 `POST /assets/{id}/understand`：
   `200`、`pipeline/jobs` 中该素材 `understand_video` 任务数 **= 0**、
   `pipeline/assets/{id}` 里该步骤 `status="skipped"`、`skip_reason` 非空。
2. 同上素材请求 `GET /assets/{id}`：`understand_status="skipped"`，`error` 为空
   （跳过不是失败，不许污染共享错误位）。
3. **只配 `video_understanding`、不配 `cover_classify`** → 仍然 `SKIP`，且
   `reason`/`slot` 指向 `cover_classify`。这一条专门锁住那 158 条的真实形态：
   断言若只看主槽位，本条必须失败。
   `classify_enabled=false` 时同一状态下改为 `RUN`（证明收缩逻辑正确）。
4. 配好两个槽位后，同一请求真的入队并跑通（证明 §7.5 的重开有效）。
5. 理解被跳过的素材，其 `breakdown` 步骤**也是** `skipped` 且原因含 `blocked_by:understand_video`
   （证明 §7.3 的传播有效，不会永远「等待前置」）。
6. 跳过不占高级档预算：`_budget_counts` 在大量跳过时仍为 0。
7. `decide()` 的顺序可测：`executor=off` + 已配模型 → `SKIP(executor_off)`；
   `executor=external` + 无模型 → `EXTERNAL`（外派不需要平台有模型）。
8. 外派素材跑完后 `model_call_attempt` 中 `operation="understand_video"` 的行数 **不增加**。
9. 外部回传的行 `produced_by="external:<agent>"`、`contract_version` 非空；
   内部兜底的行 `produced_by="internal:fallback"`。
10. 拆解行为零变化：`breakdown_*` 相关测试全绿且断言未修改。

行为性（真机）：

11. 真实浏览器里「已跳过」标签为中性色、附原因与「去配置模型」入口，无红色告警。
12. NAS 上重复跑同一素材两次，`job_queue` / `media_asset` / `video_understanding` 行数与字段净变化为零。

**基线数据留档**：实施前后各取一次
`select error, count(*) from job_queue where job_type='understand_video' and status='error' group by 1`
（2026-12-05 基线：292 = 158 + 119 + 15），用「是否停止新增」而不是「总数是否下降」判定成功 ——
历史失败行不会因为修好而消失，拿总数下降当证据就是自欺。

---

## 13. 明确不做

- 不做「自动给用户装模型」。没配就是没配，跳过要说清原因，不能替用户做决定。
- 不做「跳过也建 `VideoUnderstanding` 行」。那是把噪声换个地方存。
- 不给拆解加第三种执行器值，不让理解与拆解共用 `breakdown` scope。
- 不把 `media` 端点改成公开，不用「把 Key 放进 URL」换实现简单。
- 不在本轮发布；发布需用户显式确认，并按既有硬规则在 NAS 上更新 + 验收 + 回归。

---

## 14. 总账登记

实施时在 `docs/known-issues.md` 新增：

```
### [ ] EXEC-11 · 「视频理解没配置」被记成任务失败，且无法交给外部 agent
```

- 严重级别：P1（核心链路状态失真 + 用户无法自行完成）
- 证据（2026-12-05 NAS 实测，非估算）：`job_queue` 中 `understand_video` 失败 **292** 条，
  按 `error` 分组为「封面判类没有配置可用模型」158 /「未配置大模型 Base URL」119 /
  「视频理解调用失败，且没有可用备用模型」15。前两类属缺配置（`cover_classify` 槽位为空是
  158 条的独立成因，主槽位配了也会失败）；第三类在 `model_call_attempt` 里 44 条记录中
  38 条为 `上游 HTTP 502 ... 120-second Proxy Read Timeout`、6 条为网关 502 HTML，
  且近 6 天每天仍新增约 9 条。`model_assignment` 现状：
  `video_understanding=33`（无备用）、`cover_classify=4`、`text_analysis=4`。
- 影响：用户「还没配」这一正常状态被写成运维故障并触发告警；手动点「视频理解」只会再多一条
  同样的失败；想自己用 MCP 做完也没有通道（`/api/agent` 只有拆解，`/api/skills` 只有只读
  `GET understanding`，且外部拿不到视频文件）。
- 与 `CFG-19` 的关系：CFG-19 讲「页面没把缺失的下一步讲清楚」（UI 层），本条讲「执行平面把
  正常态当故障 + 缺外派通路」（执行层）。两者共享 `model_access_setup_state()` 的判定，
  但修的是不同层，不合并。
- 与 §9 熔断的关系：那 15 条上游 502 是**另一个病**（配了但不通），单列在 §9，不用本条勾选
  来冒充已修。
