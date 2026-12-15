# 星采工作台 · 已知问题与修复总账

> **状态**：v1.6 · 2026-10-21
> **来源**：`xsai-workbench` 全量审查 + 2026-10-18 至 2026-10-20 本机浏览器验收（产品代码以 `platform-api/main` 为准，审查基线 `0ce4351`）；已追加 2026-10-20 对抗性复审，发布门禁见 `plans/2026-10-19-release-gates.md`
> **用途**：这是所有已知缺陷、接线断链、盲区和架构债务的**唯一真源**。修复、验收、复盘都先回到这里改状态。
> **关联文档**：
> - 架构修复设计：[`plans/2026-10-17-platform-architecture-hardening-design.md`](plans/2026-10-17-platform-architecture-hardening-design.md)
> - 实施计划：[`plans/2026-10-17-platform-architecture-hardening-plan.md`](plans/2026-10-17-platform-architecture-hardening-plan.md)


## 维护规则（硬规则）

1. **一个问题一个稳定 ID**。ID 创建后不重编号、不复用、不删除。
2. `[ ]` 表示未完成；`[x]` 只表示**已修复并验收通过**，不表示“代码看起来改了”。
3. 勾选 `[x]` 前必须同时满足：
   - 修复已合入 `platform-api/main`（或对应子项目主线）；
   - 对应的自动化测试、构建和本机真实浏览器/接口验收证据已写在 `关闭记录`；
   - 回归命令通过，且没有把问题转移到其他模块；
   - 已更新受影响的 README、设计文档、UI 文案或 API 契约。
4. `关闭记录` 必须同时包含：`YYYY-MM-DD` 日期、`Evidence:` 证据（命令输出或绝对截图路径）、`Regression:` 回归结果；`not run`、`未验证`、`TODO/TBD` 一律视为未完成。示例：
   `2026-10-20 · Evidence: pytest tests/test_route_security.py -q -> 12 passed; curl /api/events/stream -> 401 · Regression: uv run pytest tests/ -q -> 863 passed`
5. 不再修复、被替代或设计撤销的问题，也必须保留条目，把标题标为 `[x]`，并在 `关闭记录` 写 `Superseded by <ID/PR/文档>`；不能直接删除。
6. 修复 PR 必须同时更新本文件；未更新总账的 PR 视为未完成。
7. 架构根因同样使用复选框：`[ ]` 表示根因仍在，`[x]` 表示**结构机制已落地并被测试约束**。根因可以早于全部子问题关闭（例如默认拒绝框架先落地，个别端点随后迁移），但 `关闭记录` 必须写明架构级证据；子问题仍各自按验收标准关闭，不能因为根因勾了就自动勾。
8. 本地自检命令：
   ```bash
   python3 scripts/check_known_issues.py docs/known-issues.md --plan docs/plans/2026-10-17-platform-architecture-hardening-plan.md
   ```
   该检查会拒绝重复 ID、缺字段、勾选但没有可复现证据、ARC 与子问题引用不一致、计划任务或 Targets 映射缺失，以及归档到历史文档的断链。

> 行号是 2026-10-17 审查快照。修复前先重新核对当前代码；如果行号漂移，以函数/路由名为准，不要机械照抄。

## 状态图例

- `P0`：安全红线或会导致数据/权限不可接受后果，必须先处理。
- `P1`：核心链路状态失真、前后端断链、配置不生效，影响真实使用。
- `P2`：可观测性、分页、时区、运维校验等质量问题。
- `P3`：文档、工具、性能或工作区卫生问题。
- `[ ]`：未完成（可在正文追加 `当前状态: 进行中`，但勾选仍保持 `[ ]`）。
- `[x]`：已修复并验收；必须带完整 `关闭记录`。ARC 条目的 `[x]` 表示结构机制已被测试约束，不要求子问题全部关闭。

## 架构根因

这些问题不是孤立的小 bug。先修根因，再逐个关闭子问题，避免“修一处、坏一处”。

### 最高优先级修复批次（第一版方案）

原则：先建立不可绕过的边界，再迁移执行协议，最后做数据生命周期。以下批次是实施顺序，不代表问题已修复；每一项仍必须按条目里的验收标准关闭。

| 批次 | 结构性目标 | 覆盖问题 | 完成条件 |
|---|---|---|---|
| 0. 基线与默认拒绝 | 路由必须显式分类；总账和计划可机器校验；先冻结新增 UI 开关 | `SEC-01` + ARC-01 骨架 | 未分类路由导致启动/测试失败；匿名 SSE 401；总账校验进入 CI |
| 1A. 外部输入边界 | 远端 HTML、封面 URL、LLM 密钥不能越过信任边界 | `SEC-02`、`SEC-07`、`SEC-14` | XSS 载荷被清洗；私网/元数据地址被拒绝；远端与历史缓存都经文件签名校验；前后端各有防线 |
| 1B. 执行协议 | handler 不再用 `return` 表达失败；job/run/asset 同终态；手动同步只入队 | `EXEC-01`、`EXEC-02`、`EXEC-03`、`EXEC-05`、`EXEC-06`、`SYNC-01`、`EXEC-08`、`UI-12` | 业务失败不会留下 `done`；手动接口 202；卡死运行可对账；没有工作流的素材返回稳定空状态 |
| 1C. 信任与凭证 | 秘密只经加密存储；登出/改密真正失效；限流可跨重启 | `SEC-03`、`SEC-04`、`SEC-06`、`CFG-05`、`CFG-16` | 普通设置拒收秘密；旧 token 立即 401；诊断按真实密钥来源判断 |
| 1D. 存储生命周期 | 路径只有一个入口；删除可重试且不留孤儿 | `DATA-01`、`DATA-02`、`DATA-03`、`DATA-04`、`DATA-05`、`DATA-06`、`EXEC-07`、`UI-08` | 空根被拒；删根 409；隐式默认根引用也计入保护；素材删除有 job 和文件清理；根目录和符号链接越界都不会被删除；API 不暴露绝对路径 |

这一版的退出条件不是“所有问题都勾完”，而是：**P0 全部关闭，且执行平面/存储边界已经替换掉旧路径**。在此之前不扩展新的同步、采集或模型功能开关，避免继续在旧协议上叠加。

### [x] ARC-01 · 默认拒绝的安全边界没有落到框架层

- 现状：路由靠每个 `APIRouter(dependencies=[...])` 自行记得鉴权；SSE 漏挂，文章 HTML 直接信任远端内容，秘密仍可能进入普通 KV。
- 目标：所有非公开路由默认拒绝；公开路由必须出现在显式 allowlist；所有外部 HTML、事件、错误文本都经过边界清洗；秘密只进加密存储。
- 验收：新增路由如果没分类，测试直接失败；未登录访问 SSE、设置、素材、Skills 管理端均返回 401；恶意文章脚本不执行。
- 子问题：`SEC-01`、`SEC-02`、`SEC-03`、`SEC-04`、`SEC-05`、`SEC-06`、`SEC-07`、`SEC-08`、`SEC-09`、`SEC-10`、`SEC-11`、`SEC-12`、`SEC-13`、`SEC-14`、`SEC-15`、`MCP-01`。
- 结构性验证: 2026-10-18 · SSE 端点已挂 `Depends(security.require_admin)`；文章正文在 `parse_article_html` 出口统一走 `sanitize_article_html` 白名单；前端 `SafeHtml` 用 DOM 白名单重建；普通设置拒绝 secret 键。2026-10-19 · API Key 与管理员登录限流迁到数据库条件 UPSERT，管理员会话只存摘要落库；远端文章图片/头像统一同源代理，全站安全响应头与兜底路由扫描测试落地。2026-10-20 · 图片边界从单一远端 MIME 检查升级为“声明类型白名单 + 位图文件签名”，历史缓存每次读取都重新校验，旧缓存不能绕过新边界。
- 关闭记录: 2026-10-19 · Evidence: `tests/test_route_security.py` 2 passed（含全部非公开 `/api` 路由匿名拒绝扫描）；`tests/test_auth_hardening.py` 8 passed；`tests/test_web_hardening.py` 7 passed；`tests/test_spa_static_boundary.py` 4 passed；本机 Chromium `docs/plans/evidence/2026-10-19-adversarial-security/result.json` 的 `passed=true`，安全头存在、私网图片被移除、签名代理 200、未签名 404、无 console/pageerror。2026-10-20 · Evidence: `tests/test_egress_ssrf.py` 17 passed，历史文章缓存中的 HTML 被拒绝、错误位图声明按签名重标注 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1106 passed, 0 skipped

### [x] ARC-02 · 缺少统一的执行平面与状态机

- 现状：API 可以直接跑长同步；handler 用 `return` 表达失败；`job_queue`、`sync_run`、`crawl_run`、`media_asset` 各自维护状态，彼此不约束。
- 目标：API 只提交命令；worker 执行；每个任务有统一 `JobOutcome`、重试分类、心跳、终态和领域运行记录；失败立即对账，不靠 30 分钟 janitor 猜。
- 验收：任何业务失败都不能留下 `job=done`；任何 `running` 领域记录都能追溯到 job；API 重启不会留下永久 `running`。
- 子问题：`EXEC-01`、`EXEC-02`、`EXEC-03`、`EXEC-05`、`EXEC-06`、`EXEC-08`、`EXEC-09`、`EXEC-10`、`EXEC-11`、`EXEC-12`、`EXEC-13`、`EXEC-15`、`SYNC-01`、`SYNC-03`、`CRAWL-01`、`DATA-07`、`UI-20`、`UI-21`、`UI-22`、`UI-23`。
- 结构性验证: 2026-10-18 · 新增命令入口 `app/application/commands/`；runner 统一 `JobOutcome` 终态；job/run 增加 heartbeat 与 job_id；`run_reconciler` 接入 worker 启动与周期对账；前端按 job/run 轮询；迁移 `0023_execution_plane.py`。
- 关闭记录: 2026-10-18 · Evidence: `tests/test_execution_plane.py` -> 11 passed；本机 Chromium 手动同步显示“已提交同步任务 #1”，worker 后 `job=done/run=success`，采集 `job=done/run=success/fetched=50`，截图 `docs/plans/evidence/2026-10-18-execution-plane/` · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 897 passed, 1 skipped

### [x] ARC-03 · 配置与平台能力没有声明式单一来源

- 现状：`SystemSetting`、环境变量、订阅字段和前端表单各自读值；有些字段有 UI 没消费者；有些全局默认永远被非空默认值覆盖。
- 目标：建立类型化配置注册表与平台能力注册表；每个配置有默认值、作用域、消费者、校验和 UI 映射；订阅级用可空覆盖，而不是用 `False` 冒充“继承”。
- 验收：删除一个配置或新增一个开关时，契约测试能指出没有消费者的字段；所有 UI 控件都能在后端找到实际读取点。
- 子问题：`SEC-03`、`CFG-01`、`CFG-02`、`CFG-03`、`CFG-04`、`CFG-05`、`CFG-06`、`CFG-07`、`CFG-08`、`CFG-09`、`CFG-10`、`CFG-15`、`CFG-16`、`CFG-17`、`CFG-18`、`CFG-19`、`CFG-20`、`CFG-21`、`CFG-22`、`CFG-23`、`CFG-24`、`CFG-25`、`CFG-26`、`CFG-27`、`CFG-28`、`CFG-29`、`CFG-31`、`CFG-32`、`CFG-33`、`CFG-34`、`CFG-35`、`CFG-36`、`CFG-37`、`OBS-07`、`OBS-08`、`SYNC-01`、`CRAWL-01`、`CRAWL-02`、`CRAWL-03`、`CRAWL-04`、`SYNC-05`。
- 结构性验证: 2026-10-18 · 秘密配置退出普通 KV：`/api/system/settings` 拒绝旧 `llm_*` 写入；旧配置只由启动时一次性认领进加密 `AiProvider`，运行期 `AiProvider`/`ModelAssignment` 是唯一来源；诊断改用 `crypto.key_is_configured()` 并报告真实来源。
- 关闭记录: 2026-10-18 · Evidence: `tests/test_llm_settings.py` 写入拒绝用例通过；`tests/test_legacy_llm_migration.py` 验证密钥加密、无明文残留、重复启动不写库、缺密钥/缺模型名可操作错误、不可读旧密文可替换；隔离 Chromium 验收见 `docs/plans/evidence/2026-10-18-llm-single-route/result.json` · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 995 passed, 1 skipped（缺 `mcp`）

### [x] ARC-04 · 内容加工没有显式工作流依赖

- 现状：下载完成后把转录、视频理解、爆款拆解按同一优先级一起入队；拆解不检查前置结果，可能产出降级报告。
- 现状边界: 下载画质已经由 `DownloadPolicy` 消费；ARC-04 仍未关闭的是**加工阶段依赖**（转录 → 理解 → 拆解），不再包含 `CFG-03` 的下载策略问题。
- 目标：用 `pipeline_run`/`pipeline_step` 表达阶段依赖；只有前置成功后，后续步骤才进入 ready 状态。
- 验收：自动拆解只有在所需转录/理解完成后才执行；强制重跑也不会绕过依赖或重复计费。
- 子问题：`EXEC-04`、`EXEC-11`。
- 结构性验证: 2026-10-19 · 新增声明式 DAG（`app/domain/workflow.py`）与持久化 `pipeline_run` / `pipeline_step`；下载、手动 API、自动门控都只注册步骤，由 `workflow_engine` 在 job 成功终态放行下游。步骤支持 `waiting_prerequisite`、强制重跑只重置目标及下游且不绕过前置；拆解服务自身也硬校验转录和视频理解结果，避免任何旁路生成降级报告。迁移 `0026_pipeline_workflow.py` 已在真实 PostgreSQL 上完成升降级验证。
- 关闭记录: 2026-10-19 · Evidence: `uv run pytest tests/test_workflow_engine.py -q` -> 16 passed；覆盖无转录时拆解等待、转录成功才放行理解、理解成功才放行拆解、失败不推进、强制重跑保留依赖、重复请求不重复建 job、已有目标不被重复计费、真实 runner 成功终态推进。迁移 `uv run pytest tests/test_migration_0026_pipeline_workflow.py -q` -> 1 passed。本机 Chromium 验收见 `docs/plans/evidence/2026-10-19-workflow-dag/result.json`、`result-desktop.json`、`result-narrow.json`、`workflow-desktop.png`、`workflow-narrow.png`；以真实点击打开详情，断言过渡结束、步骤链位于视口内、截图非空，页面显示转录排队、理解/拆解等待前置，控制台/页面/5xx 均无错误，1440/390 均无横向溢出 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1106 passed, 0 skipped；`cd web && npm run build` 成功

### [x] ARC-05 · 文件与数据库的生命周期没有事务化

- 现状：存储根可空、可被直接删除；素材删除只删 DB 行、不删文件；失败下载可能留下半成品文件。
- 目标：`StorageService` 是唯一路径解析入口；根目录有校验和引用保护；素材删除走“软删除 → worker 清理文件 → 物理删除”的可重试流程；启动/定时任务能发现孤儿文件。
- 验收：无存储根时下载明确失败而不是写 CWD；删除被引用根返回 409；删除素材后文件、转录、分析记录一致清理或可恢复。
- 子问题：`DATA-01`、`DATA-02`、`DATA-03`、`DATA-04`、`DATA-05`、`DATA-06`、`EXEC-07`、`INGEST-01`、`UI-08`、`OPS-17`、`OPS-19`。
- 结构性验证: 2026-10-18 · `resolve_asset_dir()` 对空根、相对根、`..`、失效绑定一律抛 `StorageUnavailable`，不再回退 CWD；删除根先统计账号/订阅/素材引用并返回 409，PostgreSQL FK 迁移为 `RESTRICT`；素材删除走 `deleted_at -> delete_asset job -> worker 清理 -> 物理删除`，排队中的同素材任务在软删除时撤销，janitor 按素材恢复中断删除；孤儿扫描只读且只返回相对路径。2026-10-20 · 路径解析增加所属存储根 `resolve_asset_root()`，最终目录（含符号链接）必须仍在根内；删除服务以同一根判断“目标是根”，根级历史素材只清理已知文件；引用统计与运行期解析使用同一个默认根回退规则，NULL 绑定不再被误判为“零引用”。
- 关闭记录: 2026-10-20 · Evidence: `uv run pytest tests/test_storage_lifecycle.py -q` -> 20 passed，新增默认根空 `relative_path` 保留其他文件、存储根内符号链接越界被拒绝、默认根隐式账号/订阅/历史素材引用阻止删除；`tests/test_migration_0024_storage_lifecycle.py` 1 passed（真实 PostgreSQL，`confdeltype=r`）；本机 Playwright Chromium 历史证据见 `docs/plans/evidence/2026-10-18-storage-lifecycle/report.md`，截图 `assets-list-1440.png`、`asset-detail-relative-1440.png`、`asset-hidden-after-delete-1440.png`、`referenced-root-409-390.png`；worker 后素材/转录/分析均 0 行、审计 completed · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1106 passed, 0 skipped；`cd web && npm run build` 成功

### [x] ARC-06 · 观测与运行语义没有形成闭环

- 现状：`TaskLog` 只写不读；SSE 没有前端连接且未鉴权；看板只统计 job 表，不统计领域失败；队列页只用前 100 条计算总数；`pending` 与 `failed` 的语义在 UI、API 和注释之间漂移。
- 目标：任务/运行/步骤都有查询 API；SSE 通过事件 outbox 跨进程传递；看板区分技术失败与业务失败；分页与总数来自全量聚合；`JobStats` 是状态口径的唯一定义。
- 验收：任一失败能在 UI 看到 job、run、asset 三层状态和错误；总数不再随前 100 条截断；UI 与 API 使用同一个 `JobStats` 状态定义。
- 子问题：`OBS-01`、`OBS-02`、`OBS-03`、`OBS-04`、`OBS-06`、`UI-05`、`UI-07`、`OBS-26`。
- 结构性验证: 2026-10-19 · TaskLog 查询、事件 outbox、SSE 游标重放、队列 SQL 聚合、可确认/可恢复告警与 pending/failed 语义已形成同一条链路；队列页是日志与告警的统一承接面。
- 关闭记录: 2026-10-19 · Evidence: `docs/plans/evidence/2026-10-19-observability/result.json`；子问题 `OBS-01`、`OBS-02`、`OBS-03`、`OBS-04` 均关闭，`UI-05` 已归入 ARC-06；1 万条素材列表与总览的批量查询基准见 `tests/test_asset_list_performance.py` · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1106 passed, 0 skipped

### [x] ARC-09 · 局部更新语义与能力接线没有形成可验证边界

- 现状：订阅开关用全字段 PUT 重建表单；重新扫码与账号级开关的后端能力没有接到页面；供应商连接测试/模型发现存在双路径，页面无入口。
- 目标：局部更新只读显式字段；平台能力由后端声明并驱动 UI；已保存实体的操作有明确的前端入口，并与未保存实体的预览路径复用底层用例。
- 验收：开关操作不会重置未编辑字段；账号级开关只在平台实际支持时出现；供应商测试与发现动作能从 UI 触发且结果落库。
- 子问题：`CFG-11`、`CFG-12`、`CFG-13`、`CFG-14`、`SEC-05`。
- 结构性验证: 2026-10-18 · 新增 `SubscriptionPatch`/`PATCH /api/subscriptions/{id}`，前端开关只发变更字段；新增 `GET /api/sync-switches/capabilities` 与账号卡片分类开关；重新扫码由 `editing` 状态决定携带 `account_id`；供应商清单读取收敛到 `_fetch_model_names()`，测试与发现接入供应商卡片。
- 关闭记录: 2026-10-18 · Evidence: `tests/test_subscription_patch.py` -> 8 passed；`tests/test_model_discovery_contract.py` -> 4 passed；本机 Playwright Chromium 证据 `docs/plans/evidence/2026-10-18-subscription-patch-switches/result.json`、`docs/plans/evidence/2026-10-18-provider-actions/result.json` · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 957 passed, 1 skipped（缺 `mcp`）；`cd web && npm run build` 成功

### [x] SEC-08 · 登录可无限爆破且会话只存在于单进程内存

- 严重级别: P0
- 架构根因: ARC-01
- 计划任务: T1.5
- 证据: 2026-10-19 隔离实例连续 60 次错误密码全部返回 `401`、0 次 `429`，约 2.1 秒完成；`app/core/security.py` 的 `_sessions` 是进程内字典，进程 1 签发 token 后进程 2 校验为 False，重启/多副本会丢会话。
- 影响: 网络可达时可离线式持续猜管理员密码；API 重启使合法登录全失效，多副本下登出无法保证跨进程撤销。
- 验收标准: 同一 IP 失败达到阈值后返回 `429 + Retry-After`；部署级预算阻止轮换 IP 无限猜；token 摘要落库，跨连接/进程可校验且登出、改密立即撤销；首次设密原子占位。
- 修复方向: `admin_session` 持久化会话表 + 登录尝试事件双桶预算；首次设密用主键冲突抢占；janitor 清理过期会话与尝试事件。
- 关闭记录: 2026-10-19 · Evidence: 新增迁移 `0031_auth_sessions_and_login_rate.py` 的 `admin_session`（只存 token SHA-256）与 `auth_rate_event`；登录按 IP 5 次/5 分钟、全局 25 次/5 分钟滑动计数，成功登录只清 IP 桶；setup 改为唯一键抢占；登出按 token 摘要撤销，改密递增 epoch 并清空会话。`tests/test_auth_hardening.py` 8 passed、`tests/test_auth_revocation.py` 4 passed、`tests/test_migration_0031_auth_sessions.py` 2 passed（真实 PostgreSQL 升降级 + 10 并发只放行 5）。本机隔离实例 `docs/plans/evidence/2026-10-19-adversarial-security/result.json` 记录连续错误密码 `[401,401,401,429,429,429]`、浏览器登录成功后无未处理异常；截图绝对路径 `docs/plans/evidence/2026-10-19-adversarial-security/assets-security-1440.png`（`console_errors=[]`、`page_errors=[]`） · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1106 passed, 0 skipped；`uv run alembic heads` -> `0031 (head)`

### [x] SEC-09 · 固定窗口登录限流在窗口边界存在瞬时双倍预算

- 严重级别: P2
- 架构根因: ARC-01
- 计划任务: T1.5
- 证据: 原 `app/core/security.py::_window_start()` 使用 5 分钟固定窗口；在 `:59` 耗尽预算后到 `:00` 会立即获得下一整窗额度，短时有效尝试数可达 2×limit。
- 影响: 不会恢复无限爆破（长期平均仍受限），但攻击者可集中到边界提高瞬时猜测量；当前双桶为 5/25，单管理员密码需足够熵。
- 验收标准: 改为滑动窗口或令牌桶，任意长度为窗口的区间内不超过上限；保留跨进程原子性与 `Retry-After`；并发测试覆盖边界。
- 修复方向: 由固定窗口计数升级为按登录尝试时间戳的滑动计数；不引入 Redis。
- 关闭记录: 2026-10-20 · Evidence: `auth_rate_window` 替换为 `auth_rate_event(key, created_at)`，每次尝试在同一事务内清理过期事件、按 `created_at > now-300s` 精确计数并插入 IP/全局两条事件；PostgreSQL 用按 key 排序的 `pg_advisory_xact_lock` 串行化 count+insert，SQLite 开发路径用进程锁。`tests/test_auth_hardening.py::test_failed_login_budget_does_not_reset_at_fixed_window_boundary` 验证 `12:00:59` 打满 5 次后 `12:01:01` 仍为 429；`test_sliding_window_allows_only_five_concurrent_attempts` -> 5；真实 PostgreSQL `tests/test_migration_0031_auth_sessions.py::test_sliding_window_is_atomic_under_postgres_concurrency` 10 并发只放行 5，事件表两个桶各 5 行 · Regression: `uv run pytest tests/test_auth_hardening.py tests/test_migration_0031_auth_sessions.py -q` -> 10 passed；`uv run pytest tests/ -q --disable-warnings -rs` -> 1106 passed, 0 skipped

### [x] SEC-10 · 静态回退与素材文件名可越出部署/素材目录

- 严重级别: P0
- 架构根因: ARC-01
- 计划任务: T1.1
- 证据: 生产 SPA 回退原用 `static_dir / full_path`，`GET /%2e%2e/secret.txt`、`GET /..%2fsecret.txt` 实测返回静态目录外 `TOPSECRET`；素材层只校验 `relative_path`，`video_file/audio_file` 未拒绝分隔符与 `..`，播放、转录、删目录都可能跟随到素材目录外。
- 影响: 静态越界可直接读取部署盘任意可读文件；素材字段被历史导入/手工写库污染后，可造成越界读取或删除。
- 验收标准: 编码父目录、双编码、空字节路径只回 SPA 或 4xx；真实 `/assets/*` 仍可访问；文件名必须为单层且最终 realpath 位于素材目录；越界时播放 404、删除拒绝而不执行。
- 修复方向: `resolve()` 后 `is_relative_to(static_dir)`；`safe_asset_filename()` + `ensure_within_directory()` 统一所有文件解析；目录删除前验证目标在存储根内；动态挂载时移除遮蔽 SPA 的开发根路由。
- 关闭记录: 2026-10-19 · Evidence: `tests/test_spa_static_boundary.py` 4 passed，覆盖 `%2e%2e`、`..%2f`、空字节、正常资源与“导入后挂载生产前端”；`tests/test_storage_lifecycle.py` 18 passed，新增 `../outside-secret.mp4` 文件名拒绝与媒体端点 404；本机生产式 SPA 实测 `GET /%2e%2e/secret.txt -> 200 text/html` 且响应为 index，不含 `TOPSECRET`，见 `docs/plans/evidence/2026-10-19-adversarial-security/result.json` 的 `traversal_body_prefix` · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1106 passed, 0 skipped

### [x] SEC-11 · 文章图片与头像绕过服务端出站边界，浏览器可探测内网

- 严重级别: P0
- 架构根因: ARC-01
- 计划任务: T1.1
- 证据: `sanitize_article_html()` 只检查 `http/https/` 前缀，实测保留 `<img src="http://127.0.0.1:9222/json/version">` 与内网链接；列表头像把远端 URL 直接交给 `<img>`；服务端 `fetch_image` 的 SSRF 防护不覆盖浏览器直连。
- 影响: 管理员打开恶意文章/列表时，浏览器会向内网 HTTPS/HTTP 服务发起请求，形成 DNS/端口/路径探测和信息泄露面；缺少 CSP 时 XSS 后果还会放大。
- 验收标准: API 出口把所有远程文章图片改写为带素材/序号签名的同源代理；代理复用 `fetch_image` 并拒绝私网、回环、元数据地址；头像也走同源代理；CSP `img-src` 只允许 self/data/blob；签名不匹配或伪造 URL 不能成为任意抓取器。
- 修复方向: `rewrite_article_images()` + `/api/articles/{id}/images/{index}` 与 `/api/media/avatars/{profile_id}`；统一 `media_cache`；安全响应头和 CSP；前端外部链接统一 `safeExternalUrl`。
- 关闭记录: 2026-10-19 · Evidence: `tests/test_web_hardening.py` 3 passed（安全头、私网图片移除、未签名代理 404）、`tests/test_egress_ssrf.py` 12 passed、`tests/test_followed_creators_api.py` 22 passed；本机 Chromium 证据 `docs/plans/evidence/2026-10-19-adversarial-security/result.json`：文章 HTML 只剩 `/api/articles/1/images/...`，签名图片 `200`、`1311 bytes`，未签名 `404`，CSP 为 `img-src 'self' data: blob:`，素材页 1440×900 无横向溢出、`console_errors=[]`、`page_errors=[]`；截图 `docs/plans/evidence/2026-10-19-adversarial-security/assets-security-1440.png` · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1106 passed, 0 skipped；`cd web && npm run build` 成功

### [x] SEC-12 · 图片代理未校验 MIME，远端 HTML/SVG 可伪装成同源图片

- 严重级别: P0
- 架构根因: ARC-01
- 计划任务: T1.1
- 证据: `app/core/egress.py::fetch_image` 原先对任意 `Content-Type` 原样返回；封面、头像和文章图片代理又把它直接作为响应的 `media_type`。远端可以把 HTML 或带脚本的 SVG 伪装成图片，经本站源回传后获得同源文档上下文；`image/svg+xml` 也以 `image/` 开头，简单的 MIME 前缀检查不足以拦截。
- 影响: 登录管理员打开恶意文章或头像时，代理可能把攻击者控制的 HTML/SVG 以本站源返回，绕过 CSP 对远端图片的隔离，形成存储型 XSS 或钓鱼面。
- 验收标准: 只允许位图 MIME（JPEG/PNG/GIF/WebP/AVIF/BMP）；HTML、SVG、脚本和缺失 MIME 一律拒绝；封面、头像、文章图片三条代理路径都有回归；错误响应保持 JSON，不回显远端脚本。
- 修复方向: 在统一出站边界做显式位图白名单，代理层把内容类型错误映射为 `422`，前后端都依赖同一条服务端规则。
- 关闭记录: 2026-10-20 · Evidence: `app/core/egress.py` 新增 `_RASTER_IMAGE_TYPES` 与 `EgressContentTypeBlocked`，`fetch_image` 在返回前拒绝非位图 MIME；`app/api/assets.py` 的封面/文章代理与 `app/api/media.py` 的头像代理分别返回 `422`。`tests/test_egress_ssrf.py` 15 passed，覆盖 text/html、image/svg+xml、application/javascript 和缺失 MIME；`tests/test_web_hardening.py` 6 passed，其中 `test_article_proxy_rejects_html_disguised_as_image` 断言响应为 JSON 且不含脚本。本机 Chromium 证据 `docs/plans/evidence/2026-10-19-adversarial-security/result.json` 的 `passed=true`、`console_errors=[]`、`page_errors=[]` · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1106 passed, 0 skipped；`cd web && npm run build` 成功

### [x] SEC-14 · 历史图片缓存绕过文件签名校验，旧 HTML/SVG 可经同源代理回传

- 严重级别: P0
- 架构根因: ARC-01
- 计划任务: T1.1
- 证据: `SEC-12` 的 MIME 白名单只在 `fetch_image()` 获取远端响应时执行；修复前已经写入 `media_cache`（文章图片、头像）和 `cover_cache`（素材封面）的文件，代理端点会直接读取二元内容和旧 JSON 类型并原样返回，不再经过任何远端响应校验。攻击者只要在新边界上线前让本站缓存过一次伪装内容，升级后仍可持续从本站源回传 HTML/SVG。
- 影响: 旧缓存成为绕过默认拒绝边界的持久化旁路；管理员打开文章、头像列表或素材列表时，仍可能在本站源上下文执行脚本或渲染钓鱼页面，升级本身不能消除已落盘的攻击载荷。
- 验收标准: 远端声明类型与文件签名都必须命中位图白名单；历史缓存每次读取都重新识别签名，声明错误时按签名重标注；无位图签名的旧缓存一律视为未命中；文章图片、头像、封面三条读取路径都有回归，且错误响应不回显脚本。
- 修复方向: 把“位图类型 + 文件签名”收敛为 `validate_image_bytes()` 单一边界；`fetch_image()` 与所有本地缓存读取复用同一函数；旧缓存只在签名可识别时放行，否则回落到受控出站边界或返回受控 4xx/5xx。
- 关闭记录: 2026-10-20 · Evidence: `app/core/egress.py` 新增 `_signature_image_type()` 与 `validate_image_bytes(content, declared_type, allow_missing_type=False)`，远端缺 MIME、声明非位图或字节签名不匹配均抛 `EgressContentTypeBlocked`；`app/core/media_cache.py::read()` 每次读取重新校验并按签名返回规范 MIME，`app/api/assets.py::_read_cached_cover()` 对旧封面缓存同样重校验。`tests/test_egress_ssrf.py` 17 passed（HTML 伪装成 PNG、旧缓存错误位图声明按签名重标注、旧缓存 HTML 返回 `None`）；`tests/test_web_hardening.py` 7 passed（文章旧缓存 HTML 不得回传，最终 `422`）；`tests/test_download_mirrors.py` 11 passed（封面旧缓存 HTML 不得回传，响应为 JSON 且不含 `<script>`） · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1106 passed, 0 skipped；`cd web && npm run build` 成功

### [ ] SEC-15 · 封面缓存命中的素材全部 500：`except` 子句里的名字写在 `try` 里

- 严重级别: P2
- 架构根因: ARC-01
- 计划任务: T1.1
- 证据: 2026-12-05 跑「视频理解执行方」的浏览器验收时，`/api/assets/{id}/cover` 连出 4 次 500，后端 traceback 为 `UnboundLocalError: cannot access local variable 'EgressContentTypeBlocked' where it is not associated with a value`（`app/api/assets.py:592`）。成因：`SEC-12`/`SEC-14` 给 `_read_cached_cover()` 加缓存重校验时，把 `EgressContentTypeBlocked` 的 import 写在了 `try` **内部**，而 `except (OSError, ValueError, KeyError, EgressContentTypeBlocked)` 在同一函数里——Python 在函数编译期就把它当局部名，`except` 求值时它还没绑定。只要 `try` 内真的抛异常（元数据缺 `file` 键、data 文件被清掉）就必然走到这里。换句话说：**凡是有封面缓存的素材一律 500**，而这正是生产上的常态。该缺陷自 `2b82195`（v1.0.8）起存在，一路带到 v1.0.22。
- 影响: 素材库、总览、采集详情里所有已缓存封面的卡片都是破图 + 一串 500；同时把「图片代理可用」这条判断彻底污染——真正需要靠 500 发现的故障会淹没在这片噪声里。与本轮的视频理解改动无关，是顺手撞出来的存量缺陷。
- 验收标准: 有封面缓存且缓存完好 → `200` + `image/*` + 原字节；缓存被投毒（HTML/SVG 伪装）→ 丢弃缓存回落到远端，不回传脚本；缓存只有元数据、data 文件缺失 → 有确定的业务码（回落远端）而不是 `UnboundLocalError` 的 500。第三条是**唯一**能触发 `except` 的形态，前两条走的是正常返回分支，写它们抓不到这个 bug。
- 修复方向: `EgressContentTypeBlocked` 提到**模块级** import，与 `is_public_image_url` 同一行；`try` 内只留 `validate_image_bytes`。回归测试必须构造「`try` 内真抛异常」的输入，否则测试会一直绿着而缺陷还在。
- 关闭记录: [evidence:SEC-15] 本项保持未关闭：修复 `bb34fcd` 已在本地 `platform-api/main`（`c17706d`），但尚未推送远端。按规则 3「已合入 main」在推送后即满足；本轮不替用户决定推送。2026-12-05 · Evidence: 先加的两条用例（正常缓存、投毒缓存）在修复前后都是绿的——正常缓存走正常返回分支，`except` 整段不执行；补上 `test_cover_proxy_survives_truncated_cache`（元数据在、`.bin` 不在 → `FileNotFoundError` 进 `except`）后，未修版本重现 `UnboundLocalError`，修复后 `tests/test_egress_ssrf.py` 20 passed。修复内容为把 `EgressContentTypeBlocked` 移到模块级 import，并在原地留注释说明为什么不能写在 `try` 里 · Regression: `.venv/bin/python -m pytest -q` -> 1664 passed, 2 skipped；`npx vite build` 成功；本机真实 Chromium 验收 `docs/plans/evidence/2026-12-05-understand-executor-ui/report.json` 的 `api_5xx` 由 4 条降为 0 条

### [x] ARC-07 · 前后端契约靠手写，死字段无法被发现

- 现状：Vue 页面与 FastAPI 路由、Pydantic 字段、平台能力各自维护；局部 PUT 覆盖全字段；时间/HTML/分页各页各写一套。
- 目标：从 OpenAPI 生成 TS 类型与客户端；订阅更新使用真正的 PATCH 或完整回带；统一 UTC 解析、HTML 清洗、分页与能力选项。
- 验收：删除后端字段会让前端编译失败；UI 控件与后端消费者一一对应；开关操作不会重置未编辑字段。
- 子问题：`UI-16`、`UI-17`、`API-01`、`SYNC-02`、`SYNC-04`（OpenAPI→TS 生成、操作路由调用、统一分页与时间格式化已落地并通过契约测试；分页 helper 接线和存量手写路径迁移分别由独立子问题追踪）。
- 结构性验证: 2026-10-21 · `scripts/generate_api_types.py` 从 FastAPI OpenAPI 生成组件类型、成功响应别名、`ApiResponses` 与 `apiRoutes`；`apiCall(operationId)` 消除页面手写 URL。生成器支持 `anyOf/oneOf/allOf/const/enum`，拆解接口因此得到 `BreakdownPending | BreakdownReport` 窄化联合。素材、总览、队列、采集、详情、工作流、评论与文章接口已有 Pydantic 响应契约；`PagedBar` 统一分页，`formatDate/formatDateTime/formatMonthDayTime/formatClock` 统一后端时间显示。`tests/test_api_contract_generation.py` 同时检查字段删除、响应别名、操作路由和前端 401 处 `/api/*` 路径能否命中已注册路由。
- 关闭记录: [evidence:ARC-07] 2026-10-21 · Evidence: `npm run api:check` -> API types are up to date；`npm run typecheck` 与 `npm run build` 通过；`tests/test_api_contract_generation.py` 7 passed，覆盖后端字段删除改变生成契约、操作路由表、响应类型映射和前端 API 路径解析。素材库详情、评论、文章、视频理解、工作流、拆解与队列日志均接入显式响应模型；本机 Chromium 模型状态验收见 `docs/plans/evidence/2026-10-21-model-setup-state/result.json`，桌面与窄屏均无 console/pageerror/5xx、无横向溢出 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1171 passed, 2 skipped

### [x] ARC-08 · 发布、升级、文档与工作区卫生没有统一门禁

- 现状：升级健康检查只看 200；回滚不恢复数据库；审计器可跳过检查；合规文档与实际公开展示不一致。
- 目标：发布前有版本/DB/镜像/健康/回滚证据；工具把“未执行”视为失败；文档状态与公开仓库、演示站、许可证口径一致。
- 验收：升级到错误版本会失败并回滚；审计报告明确列出 skipped 且退出码非 0；合规文档与官网/GitHub 状态一致。
- 子问题：`OPS-01`、`OPS-02`、`OPS-03`、`OPS-04`、`OPS-05`、`OPS-06`、`OPS-07`、`OPS-08`、`OPS-09`、`OPS-10`、`OPS-11`、`OPS-12`、`OPS-13`、`OPS-14`、`OPS-15`、`OPS-16`、`OPS-17`、`OPS-18`、`OPS-19`、`OPS-20`、`OPS-21`、`OPS-22`、`OPS-23`、`OPS-24`、`OPS-25`、`OBS-05`、`CFG-30`。
- 结构性验证: 2026-10-19 · 升级健康探针已按目标版本与 `db_in_sync` 校验，回滚先恢复 DB 且不可逆迁移阻止自动回滚；宣传片审计器收敛为一份 canonical 实现并要求显式 required checks；官网部署脚本校验本地 demo 产物与线上 `/demo/`；MCP 依赖已进入验收环境；工作区状态有只读门禁。
- 关闭记录: 2026-10-21 · Evidence: 升级健康探针、回滚数据库、updater 备份恢复、宣传片审计和 Skills 表面测试覆盖门禁；本轮补齐源码部署的安装/升级/回滚同一事实来源（Compose 解析值、配对 API/worker、先校验后停服、SQLite 原子恢复），并让源码升级在重启前原子重建前端正式包，`tests/test_deployment_contract.py` 17 passed。真实 Docker 卷恢复、真实 PostgreSQL 特殊字符密码、完整源码 tag 切换与 NAS 正式版升级仍分别在 OPS-12、CFG-21、OPS-13、OPS-14/OBS-05 中保持未关闭；结构机制已被测试约束，不把这些运行态证据算作已完成 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1133 passed, 0 skipped；`cd web && npm run build` 成功

### [x] ARC-10 · 前端没有统一的布局、视口与列表契约

- 现状：页面骨架把固定侧栏直接写进 CSS 网格；宽表没有统一滚动容器；演示站有一套窄屏规则，真实工作台另一套，路由级视口回归也不存在。任何新页面都可能重新把页面撑宽。
- 目标：布局骨架负责“侧栏/顶部导航/主区”的断点切换；宽表统一走 `.ui-table-scroll`；列表分页、总数与路由筛选共用一条契约；每次页面改动都有 390/768/1440 的溢出回归。
- 验收：三个断点下九个工作台页面 `scrollWidth <= innerWidth`；页面级无超出视口的元素或被裁切按钮；列表总数来自后端聚合、筛选变化重置页码、无 query 的路由进入清空旧筛选；全部后端时间字符串经统一解析器显示；桌面侧栏与窄屏顶部导航按断点切换。
- 子问题：`UI-01`、`UI-02`、`UI-03`、`UI-04`、`UI-06`、`UI-09`、`UI-10`、`UI-11`、`UI-12`、`UI-13`、`UI-14`、`UI-15`、`UI-18`、`UI-19`。
- 结构性验证: 2026-10-19 · `Layout.vue` 在 `<=820px` 隐藏侧栏、显示顶部导航；`.ui-main/.ui-content` 统一 `min-width: 0`；`ui.css` 提供 `.ui-table-scroll` 并在总览落地；`/api/assets` 用同一条筛选 SQL 的 `X-Total-Count` 驱动分页，前端由路由 query watcher 统一重查并把页码归零；`verify_ui.py` 用真实点击逐页检查三档视口，把横向滚动容器内的元素排除在页面级溢出之外，同时单独检查按钮是否被裁切。
- 关闭记录: 2026-10-19 · Evidence: `docs/plans/evidence/2026-10-19-responsive/result.json` 显示 390/768/1440 三档九页全部通过，`offenders` 与 `clippedButtons` 均为空；修复前同一脚本在 390 总览为 `scrollWidth=493`（表格 432px 撑宽），修复后为 390。素材库分页与筛选证据见 `docs/plans/evidence/2026-10-19-asset-paging/result.json`：70 条素材首屏 60、第二页 10、页头“共 70 条”，带 `platform=bilibili` 进入为 0 条，点导航“素材库”清空后回到 60 条 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1106 passed, 0 skipped

## P0 · 安全红线

### [x] SEC-01 · `/api/events/stream` 未鉴权

- 严重级别: P0
- 架构根因: ARC-01
- 计划任务: T0.2
- 证据: `platform-api/app/main.py:119-123` 直接 `StreamingResponse(subscribe())`；2026-10-18 在隔离 SQLite 实例（`:9200`）用 `curl --max-time 2 /api/events/stream` 实测无 Cookie/Token 返回 `HTTP 200`，收到 `event: hello`，随后按预期超时保持连接。
- 影响: 同网段任何人都能订阅 `asset_status`、`sync_done`、`crawl_done` 等事件，泄露任务与素材动态。
- 验收标准: 未登录返回 401；登录后可以收到事件；路由清单测试把 SSE 归类为 admin-only；前端不再回退到匿名连接。
- 修复方向: 使用默认拒绝的 admin router；SSE 接入认证依赖；事件通过 outbox 传递，不再依赖 API 进程内队列。
- 关闭记录: 2026-10-18 · Evidence: `uv run pytest tests/test_route_security.py -q` -> 1 passed；隔离实例 `curl --max-time 3 /api/events/stream` -> 401 `未登录或会话已过期`，不再返回 hello · Regression: `uv run pytest tests/ -q -rs --disable-warnings` -> 866 passed, 1 skipped

### [x] SEC-02 · 文章正文 `v-html` 未消毒，存在存储型 XSS

- 严重级别: P0
- 架构根因: ARC-01
- 计划任务: T1.1
- 证据: `platform-api/app/modules/article_import.py:104-121` 保存原始 `str(content)`；`platform-api/web/src/pages/Assets.vue:218` 用 `v-html="article.html"` 渲染。
- 影响: 恶意公众号文章可执行脚本，读取管理员 `localStorage` token，进而调用全部管理 API。
- 验收标准: 导入含 `<script>`、`onerror`、`javascript:` 链接的文章后，DOM 中不保留危险节点；后端保存的是白名单化 HTML；前端再加 DOMPurify 作为第二道防线；XSS 回归测试通过。
- 修复方向: 后端使用 `nh3`/`bleach` 白名单清洗；原始响应放 `raw_payload`，不直接进入展示字段；前端统一 `SafeHtml` 组件。
- 关闭记录: 2026-10-18 · Evidence: `uv run pytest tests/test_article_import.py -q` 覆盖 script/onclick/onerror/javascript；本机 Chromium 打开恶意文章后 `window.__xss=null`，`.safe-html` 内 `scriptCount=0`，链接 `javascript:` 被移除；`cd web && npm run build` passed · Regression: `uv run pytest tests/ -q` -> 866 passed, 1 skipped

### [x] SEC-03 · 旧版 LLM API Key 明文写入 `system_setting`

- 严重级别: P0
- 架构根因: ARC-01 / ARC-03
- 计划任务: T1.5
- 证据: `platform-api/app/api/system.py:195,206-219` 允许 `llm_api_key` 并直接 `row.value = str(value)`；当前本地库该键为 0 行，但代码路径仍可写入明文。
- 影响: 违反“所有凭证 AES-GCM 加密”红线；DB 备份、日志或只读数据库访问都会泄露密钥。
- 验收标准: `SystemSetting` 不再接受任何 secret 键；旧 `llm_api_key` 若存在则在迁移中加密转入 `ai_provider` 并清空；API 响应永不回显；秘密扫描测试通过。
- 修复方向: 统一走 `AiProvider` + `SecretStore`；删除旧 `/api/system/settings` 的 LLM/代理写入口；迁移脚本只做一次数据搬迁。
- 关闭记录: 2026-10-18 · Evidence: `PUT /api/system/settings {"llm_api_key":"sk-plain"}` -> 422；SQLite 中 `llm_api_key` 行数 0；0018 迁移已有加密搬迁逻辑；`_resolve_llm` 优先读取 `AiProvider.api_key_encrypted` · Regression: `uv run pytest tests/ -q` -> 866 passed, 1 skipped

## P1 · 核心链路与状态一致性

### [x] EXEC-01 · 下载失败时 job 仍被标记 `done`

- 严重级别: P1
- 架构根因: ARC-02
- 计划任务: T1.2
- 证据: `platform-api/app/workers/handlers.py:300-306` 下载失败只写 asset error 后 `return`；`platform-api/app/workers/runner.py:72-78` 只有抛异常才 `queue.fail`。
- 影响: 素材显示失败，处理队列显示已完成；不重试，`jobs_failed` 不增加，用户无法从队列判断真实情况。
- 验收标准: 下载失败产生 `job=error`（或按错误类型重试），素材状态与 job 终态一致；UI 显示同一条错误；重试按钮可用。
- 修复方向: handler 返回 `JobOutcome` 或抛 `RetryableJobError`/`FatalJobError`；禁止用普通 `return` 表示失败。
- 关闭记录: 2026-10-18 · Evidence: `tests/test_download_handler.py` 下载失败返回 `JobOutcome(ok=False)`；`tests/test_execution_plane.py::test_runner_exception_reconciles_asset_immediately` 经 runner 异常路径后 job=`error`、asset=`error` · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 897 passed, 1 skipped

### [x] EXEC-02 · sync / crawl 业务失败被 worker 当成成功

- 严重级别: P1
- 架构根因: ARC-02
- 计划任务: T1.2
- 证据: `platform-api/app/workers/handlers.py:453-466` 不检查 `run.status`；`sync_service.py:47-78`、`crawl_service.py:84-99` 会返回 `error` run；runner 随后 `queue.complete`。
- 影响: 处理队列、看板和重试体系看不到业务失败；账号掉线/风控期间会表现为“同步已完成但 0 条”。
- 验收标准: `SyncRun/CrawlRun=error` 时 job 必须进入 error 或重试队列；看板同时区分 job 失败和 run 失败；失败原因可从 UI 查到。
- 修复方向: 领域服务返回终态结果；执行适配层校验终态；runner 只对成功 outcome 调 `complete`。
- 关闭记录: 2026-10-18 · Evidence: `tests/test_execution_plane.py::test_real_sync_service_error_marks_job_error_not_done` 无凭证 sync -> job=`error`、SyncRun=`error` 且 job_id 可追溯；`test_real_crawl_service_error_marks_job_error_not_done` 无账号采集 -> job=`error`、CrawlRun=`error` · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 897 passed, 1 skipped

### [x] EXEC-03 · 手动同步在 API 进程内同步执行，且没有 stale run 对账

- 严重级别: P1
- 架构根因: ARC-02
- 计划任务: T1.3
- 证据: `platform-api/app/api/subscriptions.py:185-198`、`followed_creators.py:319-336` 直接 `await run_subscription_sync`；`sync_service.py:37-45` 只创建 `running`，无 janitor。2026-10-17 本地库实测有 1 条 `sync_run` 已卡 11,694 分钟。
- 影响: 长同步占用 API、可能被反向代理超时；API 重启留下永久 `running`；与“API 只做轻活”红线冲突。
- 验收标准: 手动同步返回 `202 + job_id`；API 不再直接跑平台抓取；`SyncRun/CrawlRun` 有 `job_id`、`heartbeat_at`、`finished_at`；超时运行被对账为 error 并可重试。
- 修复方向: 统一命令入口 `enqueue_sync()`；增加 run reconciler；前端轮询 job/run 状态。
- 关闭记录: 2026-10-18 · Evidence: `tests/test_execution_plane.py::test_manual_sync_returns_202_and_api_does_not_call_platform` -> 202 且 fetch 调用 0 次；stale sync/crawl/probe 与健康心跳用例通过；本机 Chromium 提交后 job/run 成功，截图 `docs/plans/evidence/2026-10-18-execution-plane/sync-submitted-1440.png`、`sync-history-success-1440.png` · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 897 passed, 1 skipped

### [x] EXEC-04 · 自动爆款拆解可能先于转录/视频理解执行

- 严重级别: P1
- 架构根因: ARC-04
- 计划任务: T3.1
- 证据: `platform-api/app/workers/handlers.py:330-338` 下载完成后立即入队；`auto_breakdown.py:72-84` 同优先级入队 transcribe/understand/breakdown；`breakdown_service.py:316-349` 不检查前置，缺转录时仍出报告。
- 影响: 自动报告降级、`understanding_available=false`、重复调用模型、用户看到“已拆解”但内容不完整。
- 验收标准: 自动拆解只在所需步骤成功后执行；强制重跑也遵守依赖；没有前置时显示 `waiting_prerequisite` 而不是生成空报告。
- 修复方向: 引入 pipeline DAG；拆解 handler 检查 step 状态；自动加工只注册步骤，不直接抢跑。
- 关闭记录: 2026-10-19 · Evidence: `tests/test_workflow_engine.py::test_breakdown_waits_for_transcript_and_understanding` 断言拆解 `waiting_prerequisite` 且 `job_id is None`；`test_breakdown_service_refuses_without_understanding` 验证无视频理解时 LLM 调用次数为 0；`test_transcribe_success_releases_understand`、`test_understand_success_releases_breakdown` 验证逐级推进；`test_force_rerun_keeps_prerequisites` 验证强制重跑不绕依赖；`test_existing_target_is_not_rebilled_without_force` 验证重复请求不重复计费；`test_runner_releases_next_step_only_after_success` 走真实 runner 路径。本机 Chromium 证据 `docs/plans/evidence/2026-10-19-workflow-dag/result.json` 显示拆解页“等待前置步骤”且不显示“拆解中…”，双视口截图非空、无控制台/页面/5xx 错误 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1106 passed, 0 skipped

### [x] EXEC-05 · 素材进行中状态在 job 失败后不会立即对账

- 严重级别: P1
- 架构根因: ARC-02
- 计划任务: T1.2
- 证据: `platform-api/app/services/asset_state.py:77-90` 只在 30 分钟且无活任务时复位；handler 在 `downloading/transcribing/analyzing` 后抛异常不会立即写回 asset error。
- 影响: 任务已经失败，UI 仍显示“下载中/转录中”最多 30 分钟，用户重复点击或误判卡死。
- 验收标准: job 进入终态时立即把对应 asset 状态写成 `error`/`done`；janitor 只作为崩溃兜底；回归测试覆盖异常路径。
- 修复方向: 执行适配层统一 `on_job_terminal()`；handler 不再各自维护三套状态落库。
- 关闭记录: 2026-10-18 · Evidence: runner 的 `JobOutcome` 失败与 handler 抛异常两条路径均调用 `reconcile_job_terminal`；`tests/test_execution_plane.py::test_runner_exception_reconciles_asset_immediately` 验证 `downloading -> error`；`test_foundation_service.py` 覆盖业务失败 outcome · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 897 passed, 1 skipped

### [x] EXEC-06 · 模型探测前置失败会让 `probe_status` 永远停在 `testing`

- 严重级别: P1
- 架构根因: ARC-02
- 计划任务: T1.2
- 证据: `platform-api/app/api/model_access.py:206-245` 先写 `testing`；`model_probe.py:290-298` 在模型/供应商/密钥缺失时直接抛 `ValueError`，没有复位；`ModelAccess.vue:833-853` 在 testing 时禁用按钮，`875-889` 轮询最多约 7 分钟后静默停止。
- 影响: 模型卡死，用户无法重新检测；能力状态与真实结果不一致。
- 验收标准: 前置失败写 `failed` + `probe_error`；worker 重试耗尽后状态可恢复；前端提供重新检测；超时 testing 被 janitor 回收。
- 修复方向: probe 使用统一 job outcome；所有异常路径写终态；增加 `probe_started_at` 和超时回收。
- 关闭记录: 2026-10-18 · Evidence: `tests/test_model_probe.py::test_probe_without_key_marks_failed_not_testing` 通过；`tests/test_execution_plane.py::test_runner_failed_probe_leaves_testing_state`、`test_stale_probe_is_failed` 验证 `testing -> failed` 且清空 `probe_started_at`；迁移 0023 增加该字段 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 897 passed, 1 skipped

### [x] EXEC-07 · 删除素材只删 DB 行，不清理磁盘文件

- 严重级别: P1
- 架构根因: ARC-05
- 计划任务: T1.4
- 证据: `platform-api/app/api/skills.py:418-447` 写 `DeletionAudit` 后 `db.delete(asset)`，没有任何文件删除或清理 job。
- 影响: 数据库记录消失但视频/音频/封面仍留在存储根，长期形成不可见孤儿文件；审计说已删除但磁盘未删。
- 验收标准: 删除请求先软删除/标记，worker 清理文件后再物理删除；失败可重试；删除后文件不存在，素材详情 410/404；审计记录完成状态。
- 修复方向: `AssetLifecycleService` + `delete_asset` job + `deleted_at`；API 不直接物理删除。
- 关闭记录: 2026-10-18 · Evidence: `DELETE /api/assets/1` 返回 202 + `job_id`，软删除后列表隐藏、详情/model-calls 404；worker 执行 `delete_asset` 后源文件、素材行、转录、分析均不存在，`deletion_audit.status=completed`；`tests/test_storage_lifecycle.py` 14 passed；截图 `docs/plans/evidence/2026-10-18-storage-lifecycle/asset-hidden-after-delete-1440.png` · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 912 passed, 1 skipped

### [x] SYNC-01 · 博主“立即同步”仍可能读 15 分钟缓存

- 严重级别: P1
- 架构根因: ARC-02 / ARC-03
- 计划任务: T1.3
- 证据: `platform-api/app/services/sync_service.py:129-166` 对 creator 订阅使用 fetch cache；`FollowedCreators.vue:695-708` 的 `syncRow` 没有 force 参数。
- 影响: 用户点“立即同步”得到旧数据，误以为平台没有新内容。
- 验收标准: 手动同步传 `force=true` 或明确显示“使用缓存”；强制刷新仍受风控冷却约束，但 UI 如实提示。
- 修复方向: 命令 payload 增加 `force`；缓存策略属于服务参数，不由 UI 猜测。
- 关闭记录: 2026-10-18 · Evidence: `tests/test_execution_plane.py::test_manual_sync_force_reaches_service` 先写 creator 缓存再手动同步，fetch 次数仍加 1，证明 force 穿透；`test_followed_creators_api.py` 断言 payload `force: true` · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 897 passed, 1 skipped

### [x] EXEC-15 · 转录占满 worker 槽位时，采集/下载一条都领不到活

- 严重级别: P1
- 架构根因: ARC-02
- 计划任务: T1.2
- 发现于: 2026-12-09 NAS v1.0.32，用户在网页上点「立即采集」后队列里 crawl 一直 `queued`、页面无反应
- 证据: `app/workers/runner.py` 当时只有 `worker_concurrency` 一个池（NAS 上配 2），每个槽都调 `queue.claim(db)` 不限类型；`NAS job_queue` 实测 `transcribe` 两条各跑近两小时（avg 863s / max 7886s），两个槽全被占住。`queue.claim` 的 `order_by(priority, id)` 只在**已经拿到行之后**排序，槽位不空时压根不会去领，所以给 crawl 提优先级没有任何用。第二层原因更隐蔽：`transcribe_parallel` 默认 1，转录任务在 `asyncio.to_thread` 里等 whisper 的 `threading.Semaphore`，于是两个「正在跑」的槽里有一个其实在空转等锁，却同样占着池子——**光调大 `worker_concurrency` 也不解决**，加上的新槽还是会被转录抢走。
- 影响: 一条长转录能让采集、下载、评论、同步、指标刷新、AI 分析全部停摆数小时，且没有任何报错或告警；用户看到的是「点了没反应」，与真实原因（池子被占）完全对不上。
- 验收标准: 长任务占满时短任务仍能领到活；长短任务的槽位数各自独立可配；存量部署只配了 `PLATFORM_WORKER_CONCURRENCY` 时升级后合计槽位不减少；有直系回归测试。
- 修复方向: 把池子按**实测耗时量级**拆成两条独立计数的车道（HEAVY：转录/视频理解；LIGHT：其余全部），车道是 `queue.claim(job_types=...)` 的**领取范围**划分而不是排序划分；旧 `PLATFORM_WORKER_CONCURRENCY` 保留为回退，按 1:(n-1) 分摊。
- 关闭记录: 2026-12-09 · 发布 v1.0.34。新增 `app/domain/jobs.py`（`LANE_HEAVY`/`LANE_LIGHT`/`HEAVY_JOB_TYPES`/`lane_of`/`job_types_for_lane`），分组依据是 NAS 生产库真实统计（`status IN ('done','dismissed')` 且 `locked_at IS NOT NULL`）：`transcribe` avg 863s、`understand_video` avg 317s 进长任务；`download` avg 仅 23s（max 416s 属慢链路个别）留在短任务。`runner.py` 改为 `_start_lane_loops()` 按车道起槽位、每条循环只在自己的类型集合里 `queue.claim(db, job_types=...)`；`lane_slots()` 支持两条新键独立配置、只配一条时另一条走默认、都没配时把旧 `worker_concurrency` 按 1:(n-1) 分摊且各车道下限 1（配 0/负数也不会把某类任务静默关死）。默认 (1, 3)。Evidence:`tests/test_worker_lanes.py` 15 条，其中 `test_crawl_claimable_while_transcribe_queue_is_backed_up` 是用户现象直系回归（8 条高优先级 transcribe 堆着，crawl 仍能领到），`test_light_lane_never_grabs_a_transcribe_even_if_it_is_the_only_job` 与 `test_heavy_lane_never_grabs_crawl` 钉双向隔离，`test_legacy_concurrency_is_split_not_dropped` 钉存量合计槽位不变；`tests/test_deployment_contract.py::test_compose_passes_lane_slots_to_worker` 钉 compose 透传（命令输出 `38 passed`，其中车道文件 `15 passed`）（漏了的表现是用户改了 `.env` 却不生效且无报错）。四次**变异验证**——两条车道都传 `list(HANDLERS)` → 红；`job_types_for_lane` 无视车道 → 红；`lane_slots()` 忽略旧 `worker_concurrency` → 红；compose 漏透传 → 红；恢复后全绿。**v1.0.34 NAS 真机**：worker 启动日志 `车道：长任务 1 槽（transcribe, understand_video），短任务 3 槽（analyze, breakdown, crawl, delete_asset, download, fetch_comments, probe_model, refresh_metrics, sync）`；验证时队列正好处于原故障形态（3 条 transcribe 在跑 + 3 条 sync 同时跑），在此状态下经 MCP 建真实采集任务，job 3143 `queued 06:06:05 → running 06:06:11 → done 06:06:17`（6 秒），`crawl_run` 13 记 `fetched=3 added=3` 并落 3 条真实作品（BV1qeaGz8EZ2 / BV1K5411m7bd / BV18VX5BsEX7）；旧版下这条 job 会一直排队到那条两小时的转录结束。详见 `docs/plans/evidence/2026-12-10-worker-lanes/`。 · Regression: `uv run pytest tests/ -q` -> 1799 passed, 2 skipped；NAS v1.0.34 上 `/api/system/version` = v1.0.34、`db_revision=db_head=0039`、`db_in_sync=true`，`.env` 已 pin `PLATFORM_VERSION=v1.0.34`，api/worker/updater/边车四个容器均在 v1.0.34。
- 残留: 长任务车道本身**没有**在 v1.0.34 上跑通过一次成功的转录（验的是「转录占着槽时采集照样能跑」，不是「转录在新版跑得通」；转录在 NAS 上长期失败是另一条独立问题）。`understand_video` 只是按实测耗时被分进长任务车道，未真机跑过。把 `PLATFORM_WORKER_LIGHT_SLOTS` 调大后的资源压力未测，只在默认 (1,3) 下观察。只验了 bilibili 采集链路。

### [x] CRAWL-04 · MCP 能触发采集，但拿不回采集结果

- 严重级别: P2
- 架构根因: ARC-03
- 计划任务: T2.2
- 发现于: 2026-12-09 用户提问「这个搜索接口 MCP 是否可以调用呢」，真机核实（NAS v1.0.32）
- 证据: `app/core/agent_manifest.py:83-88` 的 `search_assets` → `GET /api/skills/assets` → `app/api/skills.py:91` `select(MediaAsset, ContentItem).join(...)`。**内连接 `media_asset`** 是根因：没有素材行的内容在 MCP 上完全不可见。实测 `create_crawl_task(to_candidate=false)` + `run_crawl_task` → `list_crawl_runs` 显示 `fetched=3 / added=3`，但 `search_assets(platform=bilibili)` 返回 `count=0`；把 `to_candidate` 改成 `true` 重跑后，同样两个作品才出现在 `search_assets` 里（asset 9800/9801）。数据层也没有按任务查内容的接口：`ContentItem.source_id` 存了 `crawl_task.id`，但 `/api/assets` 与 `/api/skills/assets` 都不接受 `source_kind`/`source_id` 过滤（`app/api/assets.py:255-285` 只到 `source_kind`）。
- 影响: 远程 Agent 的典型用法「搜一下 XX 平台最近有哪些热门」**做不到**——`search_assets` 是搜**素材库已有内容**（`MediaAsset join ContentItem`），不是搜平台。Agent 只能：①先建 task 并 `to_candidate=true`，强行把每条搜索结果都变成下载候选（会真的下视频、占磁盘），再 `search_assets` 读回来；②或者只拿 `list_crawl_runs` 看 `fetched/added` 这两个数字，**拿不到标题/链接/播放量**。`#7` 实测还留下 2 个 download 任务（3096/3097）指向已清理的素材。
- 验收标准: 有一个 MCP 工具能「给平台 + 关键词，直接返回匹配内容的标题/链接/作者/播放量，不落库、不建下载任务」。或者 `list_crawl_runs` 之外提供按 `task_id` 查本次抓到内容的接口（`ContentItem.source_kind='crawl' AND source_id=:task_id`）。
- 修复方向: 优先加一个只读的「试搜」入口（直接调 `crawler.search()` 并返回，不入库）；退一步在 `search_assets` 里把 `media_asset` 改成外连接，并接受 `source_kind`/`source_id` 过滤。注意：试搜会真打平台接口，需要限流和账号 cookie 校验，不能做成无鉴权公网刷接口。
- 现状说明: 这是**能力缺口**，不是回归，也不是 v1.0.32 引入的。采集链路本身正常（见 CRAWL-03 的验收证据）。
- 关闭记录: 2026-12-09 · 发布 v1.0.33。按「修复方向」里优先的那条做了：新增两个只读工具。`search_platform`（`GET /api/skills/crawl-tasks/search`）试搜，直接把 `crawler.search()` 的结果返回给调用方，不落库、不建任务、不下载；没可用账号 409 并提示去登录，平台侧抓取失败 502。`list_crawled_contents`（`GET /api/skills/crawl-tasks/contents`）查 `source_kind='crawl'` 的内容，按 `source_id`（=`crawl_task.id`）可回溯「这个任务抓到了什么」，有没有 `media_asset` 行都能查到，有则带出 `asset_id`。两者同时挂在 admin REST 与 `sk-` Key 两条通道，登记进 `agent_manifest.SKILL_TOOLS`，MCP 侧为薄封装。Evidence:`tests/test_keyword_search.py` 18 条；三次**变异验证**——把 `list_crawled_contents` 改回内连接 `media_asset` → 5 红；让试搜偷偷落库 → 1 红；只回成功不回 `items` → 2 红；恢复后全绿。**v1.0.33 NAS 真机**：走真实 MCP `tools/call`，局域网与公网各跑一遍，试搜 9/9 通过（返回 5 条真实标题+BV 号+播放量）、「建任务→跑 worker→取结果」13/13 通过（`fetched=5 added=5`，`list_crawled_contents` 取回 5 条，`has_asset` 全 false）；对照组 `search_assets` 在同批内容上 `count=0`、交集 0，正是本缺陷的直接证明。公网鉴权：无 Key/错 Key → 401，有效 Key → 200。MCP 工具 49 → 51，老工具与 3 个 resource 均回归正常。详见 `docs/plans/evidence/2026-12-09-mcp-keyword-search/`。 · Regression: `uv run pytest tests/ -q` -> 1783 passed, 2 skipped；NAS v1.0.33 上 `/api/system/version` = v1.0.33、`db_in_sync=true`、`/healthz` 200、worker 正常。
- 残留: 只验了 bilibili。douyin / xhs / kuaishou / zhihu 走的是需要运行时签名或受管浏览器的另一条分支，未真机跑过——不能从 bilibili 通过推断它们也行。

### [x] CRAWL-01 · 关键词采集周期没有调度器

- 严重级别: P1
- 架构根因: ARC-02 / ARC-03
- 计划任务: T2.2
- 证据: `platform-api/app/api/crawl_tasks.py:22-32` 有 `interval_minutes`/`enabled`；`web/src/pages/Crawl.vue:108-114` 有每小时/每天/每周；`platform-api/app/core/scheduler.py:128-141` 只调度账号体检、订阅、浏览器清理和缓存清理。
- 影响: UI 承诺周期运行，实际只有“立即运行”；采集任务不会自动产出。
- 验收标准: 到期 `enabled` 任务自动入队；失败按 `last_attempt_at` 退避；删除/停用不再入队；有调度测试。
- 修复方向: 统一到期扫描器 + `CrawlTask.last_attempt_at`；与订阅共用 dedupe/退避 helper。
- 关闭记录: 2026-10-18 · Evidence: `app/core/scheduler.py::enqueue_due_crawl_tasks` 已接入 5 分钟扫描；`tests/test_capabilities_and_commands.py` 验证到期任务只入队一次、写入 `last_attempt_at`，停用/沉默期账号不入队；隔离实例执行扫描得到 `jobs=1`、`last_attempt_at=2026-10-18T23:58:03.560903`，见 `docs/plans/evidence/2026-10-18-capabilities-scheduling/scheduler-result.json` · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 938 passed, 1 skipped（缺 `mcp`）

### [x] CRAWL-02 · 关键词采集“抓评论”开关完全没生效

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.2
- 证据: `platform-api/app/services/crawl_service.py:90-97,123-125` 传了 `with_comments` 给 crawler.search，但 `modules/crawler/__init__.py:13-25` 完全忽略；入队评论时没有传 `bypass_gate=task.with_comments`。
- 影响: 开关打开不会绕过评论门控；开关关闭仍可能因全局门控抓评论；UI 与真实行为相反。
- 验收标准: 关闭时绝不入队评论；打开时按 force 语义入队；所有平台白名单/去重仍生效；两种模式各有测试。
- 修复方向: 用 `comment_mode: off|gate|force` 取代含糊布尔；crawl 和 subscription 统一映射。
- 关闭记录: 2026-10-18 · Evidence: `CrawlTask.comment_mode` + `app/services/comment_gate.py::enqueue_comment_jobs(mode=...)`；`tests/test_crawl_mode_consumption.py` 覆盖 off/gate/force，`tests/test_comment_policy.py` 覆盖共享策略；本机 Chromium 保存后 API 返回 `comment_mode=force`，截图 `docs/plans/evidence/2026-10-18-capabilities-scheduling/crawl-list-1440.png` · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 938 passed, 1 skipped

### [x] CRAWL-03 · 采集条目缺 `external_id` 会静默吞内容

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.2
- 发现于: 2026-12-09 NAS 首次真实触发关键词采集（`crawl_task` 此前 0 行，这条链路从没跑过）
- 证据: `app/modules/crawler/client.py` 里 `search_bilibili` 无条件写 `r.get("bvid", "")`（第 73 行），`search_douyin` 只判 `if not aw: continue` 不查 `aweme_id`（第 115 行），`search_xhs` 不查 `n.get("id")`（第 164 行）；只有 `kuaishou._normalize_feed` 做了 `if not photo_id: return None`。实测 B 站搜索「AI编程」20 条里 1 条 `bvid` 为空，入库成 `content_item.id=9941`，`external_id=''`、`url='https://www.bilibili.com/video/'`。
- 影响: 两层。①死链——`url` 指不回任何作品，这条素材永远下载不了。②**静默吞内容**（真正严重）：`content_item` 上有唯一约束 `uq_content_item_platform_external_account (platform, external_id, account_id)`，空 id 命中它，此后**任何**同样没有 id 的作品都被 `_upsert` 判成「已存在」直接丢弃。所有无 id 条目共用一个身份，越抓越少，界面上只表现为「少了几条」。`crawl_run` 上就是 `fetched=20 / added=19` 这种差值。
- 验收标准: 无 `external_id` 的条目在入库前被丢弃且留 WARNING；`fetched == added`（没有其他过滤时）；不产生死链；数字型 id（抖音）不被误杀。
- 修复方向: 放在 `crawler.search()` 这个所有平台的唯一出口统一过滤，不逐平台补——逐平台补一定会漏下一个。
- 关闭记录: 2026-12-09 · 发布 v1.0.32。Evidence: `tests/test_crawler_missing_external_id.py` 5 条通过，其中一条按真实响应复现（20 条里 1 条无 bvid）；**变异验证**把过滤函数改成直接返回原列表 → 3 条红（`test_search_drops_items_without_external_id`、`test_search_logs_how_many_were_dropped`、`test_bilibili_empty_bvid_never_reaches_upsert`），恢复后全绿。**v1.0.32 出厂镜像真机复验**：`fetched=17 / added=17`、`external_id=''` 0 条、死链 0 条，日志 `采集到 3 条没有 external_id 的条目，已丢弃`；`to_candidate=true` 时 `fetched=2/added=2` → 2 素材 + 2 下载任务 → 1.75GB / 2h24m 视频落盘（ffprobe 校验）。详见 `docs/plans/evidence/2026-12-09-crawl-chain-acceptance/`。 · Regression: `uv run pytest tests/ -q` -> 1765 passed, 2 skipped；NAS v1.0.32 上 `/api/system/version` = v1.0.32、`db_in_sync=true`、MCP 49 工具 + 3 资源可读、近 24h 失败任务 0。

### [x] CFG-01 · 全局同步随机区间对绝大多数订阅无效

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: `platform-api/app/models.py:151` 的 `interval_minutes` 非空默认 360；`api/subscriptions.py:35` 默认 360；`core/scheduler.py:97-100` 只有 0/NULL 才用全局随机区间；`Settings.vue:241-248` 文案却说“未单独设置时使用全局随机区间”。
- 影响: 设置页的随机同步区间永远不生效，所有订阅固定 360 分钟，且没有提示。
- 验收标准: 新订阅未显式设置时 `interval_minutes=NULL`，调度器读取全局区间；显式设置仍固定；迁移旧数据后 UI 能区分“继承”和“固定”。
- 修复方向: 字段改 nullable；API schema 用 `int | None`；迁移回填明确值或 NULL；前端显示继承标记。
- 关闭记录: 2026-10-18 · Evidence: `Subscription.interval_minutes` 新行为 `NULL`，`SubscriptionIn` 为 `int | None`；`resolve_subscription_interval()` 在调度器读取全局随机区间；迁移 `0025` 真实 PostgreSQL 验证 nullable；本机 Chromium 显示“继承全局随机区间”，API 回传 `interval_minutes=null` · Regression: `uv run pytest tests/test_capabilities_and_commands.py tests/test_migration_0025_capabilities.py -q` -> 8 passed；`tests/` -> 938 passed, 1 skipped

### [x] CFG-02 · 全局“自动转录/自动速览”对订阅内容失效

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: `platform-api/app/models.py:158-159` 订阅字段非空默认 `False`；`services/auto_process.py:35-50` 只有 `None` 才回退全局默认，订阅行永远以 `False` 覆盖；`test_auto_process.py:51-57` 还把该错误行为当成预期。
- 影响: 设置页全局开关只对 crawl/import 内容可能生效，对收藏/博主同步无效。
- 验收标准: 订阅未覆盖时使用全局默认；显式关闭仍覆盖；测试覆盖“全局 True + 订阅未设置 = True”；UI 显示继承/覆盖状态。
- 修复方向: 改三态 nullable 或独立的 override 表；重写测试语义。
- 关闭记录: 2026-10-18 · Evidence: `auto_transcribe/auto_analyze` 改为 nullable；`auto_process_flags()` 对 `None` 回退全局、`False` 保持显式关闭；新增“全局 True + 订阅未设置 = True”用例；UI 提供“继承全局/开启/关闭” · Regression: `uv run pytest tests/test_auto_process.py tests/test_subscription_settings.py -q` -> 17 passed；`tests/` -> 938 passed, 1 skipped

### [x] CFG-03 · 订阅“下载画质”是死字段

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.2
- 证据: `platform-api/app/models.py:165`、`api/subscriptions.py:44,76`、`FollowedCreators.vue:254-260` 都有 `download_quality`；worker、B站 playurl、抖音直链和 yt-dlp 路径没有任何读取点。
- 影响: 用户选 1080P/720P/仅音频不生效，且无提示。
- 验收标准: `best/1080/720/audio` 通过 `DownloadPolicy` 传入对应平台下载器；不支持画质的平台在创建时返回 422 或在 UI 标明；测试覆盖每种策略。
- 修复方向: 平台能力注册表声明 `supported_qualities`；下载服务只接受 `DownloadPolicy`，不接受 UI 自由字符串。
- 关闭记录: 2026-10-18 · Evidence: `DownloadPolicy` 从队列 payload 传入 worker；B站 playurl/DASH 限高、抖音码率档限高、yt-dlp `height<=` 均生效；平台能力接口拒绝抖音 `audio`；`tests/test_download_policy.py` 覆盖三路径 · Regression: `uv run pytest tests/test_download_policy.py tests/test_bilibili_download.py tests/test_douyin_bitrate_download.py -q` -> 17 passed；`tests/` -> 938 passed, 1 skipped
### [x] CFG-04 · 系统设置里的代理字段无效，Compose 也不透传代理

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: `platform-api/web/src/pages/Settings.vue:619,764-770` 保存 `proxy_url`；`api/system.py:195` 允许；`core/outbound.py:13-22` 只读 `settings.outbound_proxy`/`platform_proxies`；`docker-compose.yml:13-26,53-57` 未传代理环境变量。
- 影响: 网页设置代理不生效；生产按 `.env` 配置代理也可能进不了容器。
- 验收标准: 代理只有一个权威来源；API/worker 都能读到；下载、封面、平台请求按平台策略走代理；设置页不再展示无效字段。
- 修复方向: 代理归类为部署级秘密配置，使用环境变量/keyfile，不由普通 `SystemSetting` 保存；Compose 显式透传。
- 关闭记录: 2026-10-18 · Evidence: 已删除系统设置里的 `proxy_url` 写入与前端死代码，代理唯一来源为 `PLATFORM_OUTBOUND_PROXY` / `PLATFORM_PLATFORM_PROXIES`；`docker-compose.yml` 的 API 与 worker 均透传。`app/core/egress.py::client_kwargs/proxy_for` 统一读取该来源，业务出站客户端实测拿到代理参数；`tests/test_egress_boundary.py` 5 passed。 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 977 passed, 1 skipped（缺 `mcp`）；`cd web && npm run build` 成功

### [x] CFG-05 · LLM 配置存在两套读取路径

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T1.5
- 证据: `platform-api/app/modules/analysis.py:51-55` 的 fallback 只读 `settings.llm_*`；`services/understand_service.py:60-76` 读 DB `system_setting` + env；`breakdown_service.py:324-328` 又走另一条。新模型网关只在配置了 assignment 时接管。
- 影响: 设置页改了模型，部分路径生效、部分不生效；迁移模型后仍可能走旧配置。
- 验收标准: 所有 LLM 调用只经 `ModelAccessService`；环境变量只用于首次 seed provider，不作为运行时第二通道；删除旧 `llm_*` 入口。
- 修复方向: `AiProvider` 唯一供应商来源；`ModelAssignment` 唯一路由来源；legacy 路径返回明确迁移错误或自动迁移。
- 结构性验证: 2026-10-18 · 新增一次性 `claim_legacy_llm_settings()`：启动时幂等认领 DB/环境变量里的旧 `llm_*`，密钥加密进 `AiProvider`，模型与三个工作槽位建成显式实体，认领后删除旧 KV 与加工页模型选择键；只填空槽位，不覆盖已手动配置的分配。存量 0018 迁移“有分配但能力为空”的模型补为 `legacy` 能力（可运行、明确未检测），供应商连接或协议变化后自动转 `stale`。分析、判类、视频理解、拆解四条业务链全部只经 `ModelAccessService`；模块层直连 HTTP 的 fallback 已删除。`/api/system/settings/test-llm` 与 `provider/vision_model/classify_model` 加工配置入口一并移除。0018 迁移改为冻结当时的默认值，不再依赖运行期配置注册表。
- 关闭记录: 2026-10-18 · Evidence: `uv run pytest tests/test_legacy_llm_migration.py tests/test_model_access_routing.py tests/test_model_routing_integration.py tests/test_llm_settings.py tests/test_model_access_api.py tests/test_migration_0018_model_access.py -q` -> 45 passed；新旧路径契约覆盖密钥密文、重复启动无写入、不覆盖手动分配、缺密钥/缺模型名可操作分歧、不可读旧密文替换、探测失败保留待检测、legacy 能力失效、三条业务链真实走到网关；本机 Chromium 见 `docs/plans/evidence/2026-10-18-llm-single-route/result.json`、`models-1440.png`、`assignments-1440.png`、`models-390.png`（已认领的旧模型显示待检测、工作分配卡可直接触发检测、无重复模型入口、无 console/pageerror/5xx、390px 无横向溢出）；Compose 契约测试确认旧 `PLATFORM_LLM_*` 已透传到 API 与 worker · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 995 passed, 1 skipped（缺 `mcp`）；`cd web && npm run build` 成功（仅既有 chunk 体积告警）

### [x] CFG-06 · 订阅来源类型没有按平台能力校验，可能“成功但 0 条”

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.2
- 证据: `platform-api/app/api/subscriptions.py:130-145` 创建订阅只校验账号，不校验 `source_type`；`modules/xhs.py:72-75`、`modules/crawl_platforms.py:137-141` 对不支持的 source_type 直接 `return []`。
- 影响: 用户选择不支持的收藏/合集，接口成功但永远没有数据；UI 与后端能力不一致。
- 验收标准: 平台能力注册表暴露 `supported_source_types`；创建/更新返回 422 并列出可用类型；前端选项由能力接口生成。
- 修复方向: `PlatformCapabilities` + 统一校验；适配器禁止用空列表掩盖不支持。
- 关闭记录: 2026-10-18 · Evidence: `app/domain/capabilities.py` 由 `/api/platforms` 暴露；创建/更新订阅与 remote-sources 均 `422` 拒绝不支持的类型；前端选项来自能力接口；`tests/test_capabilities_and_commands.py` 覆盖小红书 favorite 与微信来源为空 · Regression: `tests/` -> 938 passed, 1 skipped

### [x] CFG-07 · 采集任务 API 缺少平台/数值边界校验

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.2
- 证据: `platform-api/app/api/crawl_tasks.py:22-32,58-99` 的 `CrawlTaskIn` 没有 `limit_per_run` 上下限、`interval_minutes` 上下限、`sort` 枚举；`update_task` 甚至会直接 `setattr` 未经校验的平台字段。
- 影响: 外部客户端可创建不可执行或异常频繁的任务；错误进入队列后才暴露。
- 验收标准: 所有字段有 Pydantic 约束；平台在 `_CRAWL_PLATFORMS`；账号与平台一致；非法值在写入前 422。
- 修复方向: 共享 `CrawlTaskIn` 约束和平台能力校验；API 与 Skills 复用同一 validator。
- 关闭记录: 2026-10-18 · Evidence: 共享 `CrawlTaskCommand` 约束平台、空关键词、sort、limit、interval、comment_mode 与账号可用性；HTTP 与 Skills 均调用 `create_crawl_task`；非法值在写入前 422 · Regression: `uv run pytest tests/test_capabilities_and_commands.py tests/test_crawl_multi_account_phase4.py -q` -> 21 passed

### [x] CFG-08 · Skills 创建采集任务绕过平台与数值校验

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.2
- 证据: `platform-api/app/api/skills.py:191-220` 的 `CreateCrawlBody` 没有 `_CRAWL_PLATFORMS`、`limit_per_run`、`interval_minutes`、`sort` 约束；只校验账号。
- 影响: AI/HTTP 客户端能创建网页无法创建的任务，破坏“API 即产品、三通道能力对等”。
- 验收标准: Skills 与前端共用同一命令 schema/use case；非法平台/数值返回 422；契约测试覆盖两边。
- 修复方向: 把创建采集任务提取为 application command，两个 transport 都调用它。
- 关闭记录: 2026-10-18 · Evidence: `app/application/commands/crawl_task.py` 成为唯一 schema/use case；`api/crawl_tasks.py` 与 `api/skills.py` 复用；MCP 参数同步增加 interval/comment_mode；契约测试证明两边对同一非法输入都返回 422 · Regression: `tests/` -> 938 passed, 1 skipped

### [x] CFG-09 · 旧 LLM 设置 UI 是死代码，入口已指向模型接入

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: `platform-api/web/src/pages/Settings.vue:619,764-792` 保留 `settings`、`saveSettings`、`testLlm`，但模板没有对应表单；模型接入页才是实际入口。
- 影响: 后续开发者会误以为仍有两套入口；也容易出现“修了死代码、真实入口没修”。
- 验收标准: 删除死代码或恢复正式入口；全仓搜索 `saveSettings`/`testLlm` 只在合法路径出现；构建通过。
- 修复方向: 删除旧 UI/状态/请求；系统设置页只保留模型接入链接。
- 关闭记录: 2026-10-18 · Evidence: `Settings.vue` 删除 `settings/saveSettings/testLlm/proxy_url` 状态与请求，只保留模型接入入口；`tests/test_settings_registry_contract.py` 扫描源码；`cd web && npm run build` 成功 · Regression: `tests/` -> 938 passed, 1 skipped
### [x] CFG-10 · 出站代理/限速边界没有覆盖所有下载与封面路径

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.2
- 证据: 走 `outbound` 的有 bilibili/douyin/crawler/browser/rate_limit；未走的有 `modules/media_download.py`、`modules/article_import.py`、`services/understand_service.py:_ensure_cover`、`api/assets.py:proxy_cover`、`analysis/vision/classify/model_protocols` 等直连。
- 影响: 需要隔离出口 IP 时，下载和封面仍从默认出口访问；代理配置给人“已全局生效”的错觉。
- 验收标准: 每个出站调用明确声明 `purpose`/`platform`；平台下载/封面支持代理；LLM 是否走代理有明确策略；导入边界测试禁止裸 `httpx.AsyncClient`。
- 修复方向: 统一 `EgressClient`/`DownloadPolicy`；`yt-dlp` 选项从策略生成；建立 import 白名单测试。
- 关闭记录: 2026-10-18 · Evidence: 新增统一出口边界 `app/core/egress.py`；封面与理解封面走 SSRF 校验出口，文章导入、抖音直链、B站 DASH、yt-dlp、微信公众号、LLM 分析/判类/视觉/拆解、模型协议均从 `client_kwargs()`/`proxy_for()` 取同一代理策略；`tests/test_egress_boundary.py` 校验构造函数真实收到代理并禁止业务模块出现未声明策略的裸 `httpx.AsyncClient`，`tests/test_egress_ssrf.py` 11 passed；`tests/test_download_mirrors.py tests/test_understand_service.py` 通过。 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 977 passed, 1 skipped（缺 `mcp`）；`cd web && npm run build` 成功

### [x] CFG-11 · 收藏夹/合集开关会静默清空订阅级存储根

- 严重级别: P1
- 架构根因: ARC-09
- 计划任务: T2.3
- 证据: `platform-api/web/src/pages/FollowedCreators.vue:778-790` 的 `subPayload()` 没有 `storage_root_id`；`api/subscriptions.py:161-164` 的全字段覆盖会把缺失字段写成 `None`；`toggleEnabled`/`toggleFull` 走该 payload。
- 影响: 用户设置的自定义存储根，点一次关闭同步或切换全量就回落到账号目录，已有素材路径也可能与新素材混放。
- 验收标准: 局部开关不改变未编辑字段；后端提供 PATCH 或前端完整回带；测试覆盖“自定义根 + toggle”不丢失。
- 修复方向: 新增 `PATCH /api/subscriptions/{id}` 只更新显式字段；前端开关使用 PATCH。
- 关闭记录: 2026-10-18 · Evidence: 新增 `SubscriptionPatch` 与 `PATCH /api/subscriptions/{id}`，未发送字段不写库，显式 `storage_root_id: null` 仍可清空；关注列表的同步与全量开关改为只发对应字段。`tests/test_subscription_patch.py` -> 8 passed，覆盖自定义根、45 分钟固定间隔、`auto_transcribe=false`、`auto_analyze=true`、1080 画质及评论模式在 toggle 后全部保留。本机 Playwright Chromium 三次请求体分别为 `{"enabled":false}`、`{"enabled":true}`、`{"only_new":false}`，见 `docs/plans/evidence/2026-10-18-subscription-patch-switches/result.json` 与 `followed-toggle-1440.png`。 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 953 passed, 1 skipped（缺 `mcp`）；`cd web && npm run build` 成功

### [x] CFG-12 · “重新扫码登录”没有把 `account_id` 传给后端

- 严重级别: P1
- 架构根因: ARC-09
- 计划任务: T2.3
- 证据: `platform-api/web/src/pages/Accounts.vue:341-352` 的 `rescan` 只设置 `editing.value`；`389-392` 的 POST 只带 `platform`/`display_name`；`api/accounts.py:196-217` 与 `schemas.py:92-97` 支持 `account_id`。
- 影响: 扫码失败过、没有 `external_id` 的账号无法原地覆盖，可能 409 或新建重复账号。
- 验收标准: 重新扫码请求带目标 `account_id`；已有账号被原地更新；新建账号路径仍无 `account_id`；扫码回归测试覆盖两种入口。
- 修复方向: 统一 `QrLoginCommand`，由 UI 明确“已有账号/新建账号”。
- 关闭记录: 2026-10-18 · Evidence: 账号页 `startQr()` 在 `editing` 存在时发送目标 `account_id`，新建账号路径不发送；后端已有的原地覆盖、无 `external_id` 重登和跨平台拒绝用例继续覆盖。本机 Chromium 从“重新扫码登录”入口发起，记录到 `{"platform":"douyin","display_name":"","account_id":1}`，见 `docs/plans/evidence/2026-10-18-subscription-patch-switches/result.json` 与 `rescan-qr-1440.png`；QR start 仅在浏览器层拦截，未创建真实平台扫码会话。 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 953 passed, 1 skipped（缺 `mcp`）；`cd web && npm run build` 成功

### [x] CFG-13 · 账号级 `sync-switches` 后端完整但前端没有入口

- 严重级别: P1
- 架构根因: ARC-09
- 计划任务: T2.3
- 证据: `platform-api/app/api/sync_switches.py` 实现并有测试；`platform-api/web/src` 全仓没有 `sync-switches` 调用；`README.md:91` 仍承诺“收藏先导入、再按需打开同步开关”。
- 影响: 用户只能手动新建收藏订阅，无法使用账号级收藏/稍后再看开关；文档与产品不一致。
- 验收标准: 账号卡片有可见开关；打开时按需创建订阅；错误可见；或删除接口与文档承诺，二选一并留痕。
- 修复方向: 优先接入账号卡片；用统一 `CapabilitySwitch` 组件渲染，不在页面硬编码平台。
- 关闭记录: 2026-10-18 · Evidence: 新增 `GET /api/sync-switches/capabilities` 作为账号级开关能力清单；账号卡片按平台渲染收藏/稍后再看/关注列表开关，状态读写 subscription 唯一真相，失败保留原状态并回显后端原因，沉默期禁用分类开关。抖音实测只显示“收藏同步、关注列表”，不显示“稍后再看”；点击关闭后 API `favorite.enabled=false`。截图 `docs/plans/evidence/2026-10-18-subscription-patch-switches/accounts-switches-1440.png`、`accounts-390.png`，`result.json` 为 `console_errors=[]`、`page_errors=[]`、`api_5xx=[]`，390px 无横向溢出。 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 953 passed, 1 skipped（缺 `mcp`）；`cd web && npm run build` 成功

### [x] CFG-14 · 供应商 test/discover 端点未被前端使用

- 严重级别: P1
- 架构根因: ARC-09
- 计划任务: T2.3
- 证据: `platform-api/app/api/model_access.py:353-409` 有 `/providers/{id}/test` 与 `/discover-models`；`web/src/pages/ModelAccess.vue:758-820` 只用 `preview-models`/`import-models`/余额/延迟。
- 影响: 存在两套“测试连接/发现模型”路径，行为与错误处理可能漂移；端点缺少真实 UI 验收。
- 验收标准: 每个公开端点有前端入口或明确标为外部 API 并由 Skills/MCP 覆盖；否则删除；接口清单测试能发现未使用端点。
- 修复方向: 统一 preview 与 discover 的底层 use case；UI 只保留一条路径。
- 关闭记录: 2026-10-18 · Evidence: 抽出 `_fetch_model_names()`，让 `preview-models`、`discover-models` 和连接测试复用同一模型清单用例；供应商卡片新增“测试连接”“读取模型”，成功/失败状态与真实错误可见，测试结果落库。`tests/test_model_discovery_contract.py` -> 4 passed，覆盖共享读取、成功落库、失败脱敏、502 明确错误。本机 Playwright Chromium 实测 `last_test_status=ok`、模型清单展示 `model-a/model-b`，见 `docs/plans/evidence/2026-10-18-provider-actions/report.md`、`provider-actions-1440.png`、`result.json`。 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 957 passed, 1 skipped（缺 `mcp`）；`cd web && npm run build` 成功

### [x] CFG-15 · 仅修改供应商 API Key 不使能力缓存失效

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: `platform-api/app/api/model_access.py:304-322` 只有 protocol/base_url 变化才 `changed_connection=True` 并 bump `config_revision`；api_key 修改直接加密写入，不 bump；`capabilities_of` 依赖 revision。
- 影响: 换到额度/权限不同的 key 后，旧能力结论仍被视为有效，路由可能继续选择不可用模型。
- 验收标准: api_key 变化同样 bump revision、重置 probe 状态、保留 stale 提示；测试覆盖 PATCH key。
- 修复方向: 供应商连接配置统一计算 fingerprint（protocol/base_url/key hash）；变化即失效。
- 关闭记录: 2026-10-18 · Evidence: `PATCH /providers/{id}` 比较解密后的 key，变化即 bump `config_revision` 并重置 probe；`tests/test_model_access_api.py::test_api_key_change_marks_capabilities_stale` 断言 revision=2 且能力为 stale · Regression: `uv run pytest tests/test_model_access_api.py -q` -> 28 passed

### [x] CFG-16 · 诊断页只检查 `data/secret.key`，会误报密钥异常

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T1.5
- 证据: `platform-api/app/api/system.py:597-598` 只判断 `settings.data_dir / "secret.key"`；生产可能使用 `PLATFORM_CREDENTIAL_ENC_KEY` 或 `credential_key_file`。
- 影响: 实际凭证可用但诊断显示异常，误导排障；也可能掩盖真正的密钥缺失。
- 验收标准: 诊断使用 `crypto.key_is_configured()` 并报告来源（env/keyfile/fallback），不泄露密钥。
- 修复方向: 统一 secret store 健康检查；给出可操作修复提示。
- 关闭记录: 2026-10-18 · Evidence: 诊断使用 `crypto.key_is_configured()` 并报告 env/keyfile/fallback 来源；`tests/test_diagnostics_key_source.py` 覆盖可用与缺失两种状态 · Regression: `uv run pytest tests/test_diagnostics_key_source.py -q` -> 2 passed

### [x] CFG-17 · 采集与订阅的评论开关语义不一致

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.2
- 证据: `api/crawl_tasks.py:28` 的 `with_comments` 被 `crawler.search` 忽略；`services/crawl_service.py:123-125` 未传 bypass；`sync_service.py:105-114` 对订阅传了 `bypass_gate`。同名开关在两条链路含义不同。
- 影响: 用户无法推断“打开/关闭评论”到底会发生什么；测试只覆盖订阅，不覆盖采集。
- 验收标准: 统一 `comment_mode=off|gate|force`；crawl 关闭=off，打开=force；subscription 关闭=gate，打开=force；两条链路都有测试和 UI 文案。
- 修复方向: 引入枚举与共享 `CommentPolicy`；迁移旧布尔。
- 关闭记录: 2026-10-18 · Evidence: 迁移 `0025` 把订阅旧布尔映射为 gate/force、采集映射为 off/force；两条链路都传 `mode`；前端统一三态文案；`tests/test_comment_policy.py`、`tests/test_crawl_mode_consumption.py` 覆盖消费 · Regression: `uv run pytest tests/test_comment_policy.py tests/test_crawl_mode_consumption.py -q` -> 6 passed

### [x] CFG-18 · 全局同步/采集配置存在“UI 有、后端没有消费者”的死字段

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: `Settings.vue:241-248` 的全局随机区间、`Settings.vue:160-167` 的全局自动加工、`FollowedCreators.vue:254-260` 的下载画质，分别被 `interval_minutes` 非空默认、订阅布尔默认、缺少下载策略消费。
- 影响: 设置页给人“已配置”的错觉，实际行为不变；后续开发会在错误假设上继续叠加。
- 验收标准: 建立配置-消费者清单；每个 UI 控件至少有一个运行时读取点；无消费者的字段删除或实现；契约测试禁止死字段。
- 修复方向: `SettingsRegistry` + `CapabilityManifest` + 生成式 UI 校验。
- 关闭记录: 2026-10-18 · Evidence: `settings_registry.py` 为主表的继承字段声明 consumer；能力清单驱动采集/订阅选项；删除代理与旧 LLM 死控件；`tests/test_settings_registry_contract.py` 校验 consumer 文件/符号和前端无死字段 · Regression: `tests/` -> 938 passed, 1 skipped；`npm run build` 成功

### [x] EXEC-10 · 模型调用审计可能永久停留 running，崩溃后无人对账

- 严重级别: P1
- 架构根因: ARC-02
- 计划任务: T1.2
- 证据: 2026-10-21 对抗性复审确认 `ModelAccessService._start_attempt()` 先把 `ModelCallAttempt.status` 写成 `running`，正常成功与 `Exception` 路径会 `_finish_attempt()`；但协程被取消、进程被杀或抛出 `BaseException` 时没有任何 `finally` 承接，`run_reconciler.reconcile_runs()` 也只回收 `SyncRun`、`CrawlRun` 和模型探测状态。调用审计页会永久显示“运行中”，无法与真实失败区分。
- 影响: worker 重启或任务取消后，用户看到永远不结束的调用记录；按“运行中”排查会把已失效的模型调用当成仍在计费，也会掩盖真实错误。缺失的终态还会让调用统计与告警长期偏高。
- 验收标准: 协程取消和 `BaseException` 都会把审计行落为 `error`；进程崩溃遗留的 `running` 由周期对账回收；仍被健康 job 心跳持有的慢调用不被误杀；审计行终态含 `finished_at`、`error_class` 与可读错误。
- 修复方向: 网关用异步上下文守卫覆盖取消路径；`reconcile_runs()` 在同一执行平面总账内按时间回收无主审计行，并识别 `analyze`/`understand_video`/`breakdown` 的活跃 job；补取消、超时、活动 job 三类回归。
- 关闭记录: [evidence:EXEC-10] 2026-10-21 · Evidence: `ModelAccessService._attempt()` 作为异步上下文守卫包住两次真实调用，`asyncio.CancelledError` 与其它 `BaseException` 会立即写 `status=error`、`error_class=cancelled|interrupted` 和 `finished_at`；正常 `Exception` 仍由原有分类与主备切换路径收口，避免重复覆盖详细错误。`reconcile_runs()` 在同一总账里回收超过阈值、且没有健康 `analyze/understand_video/breakdown` job 持有的 `ModelCallAttempt`，写 `stale_running` 与可重试提示。回归覆盖取消后不留 running、超时审计行被回收、新调用不被误杀、活动 job 持有的慢调用保持 running；`tests/test_model_access_routing.py tests/test_execution_plane.py` 22 passed · Regression: `.venv/bin/python -m pytest tests/ -q --disable-warnings -rs` -> 1208 passed, 2 skipped；两项 PostgreSQL 专项以 `XSAI_TEST_PG_URL` 运行 -> 3 passed

### [ ] EXEC-11 · 「视频理解没配置」被记成任务失败，且无法交给外部 agent

- 严重级别: P1
- 架构根因: ARC-02 / ARC-04
- 计划任务: T3.1
- 证据: 2026-12-05 NAS 实测（非估算）：`job_queue` 中 `understand_video` 失败 **292** 条，按 `error` 分组为「封面判类没有配置可用模型」158 /「未配置大模型 Base URL」119 /「视频理解调用失败，且没有可用备用模型」15。前两类属缺配置（`cover_classify` 槽位为空是 158 条的独立成因，主槽位配了也会失败）；第三类在 `model_call_attempt` 里 44 条记录中 38 条为 `上游 HTTP 502 ... 120-second Proxy Read Timeout`、6 条为网关 502 HTML，且近 6 天每天仍新增约 9 条。`model_assignment` 现状：`video_understanding=33`（无备用）、`cover_classify=4`、`text_analysis=4`。
- 影响: 用户「还没配」这一正常状态被写成运维故障并触发告警；手动点「视频理解」只会再多一条同样的失败；想自己用 MCP 做完也没有通道（`/api/agent` 只有拆解，`/api/skills` 只有只读 `GET understanding`，且外部拿不到视频文件）。跳过时素材层还写成 `understand_status=pending`，界面显示「排队中」而队列里什么都没有——NAS 上实测 277 条。
- 与 `CFG-19` 的关系: CFG-19 讲「页面没把缺失的下一步讲清楚」（UI 层），本条讲「执行平面把正常态当故障 + 缺外派通路」（执行层）。两者共享 `model_access_setup_state()` 的判定，但修的是不同层，不合并。
- 与上游 502 的关系: 那 15 条是**另一个病**（配了但不通），单列在 `plans/2026-12-05-understand-executor-and-degradation-design.md` §9 的可选熔断阶段，不用本条勾选来冒充已修。
- 验收标准: 两个必需槽位全空时请求理解 → `200` / 该素材 `understand_video` job 数 **= 0** / 步骤 `status="skipped"` 且 `skip_reason` 非空 / `understand_status="skipped"` 且 `error` 为空；只配 `video_understanding` 不配 `cover_classify` 仍 `SKIP` 且原因指向 `cover_classify`；`classify_enabled=false` 时同一状态改判 `RUN`；配好两槽位后同一请求真的跑起来；理解被跳过时 `breakdown` 也 `skipped` 且原因含 `blocked_by:understand_video`；跳过不占高级档预算；`executor=external` 无模型时仍 `EXTERNAL`；外派跑完 `model_call_attempt` 中 `understand_video` 行数不增加；回传行 `produced_by="external:<agent>"`、内部兜底 `internal:fallback`；拆解相关测试全绿且断言未修改；真实浏览器里「已跳过」为中性色、附原因与「去配置模型」入口，无红色告警、无 console/pageerror/5xx；NAS 上同一素材重复跑两次，`job_queue` / `media_asset` / `video_understanding` 净变化为零。
- 修复方向: `app/services/understand_dispatch.py::decide()` 作为唯一判定（顺序固定 `off` → `external` → 缺模型 → `run`）；闸门只接在 `_queue_ready_steps`（全仓唯一 `ready → queued` 出口）；`pipeline_step.skip_reason` 落库并由 `_refresh_waiting_states` 向依赖传播；外派不在 `_queue_ready_steps` 发 job 而是标 `StepState.EXTERNAL`，由 `claim_lease` 抽取出的租约机制承接（拆解改为委托同一实现）；`app/api/agent_understanding.py` 提供料包/认领/回传/释放四条 HTTP 通道 + 签名 media，MCP 侧新增 5 个工具走 `understand` scope；前端 `Assets.vue` 用中性色表达跳过与外派，`Settings.vue` 新增与拆解**独立**的执行方开关（两条写路径，共用 PUT 会让改理解顺手改掉拆解）。
- 配置侧进展（不改变本项状态，也不覆盖「上游 502」这个独立病因）: 2026-12-05 在 NAS 上给 `video_understanding` 配了备用模型 `13 gemini-4-hydrogen`（主仍是 `33 qwen3.8-max`），依据是它连过 5 次平台自己的 v3 视频探测（17.6s/26.5s/20.8s/30.9s/16.4s），而另外 9 个目录声称支持视频的候选全部失败（`kimi-k3` 400 服务繁忙、`mimo-v2.6-flash` 502 超时 127.5s、`gemini-4-carbon` 3 次错 1 次、`glm-5.3-flash` 404 `model_not_found` 等）。切换已用真实调用验证：把主模型指向稳定 404 的模型后，实跑得到 `used_role=fallback`、`used_model=gemini-4-hydrogen`、返回 `{"colors": ["红色","蓝色","绿色"], "text": "Z9E7"}`（三色顺序与画面 token 全对），`model_call_attempt` 留下 `primary error / fallback ok` 两组审计行。`model_access_setup_state()` -> `ready=True missing=[]`。**但这只是让失败时有人接手，并没有让上游不 120 秒超时**——主备走的是同一个聚合网关（provider 3），整条网关不可用时备用也救不了，那仍然要靠设计稿 §9 的熔断。NAS 上积压的 324 条 `understand_video` 与 207 条 `transcribe` 历史失败未清理。
- 关闭记录: [evidence:EXEC-11] 本项保持未关闭，等 P7 NAS 验收。2026-12-05 · Evidence: 代码与测试已落地（P0–P6），NAS 侧真实数据验收未执行。`tests/test_understand_settings_api.py` 6 passed、`tests/test_agent_understanding.py` 17 passed、`tests/test_understand_handler_external.py` 2 passed、`tests/test_understand_dispatch.py` 10 passed；本机真实 Chromium 对素材详情页验收：`executor=off` → 步骤「已跳过 / 视频理解已在设置里关闭」、`no_assignment` → 「没有分配模型」+「去配置模型」链接（点击走 router 到 `#/models`，不整页刷新）、`external` → 「料包已备好，等外部 Agent 认领」，三态均为 `wf-step mute` 虚线中性色；`docs/plans/evidence/2026-12-05-understand-executor-ui/report.json` 18 项断言全过、`api_5xx=[]`、`page_errors=[]`、剩余 10 条 console error 与 UI-14 的 10 次头像 422 按条数对账（非本次改动） · Regression: `.venv/bin/python -m pytest -q` -> 1664 passed, 2 skipped；`npx vite build` 成功

### [x] EXEC-12 · 被 OOM 打断的任务无限回收：重试上限形同虚设，worker 陷入崩溃循环

- 严重级别: P0
- 架构根因: ARC-02
- 证据: 2026-12-07/08 NAS 生产实测。worker 每 60~70 秒被内核 OOM 杀掉，`RestartCount=37`；一个 110 分钟视频的转录任务 `attempts=82`（`max_attempts=3`），另有 71/71/47/10 三条。dmesg 的 memcg 路径指向的就是 worker 容器，整机 8GB、swap 4GB 全部吃满。四个缺陷叠加：
  1. `transcription._load_model` 没有锁，多并发槽同时看到 `_model is None`，各加载一份 medium 权重（约 1.5GB）。日志实锤：`17:17:52.540` 与 `17:17:52.545` 两行「加载 whisper 模型 medium」。
  2. `transcription._decode_audio` 用 `subprocess.run(capture_output=True)` 把 211MB s16le 全收下，再 `astype(float32)` 出 422MB，峰值 633MB/任务；两槽并发 1.3GB。
  3. `queue.reset_stale_running` 把心跳过期的 `running` 一律改回 `queued`，**不看 `attempts`**——回收一次就白送一次重试，形成「OOM → 心跳停 → 回收 → 再 OOM」死循环。
  4. 任务从「卡死」走到「彻底失败」时 `job_stale` 告警永不关闭，NAS 上 16 条全部指向已 `error` 的任务；闸门在 `_settle` 第二轮才判跳过时素材列不同步，素材 4027 步骤 `skipped/left_empty` 而素材仍是 `error`（相差 96 毫秒）。
- 影响: 单条长视频能让整台 NAS 的 worker 永久崩溃循环，采集与所有后期加工一起停摆；后台每 30 分钟自动重试，用户无法从界面看出「它永远不会成功」。
- 修复方向: 模型加载改双检锁；解码改 8MB 分块流式读入并就地转 float32；`reset_stale_running` 回收前按 `fail()` 同一判据结算（额度用完判 `error`、收尾领域状态、发失败告警）；新增 `alerts.resolve_job_stale` 只收卡死告警、保留同任务的 `job_failed`；`_mark_skipped` 一并投影素材状态列。
- 关闭记录: [evidence:EXEC-12] 2026-12-08 · v1.0.28。修复前现场：worker 重启 37 次、内存 5.85–6.14GB anon-rss、swap 用尽。修复后现场：停掉 6 条跑挂的转录与 66 条闸门上线前的假故障（「视频理解没有配置可用模型」61 条 +「前置未完成」5 条，用 `dismiss_failed` 清除，连带收尾 66 条步骤与 66 条告警），16 条僵尸 `job_stale` 按「任务已 `error`」条件关闭，采集侧 1036 sync / 505 download / 394 fetch_comments 全部 `done`。
  测试：新增 `tests/test_queue_stale_budget.py`（7 条）与 `tests/test_workflow_engine.py::test_skipped_understand_projects_to_asset_status`，以及 `tests/test_transcription_decode.py::test_decode_audio_streams_instead_of_buffering`（用 `CountingPipe` 断言 `read()` 分块次数）；三条新用例均先在旧实现上跑红（分别红在 `只读了 0 次`、`'error' == 'skipped'`、`5 failed`）再改绿。 · Regression: `.venv/bin/python -m pytest -q` -> 1745 passed, 2 skipped。
- **更正（同日）**: 上面这条关闭记录**过早**。v1.0.28 部署后实测仍然 OOM：dmesg 在 `02:45:24`、`02:46:38`（CST）两次各杀掉一个 `anon-rss 6.10/6.13GB` 的 python 进程，`RestartCount` 升到 2。当时记为「稳定在 3.5GB」是采样落在两个任务之间的谷底，**不成立**。真正的根因见 EXEC-13。

### [x] EXEC-13 · 转录内存与视频时长成正比：110 分钟视频单任务就要 1.26GB，v1.0.28 仍未修好

- 严重级别: P0
- 架构根因: ARC-02
- 证据: 2026-12-08 NAS 生产实测。v1.0.28（含模型双检锁 + 流式解码）部署后**仍然 OOM**：dmesg 在 `02:45:24`、`02:46:38`（CST）两次各杀掉一个 `anon-rss 6.10GB / 6.13GB` 的 python 进程，`RestartCount` 升到 2。EXEC-12 里「稳定在 3.5GB」的记录是采样撞上两个任务之间的谷底，不成立。
  实测账目（110 分钟视频，`duration=6576s`）：
  1. `faster_whisper/transcribe.py:464` 的 `features = [feature_extractor(chunk) for chunk in audio_chunks]` 把**整段**音频的全部 mel 特征算完并存成 list；
  2. 同函数上方 `collect_chunks(audio, clip_timestamps)` 把整段切成块列表，是又一份完整拷贝；
  3. 于是单任务驻留 = 音频 422MB + 分块 422MB + 特征 ~420MB ≈ **1.26GB，与视频时长严格成正比**；
  4. 再叠加 2 个并发槽（`worker_concurrency=2`）同时推理，两份中间态 + 模型权重，8GB 机器必然被内核杀掉。
  实测：`_decode_audio` 单独跑 110 分钟音频，峰值 233MB（949s 版本）／解码增量 161MB（6576s 版本，修掉除法副本后）。**瓶颈不在解码，在库内部按整段处理。**
- 影响: 任何超过约 1 小时的视频都会把 worker 打进 OOM，而这类长视频正是用户最想转录的内容；worker 崩溃期间采集与全部后期加工一起停摆。
- 修复方向: 由调用方按窗口切开转录（`_run_model` 按 `transcribe_window_seconds` 切片，`_run_window` 逐窗口送入并把时间戳平移回全局坐标，窗口间留重叠区并在合并时丢弃重复段），使库内部那三份只与窗口长度相关、与视频总长脱钩；解码的 `/32768.0` 改为 `np.divide(..., out=audio)` 原地归一，省掉又一份 422MB；新增 `transcribe_parallel` 信号量把推理串行化（8 核上两个 medium 互相拖慢，串行既省内存也更快）。
- 关闭记录: [evidence:EXEC-13] 2026-12-08 · v1.0.29 已发版并在 NAS 上验收。
  **发版前真机实测**：110 分钟视频（`duration=6576s`、401MB 音频）解码后进程峰值 1719MB（其中模型 1558MB，**解码增量仅 161MB**，修复前 1.27GB）；窗口化转录运行中进程稳定在 1.13GB，cgroup 峰值 1.54GB（修复前同负载 6.10GB 被杀）。16 分钟视频完整跑通：334 段、4524 字、时间戳单调、覆盖 0→948.6s（音频 949s）、无重复无丢尾、语种 zh。
  **发版后生产验收**（`docker compose` 升级，`app_version=v1.0.29`、`git_commit=e57edc7`、`db_in_sync=true`）：恢复 4 个 110 分钟长视频，2 个并发跑满 20 分钟，cgroup 峰值**钉在 2.915GB 不再攀升**（current 在 2.5–2.8GB 循环，处理完窗口即释放），`oom_kill=0`、`RestartCount=0`、dmesg 无新增 `Killed process`（仍是升级前那 3 条）。worker 日志证实设计生效：模型只加载 1 次（`20:23:53` 单行）、按 `05:00.000`/`05:05.000` 窗口处理、语种只在首窗口检测（`20:27:35` 一次）。
  另外修掉一处配置漂移：NAS `.env` 的 `PLATFORM_VERSION`/`PLATFORM_UPDATER_VERSION` 停在 `v1.0.27` 而实际跑 v1.0.28，本次一并钉到 `v1.0.29`，否则 `up -d` 会降级回会 OOM 的旧版。
  **更正（2026-12-09）**：上面把这处漂移归因于「网页一键升级后 updater 未 pin 回写」，**这个归因是错的**。v1.0.28 是用 `PLATFORM_VERSION=v1.0.28 docker compose up -d` 手动升的，走的是临时环境变量，根本没经过网页一键升级，pin 步骤压根没触发。当时没区分「pin 逻辑失效」和「压根没走 pin 那条路」就下了结论。真正的缺陷见 EXEC-14。
  新增 `tests/test_transcription_decode.py::test_long_audio_is_transcribed_in_windows`、`::test_window_boundary_drops_overlap_duplicates`、`::test_window_takes_leading_context_but_does_not_duplicate`、`::test_language_detected_once_then_reused`、`::test_explicit_language_is_not_overridden`；前两条分别在旧实现上跑红于「只调用了 1 次，说明没有分窗口」与「每个窗口都重新检测语种（`[None, None, None, None, None]`）」再改绿。 · Regression: 全量 `1750 passed, 2 skipped`。
- 遗留: 窗口化会削弱窗口边界的上下文（已用 5 秒重叠补偿）；`transcribe_window_seconds` 默认 300 秒，可用环境变量调整。
- 后续: v1.0.30/v1.0.31 升级时又实测一次，2 个 110 分钟视频并发 cgroup 峰值 3.26GB、`oom_kill=0`、`restarts=0`，窗口化持续有效。

### [x] EXEC-14 · 版本 pin 有两条路都没写盘，边车版本压根没人管（三个独立缺陷）

- **状态**: 已修（v1.0.30 修前两个，v1.0.31 修第三个）
- **类**: ARC-08（发布/升级门禁）
- **症状**: NAS 上「升级成功了但 `.env` 还是旧版本」，以及「边车容器永远停在几个版本前」。两者叠加的实际后果是：**修好的代码用户根本用不到**——下次随便一次 `docker compose up -d` 就把服务降级回去。
- **三个独立缺陷**（同一个症状，不同的错）:
  1. **`scripts/upgrade.sh` 从不写盘。** 它用 `PLATFORM_VERSION=$TARGET docker compose up -d` 的临时环境变量升级，`.env` 一动不动。网页一键升级早就会 pin（`app/updater/versionstate.py`），命令行路径漏了整整一版。2026-12-08 NAS 上踩到：v1.0.27 跑着 v1.0.28。
  2. **pin 只写 `PLATFORM_VERSION`。** compose 里边车是 `${PLATFORM_UPDATER_VERSION:-${PLATFORM_VERSION:-latest}}`，只要 `.env` 单独钉着一条旧的边车版本，边车就永远不跟着升。**2026-12-03 v1.0.12 起连续六次踩到**，每次都是手工补钉，根因一直挂着。旧边车镜像哪天被清掉，下次重建直接 `manifest unknown`，一键升级入口消失。
  3. **探测边车镜像时漏了 `--profile updater`**（v1.0.30 修前两个时现场发现，比前两个更隐蔽）。`docker compose config` **默认不展开 profile 服务**，而边车挂在 profile `updater` 下 → 解析出的 image 是空串 → 探测恒为 `False` → pin 每次都「合理地」放弃写边车版本。日志说「目标版本没有配套边车镜像」，而那个 tag 在 GHCR 上明明存在，看起来像镜像没发出去，实际是探测自己问错了问题。
- **修复**:
  - `upgrade.sh` 在 `up -d` 之后调用新增的 `scripts/pin_env_version.py` 写回 `.env`（顺序刻意放在启动之后：升级失败不该改动 `.env`）。
  - `write_pinned_version` 增加 `updater_version` 参数；`_do_pin` 先探测 `<repo>-updater:<target>` 是否存在，**存在才写**——没有配套镜像时跟着写会把边车钉到不存在的 tag，比不升级更重。
  - 探测命令补 `--profile updater`，且把 `PLATFORM_UPDATER_VERSION` 一起覆盖成目标版本（否则永远在探 `.env` 里那条旧 tag，必然「存在」）。
  - 顺带修掉一个让 CLI 直接崩的连带问题：`app/updater/__init__.py` 在导入期就 `from app.updater.service import app`，连带执行 `app.config.Settings()`；在部署目录里跑时 pydantic 把 `.env` 的 `PLATFORM_VERSION` 当未知字段抛 `ValidationError`，一个「写一行版本号」的工具被整条服务端配置链拖死。改为惰性导入，并把版本白名单正则抽到零依赖的 `app/core/version_re.py`。
- **真机验收**（NAS，v1.0.30 → v1.0.31）:
  - 修复前，在正在跑的边车容器里调 `_updater_image_available("v1.0.30")` → `False` + 日志「没有配套边车镜像」，`_do_pin` 返回 `{'ok': True, 'updater_pinned': False}`。
  - 补上 `--profile` 后**同一个容器**返回 `True`，`_do_pin` 返回 `{'ok': True, 'updater_pinned': True}`，`.env` 从 `PLATFORM_UPDATER_VERSION=v1.0.29` 变为 `v1.0.30`。两个键都在位。
  - **注意：上面这一步是 `docker cp` 把改好的 `service.py` 塞进运行中容器做的，属于验证手段，不是部署。** 真正的验收是下面 v1.0.31 这一段——完全不碰容器内文件，只跑镜像自带的代码。
  - v1.0.31 走真实升级路径（`PLATFORM_VERSION=v1.0.31 PLATFORM_UPDATER_VERSION=v1.0.31 docker compose --profile updater pull` + `up -d`），**镜像自带**的探测结果：`_updater_image_available("v1.0.31")` → `True`、`("v1.0.30")` → `True`、`("v9.9.9")` → `False`（不存在的版本正确返回假，说明不是恒真）；`_do_pin("v1.0.31")` → `{'ok': True, 'updater_pinned': True}`，`.env` 两个键都写成了 `v1.0.31`。手工塞进容器的 `/tmp/service_fixed.py` 已删除。
  - 主栈三个容器全部 `v1.0.31`：api / worker / updater；`/api/system/version` → `v1.0.31`、`git_commit=adc380c`、`db_in_sync=true`。
  - MCP 独立栈同步升到 `v1.0.31`（从 `v1.0.25` 连升 6 个版本）。跨版本功能面实测：49 个工具、3 个资源**全部能真读出内容**（1134／399／402 字符，不是空串）、局域网直连与公网 `https://mcp.xsai5.xyz` 双路都通、无效 Key 正确 401。证据见 `docs/plans/evidence/2026-12-09-mcp-cross-version-acceptance/`。
  - 采集链路回归：抖音/B 站账号均 `active`「在线」，升级后 `sync` 任务照常跑完；近 24h 165 sync / 26 fetch_comments / 21 download / 8 transcribe 全部 `done`，近 7 天失败与死信 0 条。
  - 内存回归：2 个 110 分钟转录并发，worker cgroup 峰值 2.84GB、`oom_kill=0`、`RestartCount=0`，dmesg 无新增 OOM（最近两条仍是 12-08 02:45/02:46，早于 v1.0.29 修复）。升级前把这两个任务按 `queued`+`run_after=now()` 冻结（`attempts` 退回，不烧重试额度），升级后 7 分钟内自动恢复 `running`，没有留 30 分钟死窗。
- **测试**: 新增 11 条（`test_updater_version_pin.py` 6 条、`test_updater_sidecar.py` 4 条、`test_deployment_contract.py` 1 条）。四条关键断言都用**定向变异**验证过确实能抓住原 bug：去掉探测的 `PLATFORM_UPDATER_VERSION` 覆盖 → 红；去掉 pin 里的 updater 写入 → 红；把 `__init__` 改回即时导入 → 红；去掉 `--profile updater` → 红。· Regression: 全量 `1760 passed, 2 skipped`。
- **为什么这个 case 值得记**: 三个缺陷里有**两个**只有真机能发现。单测里 `_compose` 是 monkeypatch 的假对象，「参数传对了但命令语义不对」（profile 不展开）根本看不出来；而缺陷 2 之所以连续六次没修，是因为每次都是「手工补钉好了，问题暂时消失」，症状被治好了，根因一直挂着。**手工绕过不能算修复。**

## P1 · 认证与外部写入

### [x] SEC-04 · 退出登录和修改密码没有撤销服务端 token

- 严重级别: P1
- 架构根因: ARC-01
- 计划任务: T1.5
- 证据: `platform-api/app/api/auth.py:53-56` 的 logout 只 `delete_cookie`；`59-69` 的 change-password 只改 hash；`core/security.py:61-63` 的 `revoke_token()` 从未被调用。2026-10-18 隔离实例实测：改密前旧 Bearer token 访问 `/api/system/settings` 为 `200`，改密响应 `200` 后同一 token 仍为 `200`；logout 响应 `200` 后同一 token 访问 `/api/accounts` 仍为 `200`。
- 影响: 已泄露的 Bearer token 在 7 天内仍有效；改密码不能踢掉旧会话。
- 验收标准: logout 撤销当前 token；改密码递增 session epoch 并撤销所有旧 token；旧 token 立即 401；测试覆盖 Cookie 与 Bearer 两种通道。
- 修复方向: token 带 session epoch；`SystemSetting` 存非秘密 epoch；改密/登出统一失效。
- 关闭记录: 2026-10-18 · Evidence: token 改为携带持久化 `session_epoch` 前缀；logout 撤销当前 Bearer/Cookie token；改密递增 epoch 并清空旧会话，`require_admin` 与 `require_admin_or_scope` 均走带 DB 校验的 `token_valid()`；设置页改密后清本地 token 并回登录页。`tests/test_auth_revocation.py` 4 passed（先红后绿），含旧 Bearer、旧 Cookie、epoch 递增；本机 Playwright Chromium 登录→退出→旧 token 401，再登录→设置页改密→自动回登录页、旧 token 401，见 `docs/plans/evidence/2026-10-18-auth-revocation/report.md`、`result.json`、`relogin-after-password-change-1440.png`（`console_errors=[]`、`page_errors=[]`、`api_5xx=[]`）。 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 961 passed, 1 skipped（缺 `mcp`）；`cd web && npm run build` 成功

### [x] SEC-05 · MCP `update_cookie` 在多账号时可能覆盖错账号

- 严重级别: P1
- 架构根因: ARC-01 / ARC-09
- 计划任务: T2.3
- 证据: `platform-api/app/api/skills.py:302-345` 按 `platform` 取第一个非系统账号并更新；请求体没有 `account_id`/`external_id` 目标参数。
- 影响: 同平台多账号时，AI/HTTP 客户端可能把凭证写到主号，造成账号串号。
- 验收标准: 多账号时必须显式指定目标；找不到唯一目标返回 409；MCP 工具签名和文档同步更新；测试覆盖两账号场景。
- 修复方向: `UpdateCookieCommand(platform, account_id|external_id, credential)`；禁止隐式“第一个”。
- 关闭记录: 2026-10-18 · Evidence: `/api/skills/accounts/cookie` 新增 `CookieUpdateBody`，同平台多账号必须给 `account_id` 或 `external_id`，否则 409 且不落库；跨平台目标拒绝；单账号兼容；整段 Cookie 在 Skills 边界解析后再交给平台适配器。MCP `update_cookie` 同步新增 `account_id/external_id`，`start_qr_login` 增加 `account_id` 并透传到 QR 会话。`tests/test_cookie_targeting.py` 6 passed；`tests/test_skills_surface.py` 源码契约覆盖 MCP 目标参数（1 skip 仍仅因缺 `mcp`）。 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 984 passed, 1 skipped（缺 `mcp`）

### [x] SEC-06 · API Key 限流是进程内滑窗，重启即重置

- 严重级别: P2
- 架构根因: ARC-01
- 计划任务: T1.5
- 证据: `platform-api/app/core/api_auth.py:17-40` 的 `_rate_window` 是进程内字典；API 重启后计数清零。
- 影响: 重启或短时多副本时可通过重启绕过限流；与“API Key 带限流”的承诺不完全一致。
- 验收标准: 单进程重启后限流窗口仍有效（或明确文档化“进程内”限制并纳入多副本评估）；测试覆盖。
- 修复方向: 单机先用 PG 表实现窗口/令牌桶；多副本前必须共享存储。
- 关闭记录: 2026-10-19 · Evidence: 新增 `api_rate_window` 表（迁移 `0030`，`key_id + window_start` 唯一，随 key 级联删除）与 `api_auth.consume_rate_slot()`；限流改为条件 UPSERT，只有 `count < limit` 时才原子加一，API 与 worker 进程共享同一窗口。`tests/test_api_rate_window.py` 4 passed 覆盖跨会话持久、下一分钟重置、12 次并发只放行 5 次、30 天清理；`tests/test_migration_0030_rate_window.py` 1 passed（真实 PostgreSQL 升降级 + UPSERT + 级联）；`tests/test_api_key_rate_contract.py` 2 passed 验证 `rate_limit_per_min` 必须为 1..10000（0 会让 key 永久 429）。双进程实测：同一临时 SQLite、`:9212`/`:9213` 各一个 uvicorn 进程，limit=4，交替请求结果 `200 200 200 200 429 429` · Regression: `uv run pytest tests/test_api_rate_window.py tests/test_api_key_rate_contract.py tests/test_migration_0030_rate_window.py tests/test_skills_import.py tests/test_skills_surface.py -q` -> 14 passed, 1 skipped（缺 `mcp`）

### [x] SEC-07 · 封面代理与理解封面下载缺少 SSRF 防护

- 严重级别: P1
- 架构根因: ARC-01
- 计划任务: T1.1
- 证据: `platform-api/app/api/assets.py:438-489` 的 `proxy_cover` 直接对 `content.cover_url` 发 GET 且 `follow_redirects=True`；`platform-api/app/services/understand_service.py:197-226` 的 `_ensure_cover` 同样直接请求封面。文章的 `og:image` 来自远端 HTML，可被恶意内容控制。
- 影响: 管理员查看素材/触发理解时，服务器可能访问内网地址或云元数据端点，构成 SSRF。
- 验收标准: 封面请求只允许 http/https、拒绝私网/回环/链路本地/云元数据地址、限制重定向次数并在每跳复检；测试覆盖 `127.0.0.1`、`169.254.169.254`、内网域名、重定向到私网。
- 修复方向: 统一 `EgressClient.fetch_image(url, purpose="cover")`，使用地址解析后 IP 校验；必要时通过受控代理。
- 关闭记录: 2026-10-18 · Evidence: 新增统一 `EgressClient.fetch_image()`；只允许 http/https，解析后拒绝私网/回环/链路本地/保留/云元数据地址，校验 IP 固定到实际连接，重定向最多 5 跳且逐跳复检并限制体积；封面代理与理解封面均改用该入口，列表以 `cover_allowed` 阻止不安全 `<img>`。`tests/test_egress_ssrf.py` 11 passed，覆盖 `127.0.0.1`、`169.254.169.254`、`10/192.168`、`::1`、localhost、内网域名、重定向、超限和 API 422；本机 Chromium 见 `docs/plans/evidence/2026-10-18-cover-ssrf/report.md`、`result.json`、`assets-private-cover-1440.png`（`console_errors=[]`、`page_errors=[]`、`api_5xx=[]`）。 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 995 passed, 1 skipped（缺 `mcp`）；`cd web && npm run build` 成功

## P1 · 存储与资源生命周期

### [x] DATA-01 · 存储根允许空路径，下载可能落到进程 CWD

- 严重级别: P1
- 架构根因: ARC-05
- 计划任务: T1.4
- 证据: `platform-api/app/api/system.py:129-159` 的 `StorageRootIn` 没有 `min_length`/路径校验；`core/storage.py:111-123` 无根时返回 `relative_path`；`modules/media_download.py:78-81` 会 `mkdir`。
- 影响: 配置空路径或根被清空后，文件写到 API/worker 当前工作目录，违反“storage_root + relative_path”红线。
- 验收标准: 空路径、相对路径（非平台合法根）、重复路径被拒绝；无根时下载抛 `StorageUnavailable`；测试覆盖空根和根被删。
- 修复方向: `StorageRootValidator`；所有文件写读只经 `StorageService`；缺根是领域错误，不是回退。
- 关闭记录: 2026-10-18 · Evidence: `validate_root_path()` 拒绝空值、相对路径和 `..`；`resolve_asset_dir()` 对空根、相对根、失效绑定抛 `StorageUnavailable`，不会回退 CWD；`tests/test_storage_lifecycle.py::test_root_validation_rejects_empty_relative_and_traversal`、`test_no_root_raises_instead_of_writing_cwd`、`test_relative_or_missing_bound_root_never_falls_back_to_cwd` 通过 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 912 passed, 1 skipped

### [x] DATA-02 · 删除被素材引用的存储根会 500

- 严重级别: P1
- 架构根因: ARC-05
- 计划任务: T1.4
- 证据: `platform-api/app/models.py:277` 的 `MediaAsset.storage_root_id` 没有 `ondelete`；`api/system.py:162-169` 直接 `db.delete(root)`。2026-10-17 PostgreSQL 实测触发 `media_asset_storage_root_id_fkey` 外键错误，事务回滚。
- 影响: 用户看到 500；有素材/账号/订阅引用时无法安全删除，也没有迁移路径。
- 验收标准: 删除前统计并返回 409 + 引用数量；提供“迁移到另一根/保留根”操作；FK 使用 `RESTRICT` 或显式迁移；测试覆盖有引用/无引用。
- 修复方向: `StorageLifecycleService.delete_root()`；DB 迁移加约束；UI 显示引用而不是只提示“路径会失效”。
- 关闭记录: 2026-10-18 · Evidence: 删除被引用根返回 409 `{'accounts': 0, 'subscriptions': 0, 'assets': 1}`，文件保留；`tests/test_migration_0024_storage_lifecycle.py` 在真实 PostgreSQL 验证 `fk_media_asset_storage_root` 的 `confdeltype=r`；浏览器截图 `docs/plans/evidence/2026-10-18-storage-lifecycle/referenced-root-409-390.png` · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 912 passed, 1 skipped

### [x] DATA-03 · 素材删除缺少软删除/文件清理/孤儿扫描

- 严重级别: P1
- 架构根因: ARC-05
- 计划任务: T1.4
- 证据: `platform-api/app/api/skills.py:425-447` 直接物理删除 `MediaAsset`；`platform-api/app/services` 没有 `delete_asset` job、没有 `deleted_at`、没有孤儿文件扫描。
- 影响: 文件残留、审计与实际不一致；误删不可恢复；存储根体积统计与素材数不一致。
- 验收标准: 删除走两阶段；文件清理失败可重试；软删除后列表隐藏但审计可查；孤儿扫描报告可导出。
- 修复方向: `MediaAsset.deleted_at` + `delete_asset` job + `OrphanFileScanner`；与 `EXEC-07` 一并关闭。
- 关闭记录: 2026-10-18 · Evidence: `MediaAsset.deleted_at`、`delete_asset` job、`DeletionAudit` 终态与孤儿扫描 API/管理入口已落地；设置页“扫描孤儿文件”显示 `orphan/left.bin`，只返回相对路径且不删文件，截图 `docs/plans/evidence/2026-10-18-storage-lifecycle/orphan-report-390.png`、`orphan-report-1440.png`；恢复逻辑按素材处理，不会因另一条删除任务在跑而饿死；测试 `tests/test_storage_lifecycle.py` 14 passed，PG 迁移测试 1 passed · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 912 passed, 1 skipped

### [x] DATA-04 · 直链下载失败可能留下半成品文件

- 严重级别: P1
- 架构根因: ARC-05
- 计划任务: T1.4
- 证据: `platform-api/app/modules/media_download.py:173-190` 先创建 target 并流式写入；网络中断异常被 `download_direct` 捕获后返回失败，但没有 `unlink` 半成品（DASH 路径有清理，直链路径没有）。
- 影响: 存储根堆积不完整 `.mp4`，后续重试/体积统计/播放可能误判。
- 验收标准: 下载失败后目标文件不存在或写入 `.part` 并在失败时清理；重试从干净状态开始；测试覆盖中途异常。
- 修复方向: 统一临时文件 + 原子 rename；失败 finally 清理。
- 关闭记录: 2026-10-18 · Evidence: 直链下载写入隐藏 `.part`，成功后原子 `replace`，异常路径 `finally` 清理；`tests/test_storage_lifecycle.py::test_direct_download_failure_leaves_no_partial_file` 通过，失败后无 `.mp4`/`.part` 残留 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 912 passed, 1 skipped

### [x] EXEC-08 · 队列去重全表扫描，失败批量重试逐条提交

- 严重级别: P2
- 架构根因: ARC-02
- 计划任务: T1.2
- 证据: `platform-api/app/core/queue.py:22-45` 的 dedup 每次加载所有 queued/running job 并在 Python 比较 payload；`app/api/pipeline.py:103-112` 的 `retry_all_failed` 每条 job 调一次 `queue.retry`，每条都 commit。
- 影响: 批量同步/采集时入队复杂度随队列增长变差；大量失败重试会产生 N 次事务和长时间锁竞争。
- 验收标准: dedup 使用有索引的幂等键/唯一约束；批量重试在一个事务或分批事务中完成；压测 1 万条 queued 时入队/重试耗时可接受；有并发测试。
- 修复方向: `job_queue.dedup_key` + partial unique index；`retry_failed` 使用单条 SQL/批量事务。
- 关闭记录: 2026-10-19 · Evidence: 新增 `job_queue.dedup_key`（`job_type + payload` 的规范 SHA-256）与仅覆盖 queued/running 的部分唯一索引 `uq_job_queue_active_dedup_key`；`enqueue` 改为索引点查 + `INSERT ... ON CONFLICT DO NOTHING`，并发请求返回同一活动任务。迁移 `0027_job_dedup_key.py` 回填存量活动键、保留最早一条并收敛历史重复；`tests/test_migration_0027_job_dedup.py` 在真实 PostgreSQL 上验证回填、收敛与降级。批量重试改为 `queue.retry_failed()` 每 500 条一个事务，并在同一批次内对相同身份只恢复一条；`tests/test_queue_dedup.py` 覆盖同批重复、已存在活动任务跳过和失败终态释放键。`tests/test_queue_scale.py` 在 1 万条历史任务下验证去重 <2s、1 万条失败重试恰好 20 次提交且 <10s。 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1023 passed, 1 skipped（缺 `mcp`）；`tests/test_migration_lock.py`、`test_migration_0027_job_dedup.py`、`test_queue_pg.py`、`test_queue_scale.py`、`test_queue_dedup.py` -> 18 passed

### [x] EXEC-09 · B站下载成功但每集 NFO 元数据静默缺失

- 严重级别: P2
- 架构根因: ARC-02
- 计划任务: T3.1
- 证据: 2026-10-18 隔离实例真实采集并下载 3 条 B站视频，worker 日志连续报 `TypeError: write_nfo() got multiple values for argument 'bvid'`；`handlers._write_bili_extras` 把文件名作为第二个位置参数传入，同时又传 `bvid=` 关键字，二者占用了同一个形参。
- 影响: 视频、字幕、弹幕均成功，但 Emby/Jellyfin 缺少标题、作者、发布日期和 B站 uniqueid；异常被“增强项失败不翻转下载”吞掉，所以下载状态和页面仍显示成功，属于静默功能缺失。
- 验收标准: 单P/多P均能写出 NFO；NFO 内保留真实 BVID，文件名仍可带分P后缀；写失败有可观测日志且回归测试不再依赖“吞异常”。
- 修复方向: 将 `write_nfo` 的文件 stem 与平台 BVID 明确拆成不同参数，调用方按命名契约传值；补单P/多P写入测试。
- 关闭记录: 2026-10-18 · Evidence: `tests/test_bili_extras.py::test_write_nfo_separates_media_stem_from_bvid` 验证分P stem 与 BVID 分离、写入 uniqueid；`test_bili_multi_page.py` 通过；真实 worker 日志暴露的 TypeError 调用点已改为显式 stem · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 897 passed, 1 skipped

### [x] DATA-05 · 删除默认根下的历史素材可能递归删除整个存储根

- 严重级别: P0
- 架构根因: ARC-05
- 计划任务: T1.4
- 证据: `app/services/storage_lifecycle.py::_remove_asset_files` 原先只在 `asset.storage_root_id` 非空时查询根；未显式绑定存储根、`relative_path` 为空的历史素材会走默认根，却又跳过“目标等于根”的保护，随后 `shutil.rmtree(target)`。删除前 containment 检查的基准还是文件系统根 `/`，没有限制在存储根内；存储根内的符号链接也可把清理带出根目录。
- 影响: 一次普通素材删除可能递归清空整个默认存储根，造成不可接受的批量数据丢失；恶意/损坏历史路径还能让删除操作越出存储边界。
- 验收标准: 解析素材目录和删除清理使用同一个所属存储根；任何最终路径（含符号链接）必须在根内；目标等于根时只删除该素材已知文件，绝不 `rmtree` 根；不安全路径让删除任务失败并保留审计，而不是静默放行。
- 修复方向: 提取 `resolve_asset_root()`；`resolve_asset_dir()` 在返回前做根内 containment；删除服务以同一根做最终判别，根目录和越界路径都 fail closed。
- 关闭记录: 2026-10-20 · Evidence: `app/core/storage.py` 新增 `resolve_asset_root()`，`resolve_asset_dir()` 统一以存储根做 realpath containment；`app/services/storage_lifecycle.py` 删除清理复用同一根，不再用 `/` 作为基准，根目录只清 `video_file/audio_file`。`tests/test_storage_lifecycle.py` 18 passed，其中 `test_default_root_used_when_asset_has_empty_relative_path_is_protected` 验证未绑定根的历史素材删除后其他文件仍在，`test_symlink_inside_asset_dir_cannot_escape_storage_root` 验证符号链接越界被 `StorageUnavailable` 拒绝 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1106 passed, 0 skipped

### [x] DATA-06 · 默认存储根的隐式引用未计入删除保护

- 严重级别: P1
- 架构根因: ARC-05
- 计划任务: T1.4
- 证据: `app/services/storage_lifecycle.py::_root_references()` 原先只统计 `storage_root_id == root_id` 的显式引用；但运行期 `core.storage` 会把账号、订阅和历史素材的 `NULL` 绑定解析到有效默认根。管理员界面因此可能对仍在承载新下载和历史文件的默认根显示“0 引用”，并允许删除。
- 影响: 删除默认根后，新账号/新订阅没有有效落盘目标，历史素材失去所属根，后续播放、清理和恢复都会进入不可用状态；这是“引用保护看起来存在、实际保护错对象”的数据生命周期断链。
- 验收标准: 删除判定与运行期路径解析复用同一默认根回退规则；显式绑定默认根、继承默认根的账号、继承账号默认根的订阅、`storage_root_id=NULL` 的历史素材都计入引用；非默认根仍只统计显式引用，不能被默认根规则误伤。
- 修复方向: 在生命周期服务内先解析有效默认根，再按继承链统计隐式引用；测试覆盖只有账号、没有素材，以及只有历史素材、没有显式绑定两种路径。
- 关闭记录: 2026-10-20 · Evidence: `app/services/storage_lifecycle.py::_root_references()` 在目标是有效默认根时，把 `PlatformAccount.storage_root_id IS NULL`、继承这些账号且自身为 `NULL` 的 `Subscription`、以及 `MediaAsset.storage_root_id IS NULL` 一并计入；非默认根保持原显式统计。`tests/test_storage_lifecycle.py` 20 passed，其中 `test_default_root_is_protected_by_implicit_legacy_references` 验证历史素材阻止删除，`test_account_inheriting_default_root_blocks_deletion_even_without_assets` 验证只有继承账号也返回 `409` · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1106 passed, 0 skipped

## P2 · 观测、前端与运维

### [ ] INGEST-01 · 归档导入脚本会把「只有 SRT 没有全文」的素材标成已转录却不落转写行

- 严重级别: P2
- 架构根因: ARC-05
- 证据: `platform-api/scripts/import_douyin_archive.py:315` 的状态判定是
  `transcribe_status="done" if (full_txt or srt.is_file()) else "pending"`，但紧接着
  `:321` 写 `Transcript` 行的条件是 `if full_txt:`。两者判据不同：当某个素材目录
  **有 `.字幕.srt` 但没有 `.全文.txt`** 时，素材会被标成 `transcribe_status='done'`，
  却**没有任何 transcript 行**。
- 影响: 这类素材之后调用 `analyze` / `understand` 一律报「素材尚无转录文本，无法分析」
  （`app/workers/handlers.py:441`），而界面上显示「已转录」，用户看不出为什么加工不动。
  更麻烦的是重跑导入脚本也修不好——`aweme_id in existing` 会直接 `skipped` 掉，
  状态永远停在那个中间态。
- **当前未触发**：2026-12-09 在 NAS 上核过，9266 个 archive 素材里
  `transcribe_status='done'` 的 7165 个**全部**有 transcript 行，孤儿 0 条。
  现存 2099 个 `pending` 都是真没全文也没字幕的。所以这是个**潜伏缺陷**，
  只是现有数据恰好没走到那条分支上（全文和字幕一直是成对出现的）。
- 修复方向: 把写行条件放宽到与状态判据一致——`if full_txt or srt.is_file():`。
  `_srt_segments` 本来就支持「只有 srt」的情况（返回 `(segs, srt_full)`），
  而 `text = full_txt or srt_full` 此时会取到 srt 拼出的正文，不需要改解析逻辑。
  关键是让「状态判据」和「实体写入判据」成为同一个表达式，别再各写一遍。
- 验收标准: 构造一个「有 srt、无 txt」的目录跑导入，断言 `transcribe_status='done'`
  时必须存在 transcript 行且 `full_text` 非空；再加一条不变式测试——导入后不存在
  `transcribe_status IN ('done','transcribing')` 且无 transcript 行的素材。

### [x] OBS-01 · TaskLog 与 SSE 基本是 write-only

- 严重级别: P2
- 架构根因: ARC-06
- 计划任务: T3.1
- 证据: `platform-api/app/services/foundation.py:136-169` 写 `TaskLog`；`app/core/events.py` 只做进程内 publish；`app/main.py:119-123` 暴露 SSE；前端全仓没有 `EventSource`；没有 TaskLog 查询 API。
- 影响: 结构化任务日志无法在 UI/排障接口查看；worker 事件无法跨进程到 API；SSE 实际未形成产品能力。
- 验收标准: `/api/pipeline/jobs/{id}/logs` 可查；前端任务抽屉展示时间线；SSE 通过 outbox 跨进程且需鉴权；断线重连不丢关键事件。
- 修复方向: `event_outbox` + outbox poller；TaskLog 查询与保留策略；前端事件适配器。
- 关闭记录: 2026-10-19 · Evidence: 新增 `event_outbox`（迁移 `0028`），业务事件随业务事务提交；SSE 从 outbox 按 id 轮询，支持 `Last-Event-ID`/`last_event_id` 补发并保持鉴权。新增 `GET /api/pipeline/jobs/{id}/logs`（支持 `after_id` 增量查询）与 30 天保留清理；处理队列卡片可展开结构化日志时间线。本机 Chromium 验收见 `docs/plans/evidence/2026-10-19-observability/result.json`、`result-desktop.json`、`result-narrow.json`、`pipeline-desktop.png`、`pipeline-narrow.png`：真实 `EventSource` 回放拿到事件 id 2/5，日志时间线可见，无 console/pageerror/5xx，1440/390 均无横向溢出 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1106 passed, 0 skipped

### [x] OBS-02 · 处理队列统计只基于前 100 条

- 严重级别: P2
- 架构根因: ARC-06
- 计划任务: T3.1
- 证据: `platform-api/web/src/pages/Pipeline.vue:189-205` 用 `/api/pipeline/jobs` 默认 100 条计算 queued/running/error/done；`api/pipeline.py:83-92` 有 `/summary` 但前端未用。
- 影响: 队列超过 100 条时统计错误，重试全部/筛选决策基于错误数字。
- 验收标准: 统计使用 `/summary` 或 SQL 聚合；列表分页；UI 显示的总数与后端全量一致。
- 修复方向: 统一分页响应 + summary；不要用列表长度代替聚合。
- 关闭记录: 2026-10-19 · Evidence: 处理队列页改为调用 `/api/pipeline/summary` 的 SQL 聚合，不再用任务列表长度推导总数；验收 `summary_text` 显示全量 `2 失败`，与 `/summary` 一致。Browser evidence `docs/plans/evidence/2026-10-19-observability/result.json` · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1106 passed, 0 skipped

### [x] OBS-04 · 总览与素材列表存在全量加载/逐条查询

- 严重级别: P2
- 架构根因: ARC-06
- 计划任务: T3.1
- 证据: `platform-api/app/api/analytics.py:224-241` 把全部 `MediaAsset+ContentItem` 加载到内存计算体积；`app/api/assets.py:198-210` 对每行调用 `_latest_metric`，最多 200 次额外查询；`resolve_asset_file` 还会逐条查存储根。
- 影响: 素材到 1 万级后总览/列表响应变慢，DB 连接与内存压力上升；分页只解决返回体积，不解决单行 N+1。
- 验收标准: 总览用 SQL 聚合/缓存索引，不加载全表到内存；素材列表指标用批量查询（一次 `IN` + 最新快照子查询）；有 1 万条基准测试。
- 修复方向: 查询层 DTO/批量 loader；体积索引继续走存储缓存；增加 EXPLAIN/基准门槛。
- 关闭记录: 2026-10-19 · Evidence: 素材列表改为一次批量最新快照查询（`_latest_metrics`）与一次存储根解析，不再逐行查询；总览改为只读取 `(asset_id, root_id, relative_path, video_file, platform)` 轻量行并用 `storage.sizes_for_asset_rows()` 计算体积，不再物化全部 `MediaAsset+ContentItem` ORM。新增 `tests/test_asset_list_performance.py`：1 万条素材下列表 SQL `<20` 且 `lib` 200 行返回 `<5s`，总览 1 万条体积按平台聚合正确。 · Regression: `uv run pytest tests/test_asset_list_performance.py tests/test_dashboard_and_media.py tests/test_dashboard_account_phase5.py tests/test_final_fixes.py -q` -> 24 passed；`uv run pytest tests/ -q --disable-warnings -rs` -> 1106 passed, 0 skipped

### [x] UI-01 · 素材库最多只显示 200 条，没有总数/分页

- 严重级别: P2
- 架构根因: ARC-10
- 计划任务: T2.3
- 证据: `platform-api/web/src/pages/Assets.vue:861-870` 固定 `limit: 200`；`api/assets.py:157-195` 支持 `offset` 但返回裸数组；页头“共 {{ assets.length }} 条”只是已加载数量。
- 影响: 9k+ 归档素材中 200 条之外不可见；用户以为素材丢失。
- 验收标准: 支持分页/无限滚动；显示真实 total；筛选变化重置 offset；后端返回 `X-Total-Count` 或分页 envelope。
- 修复方向: `usePagedQuery` + `/api/assets?limit&offset` 总数；统一列表组件。
- 关闭记录: 2026-10-19 · Evidence: `/api/assets` 在保持数组响应的同时返回 `X-Total-Count`（同一条筛选 SQL 的 count，不影响现有 Skills 客户端），非法 `limit`/`offset` 返回 `422`，合法范围由查询声明约束；素材页改为每页 60 条并显示“第 X / Y 页”，页头使用真实总数，筛选变化重置到第一页，删除导致页数收缩时自动回退。`tests/test_asset_pagination.py` 5 passed 覆盖总数、筛选、空洞 offset 与非法边界拒绝。本机 Playwright Chromium 实测 70 条素材：首屏 60 张、第二页 10 张、页头“共 70 条”，无 console/pageerror/5xx。证据 `docs/plans/evidence/2026-10-19-asset-paging/result.json`、`assets-page-2-1440.png`、`assets-all-1440.png` · Regression: `uv run pytest tests/test_assets_sort.py tests/test_dashboard_and_media.py tests/test_asset_list_performance.py tests/test_storage_lifecycle.py tests/test_multi_account_content.py -q` -> 32 passed；`cd web && npm run build` 成功

### [x] UI-02 · 素材库路由筛选不会清除旧条件

- 严重级别: P2
- 架构根因: ARC-10
- 计划任务: T2.3
- 证据: `platform-api/web/src/pages/Assets.vue:943-955` 只在 query 有值时覆盖；从总览带平台/账号筛选进入后，再点导航“素材库”（无 query）旧条件仍保留。
- 影响: 用户看到“空列表/错误筛选”却不知道原因。
- 验收标准: 无 query 时清空由路由控制的筛选；页内手动筛选不被误清；测试覆盖路由切换。
- 修复方向: 明确“路由筛选”和“页内筛选”的合并规则；使用路由 watcher。
- 关闭记录: 2026-10-19 · Evidence: 路由筛选改为完整签名（platform/account_id/category），有 query 时覆盖、无 query 时清空并由路由 watcher 重查；同一路由只改哈希 query 时组件不会重新激活，watcher 负责这条原本断掉的路径，页内手动筛选不触发路由重载。本机 Playwright Chromium 实测：`#/assets?platform=bilibili` 得到 0 条且页头“共 0 条”；再点侧栏“素材库”回到 60 条首屏、页头“共 70 条”、平台选择框为空。证据 `docs/plans/evidence/2026-10-19-asset-paging/result.json` · Regression: 同 UI-01，30 passed；`npm run build` 成功

### [x] UI-03 · 时间显示按本地时区解析 naive UTC，存在偏移

- 严重级别: P2
- 架构根因: ARC-10
- 计划任务: T2.3
- 证据: `platform-api/web/src/pages/ModelAccess.vue:534-536` 与 `FollowedCreators.vue:893-897` 直接 `new Date(value)`；Assets/Pipeline 等页面会补 `Z`，口径不一致。
- 影响: 模型检测、调用记录、同步时间在东八区可能少 8 小时或显示错误。
- 验收标准: 全前端统一 `parseUtc(value)`；所有后端 naive UTC 字段补 `Z`；有单元测试/截图证据。
- 修复方向: `web/src/utils/time.ts`；禁止页面直接 `new Date(后端字符串)`。
- 关闭记录: 2026-10-19 · Evidence: 新增 `web/src/utils/time.ts` 的 `parseUtc()/utcMs()`：带 `Z` 或显式偏移的时间原样解析，后端 naive UTC 才补 `Z`，非法值返回 `null`。素材库、账号中心、采集、关注列表、处理队列、AI 接入、模型接入、系统设置的时间显示统一改用它，页面上不再有对后端时间字符串的裸 `new Date()`（仅剩本地时钟与静态演示日期）。`web/src/utils/time.test.ts` 经 esbuild 执行 `parseUtc OK (6 cases)`，覆盖 naive UTC、Z、+08:00、空值和非法值。本机 Playwright Chromium 设 `timezone_id=Asia/Shanghai`：后端 `2026-10-19T04:30:00` 在账号中心和关注列表均显示 `12:30`，页面无 `04:30`，无 console/pageerror。证据 `docs/plans/evidence/2026-10-19-utc-time/result.json`、`accounts-shanghai-1440.png` · Regression: `cd web && npm run build` 成功

### [x] UI-04 · 设置页 `weight_comment` 输入框重复

- 严重级别: P2
- 架构根因: ARC-10
- 计划任务: T2.3
- 证据: `platform-api/web/src/pages/Settings.vue:139-144` 同一 `proc.weight_comment` 连续渲染两个 `el-input-number`。
- 影响: 用户困惑；键盘/表单行为异常；后续维护容易误改其中一个。
- 验收标准: 只保留一个输入；保存值唯一；截图/构建验证。
- 修复方向: 删除重复控件；设置表单用 schema 生成或加组件测试。
- 关闭记录: 2026-10-19 · Evidence: 复核当前基线 `Settings.vue` 只有一处 `proc.weight_comment` 绑定（原记录的行号已漂移）。本机 Playwright Chromium 打开“系统设置 → 视频理解”，DOM 中“评论权重 weight_comment”标签与输入框各 1 个；把值改为 `2.5` 并保存后，`GET /api/system/process-settings` 返回 `weight_comment=2.5`，截图非空、无 console/pageerror。证据 `docs/plans/evidence/2026-10-19-settings-weight/result.json`、`settings-weight-comment-1440.png` · Regression: `cd web && npm run build` 成功

### [x] UI-05 · 总览 `pending`/`failed` 语义与注释不一致

- 严重级别: P2
- 架构根因: ARC-06
- 计划任务: T3.1
- 证据: `platform-api/web/src/pages/Overview.vue:366-367` 注释称 `processing.pending` 已包含失败项；`api/analytics.py:68-71` 的 `jobs_pending` 只统计 queued/running，failed 单独统计。2026-10-18 本机 UI 实测同一屏同时显示“队列已清空 / 没有待办”与“待加工 0 · 含 1 条失败，需重试”。
- 影响: 待办数与失败数可能重复/漏算，用户对看板数字失去信任。
- 验收标准: 明确 `queued`/`running`/`failed` 三者独立；总览 KPI 与队列 summary 一致；文案与代码一致。
- 修复方向: 使用统一 `JobStats` DTO；删除错误注释。
- 关闭记录: 2026-10-19 · Evidence: `docs/plans/evidence/2026-10-19-observability/result.json`（本机 Chromium 双视口）与 `tests/test_event_outbox.py` -> 5 passed；总览待办数改为 pending + failed + 异常账号，KPI 文案区分排队与失败 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1106 passed, 0 skipped；`cd web && npm run build` 成功
### [x] UI-06 · 前端主包约 2.1 MB，没有代码分割

- 严重级别: P2
- 架构根因: ARC-10
- 计划任务: T3.2
- 证据: 2026-10-17 `npm run build` 输出 `index-BQ1DxYtA.js 2,101.71 kB`，Vite 警告 chunk > 500 kB。
- 影响: 首屏加载慢，弱网体验差；后续页面继续增大。
- 验收标准: 路由级动态 import；主包低于项目阈值；构建无 >500 kB 警告或有明确豁免。
- 修复方向: 懒加载重页面（Assets/ModelAccess/DesignPreview）；图表库按需引入；记录 bundle 预算。
- 关闭记录: 2026-10-19 · Evidence: 九个页面全部改为路由级动态 import；Element Plus 从桶导入改为按组件/按样式导入（`vendor-element` 945→410 kB）；ECharts 拆成核心注册（`vendor-charts-core`）与样张专用的 `echarts-all` 动态块，`zrender` 独立（178 kB）；设计样张页用 `defineAsyncComponent` 再按需加载全量图表。构建入口 `index-*.js` 由 2,101.71 kB 降到 60.55 kB，`vite.config.ts` 写入 `chunkSizeWarningLimit: 600` 并对 ECharts 核心保留明确豁免（内部目录拆分会产生循环 chunk）。本机 Playwright Chromium 实测总览 2 个 ECharts canvas、裁剪区像素 stddev `[46.19,103.19,102.61]` 非空，`/design-preview` 7 个 canvas，无 console/pageerror；三档九页响应式验收也复跑通过。证据 `docs/plans/evidence/2026-10-19-bundle/result.json`、`overview-chart-1440.png`、`docs/plans/evidence/2026-10-19-responsive/result.json` · Regression: `cd web && npm run build` 无体积告警

### [x] UI-07 · 模型探测轮询超时后没有错误提示

- 严重级别: P2
- 架构根因: ARC-06
- 计划任务: T2.3
- 证据: `platform-api/web/src/pages/ModelAccess.vue:875-889` 轮询 140 次后直接 `return`，没有 toast/状态复位；后端可能仍 `testing`。
- 影响: 用户看到“检测中”消失但不知道结果，按钮仍禁用。
- 验收标准: 超时显示明确错误；后端状态可恢复；重新检测按钮可用。
- 修复方向: 与 EXEC-06 一并处理；前端轮询使用 job/run 状态而不是无限猜。
- 关闭记录: 2026-10-19 · Evidence: 前端轮询到达 140 次（约 7 分钟）时不再静默返回，而是提示并调用 `POST /api/model-access/probes/reconcile`；后端把“客户端轮询超时”当作租约到期，终止未被 worker 领取的 `probe_model` 排队任务、回收无新鲜心跳的运行任务，并把模型 `probe_status` 置为 `failed`，有新鲜心跳的 worker 不受影响。新增 `tests/test_model_probe_timeout.py` 2 passed，覆盖卡住恢复与不抢占健康任务。本机 Playwright Chromium 用虚拟时钟推进到轮询上限、并把服务端探测时间回拨 8 分钟，实测提示“模型检测超时，已恢复 1 个卡住的检测状态；现在可以重新检测”，行状态变为“检测失败”，检测按钮重新可用，无 console/pageerror。证据 `docs/plans/evidence/2026-10-19-probe-timeout/result.json`、`model-probe-timeout-1440.png` · Regression: `uv run pytest tests/test_model_probe_timeout.py -q` -> 2 passed；`cd web && npm run build` 成功

### [x] UI-08 · 素材详情接口返回绝对路径

- 严重级别: P2
- 架构根因: ARC-05
- 计划任务: T1.4 / T2.3
- 证据: `platform-api/app/api/assets.py:274-322` 的 `get_asset` 在 `file.full_dir` 返回 `str(resolve_asset_dir(db, asset))`，即存储根绝对路径；这违反“外部 API 不暴露绝对路径”的边界，也让前端/API Key 客户端看到服务器目录结构。2026-10-18 本机 UI 实测素材详情直接渲染 `/tmp/xsai-local-accept-UmLWI1/storage/douyin/ui-accept`，截图 `/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-local-ui-audit/assets-detail-absolute-path.png`。
- 影响: 路径泄露、客户端可能误用绝对路径；与“API 即产品”的红线不一致。
- 验收标准: API 只返回 `relative_path`/文件名/可访问 URL；不返回 `full_dir`；Skills 与前端契约同步更新；测试扫描响应中不含绝对路径。
- 修复方向: 删除 `full_dir`；如需诊断，放在管理员内部日志/受控端点并脱敏。
- 关闭记录: 2026-10-18 · Evidence: `/api/assets/{id}` 的 `file.full_dir` 兼容字段改为相对路径，前端显示“相对目录”；本机 Chromium 实测详情显示 `douyin/acceptance/creator/2026-10-18/ui-asset`，响应与页面均无 `/tmp/...`；截图 `docs/plans/evidence/2026-10-18-storage-lifecycle/asset-detail-relative-1440.png`；`tests/test_storage_lifecycle.py::test_detail_never_returns_absolute_path` 通过 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 912 passed, 1 skipped

### [x] OBS-03 · 任务失败没有主动告警，只有被动列表

- 严重级别: P2
- 架构根因: ARC-06
- 计划任务: T3.1
- 证据: `platform-api/app/workers/runner.py:72-78` 失败只写 job/日志；`web/src/pages/Overview.vue:56-60` 只展示计数；没有站内通知、Webhook 或“失败 N 次”告警。
- 影响: 账号掉线、下载连续失败、模型探测失败可能长期无人发现，直到用户主动打开队列页。
- 验收标准: 连续失败/长时间 running 产生可见告警（站内/事件/可选 webhook）；告警有去重与恢复；UI 能确认/关闭。
- 修复方向: 用 outbox + 告警策略（阈值、冷却、恢复事件）；不把告警塞进每个 handler。
- 关闭记录: 2026-10-19 · Evidence: 新增 `alert` 表与 `services/alerts.py`；任务终态失败、心跳超时回收分别生成可去重告警，同任务重复失败只累加 `occurrences`，确认后再次发生会重新激活，任务成功自动恢复。新增 `GET /api/pipeline/alerts`、确认/关闭端点；处理队列页展示告警与操作。`tests/test_alerts.py` 6 passed，覆盖去重、确认后重开、成功恢复、API、卡死告警和真实 runner 失败。本机 Chromium 验收见 `docs/plans/evidence/2026-10-19-observability/result.json`：告警可见、确认按钮可用并完成状态切换 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1106 passed, 0 skipped

### [x] CFG-20 · Compose 用固定值覆盖 `.env`，用户修改端口/worker/转录参数不生效

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: 2026-10-20 `docker compose config` 审查：原 `ports` 固定 `"9100:9100"`；API 的 `PLATFORM_ACCOUNT_CHECK_INTERVAL` 固定 `"15"`；worker 没有 `PLATFORM_WORKER_CONCURRENCY`/`PLATFORM_WHISPER_*`/下载节流变量；`.env.example` 的 `PLATFORM_UPDATE_REPO` 未进入任何服务。用户在 `.env` 改端口后容器仍映射 9100，配置检查更新也仍查默认仓库。
- 影响: 部署配置存在两套真源：`.env.example` 承诺可配，实际运行被 YAML 字面值截断；表现为端口打不开、更新源错误、worker 资源与转录模型按默认值跑，用户无法判断配置是否生效。
- 验收标准: 端口、周期、worker 并发/转录、代理与更新仓库经 `.env` 覆盖后出现在解析后的目标服务；API/worker 共享同一套部署值；`docker compose config` 契约测试覆盖；不改源码即可调整。
- 修复方向: Compose 只保留安全默认 `:-`，不在服务块中写死业务值；对 API/worker 各自真正消费的参数显式映射；用 `docker compose config --format json` 验证而不是文本搜索。
- 关闭记录: 2026-10-21 · Evidence: `docker compose config --format json` 契约测试验证 `PLATFORM_PORT=9201`、`PLATFORM_UPDATE_REPO`、worker 并发/whisper/代理均进入目标服务；隔离实例以 `.env` 配置独立端口 `9311` 启动并真实访问 `/api/system/version` 与网页。`tests/test_deployment_contract.py` 17 passed · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1133 passed；`cd web && npm run build` 成功

### [x] CFG-22 · Compose 默认空代理配置让应用启动前就崩溃

- 严重级别: P0
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: 2026-10-21 在独立 Compose 项目首次启动时，Compose 按设计总是向 API/worker 传入 `PLATFORM_PLATFORM_PROXIES=`；pydantic-settings 在字段校验前对空字符串执行 `json.loads("")`，进程在 import 阶段抛 `JSONDecodeError: Expecting value: line 1 column 1`，迁移未开始、API unhealthy、worker 因依赖失败不启动。用户未配置代理的默认路径因此不可用。
- 影响: 标准 Docker 首次安装与升级后重启都可能直接失败；日志表现为配置解析异常而不是网络问题，排障成本高。
- 验收标准: 空值按文档语义视为“无按平台代理覆盖”；合法 JSON 仍被解析；非法 JSON 给出明确配置错误；真实 Compose 默认启动后 API healthy、worker 运行。
- 修复方向: 对 `platform_proxies` 使用 `NoDecode`，由字段校验器统一处理空串/JSON 对象；Compose 契约测试覆盖空值与合法 JSON。
- 关闭记录: [evidence:CFG-22] 2026-10-21 · Evidence: `Settings.platform_proxies` 使用 `Annotated[dict, NoDecode]`，空值返回 `{}`，非对象或非法 JSON 抛可读 `ValueError`；重建镜像后在独立项目 `xsai-volrestore-20261021` 以默认空代理值启动，API 达到 healthy、worker 启动，随后完成真实卷备份恢复。`tests/test_deployment_contract.py::test_empty_compose_json_setting_uses_documented_default` 通过；证据 `docs/plans/evidence/2026-10-21-docker-volume-restore/result.json`。 · Regression: `tests/test_deployment_contract.py` 17 passed；全量后端 1143 passed, 1 skipped；前端构建成功

### [x] CFG-21 · 数据库密码直接拼 DSN，含 @ : / 时连接被截断

- 严重级别: P2
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: 2026-10-20 实测原 Compose 拼出 `postgresql+psycopg2://alice:p@ss:word/@db:5432/xsai`；SQLAlchemy `make_url` 把 host 解析成 `ss` 一类错误值。用户设置常规强密码即无法启动，且错误只表现为数据库连接失败。
- 影响: 用户无法使用包含常见特殊字符的数据库密码；排障会误以为是 PostgreSQL 或网络问题。
- 验收标准: 结构化 `PLATFORM_DB_*` 字段由 SQLAlchemy `URL.create` 编码；`make_url` 还原出的密码与输入一致；Compose、API、worker、db 与 updater 备份使用同一组账号；完整 DSN 仍可覆盖。
- 修复方向: 配置层使用结构化 URL 构建；Compose 传递字段而不是拼接字符串；保留 `PLATFORM_DATABASE_URL` 作为外部数据库兼容入口。
- 关闭记录: [evidence:CFG-21] 2026-10-21 · Evidence: 独立 Compose 项目 `xsai-volrestore-20261021` 使用真实 PostgreSQL 17，`POSTGRES_USER=alice`、`POSTGRES_PASSWORD=p@ss:word/`、`POSTGRES_DB=archive`；API/worker 使用结构化 `PLATFORM_DB_*` 启动，迁移到 `0032`、`/api/system/version` 返回 `db_in_sync=true`，`backup.sh` 与 `restore.sh` 使用同一组账号完成真实 `pg_dump/pg_restore`。另行以 `XSAI_TEST_PG_URL=postgresql+psycopg2://alice:p%40ss%3Aword%2F@127.0.0.1:9546/archive` 跑 Alembic 特殊密码集成测试；完整 DSN 若未编码则 `resolved_database_url` 抛出含修复指引的 `ValueError`。证据 `docs/plans/evidence/2026-10-21-docker-volume-restore/result.json`、`backup.log`、`restore.log`；`tests/test_alembic_url_with_special_characters.py` 2 passed · Regression: `tests/test_deployment_contract.py` 17 passed；全量后端 1143 passed, 1 skipped（skip 为未设置显式 PG 地址的同一集成测试）；前端构建成功

### [x] CFG-25 · 竖屏视频压缩按高度缩放，画面文字被压成色块

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: 2026-11-03 审查 `app/services/understand_service.py::_ensure_inline`：滤镜写作 `scale=-2:min(720\,ih)`，只限制高度。竖屏 1080x1920 因此被压成 406x720（宽度只剩 37.5%）。真实抖音竖屏素材（20 秒片段）实测：按高度压到 480 时，视觉模型抄画面文字只保留 8%，满屏代码文字完全糊成色块（见 `docs/plans/evidence/2026-11-03-model-capability-benchmark/portrait-height-480-illegible.png`）；按短边压到 640 时保留 99%（`portrait-shortside-720-legible.png`），体积只差 1.4 倍。
- 目标：压缩按短边缩放，横屏压高度、竖屏压宽度；实际压缩档位写进理解提示词，让模型知道「看不清可能是画质所致」。
- 验收：竖屏素材压缩后画面文字保留率 >= 0.95；提示词包含实际短边像素与码率；压缩失败仍按原逻辑抛错。
- 关闭记录: 2026-11-03 · Evidence: `_short_side_filter()` 用 `if(gte(iw,ih))` 在 ffmpeg 内按方向分流，三档改为短边 720/CRF30 → 540/CRF32 → 480/CRF34，返回 `(路径, 压缩信息)` 并把档位写进 `build_prompt(compression=...)`；`tests/test_understand_service.py::test_ensure_inline_scales_by_short_side_for_portrait`、`test_ensure_inline_reports_compression_to_prompt`、`test_build_prompt_has_no_quality_note_when_not_compressed` 通过；真实竖屏素材保留率 0.08 -> 0.99~1.00，见 `docs/plans/evidence/2026-11-03-model-capability-benchmark/report.md` 第二节 · Regression: `pytest -q` -> 1222 passed, 3 skipped；`cd web && npm run build` 成功

### [x] CFG-28 · 长视频压缩必然失败：按 CRF 压 + 固定 96k 音轨，18 分钟视频压不进 15MB

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: 2026-11-03 用真实素材实测（抖音竖屏 1080x1920，18 分 15 秒，93.86 MB）。`_ensure_inline` 三档（短边 720/CRF30 → 540/CRF32 → 480/CRF34）全部压不进 15MB 上限，产出 25.9 MB，随后 `vision.understand` 抛 `ValueError: 视频体积 25.89MB 超过上限 15MB`。继续降到短边 360/CRF40 仍有 18.1 MB。根因有二：①音轨写死 `-b:a 96k`，18 分钟音频本身就占 12.7 MB，压视频压不动总量；②CRF 是恒定质量模式，画面细节多时码率不降反升——短边 480/CRF34 实测视频流 91 kbps，比原片 660 kbps 只降到 1/7，远不足以在 18 分钟里塞进 15MB。附带：这种失败抛的是裸 `ValueError`，`handle_understand_video` 只把 `UnderstandInputError`/`ModelConfigError` 判为不可重试，所以它会**无限重试**，每次还先花 3~7 分钟重新压一遍。
- 影响: 18 分钟以上的视频（长口播、直播回放、合集）永远无法完成视频理解，任务在队列里反复重试并持续产生告警；短于这个长度但画面复杂的视频也会被压到不该有的低画质。
- 验收标准: 给定体积上限与时长，能算出目标码率并稳定压到上限以内；音轨码率随时长自适应；压不进时给出「这条视频超出当前上限，建议调高 video_max_mb」的可诊断错误且**不重试**；压缩信息里的实际档位与提示词一致。
- 修复方向: 用 `-b:v <目标>` + `-maxrate`/`-bufsize` 替代纯 CRF，目标码率 = (上限体积 - 音频预算) / 时长；音频按 `min(96, 剩余预算)` 动态给；仍超限时抛专用的不可重试错误。

- 关闭记录: 2026-11-03 · Evidence: `_ensure_inline` 改为按体积反算码率（`_bitrate_plan`：目标总量 = 上限 × 0.9 × 8 / 时长；音频 `min(96, 总量×25%)` 且不低于 24kbps；视频用 `-b:v` + `-maxrate`/`-bufsize`），不再用纯 CRF。**同一素材复验**（18 分 15 秒 / 93.86 MB / 上限 15MB）：压到 `14.41MB`、短边 720、视频 77kbps + 音频 25kbps，`elapsed=313s`，首次达标（旧实现三档全过仍 25.9MB）。压不下时抛 `VideoTooLarge`（继承 RuntimeError，规避 `except ValueError` 顺手接走），`handle_understand_video` 把它列为不可重试，不再无限重跑。附带修复分块路径的重复编码：切块改为「输入侧 `-ss` + 输出侧 `-t` + 一次按目标码率编码」，单块耗时 211.2s → 87.4s（-59%），末块从 855s 处起切只需 63.8s；回归测试 `tests/test_understand_chunked.py::test_cut_chunk_encodes_once_at_target_bitrate` 断言只编码一次且不用 CRF · Regression: `pytest -q` -> 1268 passed, 3 skipped；`cd web && npm run build` 成功
- 实测参考（同一素材，目标 13.5 MB）：视频 77k + 音频 24k → 14.41 MB 达标；该档下画面明显劣化但字幕仍可读。

### [x] CFG-27 · 拆解把 `response_format` 当保证用，模型不守格式就整个判死

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: 2026-11-03 用产品真实入口 `run_breakdown` 实测：`deepseek-v4.1-flash` 与 `MiniMax-M3` 首轮 0/3 输出合法 JSON——它们把拆解写成 Markdown 报告或带粗体的分析长文，**并且无视请求里的 `response_format=json_object`**（同一输入关掉该字段行为不变，说明上游根本没实现）。`run_llm` 原本单轮解析，解析失败直接落 `status=error`，两个能干活、只是不守格式的模型被判成不可用。附带两个可观测性缺陷：①这类失败在 `model_call_attempt` 里记成 `error_class=unknown`，按错误类型排查时完全看不见；②修复轮若只返回裸数据，落库时 routing 会保留上一次运行的模型名（实测 deepseek 跑的报告显示成 gpt-6-sol）。
- 目标：首轮不是合法 JSON 时，让模型把自己的输出改写成合法 JSON；仍失败才报错，并把失败归类为 `invalid_json`；修复痕迹与真实模型名必须落库。
- 验收：无视 `response_format` 的模型能通过真实 `run_breakdown` 产出 `status=done` 的报告；成功路径不增加调用；两轮都失败时错误可诊断且不静默产空报告。
- 关闭记录: 2026-11-03 · Evidence: `run_llm` 新增修复轮（追加 assistant=首轮原文 + 严格 schema 指令，`temperature=0`），仍失败抛 `BreakdownFormatError`（`error_class=invalid_json`，保留首轮原文摘要）；`classify_error` 识别调用方自定义 `error_class`，不再落 `unknown`；修复轮的 model/usage/routing 用自己那次调用组装，两轮用量相加，`format_repair` 写入 `viral_breakdown.routing`。真实入口验证 `after_repair_e2e.json`：deepseek-v4.1-flash 0/3 → 3/3、MiniMax-M3 0/3 → 3/3，qwen3.8-max/glm-5.3/gpt-6-sol 仍 3/3；成功路径调用次数断言为 1。单元测试 `tests/test_breakdown.py` 新增 7 项（修复成功、可关闭、两轮失败、网络错误不伪装、error_class 归类、修复留痕、model/usage 不丢）。另修正上一轮报告的勘误：`glm-5.3` 不是「5/6 写 Markdown」，那是用我手搓的极简 payload 测出来的假象，换成产品真实 payload 后 3/3 全过，见 `docs/plans/evidence/2026-11-03-model-capability-benchmark/report.md` 勘误段与「附二：本次踩的测量坑」 · Regression: `pytest -q` -> 1229 passed, 3 skipped

### [x] OBS-08 · 默认转录模型太弱，专有名词成片听错且错误会传导进拆解

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: 2026-11-03 实测本机 CPU（int8, 8 线程, 3 条真实抖音口播各约 60 秒）：`base` 对 12 个专有名词只认对 3 个——「三大系统通缸」「用完急山」「两万七千多颗型」「Guitub 开源项目」「Klaudeau Cursor」；`medium` 认对 11 个，`large-v3` 全对。这些错字会原样进入拆解提示词，模型只能基于错词推理：同一素材下 base 转录的拆解事实落地率只有 0.00~0.33（gpt-6-sol）。另测 `large-v3-turbo` 只有 9/12，快但中文专有名词鲁棒性不如 medium，不能按「turbo 一定更好」选。
- 目标：默认转录模型提到 medium；部署契约（`.env.example`、compose 默认值）同步，避免镜像默认与配置默认不一致。
- 验收：默认配置下术语命中率明显高于 base；文档写明质量/耗时取舍与 CPU 上限。
- 关闭记录: 2026-11-03 · Evidence: `app/config.py` 默认 `whisper_model` 改为 `medium`（注释写明实测 3/12 → 11/12、47 s → 100 s）；`docker-compose.yml` 与 `.env.example` 同步；完整对比表见 `docs/plans/evidence/2026-11-03-model-capability-benchmark/report.md` 第一节，原始数据 `asr_terms.json`、`seq_asr2.json` · Regression: `pytest -q` -> 1222 passed, 3 skipped

### [x] OBS-26 · 凭证解不开时同步记录里只有一句「拉取失败: 」，后面什么都没有

- 严重级别: P2
- 架构根因: ARC-06
- 计划任务: T3.1
- 证据: 2026-12-05 在 `SYNC-03` 的隔离实例验收里真踩到：`PLATFORM_DATA_DIR` 指到新目录时程序会**新生成**一把 `secret.key`，而库里凭证是用旧密钥加密的，于是 `app/core/crypto.py::decrypt_credential` 抛 `cryptography.exceptions.InvalidTag`。这个异常的 `str()` **是空字符串**，`app/services/sync_service.py:113` 把它拼成 `f"拉取失败: {exc}"`，落库得到的就是 `拉取失败: `——一句被截断的话。现象是：同步失败、能复现、库里也有记录，但**拿不到任何可行动的信息**，排查方向只能靠猜。
- 影响: 这类失败看着像网络抖动（都是「同步失败」），实际是密钥对不上，两者的处理方式完全相反。缺了这句说明，用户会把「文件放回去就好」当成「上游挂了等一会儿」，然后反复重试、反复失败。这是典型的可观测性缺口：错误发生了、也记录了，但记录下来的东西不能指导任何动作。
- 验收标准: 密钥对不上时错误文本必须非空、必须说清「是密钥问题不是网络问题」、必须指出**现在用的是哪把密钥**（来源 + 可人工对照的短指纹，且不可反推密钥本身）、必须给出唯一能修的动作；base64 损坏、密文过短、解密成功但非 JSON 三种情况也要各说各的；错误文本里**绝不能出现密钥本身**。
- 修复方向: `decrypt_credential` 捕获 `InvalidTag` 换成可行动文本，新增 `CredentialDecryptError(RuntimeError)` 供上层区分「凭证问题/网络问题」，新增 `key_source_label()` 报告密钥来源与 sha256 前 8 位指纹；三种畸形密文各给独立文案。
- 关闭记录: [evidence:OBS-26] 2026-12-05 · Evidence: 不是单测冒充验收——起独立 API 实例（`127.0.0.1:9322`）跑**同一份代码**，只把 `PLATFORM_DATA_DIR` 指向随机生成的错误密钥，然后走真实同步路径（`POST /api/subscriptions/10/sync`，解密发生在 `sync_service.py:107`）。实测落库 `sync_run` id=35：修复前 `error` 为 `拉取失败: `（空），修复后为 `拉取失败: 凭证解密失败：当前密钥和加密这条凭证时用的不是同一把（现用 /tmp/xsai-wrongkey-data/secret.key（指纹 6d3e24f7））。通常是数据目录被换过、或 secret.key 被重新生成。把原来的密钥文件放回去（或设 PLATFORM_CREDENTIAL_ENC_KEY 指向它）再重试；原密钥确实丢了就只能重新登录/重填一次凭证。`。`tests/test_crypto.py` 新增 4 条：错误非空且含「不是同一把」/`secret.key`/`PLATFORM_CREDENTIAL_ENC_KEY`、且断言**不含密钥本身**；站在 `sync_service` 拼串位置断言最终文本不会是空话；畸形密文各有各的话；指纹可对照不可反推。证据 `docs/plans/evidence/2026-12-05-credential-decrypt-error/README.md` · Regression: `.venv/bin/python -m pytest tests/test_crypto.py -q` -> 10 passed；全量 `.venv/bin/python -m pytest -q` -> 1710 passed, 2 skipped

### [x] CFG-26 · 拆解默认 90 秒超时会把「模型正在思考」判成失败

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: 2026-11-03 用生产同款请求体实测：带推理的模型输出 2k 字符拆解 JSON 需要 77~239 秒，`run_llm` 默认 `timeout=90` 会在模型仍在推理时中断，worker 记 `status=error` 并触发主备切换，等于白花一次调用还被判失败。
- 目标：拆解超时可配置，默认覆盖实测最长耗时；设置页可调。
- 验收：`timeout_sec` 进入设置 KV、API 校验、前端表单与生成的类型；默认值不低于实测最长耗时。
- 关闭记录: 2026-11-03 · Evidence: 新增 `breakdown_timeout_sec` 默认 300（API 校验 30~1800），`run_breakdown` 传入 `breakdown.run_llm(timeout=...)`，`BreakdownSettingsOut.timeout_sec` 与设置页「单次超时秒数」同步，`web/src/api.generated.ts` 已重新生成 · Regression: `pytest -q` -> 1222 passed, 3 skipped；`npm run build` 成功

### [x] OBS-07 · 拆解质量被三处硬编码上限和一处被丢弃的字段卡住

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: 2026-11-03 审查 `app/modules/breakdown.py`、`app/services/breakdown_service.py`、`app/services/understand_service.py`：转录上限写死 8000 字符且把 `full_text` 与前 20 段**重复**拼进提示词；视频理解提示词要求模型输出 `confidence`，`understand_service` 解析后直接丢弃，拆解无从判断画面描述是否可信；拆解截断转录时不做任何标注，模型把「缺失」当成「视频就此结束」，仍然照常填 `structure` / `cta`。实测一条 60 秒视频的完整 payload 约 12.7k 字符，8000 字符上限对 8 分钟以上的口播必然丢尾部。
- 影响: 长视频的转折与 CTA 永远分析不到；拆解把低置信的画面猜测当成事实写进报告；同一段转录消耗两遍上下文预算。
- 验收标准: 转录上限可配置且默认覆盖 20 分钟口播；提示词只送一份带时间戳的转录；截断时显式告知模型；视频理解自评置信度落库并在提示词中体现。
- 修复方向: `breakdown_transcript_limit` 配置项 + 设置页入口；`_transcript_text` 只输出去重后的时间轴版本；`video_understanding.understanding_confidence` 列（迁移 0033）。
- 关闭记录: [evidence:OBS-07] 2026-11-03 · Evidence: 新增 `breakdown_transcript_limit`（默认 24000，1000–200000 可调，设置页「爆款拆解」tab 有输入项）；`_transcript_text` 改为只输出 `[m:ss-m:ss] 文本` 的时间轴版本，无分段时才回退 `full_text`；截断时提示词追加「转录在此处被截断：原文 N 字符，仅提供前 M 字符」；`video_understanding.understanding_confidence` 落库（迁移 `0033`，SQLite batch 型，升降级可逆）并在拆解提示词中低于 0.6 时标注「画面结论可能不准」。`tests/test_breakdown_service.py` 新增 3 条（纯文本槽位断言、低置信标注、截断标注），`tests/test_migration_0033_understanding_confidence.py` 升降级通过 · Regression: `uv run pytest tests/ -q --disable-warnings` -> 1219 passed, 3 skipped；`cd web && npm run build` 成功

### [x] CFG-23 · 把「爆款拆解」描述成需要视觉模型，与实现不符

- 严重级别: P2
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: 2026-11-03 审查前端文案与后端实现：`web/src/pages/ModelAccess.vue:27-28` 写「视频理解与爆款拆解**必须使用多模态视觉模型**」「系统会把视频**逐镜头抽帧**送入模型」，`web/src/pages/Assets.vue:400` 写「爆款拆解依赖**逐镜头画面分析**」。实际 `app/modules/breakdown.py:157` 构造的请求只有 system/user 两段文本，走 `text_analysis` 槽位，该槽位要求的能力是 `("text", "json")`；抽帧代码（`AssetFrame` / `frames.py`）已在 2026-10-06 两档简化中整体删除，全库 grep 只命中该条文案。视频实际是**整段 base64 内联**送入模型。
- 影响: 用户被告知拆解需要视觉模型，于是把一个文字能力更弱的模型分配给了拆解槽位；反向也成立——没有视频模型的用户以为拆解完全不可用，而实际上只要有转录就能拆。
- 验收标准: 页面明确区分「视频理解需要真视频输入」与「拆解只需强文本模型且依赖视频理解先完成」；不再出现「抽帧」措辞；有测试锁住拆解走文本槽位、不发送视频。
- 修复方向: 修正 ModelAccess.vue / Assets.vue 三处文案；`tests/test_breakdown_service.py` 增加槽位与 payload 断言。
- 关闭记录: [evidence:CFG-23] 2026-11-03 · Evidence: `ModelAccess.vue` 顶部说明改为「视频理解需要能直接读视频的模型；爆款拆解只需要强文本模型」，并写明「不做图片抽帧：抽帧只看到几张静帧，读不出节奏、镜头切换和画面里的文字」；工作分配提示改为只列出通过视频序列检测的模型；`Assets.vue` 两处（视频理解 tab、爆款拆解 tab）同步修正；`workHint('text_analysis')` 说明改为「读文字，不需要看画面」。`tests/test_breakdown_service.py::test_breakdown_runs_on_text_slot_and_never_sends_video` 断言 `_CAPABILITY_REQUIREMENTS["text_analysis"] == ("text", "json")`、提示词中无 base64/video_url、落库 routing 只含 text_analysis · Regression: `uv run pytest tests/ -q --disable-warnings` -> 1219 passed, 3 skipped；`cd web && npm run build` 成功

### [x] CFG-24 · 视频能力探针是 2 秒纯色块，绿灯证明不了能读视频

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: 2026-11-03 审查 `app/services/model_probe.py:70-103`：探针视频是 64×64、前红后蓝的 2 秒纯色块，只问模型「第一个/第二个颜色」。它无法区分三种情况：真的按时间读视频、只读了首帧缩略图、根本不看画面靠常识猜。而拆解依赖的正是「时间顺序上的画面变化 + 画面里的文字」。同时 `capabilities_of` 只按 `config_revision` 与协议判失效，探针判定变严后旧绿灯仍然有效。
- 影响: 一个只会读静态图、或在低清抽帧下读不到小字的模型可以拿到「视频能力通过」，然后被分配给视频理解槽位，直到真实任务失败才发现。
- 验收标准: 探针必须验证时间顺序与画面文字两项；任一不满足即不通过；失败的 `detail` 能指出是哪一项；探针换版后旧结论自动失效，手工覆盖不失效。
- 修复方向: 探针升级为「红→蓝→绿三段、每段带随机 4 位 token」的 3 秒视频，要求模型按顺序报三色并读出 token；`probe_version` 升级到 v2 并纳入 `capabilities_of` 的失效判定。
- 关闭记录: [evidence:CFG-24] 2026-11-03 · Evidence: `_sequence_video()` 用 Pillow 画三帧（640×360、96px 白字随机 token）再经 ffmpeg concat 生成 3 秒 mp4；探测要求 `{"colors": [...], "text": "..."}`，颜色必须按 red/blue/green 顺序前缀匹配且 token 命中，两项结果分别记账为 `sequence_ok` / `text_ok`。真实生成验证：token `W4SD`、11,982 字节、时长 3.0s，抽 0.5/1.5/2.5s 三帧肉眼确认红→蓝→绿且文字清晰可读。`_PROBE_VERSION` 升为 v2，`capabilities_of` 对 `source=probe` 比对版本，不一致即置 stale 并提示「检测方法已升级，需重新检测」，`manual_override` 不受影响。`tests/test_model_probe.py` 新增「顺序错判失败」「读不到文字判失败」两条，`tests/test_model_access_routing.py` 新增「探针换版后失效」「手工覆盖不失效」两条 · Regression: `uv run pytest tests/ -q --disable-warnings` -> 1219 passed, 3 skipped

### [ ] CFG-31 · 图片能力探测不可复现：纯文本模型可能被判 `image=true`

- 严重级别: P2
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: 2026-11-04 接入本地 `qwen3.8-27b-uncensored`（纯文本模型，`/v1/models` 返回 `type: text`）后，产品探针给出 `image=true / detail=通过图片颜色探测`。但直接用同样的 16×16 纯色图调用该模型，网关返回 `503 Service Unavailable`；对同一模型重复调用 `probe_model(image=True)` 连续三次，结果分别是 `False(429)`、`False`、`False`。也就是说**全量探测那一次得到的 `true` 无法复现**。对照实验：`deepseek-v4.1-flash-free` 在同样的 16×16 与三色图上都能稳定答对（左红/右蓝/中绿全对），说明问题出在探测对「偶发命中」的判定，不是模型能力本身。
- 影响: `image` 能力会被写进 `ai_model.capabilities`，而 `required_capabilities()` 在 `use_cover=true` 时会把它当作封面判类的必需项。一个实际不能读图的模型因此可能被选中做带封面的判类，任务到运行期才失败；同时用户会看到「图片能力通过」的错误结论。
- 验收标准: 同一模型在同一配置下重复探测结果一致；探测必须能区分「模型真读了图」和「模型在猜」；纯文本模型不得被判 `image=true`。
- 修复方向: 单一纯色图 + 3 选 1 颜色的判定量太弱（1/3 概率蒙对）。应改为「随机生成一张带随机形状和随机颜色的合成图，要求同时报形状与颜色」，并把颜色池扩大；同一次探测内做 2~3 轮取全部通过（而不是任意一轮通过）；探测结果落 `probe_version` 以支持失效重测。
- 关闭记录: 未关闭（2026-11-04 发现）。本次已把它们在「工作分配」里只用于文本槽位（`text_analysis` 备用 / `prefilter`），未用于 `cover_classify`，所以当前部署不受影响。

### [ ] CFG-32 · 星算接入只能粘贴密钥：账号下 44 个模型要人工勾选，三个槽位要手工分配

- 严重级别: P2
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: 2026-11-29 核对星算桌面端契约（`xsai5.xyz` 的 `/api/desktop/v1/auth/login`、`/me/group-models`、`/me/api-key/material`、`/model-catalog`）后确认：登录一次即可拿到该账号的密钥与全部可见模型（实测 44 个，其中声明视频输入 11 个）。而平台侧模型接入页只有「去官网取密钥 → 粘贴 → 点拉取模型 → 逐个勾选 → 导入 → 再去工作分配页挑三个槽位」这条路径，用户必须自己完成 5 步，且不知道哪些模型适合哪个槽位。`providers` 里密钥已配置但 `models=[]`、`assignments` 全空的状态（见 CFG-19）正是这条长链路的典型断点。
- 影响: 接入一个新账号的模型需要理解 Base URL、密钥来源、模型清单与能力差异；任何一步中断都停在「供应商已配置但用不了」的中间态，而页面无法告诉用户下一步该做什么。这是平台「登录态与凭证统一管理要快捷」这一首要目标上最贵的一处摩擦。
- 验收标准: 用一个星算账号的邮箱+密码即可完成接入，不需要离开平台去官网取密钥；账号下全部模型自动导入并自动开始能力检测；检测通过后三个核心槽位自动填好；用户手工选过的槽位不被后台改掉；密码与密钥不出现在任何响应、日志或落库明文中；账号触发图形验证码时能就地输入而不必切换入口。
- 修复方向: 新增 `app/modules/xingsuan_account.py`（站点 API 客户端，区分 `xsai5.xyz` 账号域与 `api.xsai5.xyz` 中转域）与 `app/services/xingsuan_provision.py`（登录结果落成供应商+密钥+模型+待探测）；`POST /api/model-access/xingsuan/login` 同步完成导入并排队探测，`POST /api/model-access/xingsuan/assign` 供前端轮询进度；分配放在探测 worker 之后执行，保证「能力必须实测」这条既有闸门不被一键接入绕过。
- 追加范围（2026-11-30）· 余额显示: 接入之后要能看见「这个账号还剩多少钱」。读的是星算 `/api/desktop/v1/me` 下发的 `balance_cents`（服务端算好的权威可用余额，向下取整到分），不做 newapi 那套「额度 − 已用」的减法。关键约束：`/me` 只认桌面端登录 token，而平台有意**不保存**这个 token（存它等于多留一份账号凭据），所以余额只在登录那一次请求里读一次并落库；之后的「点一下刷新」走中转域的 newapi 兼容端点。刷新失败一律**只写错误、保留上次数字与它的时间戳**——问不到不等于之前那个数变假了，抹成空会让用户以为余额丢了；UI 上也用墨色 + 「上次」旗标而不是红色，红色读作「出事了」而这里只是「这次没问到」。
- 关闭记录: 未关闭（2026-11-30）。本机浏览器验收已通过，但还差真实星算账号与 fnOS NAS 回归，补齐后按维护规则勾选。· Evidence: `scripts/acceptance_xingsuan_login.py` 在本机真实 Chromium 上走完整个入口，结果见 `platform-api/docs/plans/evidence/2026-11-30-xingsuan-account-login/result.json`（`passed: true`，`console_errors`/`page_errors`/`api_5xx`/`password_in_requests` 全空）：星算供应商默认显示账号登录表单；错误密码就地回显「邮箱或密码不正确（再错 2 次需要输入验证码）」；第三次失败后验证码在同一个弹窗内就地出现并可补输；正确密码登录后弹窗关闭、提示「已接入 3 个模型」；模型表出现 3 行；探测由真实 worker 消费，自动填入 `text_analysis`/`cover_classify`/`video_understanding` 三个槽位（`auto_configured=1`，`prefilter` 保持为空）；中转站真的被打了 3 次（2 张图 1 段视频），每个模型的能力集合恰好等于它声明的能力。验收中发现并修复了两个真实缺陷：(1) `ModelAccess.vue` 里 `xsLoginMessage` 只有样式和状态、没有渲染节点，任何登录失败提示都不会显示；(2) `xingsuan_provision._upsert_provider` 无保护地解密旧密文，换过密钥或拷过库时登录直接 500。上游报错正文在出站前经 `crypto.redact_text(..., extra_secrets=(password,))` 擦除，密钥与密码均无明文落库。验证口径说明：假星算站点与假中转站只顶替**外部服务**，平台侧走的是真实 API、真实 worker、真实浏览器事件；假中转站用与探针同款字体的模板匹配真的读出图片底色与视频三色序列和画面文字，所以「探测通过」不是空转。· 余额证据：同一份 `result.json` 里 `balance_shown` = 「余额 ¥1234.56」（登录时读到的权威值，未点过刷新就直接显示）、`balance_kept_on_failed_refresh` = 「余额 ¥1234.56 上次」（故意让 billing 端点返 502 后仍保留数字并标注来源），截图 `07-balance.png`。· Regression: `python -m pytest -q` -> 1520 passed, 2 skipped；`npm run check --prefix web`（api:check + tsc）通过；`npm run build --prefix web` 成功；`python scripts/audit_frontend_api_calls.py` -> hand-written calls=0。缺口：真实星算账号（仓库里不应有凭据）与 fnOS NAS 上的回归，本轮都还没有做。 2026-11-30 补记（v1.0.14 已在 NAS 上通过真实浏览器点击升级完成回归）：新入口本身在 NAS 上验收通过——星算账号登录表单默认出现、三步步进说明与「登录并自动配置」按钮在场、粘贴密钥回退入口在场、供应商卡片有余额指标；9 个路由全部渲染、无 5xx、无页面报错、素材库读到真实存量 9266 条、未带会话访问 `/api/assets` 返回 401。但**登录时读 `/me` 权威余额这条主路径仍未跑通**：NAS 上那把 `xsai_` 密钥已失效（在容器内用解密后的密钥实测，`/v1/models` 与 `/v1/chat/completions` 同样 401，故不是余额代码问题），界面在失败时正确显示「余额 — / 未取到」并给出完整上游报错；星算账号登录端点本身确认可达（完整 payload 返回 `INVALID_CREDENTIALS` + `{failCount:1, threshold:3}`，契约未变）。同时发现设计文档 §18 曾断言「中转域 nginx 全透传确实提供 billing 端点」，该断言无实测支撑，已改为待验证。因此本条保持未关闭：要勾选仍需一次**有效星算账号**的登录，验到真实 `balance_cents` 落库与卡片显示。 2026-12-02 补记（v1.0.15 已在 NAS 上完成真实浏览器点击升级与回归）：星算相关入口与余额指标全部仍在（账号登录表单默认出现、三步步进说明、粘贴密钥回退入口在场、供应商卡片有余额指标）；NAS 上星算供应商余额仍显示「余额 — / 未取到」，与上一版一致，原因仍是那把 `xsai_` 密钥已失效（本轮未重新登录，未复测）。本轮新增的 `/api/system/capabilities` 与转录闸门与本条无关，详见 v1.0.15 evidence。本条仍**未关闭**，勾选仍需一次有效星算账号的登录。 2026-12-02 补记（入口位置修正）：用户反馈「登录星算之后应该自动拿到模型，不该再填请求地址和 API Key」，排查发现后端本来就是一键（`POST /api/model-access/xingsuan/login` 一次请求完成登录→拉模型→写供应商与加密密钥→排队探测，worker 探测通过后 `assign_after_probe` 自动填空槽位），问题在前端把账号登录藏在「添加模型」弹窗里：用户进页面先看到的是「添加模型」按钮，点开才是请求地址/API Key 表单。NAS 库可证账号登录这条路从未被走过——`ai_provider=2` 且两者 `credential_source=api_key`、`ai_model=0`、`model_assignment=0`、`api_call_log=0`，API 日志里只有页面挂载轮询的 `/xingsuan/assign`，没有一次 `/xingsuan/login`。已改为页顶一级入口 `.xs-connect`（星算邮箱+密码+「一键启用」，验证码与失败原因就地出现），供应商弹窗的星算预设不再给请求地址/API Key 字段、只指回页顶，空状态与装配清单也全部路由到它。CDP 真实键鼠验收 12/12 PASS（`platform-api/docs/plans/evidence/2026-12-02-xingsuan-one-click-login/`，含「失败给可读终态而非进行中文案」这一条，`isErr:true`、文案「邮箱或密码不正确（再错 1 次需要输入验证码）」）。 同一目录 `flow/result.json` 跑了完整流程（`scripts/acceptance_xingsuan_login.py`，星算站点用本地假站点顶替外部服务）：12/12 PASS——登录成功提示「已接入 3 个模型」、模型表 3 行、三个槽位自动填成 `text_analysis=2 / cover_classify=2 / video_understanding=1`（`prefilter` 仍为空，按要求不自动选）、余额显示「¥1234.56」、刷新失败保留旧值并标注「上次」、探测真打中转站 3 次、密码未出现在登录请求之外的任何出站请求、无 5xx、无控制台/页面报错。同时修掉一个脚本假阳性：`no_overlay_after_success` 之前按 `.el-overlay` 数量判定，而 Element Plus 关闭弹窗后会把该节点留在 DOM 里（`display:none`），于是「已经关掉的弹窗」被当成「挡住页面的弹窗」；改成只数可见遮罩后为 0 个。**成功分支仍未被真实账号跑通过**，故本条不勾选。 2026-12-02 补记（真实星算账号跑通成功分支 + 本轮新增的余额/充值/注册入口）：用户提供了一个真实星算测试账号，本轮在隔离 sqlite 库（独立项目库 + 独立 `PLATFORM_DATA_DIR` + 已构建前端，`127.0.0.1:9188`）上用真 Chromium 的 CDP `Input` 域真实键盘事件登录，成功分支第一次真的跑通——`POST /api/model-access/xingsuan/login` 一次请求接入 **44 个模型**，页顶直接显示 `/me` 下发的权威余额 **¥6857.74**，账号条出现、登录表单自动收起。证据 `platform-api/docs/plans/evidence/2026-12-02-xingsuan-one-click-login/real-account/result.json`（12/12 PASS，`errors` 空），截图同目录 `shots/`（`02-filled.png` 里的真实邮箱与密码已涂掉，脚本 `real-account/check.mjs` 只从环境变量读账号密码，仓库里无凭据）。同一目录 `flow/result.json` 重跑的完整流程断言从 12 条增至 **15 条全 PASS**（新增 `register_button`、`balance_bar`、`recharge_button`、`form_collapsed_after_login`）。本轮按用户要求新增三处 UI：(1) 页右上「**立即注册**」按钮直达 `https://xsai5.xyz/register.html`（之前只有一条指向官网首页的文字链，没有账号的人得自己在官网里找注册口）；(2) 接入之后页顶 `.xs-account` 条显示**账号名 + 余额 + 「刷新余额」 + 「充值」**，充值直达 `https://xsai5.xyz/wallet.html`；(3) 供应商管理弹窗里星算卡片也加了「充值」（用户是余额不够才去那里，别家供应商没有充值页所以不给）。已接入过的人进页面先看到余额和充值，登录表单默认收起，点「换账号或重新登录」再展开并把焦点送回邮箱框。**充值无法深链到弹窗，已如实处理**：星算的充值按钮是 `wallet.html` 里动态 `import` 的页内弹窗（`openRechargeModal()`），没有 URL 参数或 hash 入口，`recharge.html`/`topup.html`/`billing.html` 实测均 404，所以最深只能落到 `/wallet.html`（该页本身就是「我的余额」页，充值按钮就在余额旁边）；另外平台有意不保存星算登录态，点过去可能需要再登录一次，这段说明已写成 UI 文案而不是假装能一步到位。顺带记录真实探测分布（未改代码）：真 worker 探完 44 个模型终态 `passed=5 / partial=3 / failed=36`，自动填上 `text_analysis`、`cover_classify`（均 `claude-opus-5`），`video_understanding` 留空；`failed` 多数是上游 `/v1/chat/completions` 返 `400`（`claude-haiku-5-5`、`claude-fable-5-2` 属 `claude_passthrough_only`，只吃 `/v1/messages`；两个 qwen3 reranker/embedding 本就不吃 chat），`partial` 的三个 gemini 都是 `video=false`（探测理由「模型未按时序读到画面：期望 red/blue/green，实际 `['','','']`」），故视频槽位留空是正确结果。 2026-12-03 补记（v1.0.16 已发布并在 NAS 上完成真实浏览器点击升级）：新 UI 三件套（立即注册 / 页顶余额+充值条 / 供应商弹窗充值）在 NAS 上验收 **10/10 PASS**（`platform-api/docs/plans/evidence/2026-12-03-release-v1.0.16/feature-result.json`）：立即注册指向 `https://xsai5.xyz/register.html`、充值指向 `https://xsai5.xyz/wallet.html`、已接入时登录表单默认收起、点「换账号或重新登录」能展开并聚焦邮箱框、420px 不溢出、无页面报错；前端回归 **16/16 PASS**（`regress-result.json`，9 路由全渲染、素材库读到真实存量 9266、未带会话 `/api/assets` 返 401、无 5xx）。**NAS 上余额仍显示「未取到」**：title 里的完整报错是 `没取到余额：Client error '401 Unauthorized' for url 'https://api.xsai5.xyz/v1/dashboard/billing/subscription'`——那把 `xsai_` 密钥自 v1.0.14 起就失效，本轮没重新登录。这恰好验证失败语义正确：数字保持 `—`、标注「未取到」、报错可追，没有编造数字也没有把上次的值当现值。余额取到的正例仍在本地隔离实例 + 真实账号（`¥6857.74`）。NAS 验收截图还暴露并修掉一个排版缺陷：星算卡片右下 6 个按钮在 720px 下放不下，「充值」被挤成单独一行；已把它挪到「余额/延迟」那排指标位（语义上也更对），本地量坐标确认三项同在 `top=334`、右侧回到单行（commit `71cd406`，**该修复未进 v1.0.16 镜像**）。**本条仍不勾选**：验收标准里的「用一个星算账号的邮箱+密码即可完成接入」在 NAS 上仍未走过——NAS 侧只用失效密钥验了 UI 在场与失败语义，真实账号登录只在本地隔离实例验过。 2026-12-03 补记（v1.0.17 已发布并在 NAS 上完成真实浏览器点击升级，排版修复落地）：v1.0.16 发布后发现星算卡片操作区 6 个按钮放不下、「充值」被挤成单独一行，修复提交 `71cd406` 把「充值」从 `.provider-actions` 挪进 `.provider-metrics`（余额/延迟那一排）。**试图重打 v1.0.16 tag 无法投递代码**：升级器比较的是版本字符串不是 commit，NAS 回「当前已是最新，无需升级」并停在 `2d937ea`，因此切了 v1.0.17；`v1.0.16` tag 已指回 `2d937ea` 以匹配 NAS 实际跑过的版本。v1.0.17 在 NAS 上走完整用户路径升级（登录 → 系统设置 → 版本与升级 → 检查更新 → 升级到 v1.0.17 → 开始升级），终态 `app_version=v1.0.17`、`commit=71cd406d…`、`db_in_sync=true`、`db_revision=0036=db_head`（无新迁移），数据逐项不变（platform_account 2 / content_item 9399 / media_asset 9266 / creator_profile 749 / pipeline_run 368 / job_queue 1231 / ai_provider 2）。新 UI 验收 **12/12 PASS**（`platform-api/docs/plans/evidence/2026-12-03-release-v1.0.17/feature-result.json`），其中排版修复不靠肉眼看截图而是量 DOM 几何：余额/延迟/充值三块 `top` 全等（`463`）、右侧 `actionRows=1`、`rechargeInActions=false`（确认旧按钮已移除而非留副本）；前端回归 **16/16 PASS**（9 路由全渲染、素材库 9266、未带会话 `/api/assets` 401、无 5xx、无页面报错）。**NAS 上余额仍显示「未取到」**（`401 Unauthorized`，与 v1.0.14 起一致，本轮未重新登录），失败语义仍正确。升级器边车未跟随升级是**第五次**（`.env` 里 `PLATFORM_UPDATER_VERSION` 单独钉旧值，`app/updater/service.py::_do_pin` 只写 `PLATFORM_VERSION`），本轮又手工修正，根因仍未修、已列为下一版首项。**本条仍不勾选**：NAS 侧仍未用真实星算账号走过一次登录。 2026-12-03 补记（星算只剩账号登录一条路 + 换上官方标志）：用户提出「密钥不需要了，你不是登录账户了么，直接走账户不就行了」。原页面上其实有两条路——页顶账号登录，以及页脚/弹窗里的「已有密钥？改用粘贴 API Key」，后者背后是 `xsManual` 一套状态机，还配着「前往官网获取密钥」链接。留两条路会让人以为两件事都得做，本轮把整条粘贴路径删掉（两个按钮、官网链接、`xsManual`、`openManualKeyEntry()`、`useManualEntry()`、`.xingsuan-link` 样式），星算预设弹窗只剩说明 + 「去上面用账号登录」，弹窗底部也不再出「导入」——那会把用户重新引回需要密钥的老路。别家供应商的地址/密钥流程原样保留。同时把页顶那个 Element 星形占位换成星算官方标志（`web/public/brand/xingsuan-logo-dark.png`，页面是米白纸面故用深底版；浅底版留给将来的深色主题），供应商列表的星算卡片也带同一标志，`naturalWidth=185` 证明字节真的解码了而不只是个裂图框。验收：隔离实例（空 sqlite 库 + 正式前端产物）真 Chromium CDP `Input` 域真实键鼠 **7/7 PASS**，其中真实星算账号登录后余额 **¥6857.67**、导入 **44** 个模型，证据 `platform-api/docs/plans/evidence/2026-12-03-xingsuan-logo-and-account-only/`。写断言时踩了两个坑，一并记下：「弹窗里不许出现请求地址/密钥」不能按关键词断言——说明句本身就写着「不需要填请求地址和密钥」，否定句里含关键词，判据要改成真输入控件数 `fieldCount===0`；验收脚本一度把星算账号密码敲进工作台管理员登录框，于是卡在 `#/login`、后面全量成 `null`，差点被当成页面坏了。**本条仍不勾选**：这轮只是把入口收敛，NAS 上仍没有用真实星算账号走过一次登录。 2026-12-03 补记（v1.0.18 在 NAS 上发布并复验）：星算官方标志、去密钥入口、供应商卡片标志三件在 NAS 上验收通过——`/brand/xingsuan-logo-dark.png` 以真 PNG 返回（37449 字节，不是 v1.0.17 那个 1231 字节的 index.html），页顶标志 `naturalWidth=185`、`complete=true`（真图而非裂图框），页顶按钮只剩「立即注册 / 星算AI 官网 / 刷新余额 / 充值 / 换账号或重新登录」（「粘贴 API Key」按钮与文字都不在），星算预设弹窗 `fieldCount=0` 且无「导入」。余额仍显示「—」+「未取到」+ 完整 401 报错，与 v1.0.14 起一致，失败语义正确。证据 `platform-api/docs/plans/evidence/2026-12-03-release-v1.0.18/feature-result.json`（16/16）。**本条仍不勾选**：NAS 侧仍未用真实星算账号走过一次登录，这是唯一还缺的一条。 2026-12-03 补记（模型能力改为照抄开源能力表，自动探测默认关闭）：用户指出「模型检测是有毛病吧」「这种都有模型能力表的吧 你去找一个开源的后面直接对照就行了不要搞什么自动检测了 可以保留手动检测」。排查确认旧做法有四个真实缺陷：(1) `raise_for_status()` 把上游错误正文全丢掉，页面只剩空 `detail`；(2) 强塞 `temperature: 0` 让 `claude-fable-5-2`/`claude-sonnet-5-5` 回 400——模型可用，是请求不合规；(3) 视频探针发 `{"type":"video_url"}`，而 OpenAI chat content 根本没有这个类型，44 个模型视频项全灭；(4) `finish_reason=tool_calls` 被报成「响应内容为空」。另有一类不是 bug 的失败被误读成 bug：向量/重排/图片生成/视频生成型号本就不吃对话请求，实测必然 400。本轮改为**能力表优先**：新增 `app/services/model_catalog.py`，三级来源——内置表（models.dev 的 44 条离线快照，来源 MIT）→ 远端 `https://models.dev/api.json`（12 小时缓存）→ 都没有就返回 `None`（绝不猜）。新增 `settings.model_auto_probe`（默认 `False`）、`model_catalog_url`、`model_catalog_ttl_seconds`；登录/导入只写能力表结论，不再排 44 个探测任务，页面上「检测」按钮改名「实测」保留手动触发（显式勾选 `probe` 仍会排任务）。能力项标 `source=catalog`，实测(`probe`)与人工标记(`manual_override`)优先且不被覆盖；非对话型号状态为新增的 `not_applicable`（「非对话模型」，中性色），不是红色失败。`omni` 这类目录没给 `type` 的记 `untested`（未检测），不把「不知道」写成「失败」。顺带修掉两个写死字段：登录响应里 `probe_requested` 恒为三项、`assign_pending` 恒为三个槽位，实际一个探测都没排、槽位已经填好了，前端据此会以为还在等。**验收中发现并修掉一个此前一直存在的真实缺陷**：`legacy_llm_migration._ensure_capabilities` 的跳过名单里没有 `catalog`，每次启动都把能力表结论改写成「由旧版 llm_* 配置认领，尚未做能力检测」——`claude-fable-5-2` 的文字/JSON 项因此在重启后退化成占位符（`_KEEP_SOURCES` 已加入 `catalog`，并有回归测试证明移除该保护即失败）。验收口径：隔离实例（空 sqlite 库 + 独立 `PLATFORM_DATA_DIR` + 已构建前端，`127.0.0.1:9190`）+ **真实星算账号**登录，一次接入 44 个模型，终态 `not_applicable=14 / catalogued=29 / untested=1 / failed=0`，`probe_requested={}`、`assign_pending=[]`；真 Chromium 量出表 44 行、状态标签「非对话模型」14 /「已对照能力表」29 /「未检测」1，能力徽章带 `（能力表）` 后缀且 `title` 给出依据句，实测确认框写明「当前能力来自内置能力表（models.dev 快照）」、无控制台报错；截图 `platform-api/docs/plans/evidence/2026-12-03-model-catalog/shots/`。注意验收时 `OPENAI_API_KEY` 会从宿主机环境漏进隔离实例，触发了旧配置认领分支——启动脚本已显式 `unset`，否则验的就不再是「新装实例」。· Regression: `python -m pytest -q` -> 1555 passed, 2 skipped；`npm run check`（api:check + tsc）通过；`npm run build:release` 成功。**本条仍不勾选**：本轮改的是能力来源与探测策略，与「NAS 上用真实星算账号走一次登录」这条缺口无关，NAS 侧仍未验。 2026-12-03 补记（v1.0.19 已发布并在 NAS 上升级；复验发现修复未生效，v1.0.20 补上）：v1.0.19 在 NAS 上走网页真实点击升级到 `app_version=v1.0.19`、`commit=4bf11d7`、`db_in_sync=true`、无新迁移，数据逐项不变（`platform_account 2 / content_item 9399 / media_asset 9266 / creator_profile 749 / pipeline_run 370 / job_queue 1281 / ai_provider 2 / ai_model 44`）。**但复验发现本轮修复在 NAS 上等于没生效**：44 个模型的能力来源仍是 `source=probe`，`probe_status` 是 `failed=22 / partial=10 / passed=12`，detail 还是旧格式（`Client error '400 Bad Request'`）。根因是探针实现变了、版本号没变——v1.0.18 的探针给视频发 `{"type":"video_url"}`（OpenAI chat 没有这个类型，网关静默丢弃，44 个模型视频项全灭）、又无条件塞 `temperature:0` 让 claude 系回 400，而 `_PROBE_VERSION` 一直是 `v2`，于是这批错误结论永远有效且优先级高于能力表。这印证了「发布不等于验收」：同一个镜像在本地空库上表现完美，在存量库上被旧结论压住。v1.0.20 的修法不是把过期结论一律置为不可用（那会让用户看到「所有模型都坏了」，比旧结论更糟），而是让能力表接管，并守住一条底线——**旧实测证明过 capable 的，能力表说不能也不采信**：真实数据里 `qwen3.8-27b-uncensored` 实测能看图、`glm-5.3` 能输出 JSON，而 models.dev 没声明这两个能力，作废一条「能」的证据去换「不能」等于把用户的可用能力改小。缺 `probe_version` 的老记录也不再一律判死：只有能力表里**有这个型号依据**时才判过期，否则升级会把只能靠实测的私有型号一起打死。用 NAS 上 44 条真实 capabilities 离线复核：**19/44 结论被纠正**（`claude-fable-5-2`/`claude-sonnet-5-5` 从不可用恢复、`kimi-k3`/`gemini-4-*` 等拿回视频），**被改小的能力项 0 个**。隔离实例（真 Chromium）复验：把 NAS 真实旧记录灌进库模拟存量升级后，44/44 从 `failed` 变 `catalogued`、`probe_error` 全清空、状态标签统一「已对照能力表」、徽章 tooltip 写明「旧版实测结论已作废（探针本身判错了）」、无控制台报错。顺带修掉测试夹具把探针版本写死 `"v2"` 的问题（升级后夹具集体变成过期结论，失败原因与被测行为无关）。· Regression: `python -m pytest -q` -> 1558 passed, 2 skipped；`npm run check` 通过；`npm run build:release` 成功。升级器边车这次也未跟随（`PLATFORM_UPDATER_VERSION` 停在 v1.0.18），是**第六次**，根因仍未修。**本条仍不勾选**：NAS 侧仍未用真实星算账号走过一次登录。 2026-12-03 补记（v1.0.20 在 NAS 上升级完成，过期探针让位能力表**实测生效**）：升级终态 `app_version=v1.0.20`、`commit=3a558b3`、`db_in_sync=true`、`db_revision=0036=db_head`，`PLATFORM_VERSION` 已钉到 `v1.0.20`，数据逐项不变（`platform_account 2 / content_item 9399 / media_asset 9266 / creator_profile 749 / sync_run 660 / job_queue 1281 / ai_provider 2 / ai_model 44`）。**升级前的证据把 v1.0.19 为什么无效钉死了**：库里 127 条能力 **100% 是 `probe/v2`**（`select kv.value->>'source', kv.value->>'probe_version'` 分组结果是 `probe|v2|127`），`probe_status` = `failed=22 / partial=10 / passed=12`，能力表一条也没进来——旧结论按「实测优先」压在上面，新代码执行了但结论出不来。升级后接口读回：`probe_status` 44/44 全是 `catalogued`、`text` 来源 44/44 是 `catalog`、`probe_error` 非空数 **0**、125 条能力带 `replaced_probe`；`claude-fable-5-2` 与 `claude-sonnet-5-5` 恢复 `text=True`、`kimi-k3` 拿回 `video=True`。**最关键的一项指标是对着升级前快照逐项比出来的，不是抽样**：127 个能力项里 **35 项由「不能」变「能」、92 项不变、0 项由「能」变「不能」**——0 降级正是那条护栏（旧实测证明过 capable 的不被能力表否定）真的在工作，`qwen3.8-27b-uncensored`.image 保持 True。真 Chromium 登录后点侧栏「模型接入」：44 行全部「已对照能力表」，「检测失败」「不可用」各 0 次，徽章 tooltip 如实写「旧版实测结论已作废（探针本身判错了），当前依据：内置能力表：…」，控制台/页面/5xx 全零。证据 `platform-api/docs/plans/evidence/2026-12-03-release-v1.0.20/`（`README.md` 含前后对照、`before-models.psv`/`after-models.psv` 原始快照、`compare.py` 是那份逐项比对的脚本、`03-model-access.png` 页面截图）。三点如实记录：(1) **数据库里仍是 `probe/v2`**，因为 `capabilities_of()` 是读取时判定过期并由能力表接管、不回写库——设计上是为了让能力表漏报时可以回退到旧值，代价是直接查库看不出升级效果，验收必须看接口/页面；(2) 升级器边车仍停在 `PLATFORM_UPDATER_VERSION=v1.0.18`，是**第七次**；本轮读了 `docker-compose.yml` 的注释，那里把边车单独钉版本写成**有意设计**（主镜像推了新版本而边车没推时，跟随默认值会让边车 `manifest unknown` 起不来、一键升级入口消失），所以不能简单叫「pin 写漏」，但 `_do_pin` 确实只写 `PLATFORM_VERSION`、边车代码随之长期滞后，仍列为下一版首项；(3) 验收脚本 `scripts/acceptance_nas_upgrade.py --phase upgrade` 在 NAS 实际升级完成后卡住不返回（轮询没匹配到完成文案），本轮是杀掉脚本后手工核对终态，脚本这个假死本身是缺陷、待修。**本条仍不勾选**：NAS 侧仍未用真实星算账号走过一次登录。

### [x] CFG-34 · 只有两个槽位能留空：文字分析与封面判类留空后不算跳过，而是变成一条失败任务

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: 用户 2026-12-06 的要求：「所有的模型都是必须可以留空的」。（用户原话：所有模型都必须可以留空，如果不对请改造好了之后再进行新版本发布更新。）核对 `app/services/model_access_service.py`：`OPTIONAL_WORK_TYPES = {"prefilter", "video_understanding"}`——CFG-33 只放开了两个槽位，`text_analysis` 与 `cover_classify` 仍被当成必备。后果不只是「界面上没有留空按钮」：`workflow_engine._queue_ready_steps` 对 `analyze`/`breakdown` 没有任何模型闸门，槽位空着照旧入队，worker 里抛 `ModelConfigError`，于是用户明确不做的一步被记成失败任务、触发重试与告警。另有一处连带问题：`understand_dispatch.required_slots()` 把 `cover_classify` 当硬前置，留空判类会把**用户明确要的**视频理解整步跳过。
- 影响: 「我不想要文字分析」这个决定在系统里表现为一串红色失败，且每重试一次就再打一次上游；用户唯一能做的只有先把模型配上。判类留空则会连带关掉视频理解，是拿用户不要的可选项去否决他要的功能。
- 验收标准: 四个槽位都能在界面上留空；留空之后该步骤状态是「已跳过」、原因可读、**不产生失败任务**、不重试、不告警；「主动留空」与「从未配置」在库里可区分（否则自动分配会把用户的选择覆盖掉）；留空不掩盖真故障——配了模型但模型不可用仍然要暴露成失败；判类留空不影响视频理解本身跑。
- 修复方向: `OPTIONAL_WORK_TYPES` 覆盖全部槽位（`REQUIRED_WORK_TYPES` 为空），拆出 `AUTO_ASSIGN_WORK_TYPES`（只含仍值得自动填的 `text_analysis`/`cover_classify`）供登录/推荐使用；`ModelAssignment` 新增 `left_empty`（迁移 0039）持久化「留空」这个选择；`workflow_engine` 加 `_apply_model_slot_gate`，留空或未分配时标 `skipped`（原因码 `slot:<槽位>:left_empty|no_assignment`）且不建 job；`understand_dispatch` 增加 `left_empty` 原因码、`required_slots()` 只留 `video_understanding`；`_classify_category` 在判类留空时降级到通用模板。
- 关闭记录: [evidence:CFG-34] 2026-12-06 · Evidence: 隔离实例（`PLATFORM_DATA_DIR=/tmp/acc-leave-empty/data`、独立 sqlite 库、`PLATFORM_SERVE_FRONTEND=false`、`127.0.0.1:9333`，启动日志 `Running stamp_revision -> 0039`）上走真实 HTTP：`GET /api/model-access/assignments` 四个槽位全是 `can_leave_empty=true, optional=true`；逐个 `PUT` 成 `{"primary_model_id":null,"fallback_model_id":null}`（4 次全 200）后 `setup_state` 读回 `stage=ready_with_skips`、`title=已配置，所有加工步骤都留空`、`missing_work_types=[]`、`skipped_work_types=["text_analysis","cover_classify","video_understanding"]`、`left_empty_work_types` 四项齐全。真实素材（`asset_id=1`，带转录）跑流水线：`POST /api/assets/1/analyze` → 200（`job_id=null`），`GET /api/pipeline/assets/1` 读回 `analyze: status=skipped, skip_reason="slot:text_analysis:left_empty", error="", job_id=null`，同 run 的 `transcribe` 仍 `done`（本地转录不依赖模型，没有被误伤）；`POST /api/assets/1/breakdown` 后 `understand_video: status=skipped, skip_reason="left_empty"`，全库 `GET /api/pipeline/jobs?status=error` 返回 **0 条**——留空没有制造任何失败任务。新增 `tests/test_leave_empty_slots.py` 8 条把三种错误实现逐个钉死（留空仍入队→失败、留空卡在「等待前置」、留空拖垮不依赖它的步骤），其中 `test_left_empty_does_not_hide_a_broken_assignment` 证明配了坏模型仍会照常入队并暴露失败。迁移 0039 在空库与带存量行的库上都验过（存量行补到 `left_empty=0`）。· Regression: `cd platform-api && .venv/bin/python -m pytest tests/ -q` -> **1722 passed, 2 skipped**（基线 1691）；`cd web && bun run typecheck` 通过；`bun run api:check` -> `API types are up to date`；`bun run build` 成功。

### [x] CFG-35 · 「全部留空」判据要求四个槽位都有留空记录：只点过三个的人仍被催「分配工作模型」

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: 2026-12-06 在 **NAS 生产库**上验 CFG-34 时抓到。把三个槽位都设成留空后，`setup_state` 读回 `stage=no_assignment`、`title=分配工作模型`，而 `left_empty_work_types` 三个槽位齐全——也就是说系统一边承认「你留空了三个」，一边继续催他去分配。根因是 `everything_left_empty = all(is_left_empty(db, work) for work in WORK_TYPES)` 要求**每**个槽位都有 `model_assignment` 行且 `left_empty=True`；而 NAS 库里 `model_assignment` 只有 3 行（`text_analysis`/`cover_classify`/`video_understanding`），`prefilter` 从来没被碰过、压根没有那一行。这是最常见的真实情况，不是边角——用户只会在界面上对看得懂的那几步表态，不会去点一个他从没用过的槽位。
- 影响: 用户明确说了「所有模型都留空」，页面却一直停在「分配工作模型」并把状态算成未配置，等于把他的决定当成没做。CFG-34 修的「留空不要被当成失败」在真实库上因此只兑现了一半。
- 验收标准: 没有任何槽位配模型、且至少有一个槽位被主动留空时，状态必须是 `ready_with_skips`「已配置，所有加工步骤都留空」；刚装好、一行都没有的新用户不能被误判成全留空而跳过引导。
- 修复方向: 判据改为 `any(is_left_empty(...))` ＋ `not assigned_work`；保留「至少一个留空标记」是因为零行必须落到引导分支。新增两条反向回归测试分别锁住两个方向。
- 关闭记录: [evidence:CFG-35] 2026-12-06 · Evidence: NAS 生产库（真实存量：`platform_account 2 / content_item 9873 / media_asset 9737 / job_queue 2410 / ai_model 44`）上以事务内改值 + 回滚的方式验证，生产数据一字未动（回滚后 `cover_classify` 仍是 `44/32 left_empty=False`）：修复前 `stage=no_assignment`、`title=分配工作模型`；修复后同一场景 `stage=ready_with_skips`、`title=已配置，所有加工步骤都留空`、`missing_work_types=[]`。`decide()` 对真实素材给出 `skip reason=left_empty slot=video_understanding`，`setup_hint` 为「视频理解已留空，这一步不运行（去「模型接入」分配就会跑）」。反向守卫 `test_fresh_install_with_no_rows_is_not_mistaken_for_all_left_empty` 证明零行新装仍落 `no_provider` 引导分支。· Regression: `cd platform-api && .venv/bin/python -m pytest tests/ -q` -> **1724 passed, 2 skipped**；`tests/test_model_access_api.py` 31 passed（含本轮两条新用例）。

### [x] CFG-36 · 「自动转录 / 自动速览」默认关闭且埋在设置页阈值堆里：新装的库同步完一批视频是一库没有文字、不能检索的素材

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: 用户 2026-12-10 的原话：「我刚才发现一个问题 关于判类 转录 速览这些的自动化开关是在哪里打开关闭呢 一般是如何触发呢」，看完解释后追加：「这个藏的有些太深了 而且我觉得应该是默认打开的，你需要修改一下」。核对代码后确认这是两个独立缺陷叠在一起：① `app/core/process_settings.py` 的 `_DEFAULTS` 里 `process_auto_transcribe` / `process_auto_analyze` 都是 `(False, _BOOL)`；② 唯一能改它们的地方是「系统设置 → 视频理解」，夹在 `min_heat`、`budget`、`weight_like`、`top_pct` 等一堆阈值中间，用户查「为什么我的视频没有字幕」时根本不会翻到这里。默认关的原始理由「自动加工耗资源」在实现上仍然成立，但代价被算在了错的人头上：让素材动起来需要先知道那条路径。
- 影响: 全新部署同步完一批视频后，看到的是一个没有文字、不能检索、也不能速览的素材库；而「让它开始加工」这个必做的决定被藏起来了。这是产品默认值把用户的默认期望（素材进来就能用）说反了。
- 验收标准: 新库不写任何 `system_setting` 行时两个开关就是开的；开关在处理队列页顶部、首屏内可见，不用进设置页；点一下真落库且一次只改一个（切转录不许顺手改速览）；设置页原位置不再有第二个开关（一份配置一个写入点），只留指路牌；「速览开着但转录关着」「速览开着但没配文字分析模型」这两个「开关明明开着却没结果」的真实原因要在页面上说清。
- 修复方向: `_DEFAULTS` 两键改 `True`（读取侧兜底值就是这个字典，所以存量部署升级后自动生效，**不需要迁移**）；新增 `web/src/pages/Pipeline.vue` 顶部 `.pq-auto-proc` 常驻条，两个 `role="switch"` 直接 `PUT /api/system/process-settings` 单键更新，且**不参与 5 秒轮询**（只在 `onMounted` 读一次，否则刚点的值会被下一次轮询用旧快照盖回去）；`Settings.vue` 删掉两个 `el-switch`、换成 `.proc-elsewhere` 指路牌，同时把这两个键从 `saveProcessSettings` 的 PUT body 里移除——整批写入若带上它们，用户改任何一个阈值都会覆盖回设置页打开那一刻的旧值。
- 关闭记录: [evidence:CFG-36] 2026-12-10 · Evidence: 隔离实例（全新 SQLite `PLATFORM_DATA_DIR=/tmp/xsai-accept-autoproc/data`、`PLATFORM_SERVE_FRONTEND=true` 托管本轮 `npx vite build` 产物、`127.0.0.1:9322`，启动日志 `Running stamp_revision -> 0039`，**零模型供应商**）上跑真浏览器验收 `platform-api/scripts/acceptance_auto_process_toggle_ui.py`，真实鼠标事件驱动、断言全部以后端读回值为准 -> **30 项检查全 PASS**（`report.json`：`console_errors=[]`、`page_errors=[]`、`api_5xx=[]`）。关键实测：空库无 KV 行时 `GET /api/system/process-settings` 返回 `auto_transcribe=true, auto_analyze=true`；`.pq-auto-proc` 存在 1 个且 `bounding_box.y + height <= 1000`（1440×1000 首屏内，无需滚动）；真实点击关转录后读回 `auto_transcribe=false` 而 `auto_analyze` 仍 `true`，`.ui-switch.on` 由 2 变 1；再点恢复 `true`；关速览后读回 `auto_analyze=false` 而转录保持 `true`；转录关、速览开时出现「速览读的是转录文本，所以转录会照常跑」；零供应商实例上出现「速览会跳过：还没配文字分析模型。去模型接入分配 →」，速览一关即消失；设置页 `#pane-process` 内「自动转录 / 自动速览」只剩 1 条且是 `<a class="proc-elsewhere" href>`，该 pane 的 `.el-switch` 计数 0，真实点击指路牌后 `page.url` 以 `#/pipeline` 结尾；390px 下 `scrollWidth - clientWidth = 0` 且条形仍在。截图 6 张 + `README.md` 见 `platform-api/docs/plans/evidence/2026-12-10-auto-process-toggle/`。中间自查修正一条：第一轮 2 条 FAIL 是验收脚本定位范围问题（`el-tab-pane` 用 `v-show` 隐藏，未激活的「爆款拆解」tab 里有一个同名但不同义的「自动转录」仍在 DOM 中），断言限定 `#pane-process` 后通过，产品行为本身无误。· NAS 验收: v1.0.36 已发布并升级 NAS（`/vol1/1000/docker/platform-api/src`，主栈与 updater 边车都钉 `v1.0.36`）；`GET /api/system/version` 读回 `app_version=v1.0.36, git_commit=bc1c94b, db_revision=db_head=0039, db_in_sync=true`。升级时正好在实时下载新素材，抓到生产库上的真行为：素材 9971/9972 的 `transcribe` 自动 `running`、`analyze` 停在 `waiting_prerequisite`（不抢跑），9970 转录一完成 `analyze` 立即 `done`——「自动进转录 + 依赖不抢跑 + 转录是本地 whisper 不产生模型费用」三件事一次证明。只读浏览器验收 14/14（`platform-api/scripts/acceptance_auto_process_toggle_nas.py`：版本、`db_in_sync`、生产库两键为 `true`、条形在首屏、设置页只剩指路牌、390px 无溢出、console/pageerror/5xx 全空）；关键接口 6 条全 200、升级后 10 分钟 15 个任务完成 0 失败、API 与 worker 容器日志无异常。证据见 `platform-api/docs/plans/evidence/2026-12-10-auto-process-toggle-nas/`。刻意未做：生产上没点开关（改配置的链路在隔离实例上验过），MCP 中转容器仍 v1.0.34（独立故障域，升级会中断公网 Agent，本轮不涉及）。· Regression: `cd platform-api && .venv/bin/python -m pytest tests/ -q` -> **1800 passed, 2 skipped**（基线 1724，本轮 +76 条来自此前已合入的批次）；`tests/test_account_storage_api.py` 4 passed（含重写的 `test_process_settings_auto_flags_roundtrip`，钉住新默认值与「只带一个键的 PUT 不得补齐另一个键」）；`tests/test_auto_process.py + tests/test_process_settings.py + tests/test_settings_registry_contract.py` -> 23 passed；`cd web && npx vite build` -> `✓ built`；`vue-tsc --noEmit` 错误行数与改动前**同为 156 行**（零新增）。改默认值顺带暴露了一条既有用例的耦合：`tests/test_pipeline_e2e.py::test_download_path_respects_inflight_budget` 用「`transcribe` job 数 == budget(3)」当「在途预算放行了 3 条工作流」的代理指标，默认开启后 8 条素材各自多入队一条本地转录，计数变 8 而报错——不是预算漏了。已在该用例里显式关掉两个自动加工键以隔离变量，`tests/test_pipeline_e2e.py` 15 passed。

### [x] CFG-37 · 嵌入 / 重排模型在「工作分配」里根本看不到：检索槽位被过滤、没有调用方、也没有一句说明这个模块是干什么的

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: 用户 2026-12-15 的原话：「我们的项目是不是有那个嵌入重排的模型调用但是我在分配任务中怎么没看到」「详细调查这个模型必须要让用户可配置 并且要明确告诉用户这个模块的作用是什么」。查代码三处原因：(1) `web/src/pages/ModelAccess.vue` 只渲染 `processingAssignments`，`RETRIEVAL_WORK_TYPES = ("embedding", "reranking")` 不在可见列表里；(2) `app/services/semantic_search.py` 只有协议层（`/v1/embeddings`、`/v1/rerank`），没有索引表、没有搜索端点、没有界面入口，配了也没有任何效果；(3) 工作分配卡片只有名字与下拉框，没有解释嵌入 / 重排各自做什么。
- 影响: 用户即使导入了 `qwen3-embedding-8b` 也找不到地方配置它，不知道它和对话模型的区别，更不知道配了能得到什么。检索类槽位的语义（不影响素材加工、只是素材库的搜索入口）没有任何地方表达。
- 验收标准: 「模型接入 → 工作分配」有单独的「素材库检索」分组，两张槽位卡片各写明「这个模块是干什么的」；候选下拉只列出具备 `embedding` / `rerank` 能力的型号；没配时素材库顶部是「未启用」+ 用途说明 + 真实点击可跳到模型页的按钮，搜索接口回 409（可执行，非 500）；配好并建索引后素材库能真实键入一句「露营装备怎么选」回车，返回带「相关度」的完整素材卡片，配了重排时写明 `向量召回 … → 重排 …`；退出语义搜索回到普通列表；390px 无横向溢出。
- 修复方向: `model_access_service.py` 新增 `RETRIEVAL_WORK_TYPES`（不参与 `ready` / 跳过步骤判定、星算登录不自动分配）/ `_CAPABILITY_REQUIREMENTS` 增 `embedding` 与 `rerank` 两维；`model_catalog.py` 的 `CAPABILITY_KEYS` 加两维并在目录能力表里区分对话 / 向量 / 重排型号；`app/api/model_access.py` 给检索槽位返回 `missing_capability_note`；新表 `asset_embedding`（float32 + 余弦 + `(asset_id, model_key)` 唯一 + `content_hash` 判过期）+ `embed_assets` 队列任务 + `/api/semantic/status|search|index` + MCP 工具 `semantic_search_assets`；`ModelAccess.vue` 新增检索分组（`.role-note` 说明 + 指定模型/不用切换）；`Assets.vue` 新增「按意思搜」状态条与完整卡片结果。重排按每批 10 条、每条截断 512 字、召回上限 120 发送——真机探测发现一次送 20~60 条会把本地 `qwen3-reranker-8b` 打到 `502 CUDA OOM`；展示的相关度改用重排分（向量余弦只是召回粗分）。
- 关闭记录: [evidence:CFG-37] 2026-12-15 · Evidence: 真 Chromium（1440×1000 / 390×844，真实鼠标点击 + 真实键入回车）在开发实例（`platform-api-dev.service` 127.0.0.1:9100 + Vite 5173，PG `platform-pg-dev` 5433，76 条素材）跑 `platform-api/scripts/acceptance_semantic_search_ui.py` -> `checks=41 failed=0 passed=True`（`docs/plans/evidence/2026-12-15-semantic-search/report.json`：`console_errors=[]`、`page_errors=[]`、`api_5xx=[]`；28 条 `/api/media/avatars` 422 是既有模拟账号头像种子地址无法解析，单独记 `known_avatar_errors`；1 条 409 是脚本主动验「未配置时搜索回 409」）。关键实测：基线 `ready=false indexed=0 missing=76`；工作分配页「素材库检索」分组与两张槽位卡片存在，`.role-note` 含「按意思搜」「露营踩坑」与「它只是二审，不是前提」；真实点击「指定模型」→ 下拉只出现 `['qwen3-embedding-8b']` / `['qwen3-reranker-8b']` → 点中 → 保存，接口读回 `embedding=10, reranking=11`；`POST /api/semantic/index {all:true}` 后 `indexed=76, missing=0`；未配时素材库 `.sem-bar.idle` 显示「未启用」并解释用途，点「去「模型接入」配置」后 `page.url` 到 `#/models`，`POST /api/semantic/search` 回 409 且文案含「模型接入 → 工作分配」；配好后状态条「已索引 76 / 76 条」；真实键入「露营装备怎么选」+ Enter 后返回 60 张完整 `.asset` 卡片、页头「找到 60 条 · 按相关度排序」、首条 `露营新手必看：装备清单大公开`、卡片有「相关度」行、`.sem-how` = `向量召回 qwen3-embedding-8b → 重排 qwen3-reranker-8b`；点「退出语义搜索」后页头回「共 76 条」、分页条回来；390px `scrollWidth - clientWidth = 0`。截图 10 张 + `README.md` 见 `platform-api/docs/plans/evidence/2026-12-15-semantic-search/`。重排稳定性另做真实上游探测：20 条候选 → `502 OutOfMemoryError: CUDA out of memory`；`cap=512 bs=10 n=50` → 10.3s、`ok=50 bad=0`。· Regression: `cd platform-api && PLATFORM_DATABASE_URL=sqlite:////tmp/platsuite.db .venv/bin/python -m pytest -q --ignore=tests/test_semantic_search.py` -> **1801 passed, 2 skipped**；`tests/test_semantic_search.py` -> **60 passed**（含新增 `test_semantic_search_uses_rerank_scores_as_relevance`、`test_rerank_batches_candidates_to_stay_under_upstream_limit`、`test_rerank_truncates_documents_to_bounded_length`）；`tests/test_model_catalog.py` 新增 `test_missing_new_capability_keys_are_backfilled_from_catalog`（旧库升级后读取侧按能力表补出 embedding/rerank 维度，否则 NAS 上两个检索槽位没有候选）；`cd web && npm run check` -> API 类型同步 + `tsc --noEmit` 通过。· NAS 验收（v1.0.37）: 升级后 `/api/system/version` = `app_version=v1.0.37, git_commit=12f5749…, db_revision=0040, db_in_sync=true`，3 容器 Up；在 NAS 生产实例跑只读 `platform-api/scripts/acceptance_semantic_search_nas.py` -> `checks=29 failed=0 passed=True`（`platform-api/docs/plans/evidence/2026-12-15-semantic-search-nas/report.json`：`console_errors=[]`、`page_errors=[]`、`api_5xx=[]`；1 条 `expected_409_console` 为脚本主动验 409）。关键实测：旧库能力维度回填在真 NAS 库生效——嵌入下拉只列 `['qwen3-embedding-8b']`、重排下拉只列 `['qwen3-reranker-8b']`；工作分配页「素材库检索」分组两张卡片 `.role-note` 文案正确；未配置时素材库首屏（y=163）显示「按意思搜 · 未启用」解释 + 「去「模型接入」配置」真实点击跳到 `#/models`；`POST /api/semantic/search` 回 409 且文案指向「模型接入 → 工作分配」；`/api/semantic/status` 报 `ready=false, asset_total=10100, indexed=0, missing=10100`；5 个关键接口 200；390px overflow=0；api/worker 日志无 error。生产未配模型、未建索引、未跑真实搜索（要改用户配置并按次付费调嵌入，留给用户自己决定）；验收临时管理员 token 已 `POST /api/auth/logout` 注销（`/api/model-access/assignments` 回 401）。截图 9 张 + `README.md` 见 `platform-api/docs/plans/evidence/2026-12-15-semantic-search-nas/`。

### [x] CFG-33 · 「视频理解」留空被当成漏配：能不能留空取决于执行方，执行方是「平台自己跑」时界面根本不给留空选项

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: 用户要求「视频理解增加一个留空，默认不工作」时，代码里「是否允许留空」被写成了 `optional = executor != internal` 这种由执行方推导出来的间接判断。后果是：在 NAS 这种 `understand_executor=internal` 的部署上，「留空（不运行）」按钮**永远不会出现**，用户被告知「这一步必须配模型」，而实际上留着空只会让理解步骤被跳过、并不会报错。同一个字段还被 `setup_state` 复用，于是「用户主动选择留空」与「漏配一个必备槽位」在状态机里长得一模一样，只能都报 `assignment_incomplete`。
- 影响: 用户无法按自己的意愿关掉这一步，必须先去「系统设置」改执行方才能拿到留空选项——两个互不相关的开关被绑在一起。同时 `assign_after_probe` / `recommend_assignments` 会自动把空槽位填满，用户就算手工清空也会被后台改回来。
- 验收标准: 「视频理解」「初筛」两个槽位的留空选项**永远**可点，与执行方、与全局开关无关；留空之后状态机必须把它与「漏配」区分开，既不报红也不影响就绪判定；留空且该步骤确实会跳过时，界面要用文字说明「会跳过、不会报错、也不会有结果」；自动推荐只能补必备槽位，不得覆盖用户主动留空的槽位；用户配置了但模型不可用的可选槽位仍要照常报 `assignment_invalid`。
- 修复方向: 把「能不能留空」拆成两个正交问题——静态的 `can_leave_empty(work_type)`（只看槽位是不是 `OPTIONAL_WORK_TYPES`）与动态的 `work_type_switched_on(db, work_type)` / `skipped_work_types(db)`（这一步现在到底会不会跑）；`model_access_setup_state` 引入 `relevant = 必备槽位 ∪ 用户实际配置的槽位` 并在其上算 `missing_work`，新增 `ready_with_skips` 阶段；`AssignmentOut` 增加 `can_leave_empty` 与 `empty_skips_steps` 两个字段交给前端决定文案；`assign_after_probe` 改为只遍历 `required_work_types()`。
- 关闭记录: [evidence:CFG-33] 2026-12-05 · Evidence: `app/services/model_access_service.py` 新增 `OPTIONAL_WORK_TYPES = {"prefilter", "video_understanding"}`、`can_leave_empty()`、`work_type_switched_on()`、`skipped_work_types()`，`model_access_setup_state` 按 `relevant` 计算并在 `ready` 前插入 `ready_with_skips`；`POST /api/model-access/xingsuan/assign` 的自动填充只遍历 `required_work_types()`。真 Chromium（1500×1100，真实鼠标事件）验收 29 项全 PASS，其中最要紧的四条：留空前后端 `primary_model_id` 由 `9` 变 `null`；留空后 `can_leave_empty=true`/`empty_skips_steps=true`；`missing_work_types` 里**没有** `video_understanding`（不再当漏配）；`setup_state.stage` 由 `ready` 变 `ready_with_skips` 且 `skipped_work_types=["video_understanding"]`，页面状态条文案为「已配置，但有些步骤会跳过 / 视频理解已留空，相关步骤会被跳过（不会报错，但也不会有结果）」，卡片徽标由「已手动配置」变「已留空（会跳过）」而非红色「未配置」；收尾按开跑前快照把分配恢复为 `9/null` 并读回校验一致。证据 `platform-api/docs/plans/evidence/2026-12-05-queue-filter-and-leave-empty/result.json`、`assign-01-overview.png`、`assign-02-video-card-before.png`、`assign-03-video-card-left-empty.png`、`assign-04-ready-with-skips.png` · Regression: `cd platform-api && .venv/bin/python -m pytest tests/test_model_access_api.py tests/test_xingsuan_login.py -q` -> 51 passed（含新增 `test_left_empty_video_slot_is_a_choice_not_a_defect`）；`tests/test_understand_dispatch.py tests/test_assets_sort.py tests/test_api_contract_generation.py` -> 23 passed；`.venv/bin/python scripts/generate_api_types.py --check` -> `API types are up to date`；`cd web && bun run typecheck && bun run build` 均成功；全量 `.venv/bin/python -m pytest tests/ -q` -> 1665 passed, 2 skipped

### [x] CFG-29 · 视听信号的时间轴按「每点 1 秒」算，38 秒视频的峰值落在 337 秒

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: 2026-11-04 接入真实模型后端到端跑素材 #54（38 秒，抖音口播）时发现 `moments` 恒为空。查库：`signals.loud_peaks` 是 `[(250,254),(337,341),(166,168),...]`、`motion_peaks` 是 `[(821,822),(647,648)]`——**全部超出 38 秒片长**。根因是采样步长被当成 1 秒：`ebur128` 实测每 100ms 输出一个 M 值（pts 步进 4410 @44.1kHz），38 秒素材因此算出 383 个点；`signalstats` 是逐帧输出（30fps → 每点 0.033 秒），算出 1149 个点。`find_peaks` 用 `enumerate` 的下标直接当秒数，时间轴被整体放大 10~30 倍。融合时 `fuse_moments` 按真实片长切 30 秒窗口，窗口内一个峰值都不包含，于是候选片段恒为空——**不报错，只是静默丢失**。
- 影响: 所有素材的候选片段都可能是错的或空的；`moments` 是选段的唯一客观依据，它空掉等于视听信号这条能力完全没用上。短素材尤其明显（长素材会有一部分峰值恰好落在片内，看起来「有一两个结果」，更像真数据）。
- 验收标准: 采样曲线必须带上真实步长并据此换算秒数；所有峰值区间落在 `[0, duration]` 内；运动量这类单帧尖峰在聚合后仍能选出峰。
- 修复方向: `parse_ebur128_series` / `parse_motion_series` 从 `pts_time` 中位数反算步长并返回；`find_peaks` 增加 `step` 参数，按下标×步长换算；运动量先按 0.5 秒桶取最大值再找峰，且 `min_duration` 必须小于桶宽。
- 关闭记录: 2026-11-04 · Evidence: 同一素材（38 秒）修复后 `loud_peaks=[(31.4,34.1),(5.0,9.0)]`、`motion_peaks=[(26.97,27.47),(21.48,21.98),(4.0,4.5)]`，全部落在片内，`moments` 从 0 个变为 2 个（`0-30s score=0.878 drivers=loud+motion`、`30-38s score=0.6 drivers=loud`）。真实 9 分钟素材复验：`loud_peaks` 12 个、`motion_peaks` 12 个、`cut_dense` 8 个全部在 545.7 秒内，三套证据权重排序不同（`visual` 首选 `330-360s` score 5.05）。`tests/test_video_signals.py` 新增 7 条回归（真实 ffmpeg 片段做输入：步长解析、按步长换算秒数、桶内取最大值、单桶即算一个运动峰）· Regression: `pytest -q` -> 1292 passed, 3 skipped

### [x] CFG-30 · faster-whisper 与 PyAV 19 不兼容，本机所有转录直接崩

- 严重级别: P0
- 架构根因: ARC-08
- 计划任务: T2.1
- 证据: 2026-11-04 真机跑转录（素材 #55，18 分钟），任务 #144 三次重试全部失败，栈底是 `TypeError: open() got an unexpected keyword argument 'metadata_errors'`（`faster_whisper/audio.py:46` 调 `av.open(..., metadata_errors="ignore")`）。本机 `av 19.0.2` + `faster_whisper 1.2.1`。OBS-05 已记录过这个组合，但当时的修法是让 Docker 用 `uv.lock` 锁到 `av 17.1.0`——**本地/裸机环境没有那层锁，照样崩**。更关键的是：即使传入 wav 文件也走同一条 `decode_audio` 分支，没有绕开的办法。
- 影响: 转录是视频理解与拆解的前置步骤（`run_understand`/`run_breakdown` 都硬校验转录非空），所以这条一崩，高级档整条链路在这类环境里全部不可用，且错误信息指向第三方库内部，用户无从下手。
- 验收标准: 不依赖 PyAV 的版本；音视频文件与纯音频文件都能转；无音轨时给出可诊断错误；16kHz 单声道才是 Whisper 原生采样率。
- 修复方向: 项目自己用 ffmpeg 把音轨解成 16kHz 单声道 s16le，转成 float32 ndarray 再交给 `WhisperModel.transcribe`——它收到 ndarray 时会跳过 `decode_audio`，从而完全绕开 PyAV。
- 关闭记录: 2026-11-04 · Evidence: `_decode_audio()` 用 ffmpeg 输出 `-f s16le -ar 16000 -ac 1` 到内存，转 float32/32768；`_transcribe_sync` 传 ndarray 而非路径。真实复验：45 秒片段 decode 0.5 秒、medium/CPU 转录 67.7 秒，22 段、`language=zh`，文本里读出了「哥伯特」「GLM、Kimi」等专有名词。`tests/test_transcription_decode.py` 3 条（传 ndarray 不传路径、16kHz 单声道与幅度归一、无音轨报可诊断错误）· Regression: `pytest -q` -> 1292 passed, 3 skipped

### [ ] OBS-05 · 发布镜像缺转录运行库，且镜像内没有转录 smoke

- 严重级别: P1
- 架构根因: ARC-08
- 计划任务: T4.1
- 证据: 2026-10-20 NAS `v1.0.9` 实测 `/api/pipeline/summary` 有 3 个 `transcribe:error`，处理队列任务 #262/#264/#265 全部报 `No module named 'faster_whisper'`，3 条活跃告警；同期最近 24 小时 16 次同步全部 `done`。`platform-api/Dockerfile:27` 只安装 `".[postgres]"` 与 Playwright，未安装 `transcribe` extra；`pyproject.toml:27` 明确把 faster-whisper 放在可选 extra。依赖诊断也没有转录运行库检查项，`/api/system/diagnostics` 仍显示 FFmpeg/浏览器正常。证据 `docs/plans/evidence/2026-10-20-nas-sync-audit/result.json`、`pipeline-1440.png`。
- 影响: 发布版表面“同步正常”，但新素材无法转录，依赖转录的视频理解/分析/拆解继续失败；用户只能从队列逐条看到模块缺失，诊断页无法提前发现部署缺口。
- 验收标准: 发布镜像安装转录运行库（或 worker 拆分专用镜像并显式声明）；诊断项检查 `faster_whisper` 导入与 ffmpeg；发布 CI 在镜像内真实执行一次转录 smoke；NAS 升级后 3 个失败任务可重试成功，告警自动恢复。
- 修复方向: Dockerfile 安装 `.[postgres,transcribe]` 并增加镜像级 smoke；diagnostics 增加可选能力检查与明确修复提示；失败任务重试承接现有告警。
- 关闭记录: [evidence:OBS-05] 本项保持未关闭。2026-10-21 · Evidence: `Dockerfile` 已改为按 `uv export --frozen` 从 `uv.lock` 安装，避免浮动解析出 `av 19.0.2 + faster-whisper 1.2.1` 的崩溃组合；本地镜像 `platform-api:current-smoke-locked-20261021` 内真实转录 `faster-whisper/tests/data/physicsworks.wav` 成功，输出 `av 17.1.0`、`faster_whisper 1.2.1`、英文 2180 字符；`app/core/runtime_capabilities.py` 声明式检查转录依赖，诊断页区分必需/可选能力。发布镜像 smoke、NAS 升级后 3 个失败任务重试成功与告警自动恢复仍需正式发行环境证据 · Regression: `tests/test_runtime_capabilities.py` 4 passed；全量后端 1171 passed, 2 skipped

### [ ] CFG-19 · 供应商密钥已保存，但模型未导入/未分配，视频理解 119 次失败

- 严重级别: P2
- 架构根因: ARC-03
- 计划任务: T2.1
- 证据: 2026-10-20 NAS 实测 `/api/model-access/providers` 有 2 个启用供应商（自定义、星算AI，均 `has_api_key=true`），但 `/api/model-access/models` 为 `[]`，`/api/model-access/assignments` 的 `text_analysis`、`cover_classify`、`video_understanding` 全部 `configured=false`；队列 119 个 `understand_video` 任务报“未配置大模型 Base URL（在系统设置里填）”。这是配置状态与任务路由的断链，不是账号同步失败。
- 影响: 用户看到“供应商已配置”却无法使用视频理解；失败任务会反复重试并制造大量告警，真正的第一步（导入模型/分配能力）没有在页面上形成闭环。
- 验收标准: 页面在供应商存在但模型/assignment 缺失时给出明确阻断与唯一修复动作；后端错误不再误导为“Base URL 未配置”，而是指出缺失的模型或 assignment；导入模型后可分配并跑通一次视频理解；失败任务可按依赖重试。
- 修复方向: 将“供应商可用 / 有模型 / 有 assignment”做成同一配置状态机；错误分类复用 model access service；前端在模型接入页提供从供应商到 assignment 的连续引导。
- 关闭记录: [evidence:CFG-19] 本项保持未关闭。2026-10-21 · Evidence: `model_access_setup_state()` 现按三个工作槽位分别判定“有分配”和“当前可用”，返回 `assignment_incomplete / assignment_invalid`、`assigned_work_types`、`configured_work_types`、`missing_work_types`；模型页会列出缺失或失效的工作并提供“去分配”。本机隔离 SQLite + 真实 Chromium 种入 1 个启用供应商、1 个文字模型、仅分配文字分析，桌面与 390px 均显示“还没有分配：封面判类、视频理解”，点击“去分配”切到工作分配页，无 console/pageerror/5xx、无横向溢出，证据 `docs/plans/evidence/2026-10-21-model-setup-state/result.json`、`model-setup-desktop.png`、`model-setup-narrow.png`；`tests/test_model_access_api.py` 20 passed · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1171 passed, 2 skipped；NAS 视频理解闭环仍需独立环境证据

### [x] DATA-07 · 同步快照的播放量全部为 0，热门榜与互动率失真

- 严重级别: P2
- 架构根因: ARC-02
- 计划任务: T1.2
- 证据: 2026-10-20 NAS 最新抖音素材样本（`/api/assets?platform=douyin&limit=10&sort=latest`）的 `like/comment/favorite/share` 有真实值，但 `play` 全部为 0；总览“热门 Top”10 条播放全为 0。同步写入路径 `app/services/sync_service.py::_record_metric()` 把 `metrics.play` 写入快照，抖音适配器 `app/modules/douyin.py::_aweme_to_item()` 读取 `statistics.play_count`，但平台返回缺该字段时静默落成 0；看板无法区分“真实 0 播放”和“字段缺失/抓取失败”。当前 9317 条内容均无播放、0 已分类。
- 影响: 热门排行、播放中位数、互动率、爆款判断和创作者报告都被系统性拉低为 0；用户会误以为数据同步正常但指标没价值，实际是未知指标被当作零值写入。
- 验收标准: 缺失指标保持 `NULL`/未知，不写成 0；同步结果记录各指标来源与缺失字段；界面区分未知与 0；有存量样本回填/重抓策略；至少一条真实抖音同步内容播放量与平台一致。
- 修复方向: 统一指标 DTO 的“未知”语义，适配器不把缺失字段强转 0；`ContentMetricSnapshot` 或原始 payload 保留缺失原因；看板只对已知值计算中位数/播放聚合，并提供缺失率。
- 关闭记录: [evidence:DATA-07] 2026-10-21 · Evidence: 指标边界统一为 `app/domain/metrics.py`，缺失或不可解析值保持 `NULL`、真实 0 保留；B站/抖音/小红书/快手/知乎的同步、采集与刷新共用该边界，迁移 `0032` 允许五列 NULL。总览按每个内容唯一最新快照聚合并返回 `metric_coverage`；热门榜按最新快照而非历史峰值。`POST /api/assets/refresh-metrics/bulk` 以左连接覆盖“最新 play 为 NULL”和“完全没有快照”的视频，按 `app/domain/capabilities.py` 的指标能力排除文章及无指标平台，并复用队列去重。素材库与总览提供真实补抓入口，前端不再把媒体 0 隐藏为未知。`tests/test_metric_unknown_values.py` 10 passed（未知 vs 0、同时间戳不重复、部分覆盖、热门取最新、文章不计入播放分母和热门榜）、`tests/test_metric_refresh.py` 10 passed（无快照入队、未知入队、能力范围、重复点击去重）；本机 Chromium 1440/390 真实点击 `补抓缺失` 只发起 1 次批量请求，无 console/pageerror/5xx、无横向溢出，证据 `docs/plans/evidence/2026-10-21-metric-backfill/result.json` 与两张截图；真实 PostgreSQL 17 冒烟 `tests/test_dashboard_postgres_smoke.py` 1 passed，验证最新快照、NULL 分母、热门榜与文章排除 · Regression: `uv run pytest tests/test_metric_refresh.py tests/test_metric_unknown_values.py tests/test_capabilities_and_commands.py -q` -> 33 passed；全量后端与前端构建见本轮最终验证

### [x] UI-15 · AI 接入向导把示例目录写成真实默认值，复制后路径不存在

- 严重级别: P2
- 架构根因: ARC-10
- 计划任务: T3.2
- 证据: 2026-10-20 审查 `web/src/pages/AiAccess.vue`：`mcpProjectDir` 初值为 `/home/you/platform-api`，该值直接进入可复制的 Codex 配置、Claude 命令与 Agent 提示词。除恰好使用该路径的用户外，Agent 第一步 `cd` 就会失败。
- 影响: MCP 接入向导的“一键复制”在大多数机器上不可执行；用户会把路径错误误判成 MCP 服务或 API Key 问题。
- 验收标准: 不预填不存在的目录；未填写时复制按钮给出明确阻断；填入真实目录后生成的配置、命令与提示词一致；窄屏布局不溢出。
- 修复方向: 默认留空，只用 placeholder 说明；复制前校验项目目录和 API Key；保留“用当前地址”按钮。
- 关闭记录: 2026-10-21 · Evidence: `AiAccess.vue` 删除默认 `/home/you/platform-api`，未填目录时页面显示阻断文案且复制按钮提示；填入真实目录后生成正确 `cwd`、args 与 Claude 命令。本机 Chromium 真实点击截图 `docs/plans/evidence/2026-10-21-worker-diagnostics/ai-access/xsai-deploy-audit-ai-empty.png`、`xsai-deploy-audit-ai-filled.png`；`tests/test_deployment_contract.py::test_mcp_wizard_has_no_fake_default_directory` 通过 · Regression: `cd web && npm run build` 成功；无 console/pageerror

### [x] OBS-06 · 诊断页看不到 worker 是否存活，任务永久排队无解释

- 严重级别: P2
- 架构根因: ARC-06
- 计划任务: T4.1
- 证据: 2026-10-20 审查 `/api/system/diagnostics`：只检查 Python/数据库/密钥/FFmpeg/浏览器/调度器，不检查 worker 心跳；`queued` 任务不会被标为异常。安装脚本不启动 worker 时，页面仍全部显示正常。
- 影响: 用户无法区分“worker 正在慢慢处理”和“根本没有 worker”；所有同步/下载看起来都像卡死。
- 验收标准: worker 定期写心跳（空闲也写）；诊断页把“任务执行器”列为必需项，显示最后心跳/运行中/排队数；无心跳且有排队时给出启动命令；worker 恢复后检查自动转绿。
- 修复方向: 在 worker 启动与 janitor 周期写持久心跳；诊断读取心跳 + TaskLog + running 数；前端沿用现有异常/修复提示。
- 关闭记录: 2026-10-21 · Evidence: `app/workers/runner.py` 启动与 janitor 周期写 `worker_last_heartbeat`；`app/api/system.py` 把“任务执行器”列为必需项，按心跳新鲜度判定（队列为空也不放行）。真实表单登录的 Chromium 两态验收：离线显示“异常/心跳已过期”和启动命令，在线显示“OK/最后心跳”；1440 与 390 均无 console/pageerror/4xx/5xx，390 无横向溢出。证据 `docs/plans/evidence/2026-10-21-worker-diagnostics/result.json` 与三张截图 · Regression: `tests/test_runtime_capabilities.py` 4 passed；全量后端 1133 passed；`cd web && npm run build` 成功

### [x] UI-09 · 窄屏工作台没有响应式布局，主内容被侧栏挤压

- 严重级别: P2
- 架构根因: ARC-10
- 计划任务: T3.2
- 证据: 2026-10-18 本机 Playwright 390×844 实测：`document.documentElement.scrollWidth=719`，`main` 宽度仅 `146px`，页面横向溢出；1440×900 下 `scrollWidth=1440`、`main=1196px`。`web/src/styles/ui.css:4-13` 固定 `grid-template-columns: 252px 1fr`；窄屏规则只作用于 `.ui-app.demo-mode`。
- 影响: 手机上打开工作台时总览/表单/表格被压窄，内容横向溢出，无法正常操作；当前响应式只覆盖演示站，真实工作台没有移动端入口。
- 验收标准: 390×844 与 768×1024 下 `scrollWidth <= innerWidth`；侧栏变成顶部导航或抽屉；关键页面无横向溢出、按钮文字不重叠；桌面 1440px 布局不退化。
- 修复方向: 在 `ui.css` 增加真实工作台的窄屏布局（侧栏转顶部/抽屉），统一响应式断点；增加 Playwright 视口回归，禁止 `documentElement.scrollWidth > innerWidth`。
- 关闭记录: 2026-10-19 · Evidence: `Layout.vue` 在 `<=820px` 隐藏固定侧栏并渲染可横向滚动的顶部导航，主区 `min-width: 0` 占满整宽；`ui.css` 新增 `.ui-table-scroll`，总览四张宽表改为面板内横向滚动，不再把页面撑宽。本机 Playwright Chromium（`chromium-1248`）用真实点击导航逐页验收 390×844 / 768×1024 / 1440×900，九个页面全部 `scrollWidth == innerWidth`、`main` 分别为 390/768/1196px，无页面级溢出元素、无被裁切按钮、截图非空，desktop 侧栏与窄屏顶部导航切换正确。证据 `docs/plans/evidence/2026-10-19-responsive/result.json`、`result-narrow.json`、`result-tablet.json`、`result-desktop.json` 及 27 张页面截图；脚本 `run_acceptance.sh`、`verify_ui.py`、`seed.py`，无 console/pageerror/5xx · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1106 passed, 0 skipped

### [x] UI-13 · 窄屏断点写在 scoped CSS，发布包侧栏仍占 244px

- 严重级别: P1
- 架构根因: ARC-10
- 计划任务: T3.2
- 证据: `v1.0.8` 发布到 NAS 后，真实 Chromium 在 390×844 下九个页面中总览 `scrollWidth=835`、素材库 `503`、处理队列 `430`，侧栏仍占 286px。根因有两层：`Layout.vue` 的 `@media (max-width:820px)` 写在 scoped CSS，编译成 `.ui-app[data-v-...]`，而 `.ui-app` 是根节点、没有作用域属性；同时 NAS 使用 `data-dir='bauhaus'`，全局主题规则 `[data-dir='bauhaus'] .ui-app { grid-template-columns:244px 1fr }` 的特异性高于普通 `.ui-app` 单列规则。截图见 `docs/plans/evidence/2026-10-20-nas-upgrade/15-page-overview-390.png`、`16-page-assets-390-full.png`。
- 影响: 手机或窄窗口下主内容被压到约 104px，表格、卡片与操作按钮大面积溢出；桌面页验收无法发现，因为只有真实窄视口触发该断点。
- 验收标准: 窄屏规则必须存在于未加 scoped 的全局骨架；选择器特异性覆盖所有主题变量；390/768/1440 三档九个页面 `scrollWidth <= innerWidth`；侧栏在窄屏 `display:none`、移动导航可见，桌面相反。
- 修复方向: 把骨架断点迁回 `ui.css`，用 `.ui-app, [data-dir] .ui-app` 覆盖主题特异性，并为页面纵列与滚动容器补 `min-width:0/max-width:100%`。
- 关闭记录: 2026-10-20 · Evidence: `web/src/layout/Layout.vue` 删除 scoped 断点；`web/src/styles/ui.css` 新增全局窄屏骨架与 `[data-dir] .ui-app` 覆盖。本机生产式 Chromium 在 390/768/1440 跑九个页面真实点击导航，全部 `scrollWidth == innerWidth`、`nav_ok=true`、无 console/pageerror/5xx；证据 `docs/plans/evidence/2026-10-19-responsive-v109/result.json`、`result-narrow.json`、`result-tablet.json`、`result-desktop.json` 及 27 张截图。`v1.0.9` 已通过 NAS 前端升级并在真实 NAS 复验：390px 九个页面 `scrollWidth` 为 375/382、侧栏 `none`、移动导航 `flex`；1440px 九个页面 `scrollWidth=1425`、侧栏 `flex`、移动导航 `none`。截图见 `docs/plans/evidence/2026-10-20-nas-upgrade/22-v109-final-*-390.png`、`23-v109-final-*-1440.png` · Regression: 响应式全套 `passed=true`；`uv run pytest tests/ -q --disable-warnings -rs` -> 1108 passed；`npm run build` 成功；NAS `/api/system/version` -> `v1.0.9 / 0031 / db_in_sync=true`

### [ ] UI-14 · 历史本地头像 `/api/archive/avatar` 被远端代理误拒，454 条头像失效

- 严重级别: P1
- 架构根因: ARC-10
- 计划任务: T2.3
- 证据: `v1.0.9` NAS 复验中，关注列表对 `creator_profile.id=456` 发起 `GET /api/media/avatars/456`，响应 `422 {"detail":"头像地址不允许访问: 封面地址只允许 http/https"}`。数据库该行 `avatar='/api/archive/avatar/dy_张小珺.jpg'`；它不是坏外链，而是历史归档头像的合法同源地址。NAS 当前有 454 条头像以 `/api/` 开头、488 条不是 `http(s)://` 绝对 URL，说明这不是单条脏数据。
- 影响: 历史关注博主的头像大面积失效，每次进入关注列表都会产生一批 422；同源归档头像本应由本地静态端点直接返回，却被错误送进远端 SSRF/代理管道。
- 验收标准: `/api/media/avatars/{profile_id}` 遇到 `avatar` 为站内 `/api/archive/avatar/...` 时直接读取受控本地归档文件并返回位图；远端 `http/https` 继续走安全出站；其它 scheme/伪装地址仍拒绝；454 条历史头像不再 422；前端失败兜底仍保留。
- 修复方向: 在头像代理入口区分“本地归档资源”和“远端图片”两条受控路径；本地路径必须与 `archive_avatar` 共用文件解析与 containment，不能接受任意相对路径。
- 关闭记录: 代码已完成并提交 `d1fbe70`（已推送 main），待 NAS 正式版复验。2026-10-20 · Evidence: 新增 `app/core/archive_avatar.py` 作为 `archive_avatar` 与媒体代理共用的解析边界，只接受 canonical `/api/archive/avatar/<单层文件名>`，拒绝 query/fragment、编码分隔符、`..` 与目录逃逸；`app/api/media.py` 在远端缓存/出站请求之前读取受控归档文件，并用 `validate_image_bytes` 检查位图签名，`app/api/assets.py` 复用同一解析器。`tests/test_web_hardening.py` 11 passed，覆盖正常 JPEG、缺失文件、`..`、编码后 `../` 与远端分支不触达；全量后端 1114 passed；`cd web && npm run build` 成功 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1114 passed, 0 skipped
- 补充审计: `scripts/audit_archive_avatars.py` 将历史头像分为 `restorable_archive_file`、`missing_archive_file`、`invalid_archive_reference`、`unsupported_reference`，只读数据库和文件系统，不修改 NAS 数据；`tests/test_audit_archive_avatars.py` 2 passed。该工具用于定位 454 条数据的具体处理路径，不能替代 NAS 上的接口复验。

### [x] UI-19 · 处理队列的状态卡像坏按钮：选中态只把边框从 1px 加粗到 2px，切换后画面几乎不变

- 严重级别: P2
- 架构根因: ARC-10
- 计划任务: T3.2
- 证据: 用户报「处理队列页面有几个 tab 筛选栏是假的点了没反应」。核对代码后确认接线是通的（`setFilter()` → `filter.value` → `load()` 带 `status` 参数重查），真正的问题是**反馈强度不够**，三处叠在一起让按钮看起来死了：(1) `.pq-stat.on` 只做 `border-width: 1px → 2px` + 阴影，而这套 Bauhaus 主题到处都是 2px 黑边，等于没有视觉差异；(2) 卡片上的数字始终来自 `queue_summary` 全量聚合，点「失败」后卡片上的数一个都不变，看起来像没响应；(3) 列表是 `id desc limit 100`，实测某状态有 79 条而全量列表也是满 100 条，切换前后行数接近、行样式也接近，肉眼分辨不出来。
- 影响: 用户以为筛选坏了，于是不再用它，只能在上百条任务里往下翻。这不会报错、不会进日志，单测也全绿，属于「功能其实在、但用户用不上」的静默降级。
- 验收标准: 选中的状态卡必须与未选中在**颜色**上就能区分（不是只差边框粗细）；需要有一个地方用文字说明「现在正在看什么、有多少条」；再点一次当前卡片能取消筛选；筛选后的列表条数必须等于接口按该状态返回的条数。
- 修复方向: 选中态改反色填充（`background: var(--ink)` + `▾` 角标）；列表上方加一条 `.pq-filter-bar` 写「正在看：X · N 条 / 共 M 条（只显示最新的 N 条）」并带「显示全部」；`setFilter()` 支持重复点击取消；状态名与条数之间加 `.pq-filter-sep` 分隔符，避免渲染成「失败79 条」糊成一串。
- 关闭记录: [evidence:UI-19] 2026-12-05 · Evidence: `scripts/acceptance_queue_filter_and_leave_empty.py` 在真实 Chromium（1500×1100）用真实鼠标事件跑 29 项全 PASS：点「失败」后卡片 `class="pq-stat bad on"`，结果条文本 `正在看：失败·79 条`，界面显示的失败行数 79 与 `GET /api/pipeline/jobs?status=error` 返回的 79 一致，未筛选时的首屏是 100 行（`100 → 79 → 100` 证明画面真的变过），再点同一张卡后 `.pq-filter-bar` 消失且行数回到 100，换点「排队中」结果条变为「正在看：排队中」，全程 `console_errors=[]`、`page_errors=[]`、`api_5xx=[]`。证据 `platform-api/docs/plans/evidence/2026-12-05-queue-filter-and-leave-empty/result.json`、`pipeline-01-default.png`、`pipeline-02-filter-error.png`、`pipeline-02-filter-bar.png`、`pipeline-03-filter-cleared.png`、`pipeline-04-filter-queued.png`、`pipeline-05-summary-selected.png` · Regression: `cd platform-api && .venv/bin/python scripts/generate_api_types.py --check` -> `API types are up to date`；`cd web && bun run typecheck` 与 `bun run build` 均成功；`.venv/bin/python scripts/audit_ui_styles.py` -> `ui style audit OK: 每个渲染的 class 都有样式来源`；全量 `.venv/bin/python -m pytest tests/ -q` -> 1665 passed, 2 skipped

### [x] UI-18 · 弹层样式抄在各页 scoped CSS 里，漏抄的页面「移除」按钮点下去毫无反应

- 严重级别: P1
- 架构根因: ARC-10
- 计划任务: T3.2
- 证据: 关注列表卡片上的「移除」按钮真实点击后界面没有任何变化。根因不是点击事件没绑上，而是 `.ui-modal` / `.ui-modal-box` / `.ui-modal-body` / `.ui-modal-foot` 这组弹层样式被逐个页面复制进各自的 `<style scoped>`：`Accounts.vue`、`AiAccess.vue`、`Assets.vue`、`Crawl.vue`、`Settings.vue`、`Overview.vue` 都有副本，`FollowedCreators.vue` 是唯一漏抄的一页。Vue 会把 scoped 规则编译成 `.ui-modal[data-v-xxxx]`，别的页面根本匹配不上；于是这个“弹层”退化成文档流末尾一个无定位、无背景、无边框的普通 `div`，既不在视口里也点不到关闭。同类隐患不止弹层：`clickable`、`cat-label`、侧栏 `.label`、流水线条的 `.open` 都是“模板写了类名，但没有任何样式落点”，只是后果没那么显眼。
- 影响: 用户按了按钮却看不到任何反馈，等于该功能不可用；同类的静默降级（浮层不浮、flex 行换行、徽章丢边框）不会抛错、不会进日志，单测也全部通过，只能靠肉眼发现。仓库里任何一个新页面都可以再次踩中。
- 验收标准: 弹层组件只有一份全局定义；页面只写 class，不许重写弹层外观；每个在模板里渲染的 class 都能在共享样式表或本文件 `<style>` 里找到定义，找不到就构建失败；`clickable` 这类“只给选择器用”的钩子必须挂在已有样式的元素上，否则同样失败。
- 修复方向: 把 `.ui-modal*` 提升进 `web/src/styles/ui.css` 作为骨架级唯一实现（`.narrow`/默认/`.wide` 三档尺寸），删除六个页面的本地副本；补齐真正缺样式的类；新增 `scripts/audit_ui_styles.py` 做机械扫描并用手写用例锁死“不许再退化”。
- 关闭记录: [evidence:UI-18] 2026-11-23 · Evidence: `.ui-modal*` 已迁入 `web/src/styles/ui.css`（`position: fixed; inset: 0; z-index: 220`，`.narrow` 480px / 默认 560px / `.wide` 920px，含 `prefers-reduced-motion` 与 820px 窄屏分支），`Accounts.vue`、`AiAccess.vue`、`Assets.vue`、`Crawl.vue`、`Settings.vue`、`Overview.vue` 六处本地副本删除；`scripts/audit_ui_styles.py` 扫描全部 `.vue` 模板的静态 `class`、`:class` 对象键与数组字面量，输出 `ui style audit OK: 每个渲染的 class 都有样式来源`，findings 归零（修前 22 条）。审计器本身修掉两个会“假通过”的缺陷：比对字面量 `tab === 'keys'` 曾被当成类名（11 条误报），而对象键正则原先要求键带引号，导致 `:class="{ on: ... }"` 整类表达式根本没被看过——现在允许无引号标识符且只认 `{`/`,` 之后的键，实测 `:class="{ on: tab === 'keys' }"` 由 `[]` 变为 `['on']`、三元 `cond ? 'a' : 'b'` 仍返回 `[]`。真实 Chromium（1440×1000）用 `Input.dispatchMouseEvent` / `Input.dispatchKeyEvent` 真实点击验收归档/复原全流程 16 项全 PASS：确认弹层 `position=fixed`、`boxRect=[478,381,484,238]`、`inViewport=true`、`coversViewport=true`、标题「归档「露营的阿远」」，归档后卡片由 4 张变 3 张，归档箱 `[338,399,764,202]` 内显示头像/昵称/粉丝与「复原」，复原后回到 4 张，搜索「露营」筛出 1/4，排序「粉丝最多」得到 `[8600000,3200000,460000,0]`，全程无 console/pageerror。证据 `docs/plans/evidence/2026-11-23-archive-restore/result.json`、`01-archive-confirm.png`、`02-archive-drawer.png`、`03-archive-search-chinese.png`、`04-search-current.png`、`05-sort-followers.png`，扫描与脚本留档 `cdp.mjs`、`run.mjs` · Regression: `python scripts/audit_ui_styles.py` -> OK；`scripts/audit_frontend_api_calls.py` -> `hand-written calls=0 writes=0 reads=0`；`scripts/generate_api_types.py --check` -> `API types are up to date`；`tests/test_audit_ui_styles.py` 5 passed（仓库零 findings、比对字面量不算类名、数组与三元仍算类名、裸元素上的钩子被拒、有 findings 时退出码非零）；`tests/test_followed_creators_api.py` 29 passed；`python -m pytest tests/ -q --disable-warnings -rs` -> 1453 passed, 6 skipped；`cd web && npm run check` 与 `npm run build`/`build:release` 均成功

### [x] UI-10 · 生产前端动态挂载被开发根路由遮蔽，登录失败未承接

- 严重级别: P1
- 架构根因: ARC-10
- 计划任务: T3.2
- 证据: 隔离验收在导入 `app` 后调用 `mount_frontend()`，`GET /` 仍返回 `application/json` 的开发指引，Playwright 找不到密码框；同时登录请求失败时 `submit()` 只有 `finally`，浏览器出现未处理的 `AxiosError`，用户留在空表单没有明确反馈。
- 影响: 生产式静态挂载可能出现“服务 200、页面不出现”；登录被限流或网络失败时交互看似无响应，排障会被误判成路由或后端故障。
- 验收标准: 动态挂载后 `/` 与深链接返回 `index.html`，`/assets/*` 正常；登录错误在页面可见且不产生未处理 Promise；CSP 不阻断正常字体、图表和图片代理。
- 修复方向: `mount_frontend()` 移除开发根路由并追加显式 SPA 路由；登录 `catch` 交给统一拦截器呈现；证据脚本同时断言 HTTP、DOM、console/pageerror。
- 关闭记录: 2026-10-19 · Evidence: `tests/test_spa_static_boundary.py::test_mounting_after_import_replaces_dev_root_and_serves_spa` 通过；`web/src/pages/Login.vue` 捕获失败且 `web/src/api.ts` 在 401 时给出可读提示；本机 Chromium 生产式静态页登录成功，素材页无 console/pageerror、无横向溢出，见 `docs/plans/evidence/2026-10-19-adversarial-security/result.json`（`passed=true`）与 `assets-security-1440.png`；`safeExternalUrl` 7 用例通过（`javascript:`/`data:`/`file:` 均拒绝） · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1106 passed, 0 skipped；`cd web && npm run build` 成功

### [x] UI-11 · 协议相对文章图片被误判为站内路径，正文图片缺失

- 严重级别: P1
- 架构根因: ARC-10
- 计划任务: T1.1
- 证据: 微信公众号正文经常使用 `src="//mmbiz.qpic.cn/..."`。原 `sanitize_article_html`/`rewrite_article_images` 把以 `/` 开头的值都当同源路径，既不生成代理 URL，又把协议相对地址留在 HTML；浏览器于是请求本站的 `/mmbiz...`，在 CSP `img-src 'self'` 下图片不显示，代理也从未获得真实源地址。
- 影响: 后台文章阅读页大面积缺图；前端看起来“接口正常、正文空白”，属于典型的跨层契约断链。
- 验收标准: 协议相对图片先规范为 HTTPS 并走签名同源代理；代理向真实图片主机取图；普通相对路径仍不被误改；导入和存量文章两条渲染出口一致。
- 修复方向: 在 HTML 清洗边界统一 `_normalize_resource_url()`；清洗后再编号、签名和改写。
- 关闭记录: 2026-10-20 · Evidence: `app/modules/article_import.py` 将 `//host` 规范为 `https://host`，再交给代理改写；`tests/test_article_import.py` 15 passed 验证协议相对图片和链接；`tests/test_web_hardening.py::test_article_protocol_relative_image_uses_proxy_as_https` 验证代理实际请求 `https://mmbiz.qpic.cn/safe.jpg` 并 `200`。本机 Chromium 证据 `docs/plans/evidence/2026-10-19-adversarial-security/result.json` 的 `passed=true`、签名代理 `200`、`console_errors=[]`、`page_errors=[]` · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1106 passed, 0 skipped；`cd web && npm run build` 成功

### [x] SEC-13 · 反斜杠伪装的外部链接绕过文章 URL 白名单

- 严重级别: P1
- 架构根因: ARC-01
- 计划任务: T1.1
- 证据: 文章清洗只检查字符串是否以 `/` 开头；浏览器按 WHATWG 规则会把 `/\evil.example/x`、`/\/evil.example/x` 解析成 `http://evil.example/x`。Node 实测 `new URL('/\\evil.com/x', 'http://app.local').href === 'http://evil.com/x'`，说明服务端“站内路径”判断与浏览器实际导航不一致。
- 影响: 恶意文章可以把外链伪装成站内链接，文章正文点击后跳到攻击者站点；同样的写法用在图片上会绕过服务端图片代理和 SSRF 出口。
- 验收标准: 站内路径判定与浏览器一致；反斜杠/制表符等会改变 host 的写法被拒绝；协议相对地址先规范为 HTTPS 再走代理；http/https 绝对地址仍正常。
- 修复方向: 不做字符串前缀白名单，按浏览器等价 URL 解析后检查 scheme/host；对反斜杠先规范再判断。
- 关闭记录: 2026-10-20 · Evidence: `app/modules/article_import.py::_is_safe_resource_url()` 现在先按 WHATWG 规则将反斜杠规范为斜杠，再解析并只接受无 host 的站内路径或具名 http/https 绝对地址；`tests/test_article_import.py` 15 passed，`test_parse_rejects_backslash_disguised_external_link` 验证 `/\evil.example` 的链接与图片属性都被移除，保留普通站内链接。`web/src/components/SafeHtml.vue` 作为前端第二道防线，仅允许同源图片，并强制所有正文链接 `target=_blank rel=noopener noreferrer`；`cd web && npm run build` 通过 · Regression: `uv run pytest tests/test_article_import.py tests/test_web_hardening.py tests/test_egress_ssrf.py -q` -> 36 passed；`uv run pytest tests/ -q --disable-warnings -rs` -> 1106 passed, 0 skipped

### [x] UI-16 · 带总数列表绕过统一调用层，缺头时用当前页长度冒充总数

- 严重级别: P2
- 架构根因: ARC-07
- 计划任务: T2.3
- 证据: 2026-10-21 对抗性复审确认 `apiCallWithMeta()` 已生成但无人调用：`web/src/pages/Assets.vue::load()` 与 `web/src/pages/ModelAccess.vue::loadCalls()` 仍直接用 `api.get()`，并在 `X-Total-Count` 缺失时回退到 `data.length`。列表第 2 页只有 10 条时，页头会显示“共 10 条”，页码和筛选结果一起失真；后端字段改动也不会反映到这两个页面的编译期类型。
- 影响: 用户看到的分页总数与真实数据集不一致，可能误判同步/调用记录被截断；契约收口只完成了一半，后续改接口时前端容易继续漂移。
- 验收标准: 所有声明 `X-Total-Count` 的列表操作都经统一 helper；缺头或非法值显式失败，不用当前页长度兜底；素材列表和调用审计使用生成的操作 ID 与响应类型；演示模式的对象响应不带伪造总数。
- 修复方向: 生成 `ApiTotalHeaderOperations` 与响应类型；`apiCallWithMeta` 严格解析头；两个列表页迁移到生成操作；加契约测试扫描旁路调用。
- 关闭记录: [evidence:UI-16] 2026-10-21 · Evidence: `apiCallWithMeta()` 现在拒绝缺失/非整数/负数 `X-Total-Count`，不再为缺头补 0；`Assets.vue::load()` 使用 `list_assets_api_assets_get`，`ModelAccess.vue::loadCalls()` 使用 `list_calls_api_model_access_calls_get`，两页均直接消费 helper 返回的 `total`；`/api/model-access/calls` 增加 `ModelCallAttemptOut[]` 的 OpenAPI 响应模型，演示模式的 `paginateSnapshot()` 对对象响应返回空总数。本机 Chromium 隔离实例种入 70 条素材与 3 条调用，真实点击翻到素材第 2 页：桌面与 390px 均显示“共 70 条”、首屏 60 张/第二页 10 张，请求头两次均为 `70`；调用审计显示“共 3 条调用”、请求头为 `3`，单页不出现翻页入口；两种视口 `console_errors=[]`、`page_errors=[]`、`api_5xx=[]`、无页面级横向溢出。窄屏发现的调用表格撑宽已改为 `.ui-table-scroll`，筛选条在 620px 以下整行布局。证据 `docs/plans/evidence/2026-10-21-total-header-wiring/result.json`、`assets-page-2-desktop.png`、`assets-page-2-narrow.png`、`calls-total-desktop.png`、`calls-total-narrow.png`；`tests/test_api_contract_generation.py` 9 passed、`tests/test_demo_snapshot.py` 5 passed、`tests/test_model_access_api.py` 与 `test_demo_snapshot.py` 合计 37 passed · Regression: `cd web && npm run check && npm run build` -> API types are up to date、tsc 与 Vite build 均成功；全量后端 1195 passed, 2 skipped

### [x] UI-17 · 前端仍有大量手写 API 路径，写操作和响应字段无法编译期校验

- 严重级别: P2
- 架构根因: ARC-07
- 计划任务: T2.3
- 证据: 2026-10-21 对抗性复审确认 `web/src/pages/*` 仍普遍直接 `api.get/post/put/delete('/api/...')`；现有 `test_frontend_api_literals_resolve_to_registered_routes` 只能证明路径存在，无法发现方法、请求体或响应字段漂移。尤其写操作一旦改成 PATCH/字段改名，TypeScript 不会报错，运行期才 422/500。
- 影响: 前后端契约只收口了部分页面，升级后新页面很容易继续退回手写 URL；真实用户请求可能在提交按钮处才失败，错误承接和回归定位都更慢。
- 验收标准: 存量调用有可量化的迁移清单；写操作优先使用生成 operation ID；新增页面/写操作不得继续手写路径；审计能列出文件、行号、方法和风险级别；迁移过程不得改变现有接口行为。
- 修复方向: 增加只读审计脚本和回归测试；按“写操作 → 列表筛选 → 只读详情”顺序迁移；新代码由契约测试拦截。
- 关闭记录: [evidence:UI-17] 2026-10-21 · Evidence: 全部存量页面已从 `api.get/post/put/patch/delete('/api/...')` 迁移到生成 operation，审计脚本实测 `hand-written calls=0 writes=0 reads=0`；生成器现同时导出请求体、路径参数、查询参数、必需请求体和成功响应类型，`apiCall()` 对 operation、参数与请求体做编译期校验，`apiDownload()` 覆盖二进制出口。UI 使用的 93 个 operation 全部具备生成响应契约；`tests/test_api_contract_generation.py` 新增“UI 调用的 operation 必须有类型化响应”门禁，`tests/test_audit_frontend_api_calls.py` 把基线设为 0，任何新写 URL 都会失败。真实 Chromium 登录后走完九个导航页（1440 与 390），无 console/pageerror/5xx、无横向溢出；设置页十个页签、模型工作分配、素材详情、队列筛选、API Key 创建等 28 个真实点击步骤全部通过；证据 `docs/plans/evidence/2026-10-21-structured-acceptance/result.json`、`deep-result.json` 及 40+ 张截图。修复过程中发现并补上 AI 接入宽表格滚动容器、移动导航最大宽度和 `BulkRefreshOut` 的 `job_ids` 真实字段契约。 · Regression: `.venv/bin/python scripts/audit_frontend_api_calls.py --json` -> total=0；`.venv/bin/python -m pytest tests/ -q --disable-warnings -rs` -> 1212 passed, 2 skipped（PostgreSQL 专项 3 passed）；`tests/test_api_contract_generation.py` 11 passed；`cd web && npm run check && npm run build` 成功

### [x] UI-12 · 历史素材没有工作流时详情接口返回 null，页面会按对象解引用

- 严重级别: P1
- 架构根因: ARC-10
- 计划任务: T3.1
- 证据: `GET /api/pipeline/assets/{id}` 直接返回 `public_status()`；没有 `pipeline_run` 的历史素材得到 JSON `null`。前端与 Skills 都把返回值当对象读取 `steps`/`status`，这类素材一打开详情就可能抛 `Cannot read properties of null`，并且用户无法区分“未开始加工”和“服务异常”。
- 影响: 历史素材详情和拆解入口崩溃或显示空白，工作流状态与素材状态再次分叉。
- 验收标准: 未进入工作流的素材返回稳定的空契约（`run_id=null`、`status=not_started`、`steps=[]`）；已进入工作流仍返回真实步骤；前端无需特殊判断 `null`。
- 修复方向: 在 pipeline API 边界返回声明式空状态；增加接口契约测试。
- 关闭记录: 2026-10-20 · Evidence: `app/api/pipeline.py` 对无运行时返回 `status=not_started` 与空 `steps`；`tests/test_workflow_engine.py` 17 passed，含 `test_workflow_api_returns_empty_contract_for_legacy_asset`，并保留等待前置步骤的真实工作流断言 · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1106 passed, 0 skipped

## P3 · 发布、工具与文档

### [x] OPS-17 · 升级回滚把整份 data.tar.gz 读入内存，大卷恢复可能 OOM

- 严重级别: P1
- 架构根因: ARC-05 / ARC-08
- 计划任务: T4.1
- 证据: 2026-10-21 复审确认 `_do_restore()` 对 `db.dump` 与 `data.tar.gz` 都调用 `read()`，随后又用 `BytesIO` 解压整包；`_restore_data_volume()` 还以 `bytes` 作为 `subprocess.run(input=...)`。NAS 的 data 卷包含媒体与 `secret.key`，体积可达数 GB，回滚时正是最需要稳定的时刻，却把峰值内存绑定到备份大小。
- 影响: 数据卷越大越可能在恢复阶段被 OOM 杀死，留下“数据库已恢复、data 未恢复”的部分回滚；重试同样会再次 OOM，用户无法靠页面完成恢复。
- 验收标准: 恢复过程不把整份归档或 data 包读入内存；仍在校验通过前不动 PostgreSQL；`pg_restore` 与 data 卷解压都从磁盘流式送入；临时文件在成功/失败后都清理。
- 修复方向: 在私有临时目录中把两个成员流式落盘；只做一次嵌套 tar 结构校验；`pg_restore` 用文件句柄作 stdin，data 卷恢复也以文件句柄流式传输；保持 manifest 与“先校验后停服”的既有契约。
- 关闭记录: [evidence:OPS-17] 2026-10-21 · Evidence: `_do_restore()` 改为把 `db.dump` 与 `data.tar.gz` 分块写入 `tempfile.mkdtemp()` 下的私有文件，不再构造 `BytesIO`；`pg_restore` 和 `_restore_data_volume()` 都从文件句柄流式送入子进程；临时目录在 `finally` 中清理。真实备份由 `tar -C "$WORK" .` 生成，成员名带 `./` 前缀，恢复器现在归一化该前缀再查 manifest/db/data（此前精确匹配裸名会让真实备份在校验阶段被误拒）；嵌套归档逐成员拒绝绝对路径、`..` 与指向越界的链接，且在 `pg_restore` 之前完成。`tests/test_updater_restore_archive.py` 断言流式 stdin、真实 `./` 前缀包、越界成员拒绝，并继续覆盖缺包、manifest 缺项、数据库失败、data 失败的部分回滚事实；该专项与升级回滚合计 14 passed · Regression: `.venv/bin/python -m pytest tests/ -q --disable-warnings -rs` -> 1211 passed, 2 skipped

### [x] OPS-18 · 发布一致性脚本无法解析 annotated tag 与多架构镜像

- 严重级别: P2
- 架构根因: ARC-08
- 计划任务: T4.2
- 证据: 2026-10-21 用真实 `gh api repos/lianying1716/platform-api/git/ref/tags/v1.0.9` 复核，返回 `object.type=tag`，原脚本却直接把 tag object SHA 当作 commit；真实 `docker buildx imagetools inspect` 的 JSON 把索引放在 `.manifest`，`{{json .Image}}` 是 `linux/amd64` 等平台键的映射，原脚本读取顶层 `.manifests`/`.config`，实际只能得到空 digest 与空 labels。两项都会让正式发行验收误报或永远无法通过。
- 影响: 即使正式 tag 与 GHCR 镜像完全一致，脚本也可能报“tag 未解析为完整 commit”或“镜像没有 digest”；反过来，解析错误还可能把空事实当成通过条件，削弱发布门禁的可信度。
- 验收标准: annotated tag 解引用到最终 commit；多架构镜像选择 `linux/amd64` 子 manifest 的 digest 与 OCI labels；真实 GHCR 与 GitHub API 输出可解析；脚本保持只读，不 tag、不 push、不升级。
- 修复方向: 复用升级器已有的 tag object 解引用规则；按 Docker 实际 JSON 结构读取 `manifest.manifests`，从平台映射中取 amd64 config；测试使用真实 CLI 形状的嵌套 JSON，而不是扁平 stub。
- 关闭记录: [evidence:OPS-18] 2026-10-21 · Evidence: `github_tag_commit()` 在 `object.type=tag` 时再次请求 tag object 并取最终 commit；`image_labels()` 从 `.manifest.manifests` 选择 `linux/amd64` 子 manifest，并从平台键映射读取 config labels。对本机真实 `gh` 与 `docker buildx imagetools inspect` 执行 `--tag v1.0.9`，解析出 tag commit `061ef74264e231a4a2f217d32bbfe44db4c72338`、镜像 digest `sha256:061f7d…`、OCI revision `061ef742…`、version `v1.0.9`；因本机 `:9100` 是开发实例，脚本如实以 `passed=false` 拒绝把开发版本当发行物。`tests/test_release_provenance.py` 5 passed，新增 annotated tag 与嵌套多架构 JSON 回归 · Regression: `.venv/bin/python -m pytest tests/ -q --disable-warnings -rs` -> 1208 passed, 2 skipped；真实只读校验退出非 0 且错误仅指向开发运行实例

### [ ] OPS-19 · 边车把 compose/.env 按单文件挂载，宿主改名后升级拿到冻结快照：稳定 `denied`，且把服务停掉后回不来

- 严重级别: P0
- 架构根因: ARC-05 / ARC-08
- 计划任务: T4.1
- 证据: 2026-11-16 在 NAS 上用真实浏览器点「升级到 v1.0.11」失败，任务停在 `pull error`：「拉取镜像失败： platform-worker Skipped - Image is already being pulled by platform-api / platform-api Error denied / Error response from daemon: denied」，随后自动回滚也失败，服务被停掉（完整 job 见 `platform-api/docs/plans/evidence/2026-11-16-release-v1.0.11/upgrade-job-failed.json`）。根因不是镜像仓库或网络：**同一命令在宿主上连续 6 次全部成功**（`platform-worker Skipped - ...` 退出码 0），而在边车容器内连续 3 次全部 `denied`。边车看到的是**冻结在 10-21 的旧文件**：
  ```
  容器内 /compose/docker-compose.yml  image: ghcr.io/lianying1716/platform-api:...  size=6422 mtime=2026-10-21
  宿主真实 docker-compose.yml          image: ghcr.io/ly1713/platform-api:...       size=6690 mtime=2026-11-16
  容器内 /compose/.env  PLATFORM_UPDATE_REPO=lianying1716/platform-api  PLATFORM_VERSION=v1.0.9
  宿主 .env             PLATFORM_UPDATE_REPO=ly1713/platform-api       PLATFORM_VERSION=v1.0.11
  ```
  `docker-compose.yml` 与 `.env` 都是以**单文件** bind mount 挂在 `/compose/` 下；单文件绑定的是 inode，宿主一旦用「写临时文件 + rename」改写（编辑器、`cp`、`git checkout`、安装脚本都这么做），容器就永远看到旧 inode。最小复现（NAS 上实跑）：挂单文件时容器替换后仍读到 `old-content`，挂目录时读到 `new-content`；容器内对冻结的单文件写入能读回自己写的内容，但宿主文件不变——即 pin 会写进孤儿 inode（`tests` 之外的真实文件系统行为）。
- 影响: 任何「改过 compose/.env 后没有重建边车」的部署，一键升级都会稳定失败；更糟的是失败路径会把 `platform-api`/`platform-worker` 停掉再报错，使一次本可自愈的升级变成整站不可用，而错误信息只有一句 `daemon denied`，用户与服务方都无从判断是仓库、网络还是凭据问题。pin 写进孤儿 inode 还会让「升级后重启回退」的保护静默失效。
- 验收标准: 宿主改写 compose/.env 后，边车无需重建即可读到当前内容；多服务共享镜像产生的 `Skipped` 不被当作失败；目标镜像不在本机时，pull/recreate/rollback 都不得先停掉现有容器再失败；边车读取的 compose 与运行中容器不属于同一仓库时，给出明确可执行的诊断。
- 修复方向: `docker-compose.yml` 把 `./docker-compose.yml` 与 `./.env` 两个单文件挂载改为 `./:/compose` 目录挂载（路径不变，读写以保留 pin）；`_do_pull` 改按「目标镜像是否真的在本机」判定成败而非 compose 退出码；新增 `_stale_compose_hint()` 比对「运行中容器镜像仓库」与「compose 解析出的仓库」，在**拉取失败后**把「多半读到了过期 compose，请重建边车」追加进错误信息（不在 pull 前拦截——用户主动迁移镜像仓库时配置与运行容器本来就不同，提前拦会误判成故障）；`_do_recreate` 与 `_do_rollback` 在镜像缺失时保持现有容器不动。
- 关闭记录: [evidence:OPS-19] 2026-11-16 · **状态：部分修复——代码层已修，但修复提交在 v1.0.11 tag 之后，已发布镜像未含，生产仍跑旧逻辑，故本条重开。** Evidence: 同一条命令的对照——修复前边车容器内 3/3 失败（`Error response from daemon: denied`，退出码 1），宿主 6/6 成功；把 NAS 上两个单文件挂载改成 `./:/compose` 并 `--force-recreate platform-updater` 后，边车读到 `image: ghcr.io/ly1713/platform-api:...` 与 `PLATFORM_UPDATE_REPO=ly1713/platform-api`，容器内同一命令 3/3 成功（`platform-worker Pulled`，退出码 0），`denied` 消失。代码侧新增 `_compose_images()` / `_image_exists_locally()` / `_pull_failure_is_fatal()` / `_stale_compose_hint()`；`_do_pull` 判不出「目标镜像到底在不在本机」时不放行，`_do_recreate` 与 `_do_rollback` 在目标镜像缺失时不执行 `up`（避免先停后失败）。`tests/test_updater_sidecar.py` 新增 6 条回归：`Skipped` 且镜像在本机算成功、compose 退出 0 但镜像缺失算失败、拉取失败时把过期 compose 诊断追加进错误、拉取成功时不因仓库名变化误判、镜像缺失时不执行 up、回滚目标不可用时明确「现有容器未改动」且不执行 up · Regression: `.venv/bin/python -m pytest tests/test_updater_sidecar.py -q --disable-warnings` -> 16 passed（原 10 + 新增 6）；全量 `tests/` -> 1303 passed, 3 skipped（3 条 skip 为环境依赖：`XSAI_TEST_PG_URL` ×2、缺少 `mcp` ×1）

### [ ] OPS-20 · 升级失败后的自动回滚会选一个本机不存在的版本号，把「降级」变成停服

- 严重级别: P1
- 架构根因: ARC-08
- 计划任务: T4.1
- 证据: 2026-11-16 同一次 NAS 事故中，回滚步骤尝试 `up -d` 的目标是 `ghcr.io/lianying1716/platform-api:v1.0.7`（本地已有该镜像，但 compose 被冻结文件解析成 `lianying1716` 命名空间，见 OPS-19），失败后改报 `dependency failed to start: container platform-api-platform-api-1 is unhealthy`。更关键的是版本选择本身：`_current_version()` 读主 API 失败时返回空串，引擎用 `job.from_version or job.version` 兜底——即回滚目标可能退化成**正在升级的目标版本**，而那个版本的镜像恰恰是刚拉取失败的那个。此外若 `from_version` 指向的 tag 在本地与仓库都不存在（本机实测 `ghcr.io/ly1713/platform-api:v1.0.7` 与 `:v1.0.9` 在 GHCR 均为 404，只有 `v1.0.11`/`v1/latest` 存在），回滚必然失败，服务停在新旧都不成立的状态。
- 影响: 升级一旦失败，用户最需要的是「回到升级前」，而自动回滚可能选到一个根本拉不到的版本，结果既没升级成功也没回到原状，且过程已经停掉了容器。
- 验收标准: 回滚目标必须是**升级前真实在跑**的版本（镜像必须已在本机或可拉取）；`from_version` 未知时不得用目标版本冒充旧版本；回滚目标不可用时，明确拒绝并保持现有服务不动，而不是先停后失败。
- 修复方向: `_prepare_rollback` 先校验旧镜像可用再允许停服；`from_version` 为空时显式失败并要求人工确认，不用 `job.version` 兜底；把「回滚目标镜像解析结果」写进 job.steps 供事后审计。
- 关闭记录: [evidence:OPS-20] 2026-11-16 · **状态：部分修复——代码层已修，但修复提交在 v1.0.11 tag 之后，已发布镜像未含，生产仍跑旧逻辑，故本条重开。** Evidence: `_abort_with_rollback()` 现在先取 `target = job.from_version.strip()`；为空即终态 `failed` 并写明「无法确定升级前版本（主 API 版本探测失败），已阻止自动回滚」＋备份路径，**不再用 `job.version` 兜底**，也不会对未知版本调用 `_prepare_rollback`/`_rollback`。后续三处 `self._rollback(job.from_version or job.version, ...)` 全部改用已校验的 `target`。另外 `_do_rollback`/`_do_recreate`（见 OPS-19）在目标镜像不在本机时不执行 `compose up`，消除了「先停服务再失败」。`tests/test_upgrade_engine.py` 两条原测试改断言「回滚目标是 `from_version` 而非目标版本」，新增 `test_rollback_refuses_when_previous_version_unknown` 断言未知版本时不发生任何 rollback 调用且终态 failed · Regression: `.venv/bin/python -m pytest tests/test_upgrade_engine.py tests/test_upgrade_rollback_db.py tests/test_upgrade_health_version.py tests/test_updater_sidecar.py -q --disable-warnings` -> 43 passed；全量 `tests/` -> 1303 passed, 3 skipped（同上 3 条环境跳过）

### [ ] OPS-21 · 升级 pin 用「临时文件 + rename」写出新 inode，把宿主用户的 .env 变成 `root root / 600`，之后 `docker compose` 直接 permission denied

- 严重级别: P1
- 架构根因: ARC-08
- 计划任务: T4.1
- 证据: 2026-11-16 本机一次性 E2E 栈（真实 Docker / 真实浏览器 / 真实点击，从 v1.0.10 升到 v1.0.11）升级成功后，宿主侧 `/tmp/e2e-ops19/.env` 由 `-rw-r--r-- ztb ztb` 变成 `-rw------- root root`；紧接着以宿主用户执行 `docker compose down` 报 `open /tmp/e2e-ops19/.env: permission denied`，即升级流程自己把用户的生产配置锁死了。根因是 OPS-19 的挂载修复改变了这条路径的走向：边车把部署目录整体挂进来之后，`os.replace()` 不再撞上单文件 bind mount 的 EBUSY，rename 得以生效，于是写出的全新 inode 的属主/权限取进程默认——边车以 root 运行、`tempfile.mkstemp()` 一律 0600，两者叠加正好是 `root root / 600`。旧行为之所以没有暴露，是因为单文件挂载时 rename 必然 EBUSY、走的是「原地截断写入」，属主与权限自然不变。也就是说这是修复 OPS-19 带进来的回归，只有真正跑一遍升级（而不是单测 rename 分支）才看得见。
- 影响: 每一次网页升级都会把用户的 `.env` 换成 root 私有文件。升级本身报「成功」，但用户随后任何一次 `docker compose` 操作（查看、重启、改配置、再升级）都 `permission denied`；若用户不是 root，连读版本号都做不到，出问题时也无从自查。这条路径同时是 OPS-19 事故里「服务停掉后回不来」的放大器。
- 验收标准: pin 写出后，`.env` 的属主、属组与权限位与写入前完全一致；文件内容为新的 `PLATFORM_VERSION`；原子替换与单文件挂载的 EBUSY 兜底两条路径都不能残留临时文件；非 root（源码安装）场景下 chown 失败不影响写入成功。
- 修复方向: 写入前 `stat()` 记录原 `st_uid`/`st_gid`/`st_mode`，临时文件先 `os.chown`（对 `OSError` 容错，源码安装改不了属主也无所谓）与 `os.chmod`，再 `os.replace`；原文件不存在时不 chown、不 chmod，沿用 mkstemp 的 0600 即可。
- 关闭记录: [evidence:OPS-21] 2026-11-16 · **状态：部分修复（代码层已修，已发布镜像未含，NAS 生产实测仍触发），本条重开。** Evidence: `app/updater/versionstate.py` 在 `write_pinned_version()` 里先取原文件的 `(st_uid, st_gid)` 与 `st_mode & 0o777`，临时文件写完 fsync 后 `os.chown`（`OSError` 容错）＋`os.chmod` 还原，再走 `os.replace`；EBUSY 兜底的原路径写不变（commit `839bf6f`）。`tests/test_updater_version_pin.py` 新增 `test_write_keeps_owner_and_mode_of_existing_env`。本机 E2E 复跑（用带修复的本地镜像 `platform-api-updater:candidate-ops19b`）：pin 之后宿主 `.env` 仍为 `owner=ztb:ztb mode=644`。**但该修复提交 `839bf6f` 在 `v1.0.11` tag（`68dcb9a`）之后，从未进入任何已发布镜像**：对 GHCR 上真实的 `ghcr.io/ly1713/platform-api-updater:v1.0.11` 执行 `grep -c keep_owner /srv/app/updater/versionstate.py` -> `0`；并按其挂载方式（`./:/compose` 目录挂载、边车 root）在 NAS 上做零风险探针（临时目录，已删）：写入前 `owner=ztb:Users uid=1000 gid=1001 mode=755`，pin 后变 `owner=root:root uid=0 gid=0 mode=600`，宿主用户读取 `Permission denied`——即**当前 NAS 生产上任何一次网页升级都会复现本问题**（探针输出见 `platform-api/docs/plans/evidence/2026-11-16-release-v1.0.11/nas-pin-regression-probe.txt`）。本机 E2E 证据：`platform-api/docs/plans/evidence/2026-11-16-release-v1.0.11/e2e-upgrade/rerun-after-pin-fix/env-ownership-after-pin.txt` · Regression: `.venv/bin/python -m pytest tests/test_updater_version_pin.py -q --disable-warnings` -> 8 passed；全量 `tests/` -> 1304 passed, 3 skipped（skip 为环境依赖：`XSAI_TEST_PG_URL` ×2、缺少 `mcp` ×1）。**剩余待办：随下一个版本发布该修复，并在 NAS 上以真实升级复验 pin 后 `.env` 属主/权限不变。**

### [x] OPS-22 · 边车镜像 tag 被硬绑到主版本号，回溯钉版时边车 `manifest unknown` 起不来，一键升级入口消失

- 严重级别: P1
- 架构根因: ARC-08
- 计划任务: T4.1
- 证据: 2026-11-16 在 NAS 上把 `PLATFORM_VERSION` 置为 `v1.0.9`（回溯验证 OPS-19 修复）后，`docker compose --profile updater up -d platform-updater` 直接失败：`platform-updater Error manifest unknown`。原因在 `docker-compose.yml` 里边车的 `image` 被拼成 `${PLATFORM_UPDATER_IMAGE}:${PLATFORM_VERSION}`，tag 只能等于主版本号；而 GHCR 上该命名空间的边车镜像只发布过 `v1.0.11`（及滚动 tag `v1.0`/`v1`/`latest`），并没有 `v1.0.9`。这条约束本身没有依据——边车按设计**不随升级流程重建**（升级只 `--no-deps` 重建 `platform-api`/`platform-worker`），它与主版本号并不存在必须一致的语义。
- 影响: 两类完全正常的运维动作会把一键升级入口整个弄没：回溯钉到历史版本做验证、以及镜像命名空间迁移期间主边车发布节奏不一致。边车起不来时网页上的「检查更新/升级」全部失效，而报错只有一句 `manifest unknown`，看不出是边车镜像缺失而不是主镜像缺失。更隐蔽的是它发生在「按文档钉住一个确认可用的版本」这条最保守的路径上。
- 验收标准: 主版本号指向一个没有配套边车镜像的版本时，仍能通过显式变量把边车钉到一个确实存在的 tag；不设该变量时行为与原先一致（跟随 `PLATFORM_VERSION`）；钉住边车不得影响主服务解析出的镜像；两种 Compose 版本（本机 v5.1.1、NAS v2.40.3）都要能正确展开嵌套默认值。
- 修复方向: 边车 `image` 改为 `${PLATFORM_UPDATER_IMAGE:-...}:${PLATFORM_UPDATER_VERSION:-${PLATFORM_VERSION:-latest}}`，新增可选变量 `PLATFORM_UPDATER_VERSION`；`.env.example` 写清「留空＝跟随主版本」、钉住后的代价（边车不会自动跟着更新，换版本要单独 `--force-recreate platform-updater`）。
- 关闭记录: [evidence:OPS-22] 2026-11-16 · Evidence: `platform-api/docker-compose.yml` 的 `platform-updater.image` 改为 `${PLATFORM_UPDATER_IMAGE:-ghcr.io/ly1713/platform-api-updater}:${PLATFORM_UPDATER_VERSION:-${PLATFORM_VERSION:-latest}}`，`.env.example` 新增 `PLATFORM_UPDATER_VERSION=` 段落说明用途与生效方式。`tests/test_deployment_contract.py` 新增 `test_updater_image_tag_can_be_pinned_apart_from_platform_version`：`PLATFORM_VERSION=v1.0.9` 且不设新变量时边车解析为 `:v1.0.9`；设 `PLATFORM_UPDATER_VERSION=v1.0.11` 时边车为 `:v1.0.11` 而主服务仍为 `:v1.0.9`（防止钉边车顺手改主服务）。NAS 上先用真实 `docker compose --profile updater config` 验证嵌套默认值展开（Compose v2.40.3；`PLATFORM_VERSION=v1.0.9` 时解析出主服务 `v1.0.9`、边车 `v1.0.11`，不覆盖时两边都是 `v1.0.11`；原始输出见 `platform-api/docs/plans/evidence/2026-11-16-release-v1.0.11/ops22-nas-updater-tag.txt`），随后 `--force-recreate platform-updater` 边车正常启动、网页升级入口恢复；本机 Compose v5.1.1 上同一套配置同样正确展开 · Regression: `.venv/bin/python -m pytest tests/test_deployment_contract.py -q --disable-warnings` -> 21 passed；全量 `tests/` -> 1304 passed, 3 skipped（同上 3 条环境跳过）

### [x] OPS-11 · 无 Docker 安装缺转录依赖且不启动 worker，核心任务永久排队

- 严重级别: P1
- 架构根因: ARC-08
- 计划任务: T4.1
- 证据: 2026-10-20 审查 `platform-api/scripts/install-local.sh`：依赖仅 `uv sync --inexact $EXTRAS`，`EXTRAS` 默认只有 `--extra browser`，没有 `transcribe`；启动阶段只 `nohup uv run uvicorn ...`，worker 仅在输出里让用户“另开终端”；`--service` 的 launchd/systemd 也只注册 API。README 又把转录与同步列为产品核心能力。用户照脚本安装后，网页、登录、诊断 API 都正常，但下载/同步/转录任务没有任何消费者，永久停在 `queued`。
- 影响: 首次上机即出现“界面正常、任务不动”；用户需要自己理解 API/worker 双进程才能恢复，属于安装器与执行平面契约断裂。
- 验收标准: 默认安装转录运行库；默认同时启动 API 与 worker；`--service` 在 macOS/Linux 都注册两个常驻服务；`--no-start` 打印两条启动命令；worker 死亡有独立日志与诊断告警；真实无 Docker 安装后能消费一条测试任务。
- 修复方向: 安装脚本声明完整核心依赖，API/worker 共享 `.env.local-install`；服务单元成对生成；启动只按本安装目录记录的 PID 停止，不按端口误杀其他进程。
- 关闭记录: 2026-10-21 · Evidence: `scripts/install-local.sh` 默认安装 `--extra transcribe` 与 Playwright Chromium，后台同时启动 API + worker，systemd/launchd 各自生成两个单元；隔离源码安装生成 `secret.key`、迁移到 `0032`，API/worker 持续存活并真实消费 `delete_asset` 任务（job done、素材删除、审计 completed）。`tests/test_deployment_contract.py` 17 passed · Regression: 全量后端 1133 passed；`npm run build` 成功

### [x] OPS-12 · 备份/恢复按部署目录名猜卷名，改名部署无法备份

- 严重级别: P1
- 架构根因: ARC-08
- 计划任务: T4.1
- 证据: 2026-10-20 静态复现：`scripts/backup.sh`/`restore.sh` 原用 `basename "$ROOT"_platform-data` 推导卷名；`docker-compose.yml` 项目名为 `platform-api`，实际卷为 `platform-api_platform-data`。部署目录改名、worktree 或自定义 `COMPOSE_PROJECT_NAME` 后，升级第一步就找不到数据卷。
- 影响: 备份、恢复和升级全部不可用；最危险的是用户以为已有升级前备份，实际命令已失败退出。
- 验收标准: 卷名、数据库账号、库名和宿主端口都来自 `docker compose config`；部署目录任意命名仍正确；找不到卷时明确报错并给查询命令；恢复校验提示使用真实端口。
- 修复方向: 新增统一的 `scripts/lib/compose.sh`，运维脚本从 Compose resolved model 取事实；兼容显式 `DATA_VOLUME` 覆盖；禁止按目录名推导。
- 关闭记录: [evidence:OPS-12] 2026-10-21 · Evidence: 独立 Compose 项目 `xsai-volrestore-20261021` 使用非默认账号 `alice`、密码 `p@ss:word/`、库名 `archive` 与宿主端口 `9510`；API/worker 健康后写入数据库与 `/data` 标记，`scripts/backup.sh` 从 Compose resolved model 解析卷名并生成备份；随后把数据库标记改为 destroyed、data 标记改为 destroyed，`scripts/restore.sh` 校验 sha256 后恢复，数据库回到 `before-backup`、data 回到 `before-backup`、`secret.key` 回到 `secret-before`，`/api/system/version` 返回 `db_revision=0032 / db_in_sync=true`。证据 `docs/plans/evidence/2026-10-21-docker-volume-restore/result.json`、`backup.log`、`restore.log`。测试容器与卷已全部清理。 · Regression: `tests/test_deployment_contract.py` 17 passed；全量后端 1143 passed, 1 skipped（skip 为需显式 PG 地址的集成测试）；前端 `npm run build` 成功

### [x] OPS-13 · 源码升级仍调用 Docker 备份，MODE=local 第一步即失败

- 严重级别: P1
- 架构根因: ARC-08
- 计划任务: T4.1
- 证据: 2026-10-20 审查 `scripts/upgrade.sh`：无论 `MODE` 都先执行 `./scripts/backup.sh`，而该脚本依赖 `docker compose exec db` 与 Docker 卷；文档却提供 `MODE=local ./scripts/upgrade.sh`。源码安装没有 Docker 时，升级在 [0/3] 强制备份就退出。
- 影响: 官方支持的源码部署无法升级；用户若手工绕过备份，又会在迁移前失去可恢复点。
- 验收标准: `MODE=local` 使用本地备份（SQLite 文件或 `pg_dump` + `data` 目录）且失败即中止；备份 manifest 标明数据库类型和文件；升级后提示同时重启 API 与 worker；真实源码实例完成一次升级。
- 修复方向: 新增 `scripts/backup-local.sh`，由 `upgrade.sh` 按模式选择；本地备份不假装含 Docker 卷；拒绝生成缺数据库文件的“成功”包。
- 关闭记录: [evidence:OPS-13] 2026-10-21 · Evidence: 在临时 worktree 的真实 v1.0.8 源码安装上执行 `MODE=local ./scripts/upgrade.sh v1.0.9`：先由 `backup-local.sh` 生成含 SQLite 与 data 的备份，再 `git fetch`/tag 校验/detach checkout、`uv sync`（含 transcribe/browser）、`alembic upgrade head`，成对重启 API+worker；升级前写入的 SQLite 标记 `before-upgrade` 在升级后仍存在，版本端点返回 `db_in_sync=true`。v1.0.8 原升级脚本历史缺陷由本轮编排修复覆盖，演练只把当时 main 的编排脚本放入临时 checkout；前端重建缺口已由 OPS-15 单独登记并关闭。证据 `docs/plans/evidence/2026-10-21-local-upgrade/result.json`、`upgrade.log`、`version-v108.json`、`version-v109.json`；临时 worktree 与进程已清理 · Regression: `tests/test_deployment_contract.py` 17 passed；全量后端 1143 passed, 1 skipped；前端构建成功

### [x] OPS-15 · 源码升级只换后端，浏览器仍加载旧版前端

- 严重级别: P1
- 架构根因: ARC-08
- 计划任务: T4.1
- 证据: 2026-10-21 审查 `scripts/upgrade.sh` 的 `MODE=local`：只执行 `uv sync`、`alembic upgrade head` 和重启 API+worker，没有重建 `app/static`；安装器会构建前端，升级器却不会。用户升级源码部署后会得到“新后端 + 旧页面”，新接口/新按钮缺失或前后端字段错位，版本端点却仍报告升级成功。
- 影响: 源码部署的核心升级路径无法保证前后端同版本；回滚前也难以判断问题来自旧静态包还是新后端。
- 验收标准: 源码升级在重启前构建正式前端；构建失败或缺少 Node 时中止并保留旧 `app/static`；构建先写临时目录，成功后才替换；升级后的页面资源指纹变化且系统可正常服务；后端专用安装有显式跳过开关。
- 修复方向: 把静态包构建纳入升级前置事务；构建与依赖、迁移、进程重启使用同一版本 checkout；禁止 Vite 直接清空正在服务的目录。
- 关闭记录: [evidence:OPS-15] 2026-10-21 · Evidence: `scripts/upgrade.sh` 的本地模式在依赖同步后执行 `npx vite build` 到临时目录，校验 `index.html` 后原子替换 `app/static`，再迁移和重启；缺少 Node/npm 或构建失败即中止，旧包保留，`SKIP_WEB_BUILD=1` 只供明确的纯 API 部署。安装器使用同一暂存替换策略。真实 v1.0.8 → v1.0.9 升级演练中，`app/static/index.html` 从 `8945138c470c...` 变为 `f0546c5ecd9a...`，升级后服务返回带 `id="app"` 的新页面，SQLite 标记保留，版本端点 `061ef74 / db_in_sync=true`；证据 `docs/plans/evidence/2026-10-21-local-upgrade/result.json`、`upgrade.log`、`static-before.sha256`、`static-after.sha256`、`index-after.html`。`tests/test_deployment_contract.py` 17 passed，覆盖构建先于重启、暂存产物校验、原子替换以及成功退出时 EXIT trap 不删除新包 · Regression: `bash -n scripts/upgrade.sh scripts/install-local.sh` 通过；`uv run pytest tests/test_deployment_contract.py -q` -> 17 passed；`cd web && npm run build` 成功


### [x] OPS-14 · 正式发行物的 tag、镜像与运行提交尚无一致性证据

- 严重级别: P1
- 架构根因: ARC-08
- 计划任务: T4.1
- 证据: 2026-10-21 对比 `v1.0.9` tag 与 NAS 实测版本：tag 指向 `061ef74`，而 NAS v1.0.9 的后续运行/升级记录出现在 `77f251f`、`a6646c2` 之后的发行链；`/api/system/version` 只返回 `app_version` 与 `git_commit`，没有声明版本来自发行镜像还是源码 checkout，升级健康探针只比较版本字符串。运维无法仅凭页面判断同名 v1.0.9 的镜像实际包含哪个提交。
- 影响: 标签、镜像与源码三者可能显示同一版本却内容不同；回滚、补丁复验和问题归因都可能落到错误产物上，属于发布可追溯性盲区。
- 验收标准: 版本端点明确返回 `version_source`；发行镜像的 commit 必须可追溯到对应 tag；升级健康检查同时校验目标版本与期望提交（或 digest）；同名不同提交在页面上可见；发布前有 tag→镜像 digest→版本端点三者一致性证据。
- 修复方向: 版本端点增加来源标识；发布流水线把预期 commit/digest 写入 Release 元数据与镜像标签；updater 健康探针支持期望提交核验，并在不一致时拒绝 pin/报告失败。
- 关闭记录: [evidence:OPS-14] 代码层已具备版本来源、注解 tag→commit、期望提交转发、updater 回滚和页面状态承接：`/api/system/version` 返回 `version_source`，GitHub API 与公开 Release 回退路径都解析 tag commit，`POST /api/system/upgrade` 校验并转发 40 位 SHA，健康探针在版本/DB 同步之外核对提交，错误提交触发回滚；`tests/test_version.py` 5 passed、`tests/test_upgrade_api.py` 11 passed、`tests/test_upgrade_health_version.py` 9 passed、`tests/test_updater_sidecar.py` 相关用例通过、`tests/test_deployment_contract.py` 17 passed。当时仍缺正式发行物现场证据，该缺口已于 2026-11-23 v1.0.13 补全（见下）。 2026-11-23 · Evidence: 用户指定 v1.0.13 并明确要求发版后，发行物三方一致性证据已拿到。`python scripts/verify_release_provenance.py --repo ly1713/platform-api --tag v1.0.13 --image ghcr.io/ly1713/platform-api --version-url http://192.0.2.10:9100/api/system/version` 退出码 0、`passed=true`、`errors=[]`：annotated tag commit `312963528f082052e4b64a5d30a9c9c81450a9dc`、GHCR `v1.0.13` manifest digest `sha256:566d2c18…` 的 OCI `revision` 同为该 commit、运行实例 `running_version=v1.0.13` / `running_commit=312963528f…` / `running_source=release_image` 三者一致。CI run `45273626528` test+build 均成功，Release 非草稿非预发布，`platform-api` 与 `platform-api-updater` 的 `v1.0.13/v1.0/v1/latest` 均已推送。NAS 侧按用户路径（系统设置 → 版本与升级 → 检查更新 → 升级到 v1.0.13 → 开始升级）从 v1.0.11 升到 v1.0.13，服务端 `GET /api/system/version` 独立确认 `app_version=v1.0.13`、`db_revision=0036=db_head=0036`、`db_in_sync=true`，升级前后数据量逐项一致（9266/9382/7151/7123/2/239）。证据 `platform-api/docs/plans/evidence/2026-11-23-release-v1.0.13/provenance.json`、`release-artifacts.txt`、`git-baseline.txt`、`pre-upgrade-baseline.txt`、`nas-upgrade-state.txt`、`upgrade-result.json`、`shots/` · Regression: `python scripts/audit_ui_styles.py` OK；`scripts/audit_frontend_api_calls.py` -> `hand-written calls=0 writes=0 reads=0`；`scripts/generate_api_types.py --check` up to date；`python3 scripts/check_known_issues.py docs/known-issues.md --plan …` -> ledger OK；NAS 真实浏览器 8 路由回归全部渲染正常、无 5xx、未带会话访问 `/api/followed-creators` 401、worker 心跳持续更新、升级后新增任务与新增报错均为 0
- 补充审计: `scripts/verify_release_provenance.py` 以只读方式核对 GitHub annotated tag commit、GHCR 多架构 manifest digest 的 OCI revision/version，以及运行实例 `/api/system/version` 的版本、完整 commit 和 `version_source=release_image`；任一不一致非 0 退出。`tests/test_release_provenance.py` 3 passed。该工具不 tag、不 push、不建 Release、不升级 NAS，真实发行物证据仍须在获准发版后执行。

### [x] OPS-01 · 升级健康检查只看 HTTP 200，不校验版本

- 严重级别: P3
- 架构根因: ARC-08
- 计划任务: T4.1
- 证据: `platform-api/app/updater/service.py:133-140` 只判断响应 200；`updater/engine.py:143-154` 据此判定新版本健康。
- 影响: 镜像 tag 未切换或仍是旧版本但 200 时，升级被判成功并 pin 到目标版本。
- 验收标准: 校验 `/api/system/version` 的 `app_version == job.version` 且 `db_in_sync=true`；失败回滚；测试覆盖旧版本 200。
- 修复方向: 健康探针返回结构化版本；引擎比较目标版本与 DB 状态。
- 关闭记录: [evidence:OPS-01] 2026-10-21 · Evidence: `_do_health()` 解析 `/api/system/version` 的 `app_version`、`git_commit`、`db_in_sync` 与 revision；`health_is_target()` 同时校验目标版本、数据库同步和可选提交，旧版本或同版本错误提交即使 HTTP 200 也会失败。真实临时实例（`:9223`）调用 `_do_health` 返回 `app_version=0.1.0-dev+0ce4351, db_in_sync=true, db_revision=0030`，精确版本判定 True、`v0.0.1` 判定 False；本机 `tests/test_upgrade_health_version.py` 9 passed（含错误 commit 回滚、`unknown` 不被当作可核验 SHA） · Regression: `uv run pytest tests/test_upgrade_health_version.py tests/test_upgrade_engine.py tests/test_updater_version_pin.py tests/test_updater_sidecar.py -q` -> 33 passed；本轮升级专项 74 passed；`cd web && npm run build` 成功

### [x] OPS-09 · 检查更新失败只闪一次提示，版本页看起来像按钮无响应

- 严重级别: P3
- 架构根因: ARC-08
- 计划任务: T4.1
- 证据: 2026-10-20 在 NAS 正式实例 `v1.0.7` 用真实点击进入“系统设置 → 版本与升级 → 检查更新”；`GET /api/system/update/check` 返回 `200`，响应体为 `{"ok":false,"current":"v1.0.7","message":"检查更新失败：Client error '403 rate limit exceeded' ..."}`。前端失败分支只调用 `ElMessage.warning()` 后 `return`，没有把结果写入 `update` 状态，截图时提示已经消失，页面仍只剩“检查更新”按钮，也没有“已是最新版本”或错误卡片。证据 `docs/plans/evidence/2026-10-20-nas-upgrade/06-update-check-observed.png`。
- 影响: 共享出口 IP 触及 GitHub 未认证 API 60 次/小时限额时，用户无法区分“没有新版本”和“检查失败”；升级入口的正常首步就会表现为静默断链。
- 验收标准: 失败结果在版本页持续可见并包含可操作原因；GitHub API 限流时公开仓库可回退到 release 页面重定向，仍失败则显示恢复时间；配置只读 token 后请求携带认证头；成功、已最新、失败三种状态都有回归。
- 修复方向: 后端把 `HTTPStatusError` 分类为限流、Release 缺失和一般失败，并从 `X-RateLimit-Reset` 提取恢复时间；公开仓库在限流时回退到 `/releases/latest` 的 302 重定向；支持 `PLATFORM_UPDATE_GITHUB_TOKEN` 并透传到 Compose；前端把失败响应落为持久 `el-alert`。
- 关闭记录: [evidence:OPS-09] 2026-10-21 · Evidence: `app/core/version_upgrade.py` 使用带 `Authorization: Bearer` 的可选 token，403/429 保留 `retry_at` 与可操作消息，公开仓库回退 `/releases/latest`，且回退路径继续解析 tag commit；`Settings.vue` 把失败结果写成持久 `el-alert`，已最新和有新版本都有明确状态。`tests/test_upgrade_api.py` 11 passed（限流 fallback、回退失败、认证头、注解 tag、commit 解析失败降级、版本白名单与升级转发）；`cd web && npm run build` 成功。NAS 实测 `https://github.com/lianying1716/platform-api/releases/latest` 返回 `302 -> /releases/tag/v1.0.7` · Regression: `uv run pytest tests/test_upgrade_api.py tests/test_upgrade_health_version.py tests/test_upgrade_engine.py tests/test_upgrade_rollback_db.py tests/test_updater_restore_archive.py tests/test_updater_sidecar.py -q` -> passed；本轮升级专项 74 passed

### [x] OPS-10 · 升级进度把 updater 自身版本误显示成“当前版本”

- 严重级别: P3
- 架构根因: ARC-08
- 计划任务: T4.1
- 证据: 2026-10-20 NAS 从 `v1.0.8` 网页升级到 `v1.0.9` 时，确认弹窗正确显示 `v1.0.8`，但升级开始后进度卡显示 `v1.0.7 → v1.0.9`。`app/updater/service.py::_current_version()` 读取的是 updater 边车镜像内的构建信息，而边车按设计不随升级重建，仍停在 `v1.0.7`；主 API 实际版本由前端 `/api/system/version` 显示为 `v1.0.8`。
- 影响: 用户会误以为升级从更旧版本起跳，或怀疑 pin/镜像切换错乱；回滚目标 `from_version` 也因此可能指向边车版本而不是实际运行版本，风险会被升级后验证掩盖。
- 验收标准: 升级请求的 `from_version` 来自主 API `/api/system/version`（不可达时显式未知），而不是 updater 自身构建版本；前端进度与升级前 `ver.app_version` 一致；回滚仍使用真实旧版本。
- 修复方向: updater 在 `POST /upgrade` 前探测主 API 版本；边车版本只用于自身健康信息；测试覆盖“边车与主 API 版本不同”的场景。
- 关闭记录: [evidence:OPS-10] 2026-10-21 · Evidence: `app/updater/service.py` 的 `_probe_api_version()` 同时供健康检查和 `_current_version()` 使用，升级请求的 `from_version` 来自主 API 而非不随升级重建的边车镜像；主 API 不可达时返回明确的未知值。`tests/test_updater_sidecar.py` 覆盖“边车旧、主 API 新”和“主 API 不可达”两条回归，提交 `d1fbe70` 已进入 main · Regression: `uv run pytest tests/test_updater_sidecar.py tests/test_upgrade_health_version.py tests/test_upgrade_engine.py tests/test_upgrade_api.py -q` -> 41 passed；本轮升级专项 74 passed

### [x] OPS-02 · 自动回滚只重建旧镜像，不恢复数据库备份

- 严重级别: P3
- 架构根因: ARC-08
- 计划任务: T4.1
- 证据: `platform-api/app/updater/engine.py:167-185` 的 `_abort_with_rollback` 只调 `_rollback(from_version)`；`updater/service.py:_do_rollback` 只 `compose up`，没有 `restore.sh`/DB dump 恢复。
- 影响: 跨不可逆迁移时，旧应用配新库可能启动失败或数据不一致；所谓“自动回滚”并不完整。
- 验收标准: 升级 manifest 标记迁移是否可逆；不可逆升级前强制备份并阻止自动回滚；可逆升级恢复 DB；回滚后 `/api/system/version` 与数据校验通过。
- 修复方向: 升级计划包含 DB compatibility；失败路径执行 restore；明确人工恢复边界。
- 关闭记录: [evidence:OPS-02] 2026-10-21 · Evidence: 引擎的 `restore` 与 `reversible` 契约要求失败路径先恢复数据库再切回旧镜像；恢复失败或无备份时不声称已回滚，不可逆迁移阻止自动回滚。`_do_restore()` 从升级 tar 包读取 `manifest.json`/`db.dump` 并用 `pg_restore --clean --if-exists` 恢复。真实 Docker 卷恢复已在 OPS-12 完成；`tests/test_upgrade_rollback_db.py` 4 passed（恢复先于镜像切换、恢复失败、不可逆阻止、缺少备份），`tests/test_updater_restore_archive.py` 3 passed（归档契约与 pg_restore 调用） · Regression: `uv run pytest tests/test_upgrade_engine.py tests/test_upgrade_health_version.py tests/test_updater_sidecar.py tests/test_upgrade_rollback_db.py tests/test_updater_restore_archive.py -q` -> passed；本轮升级专项 74 passed

### [x] OPS-16 · 自动回滚只恢复数据库，未恢复 data 卷却仍报告完整成功

- 严重级别: P2
- 架构根因: ARC-08
- 计划任务: T4.1
- 证据: 2026-10-21 对抗性复审确认升级备份 manifest 包含 `data.tar.gz`（封面、媒体与 `secret.key`），但 `_do_restore()` 只读取 `db.dump` 并执行 `pg_restore`；数据归档既未校验也未恢复。引擎随后仍把终态写成 `rolled_back` 并展示“已自动回滚”。`docker-compose.yml` 还把 data 卷以 `:ro` 挂给 updater，代码层没有可用的写入路径。
- 影响: 数据库回到升级前，但 data 卷仍可能停留在升级后状态；凭证密钥、封面和媒体文件与数据库行不一致。用户看到“完整回滚”后会停止排查，恢复窗口被错过；对 NAS 这类真实数据部署属于高风险盲区。
- 验收标准: 备份缺 `db.dump` 或 `data.tar.gz` 任一都必须在改动数据库前拒绝；data 归档在恢复前完成结构校验；数据库和 data 卷分别报告恢复事实；只有两半与旧镜像都恢复才显示 `rolled_back`，否则显示部分回滚并给出人工恢复指令；发布边车使用刚构建主镜像的 digest。
- 修复方向: 恢复服务返回 `db_restored/data_restored` 双事实；Compose 给边车可写 data 卷；data 恢复采用卷内 staging + 原子换入；引擎新增 `partially_rolled_back` 终态与前端承接；归档和卷恢复都要有真实执行证据。
- 关闭记录: [evidence:OPS-16] 2026-10-21 · Evidence: `_do_restore()` 在动库前要求 `manifest.json`、`db.dump`、`data.tar.gz` 同时存在且被 manifest 声明，并校验嵌套归档非空可解；`_restore_data_volume()` 从 Compose resolved model 解析真实卷名，在目标卷内 staging 解压后原子换入，失败不先清空活数据；`docker-compose.yml` 的 updater data 挂载改为可写。回滚顺序固定为“旧镜像预检（可拉取）→ 停 API/worker → 恢复库 → 恢复 data → 完整恢复重启两者；部分恢复只重启旧 API、worker 保持停止”；引擎以 `db_restored/data_restored` 两个事实判定终态，仅两半和旧镜像都成功才 `rolled_back`，data 失败为 `partially_rolled_back`；`Settings.vue` 显示恢复步骤与人工处理提示。隔离 Docker 卷演练中，升级后损坏的 `marker.txt`、删除的 `media/cover.txt` 与 `secret.key` 均恢复为备份内容，升级新增的 `junk/orphan.txt` 被移除，证据 `docs/plans/evidence/2026-10-21-updater-data-rollback/result.json`；`tests/test_updater_restore_archive.py` 5 passed、`tests/test_upgrade_rollback_db.py` 7 passed（含数据卷失败的部分回滚和旧镜像预检失败不停止服务）；发布流水线 updater 改为以本次主镜像 digest 为 BASE_IMAGE，`tests/test_deployment_contract.py` 20 passed，含 Dockerfile 的 uv 构建器固定为 `0.13.4`；升级/回滚专项 61 passed · Regression: `uv run pytest tests/ -q --disable-warnings -rs` -> 1195 passed, 2 skipped（两项需 XSAI_TEST_PG_URL）

### [x] OPS-03 · 宣传片审计器可跳过关键项仍 `pass=true`

- 严重级别: P3
- 架构根因: ARC-08
- 计划任务: T4.2
- 证据: `promo-video/scripts/audit_video.py:405-456` 与 `promo-video-pipeline/scripts/audit_video.py:412-469`：节拍分析异常只写 `beats.error`，不进入 `verdict`；未传 `--scale-windows/--playback/--typing/--countup` 时对应检查根本不执行。
- 影响: 没做真实播放/打字/数字连续性检查也可能通过，验收报告不可信。
- 验收标准: 必需检查缺失=失败；可选检查显示 `skipped` 且退出码非 0；报告记录 requested/skipped；CI 使用完整命令。
- 修复方向: 显式 `required_checks` 配置；`pass` 只由已执行且通过的必需项决定；统一两份脚本。
- 关闭记录: [evidence:OPS-03] 2026-10-21 · Evidence: canonical 审计器的 `apply_check_policy()` 显式记录 `required/executed/skipped/missing_required/unknown_required/failed_or_skipped`；必需检查缺席、`--required-checks` 名字拼错、可选检查跳过但没有显式 `--allow-skipped`，都不会得到 `pass=true`。节拍分析异常不会伪装成已通过。真实成片 `stargather-promo-v9.mp4` 审计：必需项 `motion/audio/spec/beats` 通过；未指定可选检查时 `pass=false`（退出码 1），加 `--allow-skipped` 后 `pass=true`（退出码 0）。证据 `docs/plans/evidence/2026-10-19-promo-audit/audit-v9.json`、`audit-v9-allow-skipped.json`；`tests/test_audit_policy.py` 6 passed（含未知必需检查名） · Regression: `cd promo-video-pipeline && python3 -m pytest tests/test_audit_policy.py -q` -> 6 passed

### [x] OPS-04 · 两份 `audit_video.py` 已漂移

- 严重级别: P3
- 架构根因: ARC-08
- 计划任务: T4.2
- 证据: `promo-video-pipeline/scripts/audit_video.py` 支持 `--expect-res/--dur-tol`，`promo-video/scripts/audit_video.py` 没有；两者 BGM 查找逻辑也不同。
- 影响: 同一成片在不同目录得到不同结论，维护者不知道哪份是权威。
- 验收标准: 只有一份 canonical 实现；另一份是薄 wrapper；两份对同一输入输出一致；有差异测试。
- 修复方向: 将通用审计器放 `promo-video-pipeline/scripts/`，`promo-video` 只保留项目配置/包装。
- 关闭记录: [evidence:OPS-04] 2026-10-21 · Evidence: `promo-video/scripts/audit_video.py` 已是薄 wrapper，通过 `runpy.run_path` 转发到 canonical `promo-video-pipeline/scripts/audit_video.py`；两份不再各自维护判定逻辑。`test_wrapper_and_canonical_share_cli_contract` 验证共享 CLI 参数，策略测试 6 passed · Regression: `cd promo-video-pipeline && python3 -m pytest tests/test_audit_policy.py -q` -> 6 passed；wrapper 与 canonical 共用同一实现

### [x] OPS-05 · 官网部署脚本不校验 `/demo/`

- 严重级别: P3
- 架构根因: ARC-08
- 计划任务: T4.2
- 证据: `site/deploy-hk.sh:32-39` 只校验 `/`、`/mobile.html`、GSAP 和一张图；站点多处链接 `/demo/`（`site/index.html:567,588,968`），但部署不验证演示站。
- 影响: 官网发布成功但“在线演示”404，用户第一入口断链。
- 验收标准: 部署脚本校验 `/demo/`、demo snapshot 和关键资源；失败即非 0；记录线上响应。
- 修复方向: 增加 smoke 清单；把 demo 部署纳入同一发布验收。
- 关闭记录: [evidence:OPS-05] 2026-10-21 · Evidence: `site/deploy-hk.sh` 在部署前检查 `platform-api/web/dist-demo/index.html`、`demo-data/snapshot.json` 和入口页引用的全部指纹资源（实测解析到 2 个资源均存在）；部署后 smoke 清单包含 `/demo/` 与 `/demo/demo-data/snapshot.json`，任一非 200 立即非 0。脚本通过 `bash -n`，本地产物校验通过 · Regression: `bash -n site/deploy-hk.sh` -> OK；本地 demo 入口和 snapshot 解析通过

### [x] OPS-06 · 合规文档“不公开分发”与公开仓库/在线演示不一致

- 严重级别: P3
- 架构根因: ARC-08
- 计划任务: T4.2
- 证据: `docs/license-and-usage-compliance.md:1-20` 写“不公开分发、不开源、不对外发布”；`site/index.html:975` 公开 GitHub 产品仓库，页面提供 `/demo/`。
- 影响: 许可证/用途声明与实际状态矛盾；对外发布时无法证明合规边界。
- 验收标准: 明确当前发布状态；若公开，重新评估第三方许可证、隐私、数据保留和商标使用；文档与官网一致。
- 修复方向: 法务/产品确认发布口径；更新合规文档与 README；必要时限制 demo 数据。
- 关闭记录: [evidence:OPS-06] 2026-10-21 · Evidence: 项目所有者确认本项目按**私有、内部部署**处理，不按公开开源项目验收许可证、商标或社区分发口径。`docs/license-and-usage-compliance.md` 已把用途声明写成私有边界：不公开分发、不做开源授权、不售卖/不提供对外 SaaS，GitHub 与 `/demo/` 仅是内部协作和界面预览，不构成公开授权；同时保留第三方版权与非商业限制。`scripts/check_compliance_state.py` 改为校验这组私有边界条款、MediaCrawler 非商业声明与第三方版权留痕，不再把公开仓库/演示站本身当作矛盾；当前输出 `private-deployment compliance boundary is intact`。 · Regression: `python3 scripts/check_compliance_state.py` -> exit 0；`python3 scripts/check_known_issues.py docs/known-issues.md --plan docs/plans/2026-10-17-platform-architecture-hardening-plan.md` -> ledger OK

### [x] OPS-07 · MCP 工具面测试因缺少 `mcp` 依赖被跳过

- 严重级别: P3
- 架构根因: ARC-08
- 计划任务: T4.2
- 证据: 2026-10-17 `uv run pytest tests/ -q -rs --disable-warnings` 结果 `863 passed, 1 skipped`；跳过项 `tests/test_skills_surface.py:58`，原因 `could not import 'mcp': No module named 'mcp'`。
- 影响: MCP 工具清单/签名/路由一致性没有在本次环境验证；发布可能带着不可用的 MCP 集成。
- 验收标准: dev/CI 安装 `mcp` 依赖；该测试不再 skip；`--self-check` 通过；工具清单与 Skills 路由契约一致。
- 修复方向: 将 `mcp` 加入 dev extra 或 CI 安装；把 skip 改为 fail（除明确平台限制）。
- 关闭记录: [evidence:OPS-07] 2026-10-21 · Evidence: `uv sync --extra dev --extra mcp --extra postgres --extra browser` 已安装 MCP SDK；`tests/test_skills_surface.py` 不再 skip，覆盖 14 个工具注册、Skills 路由存在性与方法可达。临时后端 `:9224` + 真实 API Key 执行 `python -m mcp_server.server --self-check` 成功列出 14 个工具（list_accounts/check_account/start_qr_login/poll_qr_login/update_cookie/create_crawl_task/list_crawl_tasks/trigger_sync/list_followed_creators/search_assets/get_transcript/get_analytics/export_assets/import_article） · Regression: `uv run pytest tests/test_skills_surface.py -q` -> passed；本轮全量回归无 MCP 缺依赖 skip

### [x] OPS-08 · 上游项目与工作区交付卫生未纳入门禁

- 严重级别: P3
- 架构根因: ARC-08
- 计划任务: T4.2
- 证据: 2026-10-17 `platform-api` 比 `origin/main` 多 1 个未推送提交；`MediaCrawler` 工作区有 2 个未跟踪图片；`wechat-article-exporter` 比 `origin/master` 多 1 个本地提交。上游项目的完整构建/测试本次未执行。
- 影响: 交付状态不透明；本地“看起来干净”的结论不成立；上游许可证/版本可能与文档漂移。
- 验收标准: 发布前记录每个子仓库 HEAD、dirty 状态、未推送提交；上游只读项目明确不纳入产品构建；有变更时记录来源与许可证。
- 修复方向: 增加 `scripts/check_workspace_state.sh` 或发布检查清单；不自动清理用户文件。
- 关闭记录: [evidence:OPS-08] 2026-10-21 · Evidence: 新增只读门禁 `scripts/check_workspace_state.sh`，逐个子仓库记录分支、HEAD、dirty 数与未推送提交，任一不干净返回非 0；实测 `platform-api` dirty=178、`MediaCrawler` dirty=2、`wechat-article-exporter` 未推送=1，门禁以 EXIT=1 暴露真实交付状态。脚本不清理用户文件，发布前必须由该门禁拦住脏工作区 · Regression: `bash scripts/check_workspace_state.sh` -> 退出码 1；门禁可重复执行且无写入

### [x] OPS-23 · 部分测试只在本机能过：依赖被 gitignore 的 `data/secret.key`

- 严重级别: P2
- 架构根因: ARC-08
- 计划任务: T4.2
- 证据: 2026-11-23 首次 v1.0.13 发布 CI（run `45271645992`）在 `tests/test_sqlite_hardening.py` 的 `test_desktop_perf_indexes_exist_after_migration` 与 `test_create_all_and_migration_indexes_match` 上失败，报 `alembic/versions/0018_model_access.py:265 RuntimeError: 模型接入迁移需要 PLATFORM_CREDENTIAL_ENC_KEY 或已存在的 credential key file；拒绝自动生成新密钥`，本地却一直是绿的。根因是这两个测试起子进程跑 `alembic upgrade head` 时直接继承 `os.environ`，而本机 `data/secret.key` 恰好存在——那是一个被 gitignore 的文件。同一份代码在 CI 挂、在开发机绿，是典型的「只在本机能过的测试」，最坏情况是发布卡住而无人能复现。
- 影响: 发布流水线在 lint/测试阶段假阴性或假阳性；开发者无法信任本地绿灯；真正原因（测试依赖开发机私有产物）被误读成产品缺陷，可能诱使错误地放宽迁移密钥校验这道安全门。
- 验收标准: 需要数据库迁移的测试自带完整、与开发机状态无关的运行环境；把 `data/secret.key` 移走后同一批测试仍然全绿；不通过 skip 或删除测试来「修复」；迁移本身对密钥的要求不得放宽。
- 修复方向: 测试显式注入一次性 `PLATFORM_CREDENTIAL_ENC_KEY`，并把 `PLATFORM_DATA_DIR` 指到 `tmp_path`，既脱离开发机密钥也不往仓库写东西。
- 关闭记录: [evidence:OPS-23] 2026-11-23 · Evidence: `tests/test_sqlite_hardening.py` 新增 `_alembic_env()` 与 `_run_alembic_upgrade()` 两个 helper，所有需要迁移的用例统一走它们：显式注入一次性 base64 密钥 `PLATFORM_CREDENTIAL_ENC_KEY`、`PLATFORM_DATA_DIR` 指向 `tmp_path/data`、`PLATFORM_AUTO_CREATE_TABLES=false`。验证方式是**真的把 `data/secret.key` 移到 `/tmp/secret.key.bak` 再跑**，6 passed，随后恢复原文件——即在纯净环境下同样通过，测试强度没有被削弱（仍然真实执行 `alembic upgrade head` 并校验索引存在与两条建库路径一致）。确认这不是产品缺陷：`docker-compose.yml` 会传密钥，NAS `.env` 已配置，`tests/test_upgrade_rehearsal.py:59`、`tests/test_init_db_convergence.py:37` 早已注入密钥。修复提交 `3129635`，CI run `45273626528` test+build 均 success，tag v1.0.13 打在 `3129635` 上 · Regression: `data/secret.key` 移走状态下 `python -m pytest tests/test_sqlite_hardening.py -q` -> 6 passed；恢复后全量 `1453 passed, 6 skipped`；发布流水线 v1.0.13 转绿

### [x] OPS-24 · MCP 三个 resource 全部读不出来，且错误原文到不了 agent

- 严重级别: P2
- 架构根因: ARC-08
- 计划任务: T4.2
- 证据: 2026-11-29 用真 MCP stdio 会话（`mcp` 2.x `stdio_client`）读三个 resource，全部失败：
  `breakdown://contract` → `json.decoder.JSONDecodeError`（该端点返回 `content-type: text/plain`，而 `mcp_server/server.py::_get` 无条件调 `resp.json()`）；
  `breakdown://rules/hook-criteria` → 端点返回 `{criteria,max_matches,text}`，resource 把 dict 当文本返回，类型不符；
  `breakdown://packet/1` → 后端 `404 {"detail":"素材不存在"}` 的 detail 被 `raise_for_status()` 丢掉。
  三者对客户端都只呈现一句 `Error reading resource` / `Error creating resource from template`，真实原因留在服务端日志。
  同源问题也影响工具：只读 Key 调 `claim_breakdown` 时 agent 只看到 `Error executing tool claim_breakdown`，看不到「需要 scope: breakdown」。
  上一轮验收（`docs/plans/evidence/2026-11-23-breakdown-external-mcp/`）未发现，因为那里的测试只断言「resource 注册了」，从不断言「读得出内容」。
- 影响: 接入提示词让 agent 去读 `breakdown://contract` 拿输出契约——它读到的永远是一句无信息量的错误，只能凭猜测产出报告，然后被 `validate_report` 逐条丢弃。资源层等于不存在，而界面上仍显示「规则资源 3」。
- 验收标准: 三个 resource 在真 stdio 会话里都能读出内容；后端非 2xx 时 agent 收到的是人话（含状态码与 detail）而非通用文案；有测试能在修复前复现失败。
- 修复方向: 分离 `_get`/`_get_text`；后端错误统一翻译成 `BackendError`，在注册边界转成 `ToolError`/`ResourceError`（MCP SDK 只对这两类保留原文）；`@mcp.tool()` 换成自带转译的 `@tool()`，避免新增工具漏写。
- 关闭记录: [evidence:OPS-24] 2026-11-29 · Evidence: 真 stdio 会话 `mcp_loop.txt` 显示 `breakdown://contract → ok=True 1134 字符`、`breakdown://rules/hook-criteria → ok=True 399 字符`；越权时 agent 收到 `权限不足（HTTP 403）：需要 scope: breakdown, operate, admin`；缺素材时收到 `目标不存在（HTTP 404）：素材不存在`。正向全流程 `flow.txt`：`pending → resource 料包 7567 字符 → claim → submit → status=done produced_by=external:accept-2026-agent`，非法判据被逐条丢弃并回报可用 id 列表。真 Chromium（截图 `ai-access.png`）显示「可用工具（19）」+ 3 个规则资源，console.error 0 / pageerror 0、1440 与 390 均无横向溢出。新增 5 条测试在修复前 5 failed、修复后全绿。完整报告 `docs/plans/evidence/2026-11-29-mcp-resource-fix/report.md` · Regression: `uv run pytest tests/test_agent_mcp_surface.py -q` -> 11 passed；`uv run pytest tests/ -q` -> 1492 passed, 2 skipped；`npm run typecheck` 通过、`npm run api:check` 提示 types 已是最新
- 遗留未验: 后端 422 契约路径仍无法从 MCP 侧触发（工具声明 `report: dict`，客户端在序列化阶段即拦截）；多 agent 并发抢占未压测；`transcript.truncated` 截断分支未触发

### [x] OPS-25 · `public/` 下的原样文件全被 SPA 回退换成 index.html，且没有任何断言在看 content-type

- 严重级别: P2
- 架构根因: ARC-08
- 计划任务: T0.2
- 证据: 2026-12-03 在隔离实例上换星算标志时发现「图片不显示但也不报错」。查 `app/main.py::_spa_fallback`：形参写成 `full_path: str = ""`，而 Starlette 1.x 的 `request_response`（见 `starlette/routing.py`）只把 `request` 传给 endpoint，**不会**把路径参数当关键字实参展开，于是 `full_path` 恒为空串、`candidate` 恒等于 static 根目录（不是文件），最终一律回 `index.html`。受影响的是所有不走 `/assets` hash 目录的原样文件：`/brand/*`、`favicon.ico`、`apple-touch-icon.png`、`icon-*.png`、`site.webmanifest`。**这不是本地问题**：v1.0.17 的 NAS 上 `/brand/login-illustration.png` 实测返回 200 + `text/html` + 1231 字节。之所以长期没被发现，是因为状态码是 200、页面不报错、`test_spa_static_boundary.py` 与 `test_frontend_cache_headers.py` 只断言「深链回 index.html」，从没断言过「`public/` 里的文件要原样回来」。浏览器对 `img` 拿到 `text/html` 只是静默渲染失败，控制台连错误都不出——「无页面报错」这类断言结构性地抓不到它。
- 影响: 品牌图、PWA 图标、`site.webmanifest` 在正式包里全部失效，页面看起来「丑一点」但没人知道为什么；PWA 安装入口与桌面图标一起坏掉。缓存头这条本来是上一个缺陷的修复目标，也因为整个分支从未命中而一直没有真正生效过。
- 验收标准: `public/` 下的原样文件按真实字节与真实 MIME 返回；不存在的路径仍然回退 `index.html`（SPA 深链不能变成 404）；原样文件同样 `no-cache`；上面三条都有能在修复前失败的回归测试。
- 修复方向: 路径参数一律从 `request.path_params` 取；去掉形参写法并注释原因，避免下一个人改回去；测试补 `brand/mark.png` 与 `site.webmanifest` 两个 fixture，同时断言 `content-type`、字节内容和「未知路径仍回退」。
- 关闭记录: [evidence:OPS-25] 2026-12-03 · Evidence: `_spa_fallback` 改为 `full_path = request.path_params.get("full_path", "")`，并保留既有的 `resolve()` + `is_relative_to(base)` 越界防护（`/%2e%2e/secret` 解码后仍被挡在 static 之外）。先写失败用例再改代码：`tests/test_frontend_cache_headers.py::test_public_file_is_served_verbatim` 在修复前红、修复后绿，`::test_unknown_path_still_falls_back_to_index` 保证修完深链仍是 200 + index.html；该文件 6 passed。隔离实例（`127.0.0.1:9188`，正式前端产物）实测 `logo: 200 37449 image/png`、`illus: 200 410933 image/png`、`manifest: 200 502`、`deeplink: 200 text/html; charset=utf-8`；真 Chromium 里页顶星算标志 `naturalWidth=185`、`complete=true`（裂图会是 0）。NAS 上还跑着旧行为，修复随下一版镜像投递 · Regression: `python -m pytest -q` -> 1526 passed, 2 skipped；`npm run check`（api:check + tsc --noEmit）通过；`npm run build:release` 成功
- 2026-12-03 补记（v1.0.18 已在 NAS 上走真实升级链路发布并复验）：升级前先抓了基线——`GET /brand/xingsuan-logo-dark.png` 返回 `200` + `text/html; charset=utf-8` + **1231 字节**，正文是 `<!doctype html>`（记录见 `platform-api/docs/plans/evidence/2026-12-03-release-v1.0.18/before-v1.0.17-brand-probe.txt`）。升级到 v1.0.18 后同一请求变成 `image/png` + **37449 字节**（= 仓库里那份文件的真实大小）；`/brand/xingsuan-logo-light.png` 34827、`/favicon-32.png` 1311 `image/png`、`/site.webmanifest` 502 `application/manifest+json`、`/brand/login-illustration.png` 410933 `image/png`，全部带 `no-cache`；不存在的路径仍是 `200 text/html` + index（SPA 深链没被弄成 404）。功能验收 **16/16 PASS**、前端回归 **16/16 PASS**，证据 `platform-api/docs/plans/evidence/2026-12-03-release-v1.0.18/`。判据关键是**量字节和 content-type**：只断言 `status===200` 在修复前也是绿的。

### [x] MCP-01 · MCP 只能在本机以 stdio 子进程接入：Docker/NAS 用户机器上没有源码，等于用不了

- 严重级别: P2
- 架构根因: ARC-01
- 计划任务: T0.2
- 证据: 2026-12-03 用户提出「你有没有考虑过局域网接入，还有图片中这种 Gemini 接入的方式」。核对现状：`mcp_server/server.py` 只走 `mcp.run(transport='stdio')`，接入向导要求的「platform-api 目录 → `uv sync --extra mcp` → 启动本地小进程」在 Docker 部署（NAS 是典型）上不成立——容器里没有 `uv`、用户也不该为了接 MCP 去容器里装工具链。同一批工具（43 个）对这部分用户等于不可用，而平台的首要目标是「账号登录态统一管理要快捷」。
- 影响: 只有源码安装的用户能用 MCP；Docker NAS 用户只能自己写脚本调 HTTP API。远程（局域网 / 反向代理 / 云端 Agent）完全无法接入。
- 验收标准: 客户端只填 URL + API Key 即可接入，工具与 stdio 版同源同数；鉴权复用同一套 Key（同表、同 scope、同限流、同审计），不能成为绕过限流的旁路；Host 头校验默认只放行本机（不改配置不会暴露到局域网）；未启用时不挂载且不影响启动；远程默认不允许写操作；Docker 镜像里该功能真的可用（含缺 SDK 时降级而非启动即崩）。
- 修复方向: 新增 `app/core/mcp_remote.py`，用 SDK 的 `streamable_http_app()` 挂精确 `Route`（`Mount` 要么 307、要么吞掉 SPA），前置 `BearerGuard` 用 `api_auth.authenticate_scope` 逐请求校验并把 Key 放进 `ContextVar`；外层 FastAPI 必须转接子应用 lifespan；工具转发地址改用请求 Host 推出的自身端口（不用 `settings.port`）；写操作开关放在 `_post`（所有写的唯一出口）。
- 关闭记录: 2026-12-03 · **已在 NAS 上端到端跑通并验收**（v1.0.21，公网 HTTPS 经香港转接到 NAS 独立实例）。Evidence: 本地隔离实例上 `/mcp` 缺 Key → 401 + `WWW-Authenticate`、假 Key → 401、有效 Key → 200 并列出 43 个工具、`list_accounts` 返回 `{"items":[],"count":0}`、`read` Key 调写工具 403「需要 scope: operate, admin」、伪造 Host → **421 Invalid Host header**。`tests/test_mcp_remote.py` 15 passed。前端「AI 接入」页新增「本机进程 / 远程 URL」两种接入方式，`scripts/acceptance_mcp_remote_ui.py` 在真 Chromium 上对**两个实例**各跑一遍全 PASS：启用态（9331）与关闭态（9334）——后者要验的正是「开关关着时页面必须告警而不是生成一个假 URL」，断言写成「告警出现与否 == 后端 `remote.enabled` 的取反」而不是固定「不该出现」（固定写法只能在一个实例上成立）。`/api/agent/manifest` 新增 `remote` 字段，前端据此渲染，不在前端猜。· **NAS 实测（这是本条关闭的依据）**：`https://mcp.xsai5.xyz/mcp` → 香港 nginx（只中继 `/mcp`，其余 404）→ SSH 反向隧道 → NAS 独立容器 `platform-api-mcp`（`127.0.0.1:9101`，非主栈 9100）。7/7 断言全通过：TLS 证书 `CN=mcp.xsai5.xyz`、`/healthz` 200、根路径 404（不暴露 NAS 网页）、无 Key 401、假 Key 401、有效 Key 列出 **43 个工具**、`list_accounts` 返回**真实账号数据**（证明 Key 校验与工具转发打的是本实例自己的库，不是主栈）、写工具被挡且错误里点名 `PLATFORM_MCP_REMOTE_ALLOW_OPERATE`。用**真实 MCP 客户端 SDK**（不是 curl）握手也通过：`server_info=xsai-platform`、43 工具、`list_accounts` `is_error=False`。同一套断言从 NAS 内网与从本机经公网各跑一遍，均 7/7。Host 校验未被放宽：伪造 Host → 421、回环直连 `127.0.0.1:9101` → 421，只有白名单域名放行。调度器未重复：独立实例只有 2 条 GC 任务（`cleanup_browser_sessions` / `cleanup_fetch_cache`），主实例 5 条全保留；`PLATFORM_ACCOUNT_CHECK_INTERVAL=0`、`PLATFORM_SUBSCRIPTION_SCAN_INTERVAL=0`。自助恢复演练：香港侧踢断隧道 → systemd 10 秒内重连、端口恢复监听；`systemctl restart docker`（等价整机重启）后独立实例与主栈全部自动恢复，恢复后再跑一遍断言仍 7/7。主栈回归：`/api/overview`、`/accounts`、`/subscriptions`、`/crawl-tasks`、`/ai/providers`、`/agent/manifest` 全 200，worker 正常运行，`db_in_sync=true`（v1.0.20→v1.0.21 无新迁移，`db_revision` 仍 0036）。· **验收中发现并修掉第 4 个真实缺陷（本地验收没暴露）**：`build_allowed_hosts` 对裸主机名只补 `host:*`，而 HTTPS 走 443 时客户端发的 Host **不带端口**（`mcp.xsai5.xyz`），SDK 精确匹配 → 配置完全正确却每个请求 421。实测：`allowed=['mcp.xsai5.xyz:*']` 时 `_validate_host('mcp.xsai5.xyz') is False`、`:443` 才是 True。修法为裸主机名展开成 `host` 与 `host:*` 两条（只补裸名会挡掉 `:9100` 直连，只补 `:*` 会挡掉 HTTPS），IPv6 按方括号判端口；原测试 `assert build_allowed_hosts("192.168.2.4") == ["192.168.2.4:*"]` 把这个缺陷固化成了预期，已改为直接调用 SDK 的 `TransportSecurityMiddleware._validate_host` 断言放行/拒绝两端。前三个缺陷（`_build()` 先 import SDK 再判开关、端点地址输入框绑空 ref、`.gfield-note` flex 撑爆窄屏）见 v1.0.21 提交。Dockerfile 同步补 `COPY mcp_server/` 与 `--extra mcp`。文档：`docs/mcp-integration.md` 增「只填 URL」一节，新增 `docs/mcp-public-deployment.md`；NAS 侧运维手册在 `/vol1/1000/docker/platform-api-mcp/README.md`。**限制如实记录（不因关闭而抹掉）**：(1) 平台**没有** OAuth 授权服务器（无 `/authorize`、`/token`、`/.well-known/oauth-*`），Gemini「Cloud MCP」只给 Server URL + OAuth 客户端 ID/密钥、没有填自定义请求头的地方，因此 **Gemini 那种接法仍无法直接连通**，`docs/mcp-public-deployment.md` §0.1 把这条边界写在最前面并给出三条路；(2) 远程通道默认只读，写操作需显式开 `PLATFORM_MCP_REMOTE_ALLOW_OPERATE=true`，NAS 上保持关闭；(3) 公网入口依赖 NAS → 香港的 SSH 反向隧道这一条链路，香港那台机器是单点。· Regression: `python -m pytest -q` -> **1573 passed, 2 skipped**（含 Host 白名单修复后的 15 条）；`npm run build:release` 成功；`python scripts/generate_api_types.py --check` 无漂移。
- 2026-12-03 补记（Gemini 接法打通 + 「取数 → 爆款拆解 → 落成文档」整链验收）：上面限制 (1)「平台没有 OAuth 授权服务器、Gemini 那种接法仍无法直接连通」已解决，但**解法不是内置、而是外挂**。过程如实记录：先做进了 platform-api 本体（4 张表、665 行、一条数据库迁移、`api_auth` 里并行的身份通道），跑通后按用户要求改为独立进程——OAuth 是「某个客户端的接入形状」，不是平台能力，只有 Gemini 这类不能填请求头的客户端需要它；做进本体等于让所有部署（包括不接 Gemini 的）都背这张迁移和四张表。现在形态是 `mcp-oauth-gateway/`：对外演标准 OAuth 2.1 授权服务器（`/authorize` + `/oauth/consent` + `/token` + `/register` + `/revoke` + 两份 `/.well-known` 元数据，授权码 + PKCE S256，令牌只存 sha256），对内拿**一把普通 `sk-` API Key** 转发到`platform-api` 的 `/mcp`。**platform-api 一行源码都不用改**，权限严格等于那把 Key 的scope，网关不放大也不另立模型。限制 (2) 的边界同时收窄：`claim_breakdown` / `submit_breakdown_report` / `release_breakdown`（breakdown scope 的协议本体）与 `export_assets`（纯读取，只借 POST 传 id 列表）在 `PLATFORM_MCP_REMOTE_ALLOW_OPERATE=false` 下**可用**，账号登录态与采集任务类的写操作仍然照拦。Evidence: `mcp-oauth-gateway/scripts/acceptance_gemini_style.py` 真起 platform-api + 网关两个进程，用**真实 MCP 客户端 SDK** 按 Gemini 的方式接入，**14/14 全 PASS**：读元数据（issuer 逐字符相等）→ 读受保护资源元数据 → 动态注册 → `/authorize` 只给同意页不给授权码 → 管理员确认后拿到授权码（state 原样回传）→ 授权码 + PKCE 换令牌 → 经网关 MCP 握手（`xsai-platform`, 43 tools）→ 工具清单与上游同源 → 调真实工具 `list_accounts` 得到 `{"items":[],"count":0}` → 列表信封一致 → 撤销令牌后立即 401。另 26 条单测覆盖协议与转发两头，其中转发测试**起真的上游服务**而不是 mock：断言上游收到的 Authorization **就是上游 Key**、客户端令牌没被带过去、`Mcp-Session-Id` 双向透传、SSE 逐块流式、上游调试头被白名单拦掉。**这一条链跑出四个此前只在真实转发下才暴露的缺陷（均已修，且都留在 platform-api，与 OAuth 无关）**：(a) `_post` 按 HTTP 动词拦写，把 breakdown 协议本体一起拦掉，远程通道（Docker/NAS 用户唯一的那条）上外置拆解整体失效——改为 `remote_ok=<理由字符串>` 显式开口，默认仍 fail-closed，逼下一个加写工具的人先写清爆炸半径。(b) 旧做法依赖`ContextVar` 跨请求传身份，而它**不跨真实 HTTP 回环请求**，表现为「握手全绿、工具调用全 401」；外挂方案根本不需要这条通道——转发时把令牌换成 Key 即可，身份问题从架构上消失。(c) `get_asset_comments` 返回 `comments`，其它列表工具返回 `items`，客户端按 `items` 读会把 5 条读成 0 条——在 MCP 工具边界归一成 `{"items","count","total","offset"}`，后端契约不动（`web/src/pages/Assets.vue` 正在用 `comments`）。(d) 导出文档只有标题/摘要/标签/转录，**既没有互动数据也没有拆解结论**，等于「数据拿到了、拆解做完了、结果带不走」——新增 `app/services/breakdown_doc.py::render_breakdown_markdown` 与 `format="breakdown"`，未完成的拆解进 `skipped` 并写明原因（`拆解未完成（status=pending）`），不悄悄消失。修 (d) 时又挖出「同一条格式白名单写了三份」：`api/skills.py` 那份 `ExportBody` 把格式限死在 md/json，MCP 转发过来的 `breakdown` 在**那一层**被 422，而错误详情在转发链上看不见，表现为「导出成功但文档 0 字符」，白查了两轮——删掉重复模型、`skill_export_assets` 直接复用 `assets.ExportRequest`，`EXPORT_FORMATS` 成为唯一白名单。Regression: `python -m pytest -q` -> **1583 passed, 2 skipped**（回退内置 OAuth 后，保留上述四项产品修复）；`python scripts/generate_api_types.py --check` 无漂移；`mcp-oauth-gateway` 单测 26 passed；端到端验收 14/14。
- 2026-12-04 补记（网关上公网 + 三个只在真实拓扑下才暴露的坑）：网关已经部署在 NAS 上并对外可用，**Gemini 的 MCP 连接器现在能直接填表接入**。对外地址 `https://mcp-gw.xsai5.xyz`，链路是 `Gemini → 香港 nginx → SSH 反向隧道 :9300 → NAS 上的 mcp-oauth-gateway 容器 → platform-api-mcp:9100/mcp`。老的 `mcp.xsai5.xyz`（直连 API Key，只中继 `/mcp`）一个字节没动，两条路并存。**关于用户问的「`fnos.xsai5.xyz` 是否要改指香港地址」：不要改，也不该改** —— 它是飞牛管理界面（A 记录 `192.168.2.4` + AAAA 公网 IPv6），另有一个 `fnos-cf` 走 Cloudflare Tunnel；把它改指香港等于把 NAS 后台公开到公网，纯亏。Cloudflare Tunnel 与 MCP 链路本来就是两条独立的路。网关另开了 `mcp-gw` 子域，**刻意不走 CF 代理**（`proxied=False`）——CF 会缓冲 SSE，MCP 的流式响应会被攒住。Evidence: `mcp-oauth-gateway/scripts/acceptance_public.py` 完全从公网按 Gemini 的方式接入，**18/18 全 PASS**：元数据 issuer 与公网地址逐字符相等 → 受保护资源指向 `/mcp` → 未授权 401 且带 `resource_metadata` → 动态注册 → 同意页可开且**错误管理员密码被 401 拒** → 正确密码 302 回跳拿授权码 → 换令牌 → 真实 MCP SDK 握手（`xsai-platform`）→ 工具清单非空 → `list_accounts` / `search_assets` 拿到 platform-api **真实数据** → 授权码不可重放 → 重放连带撤销令牌（安全设计，实测 401）。**三个只在真实拓扑下暴露的缺陷（均已修）**：(a) **网关转发丢了 `Host` 头** → httpx 按上游 URL 自动填成服务名 `platform-api-mcp:9100` → platform-api 的 DNS-rebinding 白名单只认外部域名 → 一律 `421 Invalid Host header`。恶劣之处是元数据、注册、同意页、令牌全都成功，**只有工具调用失败**，错误信息完全指不到 Host 这一层。修法是新增 `GATEWAY_UPSTREAM_HOST`（填上游白名单里已有的外部域名，不必为迁就网关放宽白名单），并把假上游改成**真的校验 Host**（对标 platform-api 行为）；把修复注释掉时该用例与另外三条一起失败，证明它抓得住。(b) **香港 `mcptunnel` 公钥的 `permitlisten` 写成逗号列表 `"9101,9300"` 是非法值**（`man sshd` 明确多端口要写成重复的 `permitlisten=` 选项），sshd 会把整条公钥判为不可用**并静默跳过** → 认证回退密码 → 两次密码失败 → **fail2ban 封掉家宽 IP** → 隧道彻底连不回来（连带把原本正常的 9101 一起打断）。已改成 `permitlisten="9101",permitlisten="9300"`；这也解释了「为什么重启隧道会把自己锁在门外」。运维上要记住：NAS 与开发机共用同一个家宽出口 IP，一旦被封两处同时失联，只能从别的机器（如 `nexai-vps2`）带 key 跳进去 `fail2ban-client set sshd unbanip <ip>`。(c) **v1.0.21 镜像的导出格式白名单只到 md/json**，本地已加 `breakdown` 但未发版；同时 `PLATFORM_MCP_REMOTE_ALLOW_OPERATE=false` 这个粗粒度总闸把「导出文档」和「认领/回传拆解」一起当写拦掉，整条链断在「取数成功、出文档失败」。**处置（未发版）**：NAS 上把该开关置 `true`，但真正的护栏是**上游 Key 的 scope**——网关那把 Key 只有 `read` + `breakdown`，实测九个危险写端点（建采集任务 / 账号检查 / 删素材 / 处理素材 / 导文章 / 重试任务 / 跑采集任务 / 改采集任务 / 扫码登录路由）**全部 403**，而导出与拆解正常放行。结论写死在 compose 注释里：**那把 Key 的 scope 就是整条链的权限上限**，要让远程能写必须先在平台给它加 `operate`，那是显式的第二次决定。**剩余已知边界（如实记录）**：`format="breakdown"` 的导出仍 422（要等 v1.0.22 带那个修复上线）；但已实测**可用替代路径**：`get_asset_detail` + `get_breakdown` + `get_asset_comments` 三个只读工具取料，由客户端用同一份 `render_breakdown_markdown` 渲染，已产出 410 字符的完整拆解文档（含数据在前、结论在后、评分、钩子、评论依据），**不依赖任何未发版的修复**。另 `409 拆解前置未完成：需要先完成视频理解` 是业务状态而非故障。Regression: `mcp-oauth-gateway` 单测 **27 passed**（新增 Host 用例）；公网端到端 **18/18 PASS**；原有 `mcp.xsai5.xyz` 在隧道修复后复测：`/healthz` 200、`/mcp` 401 带 `WWW-Authenticate`，未被本次改动影响；platform-api 主栈容器全程未重启。
- 2026-12-04 补记（局域网管理员级直连：用户问「本机能不能连飞牛 MCP 做管理员级管理」）：**能，已实测 9/9 通过，且 platform-api 源码零改动、未发版**。`platform-api-mcp` 端口映射从 `127.0.0.1:9101:9100` 改为 `0.0.0.0:9101:9101` 并显式 `--port 9101`，`PLATFORM_MCP_ALLOWED_HOSTS` 增加 `192.168.2.4:9101`。本机（`192.168.2.7`）直连 `http://192.168.2.4:9101/mcp`，用一把新建的 `read+operate+admin` Key（`nas-admin-local`，明文只在开发机 `/tmp`，600）可列 43 个工具、读到真实账号与素材、`refresh_asset_metrics` 真写成功、`delete_asset` 不再被 scope 拦（撞不存在的 id 返回「素材不存在」而非「权限不足」）、`start_qr_login` 放行后被抖音风控拦（业务侧限制，恰好反证请求真打到平台）。**挖到并修掉一个只在「局域网直连」下才暴露的缺陷**：`app/core/mcp_remote.py::_scope_port()` 把**请求 Host 头里的端口**当成「本进程监听端口」，工具转发打 `http://127.0.0.1:<该端口>`；走香港隧道时 Host 是 `mcp.xsai5.xyz`（443 不写端口）→ 取不到 → 回落 `PLATFORM_API_BASE`（恰好 9100，**恰好对**）；局域网直连时 Host 是 `192.168.2.4:9101` → 去连容器内的 `127.0.0.1:9101` → 容器只听 9100 → `Connection refused`（容器内实测 9100→200、9101→拒连）。恶劣之处：握手、列工具、`healthz` 全绿，只有真调工具失败，报错写的是「连不上后端」而完全指不到端口映射。修法是让宿主端口 == 容器端口（`9101:9101` + `--port 9101` + `API_BASE`/`healthcheck` 同步 9101），两条路同构，不需要改代码。**这是有意的安全姿态改变，边界必须留档**：端点从「只经隧道 + TLS」变成「整个局域网可达」，护栏只剩 Key 的 scope；已实测反证——同一端点换 `read`-only Key，`delete_asset`/`create_crawl_task`/`process_asset`/`update_cookie` 四个管理工具**全部 403「需要 scope: operate, admin」**（探针 Key 用完即删）。退回原姿态：`ports` 回 `127.0.0.1:9101:9101`、删掉 `ALLOWED_HOSTS` 里那条局域网项。Evidence: `docs/plans/evidence/2026-12-04-lan-mcp-admin-access/`（`admin_ops.txt` 9/9、`public_regress.txt` 2/2、`scope_probe.txt` 4/4、`README.md` 含改前改后对照表与回退步骤）。Regression: 香港隧道那条老路用真 MCP SDK 复测 **2/2 PASS**（`list_accounts` 拿到真数据，证明 `PLATFORM_API_BASE` 未写错）；公网网关 `mcp-gw.xsai5.xyz` `/healthz` 200、issuer 未变；主栈 `platform-api` 网页 200、容器未重启；三条路（NAS 回环 9101 / 局域网 9101 / 公网 healthz）各 200。

### [x] API-01 · 跨端点复用靠「直接调用路由函数」，FastAPI 的 `Query` 默认值是对象、恒为真，端点静默返回错数据

- 严重级别: P2
- 架构根因: ARC-07
- 计划任务: T2.3
- 证据: 2026-12-04 排查「前端开关和后端动作到底接没接线」时发现：NAS 上有 238 条有效 creator 订阅（`select count(*) from subscription where source_type='creator' and deleted_at is null` → 238），`GET /api/skills/accounts/1/sync-switches` 也报 `followed_count: 238`，但 `GET /api/skills/followed-creators` 返回 `[]`、MCP 工具 `list_followed_creators` 返回 `{"items":[],"count":0}`，HTTP 一律 200，日志无错误。根因在 `app/api/skills.py::skill_list_followed_creators`：它为复用投影逻辑**直接调用** `app/api/followed_creators.py::list_followed_creators`，而后者签名是 `archived: bool = Query(False)`。FastAPI 只在走 HTTP 时才把 `Query` 对象解析成值；直接调用拿到的是 `Query(False)` 对象，`bool(Query(False)) is True`（实测），于是恒走「只看归档」分支。归档数为 0 → 空列表。这条 bug 无法靠「接口通不通」的测试发现：现有 `tests/test_skills_surface.py::test_every_skill_route_reachable_with_key` 只断言 `status_code != 405`，空数组照样过。
- 影响: AI/外部 Skill 通道上的「关注博主」长期是空的，且**没有任何报错**——agent 会认为用户没关注任何人，据此跳过同步决策；MCP 接入文档还写着「返回的 id 可直接传给 trigger_sync」，实际永远拿不到 id。同时这是一个**模式性隐患**：`app/api/skills.py` 里有 28 处绕过 FastAPI 直接调用其它路由函数，任何一处漏传带 `Query`/`Body`/`Path` 默认值的参数都会复现同类静默错误。
- 验收标准: 跨端点复用必须调用**不依赖 FastAPI 参数解析**的业务函数；有测试在修复前能复现（内容断言，不是状态码断言）；有一套能自动发现「直调路由函数且漏传特殊默认值」的检查。
- 修复方向: 把投影逻辑抽成纯业务函数 `list_followed_creators_projection(db, *, platform, account_id, archived)`，路由函数只做「解析参数 → 调它 → 返回」，`skills.py` 改调业务函数。另写一段 AST 审计脚本：解析 `skills.py` 的全部 `from app.api.X import f`，对每个被直调的函数取其 `Query/Body/Path/Header/Form` 默认参数，与调用处实际传入的关键字参数比对，漏传即报。
- 关闭记录: 2026-12-04 · Evidence: 修复前在内存 SQLite 里造 1 条 creator 订阅，`list_followed_creators(platform=None, account_id=None, db=db)` 直调返回 `len=0`（复现）；抽出 `list_followed_creators_projection` 后直调返回 1 条。新增 `tests/test_followed_creators_api.py::test_skills_followed_creators_returns_live_rows_not_archived`，断言 `{author_name} == {"老饭骨","影视飓风"}` 且归档后活列表只剩 1 条、`archived_at is None`——断言的是**内容**，修复前该用例失败（`assert set() == {'影视飓风','老饭骨'}`），修复后通过。AST 审计脚本 `/tmp/audit_defaults.py` 全量扫描 `app/api/skills.py` 的 28 处直调：修复前 `followed_creators.list_followed_creators` 漏传 `archived`（1 处），修复后 **0 处漏传**（其余 6 个带特殊默认值的直调函数 —— `analytics_creators`、`analytics_keywords`、`list_comments`、`list_runs`、`get_job_logs`、`list_jobs` —— 均显式传参）。· Regression: `python -m pytest tests/test_followed_creators_api.py tests/test_skills_surface.py -q` -> **36 passed**；全量 `python -m pytest -q -p no:randomly` -> **1589 passed, 2 skipped**（304.94s）。· 范围边界（如实记录）：本轮证据全部来自本地源码与内存 SQLite；NAS 上在跑的 v1.0.21 镜像仍带此 bug，要等下次发版才修好，修复上线后应在 NAS 上用 MCP 探针复测 `count > 0`。

### [x] SYNC-02 · 「同步」被拆成两个开关，只开前一个会产出素材库里永远看不见的孤儿内容

- 严重级别: P1
- 架构根因: ARC-07
- 计划任务: T2.3
- 证据: 2026-12-04 用户提出「我打开了同步等于不会下载，那么下载按钮的开关在什么位置呢」「这逻辑也太混乱了，这么多开关谁能看清楚，做一下收拢，打开同步按钮就等于下载」。排查发现这不是界面措辞问题，而是**两层字段只有一个消费者**：`subscription.sync_videos` 决定要不要拉博主投稿（`app/core/scheduler.py:96`、`app/services/sync_service.py:65`），`subscription.auto_download` 决定拉到新内容后要不要建 `media_asset` 并排下载任务（`app/services/sync_service.py:115` 是**全系统唯一**创建 asset 的路径）。只打开前者时，内容写进 `content_item`、`media_asset` 里没有行；而素材库 `GET /api/assets` 是 `select(MediaAsset, ContentItem).join(ContentItem, ...)`（`app/api/assets.py:251`），没有 asset 行就**永远查不到**。用户看到的是「同步成功、素材库空」。NAS 实测存量：2026-11-22 → 2026-12-02 期间 **133 条内容没有任何 asset 行**；同期 239 条 creator 订阅里 `auto_download` 为真的 **0 条**。前端还把这个实现细节原样暴露成两个开关（卡片上的「关注关系」+ 弹窗里的「自动下载」），用户必须先理解两层模型才能完成一件「我要下这个博主的视频」的事。
- 影响: 用户按字面理解打开「同步」后，既没拿到视频，素材库也拿不出证据——同步看起来成功了，实际什么都没落地。这类半吊子行还会一直占着 `content_item`，`only_new` 判重会把它们当「已入库」，后续即使打开下载也不会补下，等于永久丢失。
- 验收标准: 一个开关表达一个意图——打开博主同步就必须真的下载到素材库；三个写入入口（关注博主 PUT、订阅 PATCH/PUT、Skill/MCP 通道）写其中一个字段时另一个必须同生同死；收拢后跑一次真实同步，内容必须能在 `GET /api/assets` 里查得到（端到端断言，不是字段断言）；归档/复原不得改动这个意图；非博主来源（收藏夹/点赞/合集）不被顺手加上第二层开关。
- 修复方向: 新增 `app/domain/subscription_switches.py` 作为**唯一**写口（`set_sync_intent` / `sync_intent_on` / `is_creator`），三个入口全部改调它；前端 `FollowedCreators.vue` 卡片只留一个同步开关，`toggleSync()` 同时写两个字段，弹窗收敛为单个「启用同步」并删掉独立的「自动下载」开关，新建/编辑表单默认值与提交值一律 `sync_videos == auto_download`。
- 关闭记录: 2026-12-04 · Evidence: 后端不变量 `app/domain/subscription_switches.py`，三个入口（`app/api/followed_creators.py` 的 PUT 与 `/sync`、`app/api/subscriptions.py` 的 create 与 `_apply_subscription_changes`）统一走它。新增 `tests/test_sync_implies_download.py` 9 passed，其中端到端用例走「调接口打开开关 → `run_subscription_sync` → 断言 `content_item` 2 条 **且** `media_asset` 2 条 **且** `GET /api/assets` 真能列出 2 条」；把 `set_sync_intent` 换回 `sub.sync_videos = ...` 后该文件 **4 failed**（`test_followed_creator_put_writes_both_switches`、`test_skill_channel_writes_both_switches`、`test_turning_sync_off_closes_both_switches`、端到端那条），证明测试抓得住而不只是陪跑。前端真 Chromium 验收 `scripts/acceptance_followed_sync_toggle.py` 在隔离实例上 **12/12 PASS**（`docs/plans/evidence/2026-12-04-followed-sync-toggle/report.json`）：卡片上同步开关只有 1 个、「关注关系」独立开关 0 个、列表页「自动下载」控件 0 个；真实鼠标点开后 `sync_videos` 与 `auto_download` **同时**变 true（`{"sync_videos": true, "auto_download": true}`），再点一次同时回 false；弹窗只剩「启用同步」，无「自动下载」「关注视频」；console.error / pageerror / 5xx 全为 0。截图 `after-on.png`、`after-off.png`、`dialog.png`。**验收中顺带修掉一个真实缺陷**：`FollowedCreators.vue` 的 `activePlatform` 写死 `'douyin'`，只有 B 站账号的用户一进页面就落在空 tab 上，看到「这个账号下还没有跟踪任何来源」——明明库里有 3 个博主；改为 `syncAccountSelection()` 在当前平台无账号时跳到第一个真有账号的平台（首次验收就因此拿不到卡片，修后才跑通）。· Regression: `python -m pytest tests/ -q -p no:randomly` -> **1598 passed, 2 skipped**（274.20s）；`npm run typecheck` 通过；`npm run build:release` 成功（`FollowedCreators-BdDnayjp.js 35.68 kB`）；`.venv/bin/python scripts/generate_api_types.py --check` 无漂移。· 范围边界（如实记录）：本次只保证**今后**不再产生半吊子状态；NAS 上那 133 条存量孤儿内容与「239 条订阅 `auto_download` 全为 0」的历史数据**没有回填**，需要一次显式数据迁移（补 `auto_download` 或补 `media_asset`），那会改变生产数据、要单独确认。NAS 上在跑的 v1.0.21 镜像仍带旧前端与旧写入逻辑，要等下次发版才生效。**第二轮（同日补完）**：发版后复查 NAS 存量，发现 133 条孤儿里剩 **62 条全部来自「我的收藏」**（订阅 id 201）——`app/api/sync_switches.py` 的账号级开关建/改订阅时只写 `enabled`，从不写 `auto_download`，与博主语义收拢前是同一个病。已扩展收拢范围：账号级「收藏同步」/「稍后再看」开关改调同一个 `set_sync_intent`，`tests/test_sync_implies_download.py` 加 4 条（含端到端：调 `/api/accounts/{id}/sync-switches/favorite` 打开 → `run_subscription_sync` → `GET /api/assets` 真列出 2 条），撤回 `sync_switches.py` 的修复后该文件 **4 failed**、恢复后 **13 passed**。v1.0.22 在 NAS 上的真机验收见 `docs/plans/evidence/2026-12-04-nas-sync-toggle/report.json`（10/10 PASS，挑一条未开同步的真实订阅开→验→关，结束后字段回到原值，净变化为零）。修复后的全量回归 **1602 passed, 2 skipped**。

### [x] SYNC-03 · 「全量」只是刷新了标题：老视频一条都没下载，用户打开全量还是空的

- 严重级别: P1
- 架构根因: ARC-02
- 计划任务: T2.3
- 证据: 2026-12-05 用户提出「全量就是所有视频下载，增量就是从现在开始的新视频下载，做成按钮开关，开是全量关是增量，默认是增量，必须要做到真实接线真实动作」。排查发现当时的「全量」只做了一半：`only_new=False` 只让 `_upsert_content` 覆盖刷新标题/URL/封面/作者名（`app/services/sync_service.py:_REFRESH_FIELDS`），而「内容有没有下载」体现在 `media_asset` 上；`sync_service.py` 里创建 asset 的唯一路径是 `is_new and auto_download`（只对**本次新入库**的内容生效）。结果是：历史库里那些**已入库但从没下载**的内容（NAS 实测 29 条）、以及 `download_status=error/pending` 的失败项，打开全量后一条都不动——同步记录显示「成功」，素材库依旧是空的。用户在真机上看到的现象就是「全量开了跟没开一样」。
- 影响: 「全量」这个承诺无法兑现，而且是**静默**的：没有报错、没有失败标记，只有「怎么还是没下」。这类缺口靠肉眼无法区分「没下过」和「下失败了」，只能看着素材库发呆。
- 验收标准: 开关必须是一个意图（开=全量、关=增量、默认增量），三个写入口（博主 PUT、订阅 PATCH、账号级开关）都写同一个真相 `subscription.only_new`；打开全量后跑一次真实同步，历史缺口必须重新拿到 `media_asset`、排进 `download` 队列、worker 真把文件落到磁盘；增量同步则必须 `queued == 0` 且不碰历史；同步历史抽屉要能看出这一轮补了几个。
- 修复方向: 新增 `_backfill_downloads`（覆盖"没有 asset 行"/`error`/`pending`/`done` 但 `video_file` 为空四类缺口，带 `_BACKFILL_BATCH=200` 分批与在队去重），`sync_run` 增加 `queued` 列（迁移 0038）如实上报本轮补下载数；全量档的拉取上限单独用 `_FULL_FETCH_CEIL=500` 且不截断到 `max_items`；前端 `DownloadScopeSwitch.vue` 一个开关，博主页/账号页共用。
- 关闭记录: 2026-12-05 · Evidence: 真 Chromium（1560×1180，真实鼠标点击 + 真实键盘输入搜索）跑 `scripts/acceptance_download_scope_toggle.py`，在隔离实例（`platform_accept` 库、211 条订阅、API :9321、独立 worker、vite :5174）上 **39 项全 PASS**，`console_errors=0 page_errors=0 api_5xx=0`。关键数字：增量 run #45 `fetched=10 added=0 updated=0 queued=0`（不碰历史，3 条缺口仍然没有 asset 行）；全量 run #46 `fetched=31 added=0 updated=31 queued=3`；3 条缺口拿到 asset 188/187/186 且 `download_status=done`、`playable=true`；磁盘真实文件 `养成这7个AI习惯，工作效率提升50%...7690576635892539995.mp4`（20,400,736 B）、`Agent的工作边界#agent#大模型#skill#ai_7694634447571837386.mp4`（8,888,822 B）、`如何消除AI幻觉...7696085598658614666.mp4`（5,669,615 B）；同步历史抽屉行文本 `12/05 10:12 成功 31 0 31 3 —` 与 `12/05 10:12 成功 10 0 0 0 —`；收尾按开跑前快照恢复为 `only_new=true, sync_videos=false, auto_download=false, enabled=true`（`applied=true`）。证据 `platform-api/docs/plans/evidence/2026-12-05-download-scope-toggle/`（`report.json` + `README.md` + `fc-01`…`fc-06`、`acc-01`…`acc-03` 截图）。**验收中抓到一个被这次改动放大的真实缺陷**，见 `SYNC-04`：第一轮跑这份验收时，磁盘上那份 2,605,647 B 的 `.m4a` 被记成"视频下载成功"，正是它。· Regression: `cd platform-api && .venv/bin/python -m pytest tests/ -q -p no:randomly` -> **1691 passed, 2 skipped**（281.31s，含本轮新增 15 条）；适配器改动后重跑 `scripts/acceptance_download_scope_toggle.py` 仍全 PASS。

### [x] SYNC-04 · 抖音图文帖被当成视频：下载"完成"了，磁盘上只有 2.6MB 的背景音乐

- 严重级别: P1
- 架构根因: ARC-07
- 计划任务: T2.3
- 证据: 2026-12-05 在 `SYNC-03` 的补下载验收里抓到。博主「JC的AI实验室」的 `7691245712365324398` 是**图文帖**（`aweme_type=68`、`media_type=2`、`images=9`、`duration=0`），它的 `video.play_addr` 指向的是**背景音乐**：`curl -sI` 实测 `content-type: audio/mp4`、`content-length: 2605647`。而 `app/modules/douyin.py:_aweme_to_item` 一律写 `content_type="video"` 并把 `_pick_play_url()` 塞进 `extra.download_url`，于是同步把它当视频入库、全量补下载把它当视频下、worker 如实写 `download_status=done`——素材库显示「视频已下载」，点开是两分半的音频。**没有 `SYNC-03` 的补下载，这条缺陷几乎不会被发现**：它原本躺在"从没下载过"的缺口里。
- 影响: 直接毁掉「全量 = 所有视频都下载」的可信度：用户等来的"下载完成"里混着只有配音的假视频，而且它是 `done` 状态、不在任何失败列表里，没有任何地方会提示他"这条其实没下到画面"。下游的视频理解/转录也会拿这段音频当视频素材去处理。
- 验收标准: 图文帖入库必须是 `image` 且 `extra.download_url` 为空（不进下载队列）；判据不能只认 `aweme_type`（平台改枚举值就复发），必须是"有可用图 + 没有真正的视频流"；**已经误判的历史行必须能被全量自己纠回来**——改判后旧素材不能再谎报"已完成"，也不能继续把音频当视频播；反向改判（图文→视频）不得删掉任何已落盘文件。
- 修复方向: `app/modules/douyin.py` 新增 `_has_video_stream`（`video.duration > 0` 或存在带 play_addr 的码率档才算有视频流——图文帖两样都没有）与 `_is_image_post`（要求至少一张图带 URL，响应里 `images: [{"url_list": []}]` 这种占位不算），`_aweme_to_item` 据此写 `content_type`、清空直链、封面取第一张图；`app/services/sync_service.py` 让全量刷新同时更新 `content_type` 与合并 `extra`（逐 key 合并而非整体覆盖，保住小红书 `xsec_token` 这类平台上下文），并在类型变化时新增 `_retire_misclassified_asset`（把 `done` 的旧素材退回 `pending`、清空文件名与错误，让它自动落进 `_backfill_downloads` 的缺口）。
- 关闭记录: 2026-12-05 · Evidence: `tests/test_douyin_image_post.py` **10 passed**（撤回 `_is_image_post` 后 5 failed，证明测试抓得住）；`tests/test_sync_settings.py` 新增 4 条（全量刷新 `content_type`、`extra` 合并保住 `xsec_token`、作废假视频素材、反向改判不删文件）共 **17 passed**。真 Chromium 验收 `scripts/acceptance_image_post_reclassify.py` 在隔离实例上 **11 项全 PASS**（`docs/plans/evidence/2026-12-05-image-post-reclassify/report.json`，截图 `ip-01-scope-full.png`、`ip-02-assets-image-tab.png`）：开跑前该行确为「已完成的视频」（缺陷现场成立）→ 真实点击打开同步与全量 → 真实点「立即同步」跑全量（`updated=31`）→ 该行 `content_type` 变 `image`、`download_status` 不再是 `done`、`playable=false`，素材库「图文」筛选下能真实看到它。`console_errors=0 page_errors=0 api_5xx=0`（另有 7 条 `env_noise: demo_avatar_422`：隔离库 demo 账号头像指向假域名 `demo.example.com`，头像代理按 SSRF 策略如实回 422，属验收集自身数据噪音，已单列不混入缺陷判定）。· Regression: 全量 `.venv/bin/python -m pytest tests/ -q -p no:randomly` -> **1691 passed, 2 skipped**；`SYNC-03` 的 `scripts/acceptance_download_scope_toggle.py` 在本轮改动后重跑仍全 PASS，两个验收互不影响。· 范围边界（如实记录）：本次验收只覆盖隔离实例，NAS 生产库里同类误判的存量条数**没有统计、也没有主动回填**；下一条真实全量同步会自动纠正订阅名下的行（改判 + 作废），但磁盘上那些已经下成音频的文件**不会自动删除**（只作废不删文件），要清理得单独确认。

### [x] SYNC-05 · 「导入我的关注」永远只拉得到 200 个：上限藏在适配器默认值里，调用方看不见

- 严重级别: P1
- 架构根因: ARC-03
- 计划任务: T2.3
- 证据: 用户 2026-12-07 的原话：「调查一下我们的关注列表这个接口好像是坏的 我看到我的账户关注数足有 500 多」。三层实测排除了「接口坏」这一条：**(1) 平台侧没问题**——用 NAS 真实 Cookie 沿 `offset` 一路翻到底，实测 `PAGES = 26  SUM_ROWS = 508  DISTINCT = 508`，平台自己报 `total=508`，取数能力完全够；**(2) 列表投影没问题**——`list_followed_creators_projection` 没有分页也没有上限，返回的就是库里全部行，它只返回 204 条是因为库里**只有** 204 条活行；**(3) 断在刷新入库**：`app/api/followed_creators.py::refresh()` 调的是 `lister(credential)`，**不传 limit**，而 `app/modules/douyin.py::list_followings` 与 `app/modules/bilibili.py::list_followings` 的默认值当时是 `limit=200`。NAS 生产库按创建日期分组正好印证：`2026-10-13 → 200 条（id 1–200，同一批创建）`，此后每次刷新只零星补上几个新关注的。**上限藏在别人不会点进去看的默认值里**：调用方写的是「取我的关注」，拿到的是「取我的前 200 个关注」，一行日志都不会留。
- 影响: 关注 508 人的账号，238 个博主**从来没进过系统**——不报错、不在任何失败列表里、也永远不会被下一次刷新补上（每次刷新还是只取前 200，新关注的人排在后面就永远轮不到）。这些博主名下的视频不会被同步、不会被下载、也不会出现在任何统计里；用户唯一能感知到的异常就是「数字对不上」，而这正好是最容易被当成显示 bug 忽略的一类症状。它还有一个副作用：长期掩盖了本条目后半段那个归档缺陷（见下）。
- 验收标准: 「导入我的关注」必须拉到平台说完为止，不设人为上限；显式传 limit 时仍要能控量（弹窗只需要挑一个博主，不该为此等 25 页）；翻页必须有刹车——`has_more` 为假、`offset` 不前进、页数兜底，三者任一都停（对平台无限请求等于自爆风控）；`offset` 缺失与 `offset=0` 不能混为一谈（平台确实会用 0 表示「下一页从这里开始」）；刷新**不得**推翻用户已归档的博主（归档是用户意图，不是「待恢复」）；刷新返回的人数与列表实际多出来的人数对不上时，界面必须能解释这个差额。
- 修复方向: 三层。**(1) 默认值**：`douyin`/`bilibili` 的 `list_followings` 改成 `limit: int | None = None`（拉全），`refresh()` 显式传 `limit=None`——「取我的全部关注」是一个不允许有上限的操作，依赖别人的默认值等于把上限藏起来；精简版 `_list_followings`（新建订阅弹窗用）保持 50 的默认值，它只需要挑一个。**(2) 刹车**：`has_more` 为假 / `offset` 不前进 / `pages < 300` 三者取一即停（300 页 = 6000 人，远超任何真实账号）；`data.get("offset")` 只在 `None`/空串时退回 `offset + count`，值为 0 要当作真实值——用 falsy 判断会把它误判成缺失，实测直接退化成「只拉一页」。**(3) 归档不被推翻**：删掉 `sub.deleted_at = None`，改为只补昵称/头像、不动 `deleted_at`；`FollowedRefreshOut` 新增 `archived` 计数，前端在刷新按钮上显示已等待秒数（抖音每页固定 20 条 + 页间 2~10s 随机等待，508 人就是三分钟，原来只有「拉取中…」四个字，用户只会以为卡死然后去连点），成功后提示「已导入 N 位，其中 M 位你已归档，保持归档未动」。
- 关闭记录: [evidence:SYNC-05] 2026-12-07 · Evidence: 真平台取数（NAS 真实 Cookie、修复后代码）实测 `FETCHED 508 DISTINCT 508 SECONDS 175.8`（FIRST `AI骑士熊猫君`、LAST `逐风`），与平台自报 `total=508` 一致。生产库**副本**上跑真实 `refresh()` 得 `{'count': 508, 'cached': False, 'cooling': False, 'archived': 33} SECONDS 160.9`；刷新后副本 `510 total / 34 archived / 476 live`，`live 且 enabled=false` 的行数为 **0**；列表投影直调 `LIST live = 476`、`LIST archived = 34`，最后一位 `逐风` 带真实 `follower_count = 14833`（证明新入库的不只是名字，粉丝数富化也跟到了第 476 位）。真 Chromium（1440×900 与 390×844，**真实鼠标事件**：填密码登录、点搜索框输入、点「归档」、按 Esc）在隔离实例（副本库 + API `:9347`）跑 `scripts/acceptance_followed_creators_scale.py`，**6/6 全 PASS**，`console_errors=0 page_errors=0 api_5xx=0`：渲染 **477** 张卡片、「跟踪中 477」与卡片数一致、搜到第 477 位博主（旧版此人不在库里）、归档箱 **34** 条、390px 横向溢出 0；性能实测 477 卡片 / **15636** DOM 节点 / DOMContentLoaded **71ms** / load **76ms**，头像 `loading="lazy"` 只发出 **57** 个请求、0 失败。证据 `docs/plans/evidence/2026-12-07-followed-creators-scale/report.json` + `P0-list.png`、`P1-search-last.png`、`P2-archive.png`、`P3-narrow-390.png`。**验收过程中逮到并修掉一个被这个 bug 长期掩盖的真缺陷**：`refresh()` 原来会对「平台仍在关注」的每个博主无条件写 `sub.deleted_at = None`，也就是**刷新会把用户归档过的博主全部拽回列表**——只拉前 200 个时几乎遇不到（大多数归档的人根本不在前 200 条里），一旦取数改成拉全，副本上实测归档数由 **34 → 1**，33 个博主会被一次性复活。已改为保持归档、只更新资料，并新增 `archived` 计数让界面能解释差额。· Regression: `tests/test_list_followings.py` 新增 6 条（默认拉全 26 页 520 条且请求数正好 26、显式 limit 仍生效、offset 不前进只请求 1 次、has_more 恒真时 300 页封顶、B 站默认不被 200 截断），`tests/test_followed_creators_api.py` 新增归档不被刷新推翻（含只更新资料不改归档状态）与「恢复必须走显式 `POST /restore`」；全量 `~/.venvs/platform-api/bin/python -m pytest tests/ -q -p no:randomly` -> **1736 passed, 2 skipped**（275.19s）· 范围边界（如实记录）：修复已合入 main（`e0fa2f9`）但**还没发版**，NAS 上跑的还是旧镜像，生产库现状为 `creator 204 活 / 34 归档`，要等发布后由用户点一次「导入我的关注」才会拉全。验收是在生产库的 `pg_dump` 快照副本上做的；过程中曾误在生产库本体上跑过一次全量刷新（读数一度变成 510 活 / 1 归档 / 509），已按快照逐行还原到原状——`creator` 共 238 行、其中 **204 活 / 34 归档**（与刷新前一致），alembic 版本仍是 `0039`。

### [x] UI-20 · 处理队列只有「全部重试」，没有「清除失败」：几百条失败任务会永远挂在列表上

- 严重级别: P2
- 架构根因: ARC-02
- 计划任务: T2.3
- 证据: 用户 2026-12-05 的原话：「那个失败的有没有一键清除」。核对后发现当时只有一个「全部重试」，且它被误标成危险色（`danger`）——方向正好反了：重试什么都不会消失，清除才会。NAS 实测积压 `understand_video` 324 条、`transcribe` 207 条失败任务（2026-12-05 11:43 读数），界面上没有任何办法把它们从队列里拿走；「全部重试」对上游 120 秒超时这类失败只会再造一批同样的失败。用户真正的诉求是「承认这一批不跑了，让它从眼前消失」，而这个动作当时不存在。
- 影响: 队列页被历史失败永久占满，新失败挤在几百条旧账里，等于失去了「看队列知道现在出了什么事」的能力。更隐蔽的后果是它会诱导用户去点「全部重试」——对已经确定修不好的失败批量重试，只是把几百条失败变成几百条新失败，还会真打上游。
- 验收标准: 能一键清掉全部失败任务，也能按类型清；清除**不可逆**，所以必须先报数（清多少条、分别是什么类型）再让用户确认，且确认框里点「取消」必须什么都不发生；清完之后失败数归零、默认列表里再也看不到它们，但**任务行必须留在库里、`error` 原文完整保留**（失败原因不能跟着消失）；清除必须连带收尾它驱动着的业务状态（`sync_run` 不停在「执行中」、`pipeline_step` 不停在「执行中」、卡在 `pending` 的下载素材不能一直显示下载中、挂在这些任务上的告警要 resolved）；排队中和已完成的任务一条都不能被误伤；已完成下载的素材不能被清理改坏。
- 修复方向: 新增 `app/services/queue_cleanup.py`（`dismiss_failed()` / `counts_by_type()` / `_settle_business_state()`），状态新增 `dismissed`；**绝不物理删除任务行**——`pipeline_step.job_id`、`task_log.job_id`、`alert.job_id` 三个外键都是 `ON DELETE SET NULL`，删行会把追踪链一起抹掉；`dedup_key` 一并置空作卫生清理——**但真正让同一件事能重新投递进来的是状态改写**，不是这个置空：`queue.enqueue` 的去重查询只认 `status IN ('queued','running')`，`dismissed` 天然不在视野里（删除验证已确认：把状态改回 `error` 会让 5 条测试失败，只去掉 `dedup_key = None` 则一条都不失败）；`list_jobs` 默认排除 `dismissed`（否则用户清完发现任务还在，等于没清）；新增 `GET /api/pipeline/jobs/failed/preview` 与 `POST /api/pipeline/jobs/failed/cleanup`，`web/src/pages/Pipeline.vue` 加「清除失败（N）」按钮并复用既有确认弹窗；「全部重试」改回非危险色。
- 关闭记录: [evidence:UI-20] 2026-12-05 · Evidence: 真 Chromium（1500×1100，真实鼠标点击）在隔离实例（`platform_accept` 库克隆自 dev，API `:9321`、独立 worker、vite `:5174`）上跑 `scripts/acceptance_queue_cleanup.py`，**29 项全 PASS**，`console_errors=0 page_errors=0 api_5xx=0`。关键数字全部来自后端读回：开跑前 `error=79`，预览接口 `total=79`、`by_type={下载素材:33, 抓取评论:16, 同步收藏:13, 视频理解:11, 语音转文字:2, AI 分析:2, 关键词采集:2}`；按钮文本 `清除失败（79）`；确认框正文 `将清除 79 条失败任务：下载素材 33 条、抓取评论 16 条、同步收藏 13 条、视频理解 11 条、语音转文字 2 条、AI 分析 2 条、关键词采集 2 条。清除后它们不再出现在队列里，也不会计入失败数；任务记录本身保留，失败原因仍可回查。`，确认按钮 `清除 79 条`；点「取消」后 `error` 仍为 79（一条没少）；点「清除」后 `error=0`、`dismissed=79`、默认列表 `default_statuses=["done"]`、界面徽标集合 `["已完成"]`、失败卡片显示 0；样本任务 id=144（`transcribe`）清后仍是 `200`、`status="dismissed"`、`error` 原文 `open() got an unexpected keyword argument 'metadata_errors'` **逐字未变**；连带收尾实际发生（提示语 `已清除 79 条失败任务；同时收尾了加工步骤 1 条、告警 1 条`）；27 条已完成素材在清理前后签名完全一致。证据 `platform-api/docs/plans/evidence/2026-12-05-queue-cleanup/report.json` + `qc-01-before.png`、`qc-02-clear-button.png`、`qc-03-confirm-dialog.png`、`qc-04-after-cleanup.png`。`tests/test_queue_cleanup.py` 12 条、`tests/test_pipeline_cleanup_routes.py` 3 条 · Regression: 全量 `.venv/bin/python -m pytest -q` -> 1710 passed, 2 skipped；`cd web && npm run typecheck` 通过；`.venv/bin/python scripts/generate_api_types.py --check` -> `API types are up to date`

### [x] UI-21 · 模型接入没有厂商标志：44 行模型清单只有两列文字，扫读时看不出「哪几家在用」

- 严重级别: P3
- 架构根因: ARC-02
- 计划任务: T2.3
- 证据: 用户 2026-12-07 的原话：「我发现我们的没有模型 logo 显得非常空洞你来补上这个空缺」。当时「已导入模型」表第一列只有 `display_name` + `model_key` 两行等宽文字，44 行里 `claude-*`、`gemini-*`、`deepseek-*` 视觉上完全平权，要看懂「这台机器接了几家厂商」必须逐行读字符串；工作分配卡片也只有模型名，读不出「视频理解用的是 Gemini」这种关键事实。
- 影响: 纯可读性损失，没有功能错误。但它让「模型接入」这个高频页面在 44 行规模下退化成一张清单，用户每次确认配置都要做一次字符串解析。
- 验收标准: 已导入模型表、工作分配卡片、模型下拉选项三处都要有厂商识别锚点；标志必须**单色墨线**（跟随主题墨色，不引入厂商主色，否则暖米白纸底 + 近黑细线的印刷风格会被打散）；**认不出厂商的模型必须留白**——宁可空着，也不能把 A 家的模型挂上 B 家的商标，那是错误信息而不是装饰缺失；标志不能把模型名挤到被截断；同一列里图形标志与字母标志必须**同样占地**，否则一列图标忽大忽小比没有图标更乱；图形必须大到真的认得出细节。
- 修复方向: 新增 `web/src/brand/vendors.ts`（前缀 → 厂商登记表，图标取自 `simple-icons` 16.40.0 的 **CC0-1.0** 几何路径，只做识别性使用）与 `web/src/components/VendorMark.vue`（图形 / 字母 / 留白三态）；`ModelAccess.vue` 接在三处：表格首列 `.model-cell`、两个 `el-option` 的 `.opt-row`、工作分配卡片新增的「当前生效」chip 行（`savedModels()` 读的是**已保存**的 `item.primary_model`，不是编辑态——否则标签会在用户还没点保存时先撒谎）。OpenAI / xAI / 智谱 GLM / 小米 MiMo 在 simple-icons 已按商标政策移除，官方也没有可自由使用的矢量资产，这几家只用字母标记，不伪造商标；日后拿到授权资产只需在 `vendors.ts` 补 `path`。
- 关闭记录: [evidence:UI-21] 2026-12-07 · Evidence: 真 Chromium（1440×1000，**真实鼠标事件**：点 tab、点下拉、点选项、点保存）在隔离实例（独立 SQLite + `PLATFORM_SERVE_FRONTEND=false`，API `:9345`、vite `:5200`）上跑 `scripts/acceptance_model_vendor_marks.py`，**25 项全 PASS**，`console_errors=0 page_errors=0 api_5xx=0`。种子改走产品自己的 `POST /api/model-access/providers/import-models`，灌的是 **44 个 NAS 真实模型 key + 1 个诱饵 `omni-moderation-latest`**（共 45 行）：实测 `glyph_rows=29`、`letter_rows=15`，真实 key **无一留白**；诱饵行**确实留白**——它防的是「`omni` 按前缀匹配把 OpenAI 的模型挂上 Gemini 标志」这个错误，用户 2026-12-07 指出 `omni` 属于 Gemini 后，映射已改为 exact 精确命中 Google。29 个图形标志填充色集合长度为 1（单色墨线成立）；标志左边界全表同一个 x、模型名左边界同一个 x、标志宽度集合长度为 1；45 行没有任何一行出现 `scrollWidth > clientWidth`（没被图标挤到截断）。下拉选项全部带标志。保存回路是真实驱动：点开下拉 → 点一个**与当前不同**的选项 → 点保存 → 后端读回值换成它且卡片「当前生效」同步更新。工作分配卡片四条「当前生效」标签实测 `主=solid / 备=dashed`（文字分析与视频理解各一条）。证据 `platform-api/docs/plans/evidence/2026-12-07-model-vendor-marks/report.json` + `models-table-marks.png`、`assignments-chips.png`、`assign-dropdown-marks.png`、`assignment-card-文字分析.png`、`assignment-card-视频理解.png`、`logo-legibility-compare.png`、`letter-marks.png`。**验收过程中抓到并修掉两个真实缺陷**：(1) 标志原为 22px，1:1 像素截图证明 DeepSeek 鲸鱼、MiniMax M、Moonshot K 糊成一团墨点 → 表格内改 `lg`(28px)，行高 81px 不占额外空间，并加「图形 ≥28px」一条守回归；(2) 字母标记用 `em` 字号，28px 盒子里只算出 **6.9px**，字缩成一个点，且只包住文字导致与图形标记视觉占地差一倍 → 改为 `--vm-mark-size` 按档位给绝对值（sm 8 / md 11 / lg 14）、字母块撑满盒子，并加「字母 ≥12px」「两种标记同占地」两条。另修一处类名冲突：表格新单元格原名 `.model-name` 与模型导入弹窗里的同名 span 撞车，弹窗的 `overflow-wrap:anywhere` 会串到表格，已改名 `.model-cell` / `.model-cell-text`。**验收脚本自身也修了一个会伪造缺陷的坑**：`page.goto` 到只有 hash 不同的地址时浏览器不重载文档，SPA 拿着上一轮的工作分配 draft，点保存会把备用模型写成 `null`，读回来活像「产品把备用模型弄丢了」——新增 `_open()` 在同文档跳转后补一次 `reload`，并在注释里写明原因。· Regression: `cd web && npx vue-tsc --noEmit` -> **71 errors，与改动前 `git stash` 对照完全一致（零新增）**；`npm run build` 成功；全量 `python -m pytest tests/ -q` -> 1724 passed, 2 skipped（本轮未改后端，基线不变）。· 范围边界（如实记录）：本次只在隔离实例验证，**没有上 NAS 生产**；NAS 真实 44 个模型 key 的厂商映射已用同一份规则逐条核对（OpenAI 9 / Anthropic 6 / Google 6 / Qwen 6 / ByteDance 6 / MiniMax 2 / DeepSeek 2 / 智谱 2 / xAI 2 / 小米 2 / Moonshot 1，**无一留白**），但**没有在 NAS 的真实 44 行数据上跑过这份验收**。

### [x] UI-22 · 调用审计展开一条记录就占满整屏：862 字原始计费 JSON 被当正文渲染

- 严重级别: P2
- 架构根因: ARC-02
- 计划任务: T2.3
- 证据: 用户 2026-12-07 的原话：「我刚才看到调用审计页面一条内容占据一整块屏幕，你需要重新设计需要展示的内容 哪些几百个文字的怎么能直接放上面」。真 Chromium（1440×900）在隔离实例（独立 SQLite + `PLATFORM_SERVE_FRONTEND=false`，API `:9346`、vite `:5201`）实测：折叠态每行 65px 正常，**展开一条后整行 648px**，900px 的视口被一条记录吃掉八成。定位到具体元凶：`usage` 那一格在 339px 宽的网格列里渲染 **862 字**原始 JSON，单格 402px 高；报错原文 452 字直接铺开再占 94px。数据按 NAS 生产真实报文同形构造（最长 usage 923 字、最长报错 202 字）。
- 影响: 不只是「不好看」。审计页的核心用途是排查失败调用，一行占满一屏意味着看两条记录就要滚三屏，扫读能力归零；而且真正要看的数字（花了多少 token、错在哪）被埋进花括号里，等于没展示。
- 验收标准: 展开一条**最坏情况**（原始报文最长）的记录后，整行不超过视口三分之一；token 用量以「总计/输入/输出」呈现而不是原始 JSON；原始报文与完整报错默认收起但可点开；1440px 与 390px 均无横向溢出；控制台无 error。
- 修复方向: 展开区拆成两层。**扫读层**：左侧 token 用量归一成三个数（缓存命中与推理 token 是输入/输出的子集，只做脚注，单列会让人重复计数），右侧一行键值对给耗时/HTTP/操作/结束/错误分类/分组。**取证层**：原始计费报文与完整报错默认收起。新增 `web/src/utils/usage.ts` 把上游 8 种 usage 形态归一化，认不出的形态返回空数组、界面退回「没返回用量」，不编一堆 0。失败时用 `errorHeadline()` 先在红块里给一句结论。
- 关闭记录: [evidence:UI-22] 2026-12-07 · Evidence: 真 Chromium（1440×900 与 390×844 两档，**真实鼠标事件**：点 tab、点「详情」、点折叠块标题，不用 JS 改状态）在隔离实例跑 `scripts/acceptance_call_audit_density.py`，**15 项全 PASS**，`console_errors=0 page_errors=0 api_5xx=0`。核心数字：展开**最坏情况**（原始报文 **1193 字**那条，脚本按折叠标题里自报的字数挑，不挑到小样本）后整行 **94px**，是视口高度的 **10%**（旧版 648px / 72%）；折叠态每行 65px，**一屏 13 条**；token 呈现为 `总计 31k / 输入 28k / 输出 2.2k 含推理 1.1k`；原始用量与完整报错展开前 `checkVisibility=false`、真实点击标题后 `=true` 且 `details.open=true`（证明折叠不是摆设，也不是「根本不渲染」）；失败记录给出 `上游 HTTP 502：[api_error] The origin web server did not return…` 一句结论（≤80 字）而不是 452 字原文；390px 下整页与展开区横向溢出均为 0。证据 `platform-api/docs/plans/evidence/2026-12-07-call-audit-density/report.json` + `audit-collapsed.png`、`audit-expanded.png`、`audit-failed.png`、`audit-raw-expanded.png`、`audit-narrow-390.png`，`before-after/` 下有前后对比图。**过程中修掉两个自己的错误**：(1) `el-collapse` 没在 `main.ts` 的按需注册清单里，直接写标签等于渲染未知元素，折叠完全失效、原文照样铺满——改用原生 `<details>`，零依赖且语义正确；(2) 验收脚本第一版按 `pre.innerText.length` 挑「最大 usage」，但收起状态下 `<pre>` 不可见、`innerText` 读不到，结果挑中一条 79 字的，只证明了一个 94px 的空壳——改为读折叠标题里自报的字数，才真正量到 1193 字的最坏情况。· Regression: `cd web && npx vue-tsc --noEmit` -> **71 errors，与改动前完全一致（零新增）**；`npm run build` 成功；`web/src/utils/usage.test.ts` **30 条用例全过**（输入逐条取自生产真实报文：OpenAI / Gemini billing_usage 套壳 / Anthropic 缓存与 thinking / 缓存命中拆分 / 未知形态）。· 范围边界（如实记录）：只在隔离实例验证，**没有上 NAS 生产**；构造数据与 NAS 真实报文同形（字段与长度对齐），但**没有在 NAS 的真实调用记录上跑过这份验收**。

### [x] UI-23 · 处理队列页的告警把筛选和任务列表顶到 8 屏之外，整页变成报错页

- 严重级别: P2
- 架构根因: ARC-02
- 计划任务: T2.3
- 证据: 用户 2026-12-07 的原话：「合并主线 main 然后继续修复处理队列页面的几个筛选按钮，点击之后永远都会被：……这些内容顶掉 完全没有一个处理队列页面的作用了 整个成了报错页了」。隔离实例（独立 SQLite，API `:9347`、vite `:5202`，40 个任务 + 78 条活跃告警）用真 Chromium（1440×900）实测：告警块位于筛选卡与任务列表**上方**，一条告警一张卡片，渲染出 **7324px**；点「已完成」后筛选**确实生效**（结果条文案 `正在看：已完成·22 条`），但结果条在 **y=7601**、任务列表在 y=7648，而视口只有 0–900，屏幕中央是 `.pq-alert-main`，文档总高 10537px。NAS 生产库核对：78 条活跃告警（`job_failed` 65 + `job_stale` 11 + acknowledged 2），但 `kind + job_type` 去重后**只有 4 组**——用户看到的 78 张卡片在说的是 4 件事。
- 影响: 处理队列页失去了它唯一的用途。用户点任何筛选都得不到反馈，只能一路滚 8 屏去找结果；更糟的是「确认」按钮也被证明是假动作（见下）。这不是「不好看」，是页面功能被自己的一块内容挤没了。
- 验收标准: 首屏就能看到筛选结果条与任务列表；告警折叠态高度不随告警条数增长；告警按类分组且组数远小于告警条数；点筛选卡后画面落在筛选结果上而不是告警块；组级操作只影响这一组、不误伤其它类型；1440px 与 390px 均无横向溢出。
- 修复方向: 三层。**(1) 前端分组**：新增 `web/src/utils/alerts.ts`，按 `kind + job_type` 聚合，`occurrences` 求和（「共发生 2109 次」），代表说明取最新一条，待处理组优先排序。**(2) 布局**：告警整块改成原生 `<details>`，收起时只有一行 **39px** 摘要（「2 类运行告警 · 78 条待处理 · …最需处理」），点开才展开，展开区 `max-height: 590px` 内部滚动，放在筛选卡与队列面板之间——一行摘要够小，不至于看不见，也不至于占地盘。**(3) 后端组级接口**：新增 `POST /api/pipeline/alerts/acknowledge-group` 与 `/resolve-group`（`app/services/alerts.py` 的 `acknowledge_many` / `resolve_many`，`kind` + `job_type` 过滤）。不能靠前端循环发 78 个 POST：慢，且中途失败会留下半组已确认、半组没确认的中间态。顺手修掉一个被掩盖的真缺陷：`list_alerts` 同时返回 `active` 和 `acknowledged`，所以原来的「确认」点了之后列表**一条都不会少**——用户看到按钮没反应，与本次投诉是同一类问题。
- 关闭记录: [evidence:UI-23] 2026-12-07 · Evidence: 真 Chromium（1440×900 与 390×844，**真实鼠标事件**：点筛选卡、点告警折叠条、点「关闭这组」，不用 JS 改状态）在隔离实例跑 `scripts/acceptance_pipeline_alert_noise.py`，**18 项全 PASS**，`console_errors=0 page_errors=0 api_5xx=0`。核心数字：告警折叠态 **39px**（旧版 7324px，是旧版页面总高 10537px 的 70%）；展开后 **309px**、只有 **2 组**（隔离库里 78 条告警的实际分布是 transcribe 49 + understand_video 29）；点「已完成」后筛选结果条 **y=256**（旧版 y=7601，从第 8 屏回到首屏）、`scrollY=0`、文案 `正在看：已完成·22 条`，22 条已完成任务直接铺在眼前；点「关闭这组」后该组消失而另一组仍在（`before 2 组 → after 1 组`），证明组级过滤没有误伤同类以外的告警；390px 下整页与告警块横向溢出均为 0。证据 `platform-api/docs/plans/evidence/2026-12-07-pipeline-alert-noise/report.json` + `P0-first-paint.png`、`P1-alerts-open.png`、`P2-filter-done.png`、`P3-group-closed.png`、`P4-narrow-390.png`。**过程中修掉三个自己的错误**：(1) 第一版把告警块挪到页面**底部**，验收判「告警摘要行在首屏可见」直接失败——39px 的一行完全放得下，藏到底部等于用户看不见，改回队列上方；(2) `alertToOut` 手抄了 8 个字段，把分组要用的 `kind` / `job_type` / `first_seen_at` 漏掉了，78 条会全挤进同一个空字符串组，界面上「4 类」会变成「1 类」，改为保留后端全部字段只收敛 severity；(3) 分组里的 `jobIds` 没去重，界面渲染出「#4·#6·#8·#4·#6」这种自我重复，改为去重并单独给 `jobCount`。另有两条**自己的验收断言写错**（把 40 条任务 2900px 的中心当成「首屏内」判据、把文档总高上限写死 3000px），都已改成判「列表顶端在视口内」与「告警块有没有主导页面高度」。· Regression: `npm run build` 成功；`web/src/utils/alerts.test.ts` **20 条用例全过**（分布逐条取自 NAS 生产 `alert` 表：78 条 → 4 组，含 pending 排序、occurrences 求和、说明取最新、job_id 去重）；后端 `tests/test_alerts.py` 由 6 条增至 **11 条全过**（新增组级确认只动本组、组级关闭连 acknowledged 一起收、无过滤时全关、两个新端点的 HTTP 回路、关闭后 active 归零）。· 范围边界（如实记录）：只在隔离实例验证，**没有上 NAS 生产**；隔离库的 78 条告警按 NAS 的 `kind`/`job_type` 分布同形构造，但**没有在 NAS 的真实告警数据上跑过这份验收**。

## 模块覆盖矩阵（审查台账）

> 用途：证明本轮审查不是只挑几处明显 bug，而是按模块逐项过了一遍。矩阵只做索引；问题正文、证据和验收标准仍以上方条目为准。`覆盖状态` 表示本轮实际做到的程度，不代表功能已验收。

| 模块/边界 | 审查内容 | 关联问题 | 覆盖状态 |
|---|---|---|---|
| HTTP 入口与鉴权（`app/main.py`、`app/api/auth.py`、`core/api_auth.py`、`core/security.py`） | 路由依赖、SSE、Cookie/Bearer、登出、限流、错误出口 | `SEC-01`、`SEC-04`、`SEC-06`、`SEC-08`、`SEC-09` | 静态审查 + 本机隔离实例实测：匿名 SSE 401、改密/登出旧 token 立即 401、限流有限次后 429；滑动窗口在 PostgreSQL 10 并发下只放行 5 |
| 图片与 HTML 出站（`core/egress.py`、`core/media_cache.py`、`modules/article_import.py`、`api/media.py`、`components/SafeHtml.vue`） | SSRF、MIME、文件签名、历史缓存、协议相对/反斜杠 URL、同源代理、外链隔离 | `SEC-07`、`SEC-11`、`SEC-12`、`SEC-13`、`SEC-14`、`UI-11` | 静态审查 + 本机 Chromium 与 Node URL 语义实测；HTML/SVG/脚本 MIME、私网地址、反斜杠伪装外链、旧缓存 HTML 均拒绝；错误声明的旧缓存按文件签名重标注；真实图片代理和头像代理走通 |
| 账号与扫码（`app/api/accounts.py`、`app/api/sync_switches.py`、`services/qr_sessions.py`、`browser_qr.py`） | 扫码目标、多账号、Cookie 写入、账号级开关 | `CFG-12`、`CFG-13`、`SEC-05` | 静态审查 + 现有单测；未连接真实账号验证扫码 |
| 订阅与博主（`api/subscriptions.py`、`api/followed_creators.py`、`services/sync_service.py`、`broadcast`/调度） | 创建/更新、缓存、force、存储根、继承配置、调度、关注列表取数上限 | `EXEC-03`、`SYNC-01`、`SYNC-05`、`CFG-01`、`CFG-02`、`CFG-03`、`CFG-06`、`CFG-11`、`CFG-12`、`CFG-17` | 静态审查 + 服务测试；关注列表用 NAS 真实 Cookie 实测拉到平台自报的 508 人全量（`FETCHED 508 DISTINCT 508`），并在生产库副本上跑通真实 `refresh()`（508 入库 / 33 保持归档）；未做真实平台同步下载 |
| 关键词采集（`api/crawl_tasks.py`、`services/crawl_service.py`、`modules/crawler/*`、`core/scheduler.py`） | 周期调度、平台/数值校验、评论模式、Skills 复用 | `CRAWL-01`、`CRAWL-02`、`CFG-06`、`CFG-07`、`CFG-08`、`CFG-17` | 静态审查 + 现有测试；MediaCrawler 全链路未跑 |
| 素材与文章（`api/assets.py`、`api/imports.py`、`modules/article_import.py`、`services/import_service.py`） | HTML 清洗、图片 MIME 与文件签名、历史缓存、协议相对地址、封面拉取、绝对路径、删除、详情响应 | `SEC-02`、`SEC-07`、`SEC-10`、`SEC-11`、`SEC-12`、`SEC-14`、`DATA-01`、`DATA-03`、`UI-01`、`UI-02`、`UI-11`、`UI-12`、`UI-08` | 静态审查 + 恶意文章/私网图片/HTML 伪装图片/旧缓存 HTML/协议相对图片/静态越界/签名代理与真实浏览器加载；真实公众号抓取未做 |
| 模型接入（`api/model_access.py`、`services/model_access_service.py`、`model_probe.py`、`modules/model_protocols.py`） | 供应商/模型/能力/assignment/probe/调用日志 | `SEC-03`、`EXEC-06`、`CFG-05`、`CFG-15`、`UI-07` | 静态审查 + 现有模型测试；未调用真实供应商验证探测 |
| 队列与运行状态（`api/pipeline.py`、`core/queue.py`、`workers/runner.py`、`workers/handlers.py`、`services/asset_state.py`） | job 终态、业务失败、去重、重试、卡死对账 | `EXEC-01`、`EXEC-02`、`EXEC-03`、`EXEC-05`、`EXEC-06`、`EXEC-08`、`OBS-01`、`OBS-02` | 静态审查 + 现有测试；本地库发现 1 条长期 running |
| 内容加工（`services/auto_process.py`、`auto_breakdown.py`、`breakdown_service.py`、`understand_service.py`、`transcription.py`、`vision.py`） | DAG 依赖、自动开关、降级结果、封面下载、模型调用 | `EXEC-04`、`CFG-02`、`CFG-03`、`CFG-05`、`CFG-10`、`CFG-19`、`OBS-05`、`SEC-07` | 静态审查 + 现有测试；NAS 实测转录 3/3 失败、视频理解 119/119 失败；无真实转写/视频理解成功回归 |
| 指标与看板（`api/analytics.py`、`modules/douyin.py`、`services/sync_service.py`、`content_metric_snapshot`） | 指标缺失语义、快照写入、热门榜/互动率聚合 | `DATA-07` | NAS 真实样本核对：点赞等有值、播放全为 0；未做真实平台指标对照回填 |
| 存储与生命周期（`core/storage.py`、`services/storage_lifecycle.py`、`api/system.py` 存储根、`models.py` 外键、`workers/handlers.py`） | 根校验、绝对路径、显式与隐式引用保护、两阶段删除、半成品/孤儿、根目录删除保护 | `DATA-01`、`DATA-02`、`DATA-03`、`DATA-04`、`DATA-05`、`DATA-06`、`EXEC-07`、`UI-08` | 静态审查 + PostgreSQL 外键实测 + 默认根隐式引用/符号链接破坏性回归；未做真实 NAS 清理演练 |
| 配置与出站（`core/sync_settings.py`、`process_settings.py`、`comment_settings.py`、`core/outbound.py`、`modules/media_download.py`） | 配置消费者、代理、限速、下载策略、SSRF | `CFG-01`、`CFG-02`、`CFG-04`、`CFG-10`、`CFG-15`、`CFG-18`、`SEC-07` | 静态审查 + 代码路径对照；未做代理/限速真实网络实验 |
| 平台适配器（`modules/bilibili.py`、`douyin.py`、`xhs.py`、`crawl_platforms.py`、`crawler/*`、`bili_comments.py`、`xhs_comments.py`、`ks_comments.py`、`zhihu_comments.py`） | source type、画质、评论、签名、登录态、失败语义 | `CFG-03`、`CFG-06`、`CFG-10`、`CFG-17`、`CRAWL-02`、`SEC-07` | 静态审查；没有逐平台真实抓取/登录回归 |
| 前端壳与页面（`web/src/pages/*`、`layout/Layout.vue`、`router.ts`、`api.ts`） | 路由筛选、分页、时区、轮询、死控件、空状态契约、路径、响应式、bundle、外链、头像接线、总数头消费、筛选反馈强度、厂商标志可读性 | `UI-01`、`UI-02`、`UI-03`、`UI-04`、`UI-05`、`UI-06`、`UI-07`、`UI-08`、`UI-09`、`UI-10`、`UI-11`、`UI-12`、`UI-16`、`UI-19`、`UI-21`、`UI-22`、`UI-23` | 本机 Chromium 实测九个导航页、登录失败承接、CSP 下的静态素材页、实际头像代理样式和 390px/1440px 布局；本轮补测 70 条素材翻页与调用总数头，控制台无 error，网络无 5xx；模型接入页以真实鼠标事件验证 45 行（44 个 NAS 真实 key + 1 个诱饵）标志渲染与保存回路；调用审计展开区实测把 648px 压到 94px，最坏情况 1193 字原始报文默认收起；处理队列 78 条告警按类压成 2 组、折叠成 39px 一行，点筛选后结果条从 y=7601 回到 y=256 |
| 观测与告警（`core/events.py`、`services/foundation.py`、`api/analytics.py`、`api/pipeline.py`、前端看板） | TaskLog、SSE、聚合、分页、失败可见性 | `OBS-01`、`OBS-02`、`OBS-03`、`OBS-04`、`UI-05` | 静态审查 + 鉴权 SSE、事件游标回放、前端 EventSource、TaskLog 时间线、告警确认的本机 Chromium 实测；断网重连未演练 |
| 升级器（`app/updater/service.py`、`engine.py`、`versionstate.py`、`api/system.py`、`core/version_upgrade.py`、`deploy/*`） | 检查更新、版本门禁、数据库与 data 卷备份/回滚、不可逆迁移 | `OPS-01`、`OPS-02`、`OPS-09`、`OPS-16` | 自动化测试 + 临时实例健康探针 + 隔离 Docker 卷回滚演练；NAS 正式前端真实点击仍受发布确认约束 |
| Skills / MCP（`api/skills.py`、`mcp_server/*`、`tests/test_skills_surface.py`） | 命令 schema 复用、多账号 Cookie、工具清单、依赖 | `SEC-05`、`CFG-08`、`OPS-07` | pytest 4 passed + 真实临时后端 self-check；不再 skip |
| 发布/工具链（`promo-video*`、`site/deploy-hk.sh`、`.github/workflows/*`） | required checks、canonical 脚本、demo smoke、工作区卫生 | `OPS-03`、`OPS-04`、`OPS-05`、`OPS-06`、`OPS-08` | 真实成片审计 + 脚本本地校验；线上发布 smoke 未执行 |
| 数据库与迁移（`app/models.py`、`alembic/versions/*`、`deploy/*`） | 外键、nullable、索引、迁移兼容与备份 | `DATA-02`、`CFG-01`、`CFG-02`、`EXEC-08`、`OPS-02` | 静态审查 + 单条 PostgreSQL 外键实测；未做迁移 dry-run |
| 上游项目（`bili-sync`、`dysync.net`、`MediaCrawler`、`wechat-article-exporter`、`faster-whisper`、`yt-dlp`） | 只读能力边界、许可证、版本/工作区状态 | `OPS-06`、`OPS-08` | 仅工作区状态核对；未做全量构建/测试 |

### 尚未验证的盲区（必须保留到有证据为止）

- 本机 UI 覆盖无真实凭证的隔离实例：登录、九页导航、账号同步开关、订阅同步开关、设置页标签、素材详情、模型探测超时恢复和响应式布局已走通；账号重扫、真实素材删除和平台真实数据仍未验证。
- NAS 生产：没有执行发版后的更新、版本核对、数据库同步和功能回归。
- 平台真实数据：没有用真实 B 站/抖音/小红书/快手/知乎账号验证采集、登录态、风控、下载和评论链路。
- 观测链路：匿名 SSE 401、鉴权 SSE 回放、worker 事件跨进程、前端事件承接和 TaskLog 时间线已有本机证据；断网重连与长时间保留清理仍未做真机演练。
- 工具链：MCP 测试已不再 skip，宣传片审计器成片与官网 demo 产物已有本机证据；官网线上 smoke 与 NAS 正式版升级/回滚仍没有执行证据（隔离 Docker 卷恢复已有证据）。

### 本机 UI 验收记录（2026-10-18）

- 环境：隔离 SQLite `/tmp/xsai-local-accept-UmLWI1/platform.db`；后端 `:9200`；前端 `:5174`；Chromium 无头真实浏览器；临时管理员密码，验收后销毁。
- 覆盖：登录 → 九个导航页 → 账号同步开关 → 订阅同步开关 → 设置页存储/诊断/版本/管理员标签 → 素材详情 → 390×844 / 1440×900 布局。
- 结果：当日基线复现 `SEC-01`（匿名 SSE 200）、`SEC-04`（改密/登出后旧 token 仍 200）、`UI-05`（队列已清空与含 1 条失败并存）、`UI-08`（详情显示绝对路径）、`UI-09`（390px 下页面宽 719px、主区 146px）；这些已在后续条目关闭，当前状态以各条 `[x]` 与 2026-10-19 证据为准。
- 截图：`/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-local-ui-audit/assets-detail-absolute-path.png`、`/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-local-ui-audit/mobile-390-overview.png`。

## 已知边界（非缺陷，暂不纳入本轮修复）

这些限制在当前“单 API + 单 worker + PostgreSQL”架构下可接受；一旦改变部署形态，必须重新评估并升级为正式问题：

- 管理员会话与登录/API Key 限流现已落 PostgreSQL；登录限流按直连 peer IP 做 5 分钟滑动计数。若在反向代理后部署，必须由受信代理覆盖 `X-Forwarded-For` 并配置 ASGI 的 proxy headers，不能直接把客户端头当身份。
- `rate_limit` 的令牌桶是进程内；多 worker 进程会把限额乘以进程数。
- `storage.cached_root_file_sizes`/`cached_dir_size` 是进程内缓存；多 API 副本可能出现短时不一致。
- SQLite 仅用于开发/测试；生产必须 PostgreSQL，外键/`SKIP LOCKED`/迁移锁都依赖 PG 行为。
- 单管理员模式不支持多用户、角色和租户隔离；引入多用户前必须先重构权限模型。
- 微信单篇文章导入只支持公开 `mp.weixin.qq.com/s...` 链接，不支持公众号历史列表。

## 审查验证基线（2026-10-17）

> 2026-10-18 追加：总账校验测试已落地在根 `scripts/test_check_known_issues.py`（5 项通过）；产品代码与 `platform-api` 测试基线未改动，仍为 `863 passed, 1 skipped`。
>
> 2026-10-20 更新：当前全量回归为 `1106 passed, 0 skipped`；对抗性复审新增 `SEC-14`、`DATA-06`，定向回归见各条关闭记录。
>
> 2026-12-05 更新：全量回归基线升至 `1665 passed, 2 skipped`（`cd platform-api && .venv/bin/python -m pytest tests/ -q`）。本轮新增 `UI-19`、`CFG-33` 两条已关闭条目，回归明细见各自关闭记录。

> 2026-12-15 更新：全量回归基线升至 `1801 passed, 2 skipped`（`cd platform-api && .venv/bin/python -m pytest tests/ -q`）。本轮新增 `CFG-37`（嵌入/重排模型可配置 + 素材库「按意思搜」，v1.0.37）。

> 2026-12-10 更新：全量回归基线升至 `1800 passed, 2 skipped`（`cd platform-api && .venv/bin/python -m pytest tests/ -q`）。本轮新增 `CFG-36`（自动转录 / 自动速览默认开启，开关搬到处理队列页顶部），回归明细见该条关闭记录。

> 2026-12-06 更新：全量回归基线升至 `1724 passed, 2 skipped`（`cd platform-api && .venv/bin/python -m pytest tests/ -q`）。本轮新增 `CFG-34`、`CFG-35` 两条已关闭条目（四个模型槽位全部可留空，留空=跳过而非失败任务；只点过部分槽位也不再催配置），回归明细见各自关闭记录。

- `cd platform-api && uv run pytest tests/ -q -rs --disable-warnings`：`863 passed, 1 skipped`；跳过原因见 `OPS-07`。
- `cd platform-api/web && npm run build`：通过；`index-BQ1DxYtA.js` 2,101.71 kB，见 `UI-06`。
- SSE 未登录请求（历史基线与当前状态）：2026-10-18 基线为 `HTTP/1.1 200 OK`；修复后 `tests/test_route_security.py` 与隔离实例均为 `401`，见 `SEC-01`。
- PostgreSQL 删除被引用存储根：`ForeignKeyViolation media_asset_storage_root_id_fkey`，事务回滚，根仍存在，见 `DATA-02`。
- 本地演示库状态：`media_asset download done=47/error=27/pending=2`；`job done=36/error=78`；`sync_run error=9/running=1/success=18`；`sync_run#9` 卡 `running` 约 11,694 分钟，见 `EXEC-02`/`EXEC-03`。
- 未验证（截至 2026-10-20）：真实账号同步/采集、NAS 生产升级与 `pg_restore` 演练、官网线上 smoke、六个上游项目全量构建。登录态 UI 点击、MCP 工具面、隔离 Chromium 验收已有证据；对应风险仍以各 OPS 条目和盲区清单为准，不能用“未验证”替代修复。
