# 星采工作台 · 架构加固设计（v1）

> 日期：2026-10-17
> 状态：设计已提出，待按实施计划分阶段落地
> 审查总账：`docs/known-issues.md` 共 61 个问题、8 个架构根因；ARC 与子问题双向映射由脚本校验。
> 关联总账：[`../known-issues.md`](../known-issues.md)
> 关联计划：[`2026-10-17-platform-architecture-hardening-plan.md`](2026-10-17-platform-architecture-hardening-plan.md)

## 1. 结论先行

这次不是修 61 个互不相关的小问题。审查暴露的是八类结构性缺口：

1. **安全靠路由自觉**：SSE 漏鉴权、文章 HTML 直接信任、秘密仍可能进普通 KV。
2. **执行语义靠 handler 自觉**：`return` 可以表示失败，领域 `run=error` 可以被 worker 当成成功。
3. **配置与平台能力靠多处复制**：UI 有开关，运行时没有消费者；全局默认被非空字段永久覆盖。
4. **加工链路没有依赖图**：转录、视频理解、拆解按同一优先级抢跑。
5. **文件和数据库没有统一生命周期**：空根会写 CWD，删根会 500，删素材不删文件。
6. **观测面没有闭环**：日志只写不读，SSE 不鉴权且没有前端，统计只看前 100 条。
7. **前后端契约靠手写**：字段、PATCH 语义、时间/分页/能力选项各自维护，死字段无法自动发现。
8. **发布与工作区没有统一门禁**：升级健康检查、回滚、工具审计和交付卫生彼此脱节。

前六类对应 ARC-01 至 ARC-06；第 7 类对应 ARC-07（契约），第 8 类对应 ARC-08（发布/工作区门禁）。ARC-07/08 是这次审查新增的次级根因，防止把契约和交付问题当成零散小修。

**目标架构不是微服务，也不是大重构换框架**。继续保留 FastAPI + PostgreSQL + 单 API + 单 worker + Vue 3，但把边界做硬：

- 模块化单体（modular monolith），按用例而不是按表组织业务；
- 传输层、应用层、领域层、适配层、基础设施层分离；
- 默认拒绝的安全边界 + 类型化配置/能力注册表；
- 统一命令与执行平面 + 显式工作流 DAG；
- 事务化资源生命周期 + 跨进程事件 outbox；
- OpenAPI 生成前端契约，UI 控件与后端消费者可自动对账。

这套结构可以在不中断现有功能的前提下分五个阶段迁移（Phase 0-4）。每批都能独立上线、独立验收、独立回滚。

## 2. 为什么现在必须做

项目还在初期，当前修复成本低；如果继续在现有骨架上加页面和功能，会出现三种“屎山”加速器：

- **语义债**：同一个 `status` 在不同表含义不同，失败可以既 `error` 又 `done`。越晚统一，存量数据越难对账。
- **接线债**：每个新开关都新增一条 UI -> API -> DB -> worker 的隐式链路，没有契约测试，死字段会指数增长。
- **生命周期债**：文件、DB、任务、审计各自删除/重试，孤儿文件和不可恢复删除会越来越难清理。

因此优先级不是“先把 61 个点逐个打补丁”，而是先立四个地基：

1. 默认拒绝的安全边界；
2. 命令/执行/状态机；
3. 配置与能力注册表；
4. 存储生命周期。

其余问题作为这些地基的验收用例逐个关闭。

## 3. 目标架构

### 3.1 分层与依赖方向

```text
web/ (Vue) --OpenAPI generated client--+
mcp_server/ (thin wrapper) ------------+--> transport/http (FastAPI routers)
curl / external HTTP ------------------+             |
                                                      v
                                           application/commands + queries
                                                      |
                              +-----------------------+-----------------------+
                              |                       |                       |
                              v                       v                       v
                         domain/services         domain/policies        workflow/engine
                              |                       |                       |
                              +-----------------------+-----------------------+
                                                      v
                                     ports/ (repository, storage, clock, queue,
                                             egress, secrets, event bus)
                                                      |
                              +-----------------------+-----------------------+
                              |                       |                       |
                              v                       v                       v
                       infrastructure/db       storage/local          adapters/platforms
```

硬规则：

- **transport 不写业务逻辑**。路由只做认证、参数解析、调用 command/query、映射响应。
- **application 不直接碰 SQLAlchemy/httpx/Playwright**，只依赖端口接口。
- **domain 不读环境变量、不读 `SystemSetting`**，配置由 application 注入。
- **worker 与 API 调同一套 application use case**，只是触发来源不同。
- **适配器只负责平台协议**，不决定重试、状态、告警或 UI 文案。

按仓库现状，不需要立刻把 `app/` 全部搬家。第一步在现有目录内建立清晰子包，逐步迁移调用方；旧模块保留薄兼容层，迁移完成后再删。

建议的目标目录：

```text
app/
  transport/
    http/
      routers/
      security.py          # 默认拒绝路由装配
      errors.py            # 领域错误 -> HTTP 映射
      dependencies.py
  application/
    commands/
      accounts.py
      subscriptions.py
      crawl.py
      assets.py
      models.py
    queries/
      assets.py
      pipeline.py
      settings.py
    dto.py
  domain/
    jobs.py                # JobOutcome / RetryClass / JobState
    pipeline.py            # PipelineRun / Step / dependency
    config.py              # typed setting descriptors
    capabilities.py        # platform capability manifest
    storage.py             # StorageRoot / StorageLease / lifecycle errors
    errors.py              # NotFound / Conflict / Unsupported / Unavailable
  ports/
    repositories.py
    queue.py
    storage.py
    egress.py
    secrets.py
    events.py
    clock.py
  infrastructure/
    db/
    storage/
    egress/
    events/
  services/                # 迁移期保留，逐步变成 application/domain 的实现细节
  modules/                 # 平台适配器，保持现有
  workers/
```

迁移原则：**新代码只进新边界；旧代码按调用链迁移；禁止在新旧两套同时增加功能。**

### 3.2 默认拒绝的安全边界

#### 路由分类

新增 `transport/http/router_registry.py`，每个 router 必须声明：

```python
RouteGroup(
    name="events",
    prefix="/api/events",
    auth=AuthPolicy.ADMIN,
    exposed_to_api_key=False,
    reason="internal event stream",
)
```

允许的 `AuthPolicy`：

- `PUBLIC_READ`：只读且明确列举，例如 `/api/system/version`；不得包含业务数据。
- `ADMIN`：管理员 session 或管理员 API Key。
- `SCOPE_READ`：API Key 拥有 read/operate/admin。
- `SCOPE_OPERATE`：API Key 拥有 operate/admin。
- `SCOPE_ADMIN`：API Key 拥有 admin。

路由装配器在启动时检查：

1. 所有路由必须有 `RouteGroup` 分类；
2. 所有 `/api/*` 路由必须出现在 allowlist 或分类表中；
3. 公开路由只允许 GET/HEAD，且响应标注 public；
4. 未分类路由导致启动失败或测试失败。

这样 `SEC-01` 不是靠人工记得挂 `Depends`，而是“没分类就不能启动”。

#### 内容边界

- 外部 HTML 在**写入时**清洗，展示时再清洗一次：
  - 后端 `nh3` 白名单：允许排版标签、图片、链接；禁止 `script/style/iframe/on*`、`javascript:`、`data:` 脚本。
  - 原始 HTML 只进 `raw_payload`，并标记来源和抓取时间。
  - 前端统一 `SafeHtml` 组件，内部使用 DOMPurify；禁止页面直接 `v-html`。
- 所有外部错误/日志在写库/返回前统一 `redact_text`，并把“本次使用的秘密”作为额外参数传入。
- 秘密类型只有 `SecretStore` 能写：`AiProvider.api_key_encrypted`、`AccountCredential.ciphertext`、未来 webhook secret。`SystemSetting` 永不接受 secret key。

#### 认证生命周期

- Session 表/内存结构包含 `session_epoch`。
- 修改密码或“退出所有设备”时递增 epoch 并撤销 token。
- Logout 撤销当前 token，并删除 Cookie。
- 迁移到多副本前，session 存储从进程内改为 PG 表；接口不变。

### 3.3 统一执行平面

这是最高优先级的架构改动。目标：**API 只产生命令，worker 只执行命令，领域状态只由终态结果推进。**

#### 统一命令

```python
@dataclass(frozen=True)
class EnqueueResult:
    job_id: int
    deduped: bool

class CommandBus:
    def submit(self, command: Command) -> EnqueueResult: ...
```

所有长操作只允许通过 `CommandBus.submit`：

- `SyncSubscription(subscription_id, force=False)`
- `RunCrawlTask(task_id, force=False)`
- `DownloadAsset(asset_id)`
- `TranscribeAsset(asset_id, options=...)`
- `UnderstandAsset(asset_id, force_category=None, use_cover=None)`
- `BuildBreakdown(asset_id, force=False)`
- `ProbeModel(model_id, scope)`

API/UI/MCP/Skills 都调用同一 command。禁止从 router 直接调用平台抓取、下载或模型探测。

#### JobOutcome 与重试分类

```python
class RetryClass(str, Enum):
    NEVER = "never"          # 数据缺失、非法输入、永久 4xx
    BACKOFF = "backoff"      # 网络、5xx、限流
    RISK_COOLDOWN = "risk"   # 平台风控，按冷却时间重试
    MANUAL = "manual"        # 需要用户处理（登录失效、路径无效）

@dataclass(frozen=True)
class JobOutcome:
    ok: bool
    retry: RetryClass
    code: str
    message: str
    detail: dict = field(default_factory=dict)
```

Runner 只接受 `JobOutcome`：

- `ok=True` -> `queue.complete`
- `ok=False, retry=NEVER` -> `queue.fail(retry=False)`
- `ok=False, retry=BACKOFF` -> `queue.fail(retry=True, delay=...)`
- `ok=False, retry=RISK_COOLDOWN` -> `queue.fail(retry=True, delay=cooldown)`
- `ok=False, retry=MANUAL` -> `queue.fail(retry=False)` + 用户可见操作提示

**普通 `return` 不再表示失败。** 旧 handler 必须迁移；迁移期用一个适配器把 `None` 解释为成功、把异常解释为可重试，但新代码禁止使用。

#### 任务状态与领域状态

`job_queue` 保持技术执行状态；新增/使用领域运行表表达业务结果：

- `sync_run.job_id`、`crawl_run.job_id`；
- `workflow_run` / `workflow_step` 表达加工链路；
- `media_asset` 的 download/transcribe/analyze/understand 状态由 step 结果驱动；
- 一张状态对照表成为唯一语义：

| job 状态 | 领域状态 | UI |
|---|---|---|
| queued | pending/waiting_prerequisite | 排队中 |
| running | doing | 进行中 |
| done + outcome.ok | done | 完成 |
| failed + retryable | pending + retry_at | 等待重试 |
| failed + fatal | error | 失败，可处理 |
| cancelled | cancelled | 已取消 |

禁止出现 `job=done` 但 `sync_run=error`、`asset=error` 却没有失败 job 的状态组合。启动时/每次终态都做断言，测试覆盖状态矩阵。

#### 手动操作

所有手动同步/采集/加工返回 `202 Accepted` + `job_id`，不再阻塞 HTTP 请求。前端轮询 job/run 或订阅 SSE。这样 `EXEC-03` 自然消失。

### 3.4 配置与平台能力注册表

#### 类型化配置

```python
@dataclass(frozen=True)
class SettingSpec:
    key: str
    type: Literal["int", "float", "bool", "enum", "json", "secret", "path"]
    scope: Literal["install", "account", "subscription", "crawl_task"]
    default: object
    nullable: bool = False
    consumer: str                  # 唯一读取点标识
    ui: str | None
    validate: Callable[[object], object]
```

规则：

- 每个 UI 控件必须映射到一个 `SettingSpec`，且 `consumer` 指向实际运行时函数。
- 安装级秘密（代理密码、LLM key、webhook secret）不允许进普通 `SystemSetting`。
- 订阅级“继承全局”用 `NULL`，不用 `False`；三态字段在模型层显式声明。
- 配置读取只通过 `SettingsRegistry.resolve(scope, owner)`，不在业务代码散读 KV。

迁移策略：

1. 先建立 registry 与现有键的映射；
2. 为每个键填 `consumer` 与测试；
3. 没有 consumer 的键标 `DEAD`，要么实现要么删除；
4. `interval_minutes`、`auto_transcribe`、`auto_analyze` 改为 nullable 并迁移；
5. 旧 `llm_*` 迁移到 `AiProvider`，删除第二读取路径。

#### 平台能力清单

```python
@dataclass(frozen=True)
class PlatformCapabilities:
    platform: str
    supports_qr: bool
    source_types: frozenset[str]
    singleton_sources: frozenset[str]
    download_qualities: frozenset[str]
    comment_support: bool
    proxy_required: bool
```

能力清单驱动：

- 新建订阅的来源类型选项；
- 采集任务平台/账号校验；
- 下载画质选项；
- 评论模式；
- 账号卡片开关；
- 前端路由/按钮是否展示。

禁止适配器用 `return []` 表示“不支持”；不支持必须在能力层拒绝并返回 422。

### 3.5 工作流与加工依赖

用一个轻量的数据库工作流表，不引入 Celery/Redis：

```text
workflow_run(id, asset_id, kind, status, created_at, finished_at)
workflow_step(id, run_id, step, status, attempts, depends_on, job_id, error, updated_at)
```

典型链路：

```text
download -> transcribe -> understand_video -> breakdown
                     \-> analyze
```

规则：

- step 只有 `depends_on` 全部成功才进入 `ready`；
- runner 只领取 `ready` 的 step job；
- 失败按 `RetryClass` 重试，依赖 step 不重复创建；
- 强制重跑只重置目标 step 及下游，不绕过依赖；
- `breakdown` 在前置未完成时状态是 `waiting_prerequisite`，不生成空报告。

这直接关闭 `EXEC-04`，并为后续新增“字幕、封面、OCR、切片”等步骤提供统一扩展点。

### 3.6 存储与资源生命周期

#### 唯一入口

新增 `StorageService`：

- `resolve_root(account|subscription|asset)`；
- `ensure_writable(root)`；
- `allocate_lease(asset) -> StorageLease`；
- `commit_file(lease, temp_path)`；
- `delete_asset_files(asset)`；
- `scan_orphans(root)`。

业务层禁止拼 `storage_root + relative_path`，只能拿 `StorageLease`。这样 `DATA-01`/`DATA-04` 不会在新路径重现。

#### 存储根

- 创建时校验：非空、绝对路径（或平台声明合法的 UNC）、存在/可写、去重；Windows 路径允许“保存待校验”，但必须显式标记 `unverified`。
- 删除时：先统计素材/账号/订阅引用；有引用返回 409，提供迁移操作；无引用才软删除 + 后台清理。
- FK 迁移为 `RESTRICT` 或 `SET NULL` 需要与业务语义一致；推荐 `RESTRICT` + 显式迁移，避免静默丢根。

#### 素材删除

两阶段：

1. `DELETE /assets/{id}` -> `asset.deleted_at = now()`，创建 `delete_asset` job；返回 202；
2. worker 清理文件/封面/临时文件，然后物理删除或保留 tombstone；失败重试，用户可见。

孤儿扫描定期报告：DB 有记录但文件缺失、文件存在但 DB 无记录。报告只读，不自动删除。

### 3.7 事件与可观测性

#### Outbox

worker 不能直接往 API 进程的 `asyncio.Queue` 发事件。新增：

```text
event_outbox(id, event_type, payload, created_at, published_at, attempts)
```

- worker 在业务事务内写 outbox；
- API/worker 的 poller 发布到 SSE；
- SSE 消费者按 `Last-Event-ID` 重放；
- 事件必须鉴权；前端统一 `useEventStream`，断线重连。

Event 只传 id 和状态，不传秘密；大对象通过查询接口取。

#### 任务日志

- `TaskLog` 增加查询 API：`GET /api/pipeline/jobs/{id}/logs`；
- 前端任务抽屉展示 claim/retry/fail 时间线；
- 日志保留策略：按天/条数清理，错误日志优先保留；
- 失败卡片同时显示 job、run、asset 三层状态和可操作建议。

#### 统计

- 队列统计只从 SQL 聚合 `/summary` 读取；
- 总览使用同一个 `JobStats` DTO；
- 列表分页返回 `items/total/limit/offset`，不再用数组长度冒充总数。

### 3.8 前后端契约

#### OpenAPI -> TypeScript

- 后端为每个响应定义 Pydantic model，禁止裸 `dict`；
- CI 运行 `openapi-typescript` 生成 `web/src/api/schema.d.ts`；
- 前端 API 客户端从生成类型推导，删除手写重复 interface；
- 删除/重命名字段导致前端编译失败。

#### 更新语义

- 部分更新使用 `PATCH`，只更新显式字段；
- `PUT` 只用于“完整替换”且前端必须回带全部字段；
- 订阅开关、账号存储、模型分配等局部操作一律走 PATCH/command；
- 前端开关不再构造完整对象，避免 `CFG-11` 类清空。

#### UI 契约

- 每个控件由 `SettingsRegistry`/`CapabilityManifest` 生成选项；
- 禁止页面硬编码平台能力；
- 统一 `parseUtc`、`SafeHtml`、`PagedTable`、`useJobPolling`；
- 路由 query 是显式筛选状态，清空 query 必须清空对应筛选。

### 3.9 发布与运维门禁

- 升级健康检查校验版本、DB revision、`db_in_sync`，不只 200；
- 升级前生成兼容性 manifest：可逆/不可逆迁移、备份路径；
- 不可逆迁移禁止自动回滚到旧应用；要么恢复 DB 备份，要么阻止升级并提示人工；
- 官网发布校验 `/demo/` 与关键资源；
- 宣传片审计器：必需检查缺失=失败，可选检查显式 `skipped` 且退出码非 0；
- 发布检查脚本记录每个子仓库 HEAD、dirty、未推送提交。

## 4. 数据模型演进

### 4.1 新增/调整表

| 表/字段 | 目的 | 迁移注意 |
|---|---|---|
| `job_queue.outcome_code/outcome_detail` | 统一终态语义 | 可空；旧 job 回填 `legacy` |
| `job_queue.heartbeat_at` | 识别卡死 | 可空；runner 每 30s 更新 |
| `sync_run.job_id`、`crawl_run.job_id` | 运行与 job 关联 | 回填可空；新记录必填 |
| `sync_run.heartbeat_at`、`crawl_run.heartbeat_at` | 领域运行对账 | 可空 |
| `workflow_run`、`workflow_step` | 加工 DAG | 新表 |
| `event_outbox` | 跨进程事件 | 新表；按 `published_at` 清理 |
| `media_asset.deleted_at` | 软删除 | 可空；列表默认过滤 |
| `subscription.interval_minutes` | 改 nullable | 旧 360 回填为 NULL 或保留明确值，需产品确认 |
| `subscription.auto_transcribe/auto_analyze` | 改 nullable | NULL=继承；False=显式关闭 |
| `storage_root` 唯一约束 | 防重复路径 | 先清理重复数据 |
| `media_asset.storage_root_id` FK | `RESTRICT` 或显式迁移 | 先统计引用 |

### 4.2 状态迁移原则

- 所有新迁移必须可重复执行、可回滚或有明确“不可逆”标记；
- 数据回填先 dry-run 统计，再写入；
- 不改用户已设置的显式值：只有“默认生成”的 360/False 才转为 NULL；显式 360 保留；
- 迁移期间旧 worker 必须能读新表（expand/contract），不允许一次性重命名所有字段。

## 5. 分批实施策略

### 阶段 0：基线与门禁（必须先做）

- 建立总账检查脚本；
- 增加状态矩阵/路由分类/契约测试骨架；
- 记录当前测试、构建、SSE、存储根删除证据；
- 冻结新增 UI 开关，直到配置 registry 完成。

### 阶段 1：安全与执行平面（最高优先级）

目标：先消除 P0 和数据级 P1。

1. 默认拒绝路由与 SSE 鉴权；
2. 文章 HTML 清洗；
3. 秘密迁移到 SecretStore，删除明文 LLM key 入口；
4. `JobOutcome` + `RetryClass` + 终态对账；
5. 手动 sync/crawl 改入队；
6. 存储根校验、删除引用保护、素材两阶段删除；
7. 会话撤销。

验收：P0 全部关闭；`EXEC-01/02/03/05/06/07`、`DATA-01/02/03/04`、`SEC-04` 关闭。

### 阶段 2：配置、能力与契约

1. `SettingsRegistry` + `CapabilityManifest`；
2. 订阅三态字段、全局随机区间、下载画质、评论模式；
3. 采集到期扫描与采集评论接线；
4. 代理/LLM 单一配置源；
5. PATCH 更新语义、OpenAPI 生成客户端；
6. 账号重扫 `account_id`、`sync-switches` 入口、模型 test/discover 统一。

验收：`CFG-01` 至 `CFG-18`、`CRAWL-01/02`、`SYNC-01`、`SEC-05` 关闭。

### 阶段 3：工作流、观测与前端一致性

1. `workflow_run/step` 与依赖 DAG；
2. 事件 outbox、TaskLog 查询、SSE 前端；
3. 队列 summary/分页、素材分页与总数；
4. 时间/清洗/分页/轮询统一组件；
5. 路由筛选清理、重复控件、总览语义。

验收：`EXEC-04`、`OBS-01/02`、`UI-01` 至 `UI-07` 关闭。

### 阶段 4：发布与工具链

1. 升级版本/DB 健康校验与不可逆迁移策略；
2. 审计器统一与 required checks；
3. 官网 `/demo/` smoke；
4. MCP 依赖与契约测试；
5. 合规口径与工作区状态检查。

验收：`OPS-01` 至 `OPS-08` 关闭。

## 6. 测试策略

### 6.1 状态矩阵

为每个 `job_type` 断言：

```text
成功: job=done, run=success, asset=done
可重试: job=queued/error, run=error/pending, asset=pending/error
永久失败: job=error, run=error, asset=error
取消: job=cancelled, run=cancelled, asset=cancelled
```

任何组合不合法，测试失败。

### 6.2 契约测试

- 路由分类：所有 `/api/*` 已分类；公开路由白名单固定；
- OpenAPI：生成客户端可编译；删除字段导致编译失败；
- 配置：每个 `SettingSpec` 有 consumer 测试；
- 能力：每个平台每个 source_type/quality 有 allow/deny 用例；
- Skills 与 HTTP 调用同一 command 的等价测试。

### 6.3 安全测试

- SSE 未登录 401；
- XSS 载荷不执行；
- 秘密不在 API/日志/DB 普通 KV；
- token 撤销立即生效；
- 存储路径穿越、空根、UNC、软链；
- 代理/下载/封面路径不出现裸客户端。

### 6.4 生命周期测试

- 删根有引用 409，无引用成功；
- 删素材文件清理失败可重试；
- 下载中断不留半成品；
- 孤儿扫描报告准确；
- API 重启后 run 不永久 running。

### 6.5 真机验收

涉及 UI 的修复必须用真实 CDP 事件走完整流程；截图使用绝对路径；先开错误收割，结束后查报告。没有登录态/真机证据的项不能勾 `[x]`。

## 7. 迁移与兼容

- **Expand -> migrate -> contract**：先加新表/字段和双写，再切读，最后删旧字段。
- 旧 API 行为保持一个版本：例如 `PUT /subscriptions/{id}` 仍可用，但内部改为 PATCH 语义；前端先迁移，下一版本删除旧入口。
- 旧 job 记录不强行重写；新增 `outcome_code=legacy`，在 UI 标为历史。
- 旧 handler 通过适配器过渡；新增 handler 必须实现新协议。
- 每个阶段独立开关（例如 `FEATURE_OUTBOX`），默认关闭到验收通过；开关也纳入 SettingsRegistry，不允许永久隐藏。

## 8. 明确不做的事

- 不引入 Redis/Celery/Kafka；
- 不拆微服务；
- 不重写前端框架；
- 不把所有表一次性重构；
- 不为了“架构漂亮”增加抽象层；每个抽象必须消除一个真实重复或边界泄漏；
- 不在修复安全问题的同一批里做大规模 UI 改版。

## 9. 成功标准

架构加固完成后应满足：

1. 新路由未分类无法启动；未登录无法访问任何非公开数据。
2. 任何任务失败都能在 job/run/asset 三层看到一致状态，且可重试或有明确人工动作。
3. API 不再执行长任务；API 重启不产生永久 running。
4. 每个 UI 开关都有运行时消费者；死字段检测失败会让 CI 红。
5. 自动加工严格按依赖执行，不产生空报告或重复计费。
6. 删除素材/存储根有可恢复、可审计的生命周期；磁盘无静默孤儿。
7. 队列/素材统计与分页来自全量数据，不再被 100/200 截断。
8. 发布升级校验版本与数据库，不可逆迁移不会假装自动回滚。
9. 总账 `docs/known-issues.md` 中所有 `P0/P1` 条目关闭并有证据。

