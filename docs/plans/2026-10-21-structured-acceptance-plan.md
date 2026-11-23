# 星采工作台 · 成熟结构化验收方案

> 版本：v1.0 · 2026-10-21
> 适用对象：`platform-api` 及其 Vue 前端；私有部署，不按公开开源项目的商标/许可证口径验收。
> 唯一问题真源：`docs/known-issues.md`。本方案只定义「怎么验、什么算通过、证据放哪」，不替代问题总账。

## 1. 目标与原则

验收的目标不是“能打开”，而是证明三件事同时成立：

1. **用户路径成立**：真实用户能完成登录、配置、同步、采集、查看与升级前检查。
2. **失败路径有承接**：接口失败、配置缺失、worker 离线、部分回滚都能在界面上解释并给出动作。
3. **契约不被绕过**：前后端字段、请求方法、分页总数、二进制响应都有编译期与运行期证据。

原则：

- 真实浏览器、真实表单、真实 DOM 事件；不用 jsdom 或单测冒充 UI 验收。
- 每次验收使用隔离数据库、隔离端口和临时存储根；绝不拿生产数据做可写验收。
- 截图、日志、JSON 结果必须落盘；失败也保留现场。
- 可以只验代码的层级在 CI 收口；需要 NAS/供应商/正式发行物的层级单独标注，不能混称“已完成”。

## 2. 验收分层

| 层级 | 名称 | 触发时机 | 环境 | 是否阻断合并 |
|---|---|---|---|---|
| L0 | 静态契约与台账门禁 | 每次提交 | 本机 | 是 |
| L1 | 后端自动化回归 | 每次提交 | SQLite + 可用 PostgreSQL | 是 |
| L2 | 前端构建与类型门禁 | 每次提交 | 本机 Node | 是 |
| L3 | 本机真实浏览器冒烟 | 每个功能批次 | 隔离后端 + Vite + Chromium | 是 |
| L4 | 本机浏览器深度流程 | 涉及写操作/升级/配置/分页 | 隔离数据 + 预置种子 | 是 |
| L5 | 部署参考环境验收 | 发版后 | NAS / Docker | 是（发版门禁） |
| L6 | 外部依赖闭环 | 发版后或供应商变更 | 真实模型 / 平台账号 | 是（对应问题项） |

## 3. 每次迭代的最小验收包

### L0 静态契约与台账

```bash
cd platform-api
.venv/bin/python scripts/audit_frontend_api_calls.py --json   # 必须 total=0
.venv/bin/python scripts/generate_api_types.py --check         # 必须 up to date
cd ..
python3 scripts/check_known_issues.py docs/known-issues.md   --plan docs/plans/2026-10-17-platform-architecture-hardening-plan.md
python3 -m unittest scripts.test_check_known_issues -v
```

通过标准：

- 无任何 `api.get/post/...('/api/...')` 手写调用。
- 每个被 UI 调用的 operation 都有生成响应类型；缺失即测试失败。
- 总账所有 `[x]` 都有日期、`Evidence:`、`Regression:`，且不含占位词。

### L1 后端回归

```bash
cd platform-api
.venv/bin/python -m pytest tests/ -q --disable-warnings -rs
XSAI_TEST_PG_URL='postgresql+psycopg2://...'   .venv/bin/python -m pytest tests/test_dashboard_postgres_smoke.py   tests/test_alembic_url_with_special_characters.py -q -rs
```

通过标准：全绿；只有明确记录的环境型 skip，且对应 PostgreSQL 专项已补跑。

### L2 前端构建

```bash
cd platform-api/web
npm run check && npm run build
```

通过标准：OpenAPI 类型无漂移、`tsc` 无错误、Vite 构建成功。

### L3/L4 本机浏览器验收

启动隔离实例：

1. 临时 SQLite + 临时 `PLATFORM_DATA_DIR` + 随机端口。
2. 首次启动通过 `/api/auth/setup` 设置管理员密码。
3. 启动 Vite，指向该后端。
4. 用真实 Chromium 登录并走页面流程。

每次至少覆盖：

- 视口 `1440x900` 与 `390x844`。
- 九个导航页面全部可进入。
- `scrollWidth <= innerWidth`，无页面级横向溢出。
- `console_errors`、`page_errors`、`api_5xx` 为空。
- 关键写操作真实点击并断言页面状态变化，不只断言请求发出。

本批次额外深度流程：

- 模型接入：列表加载、设置页打开、工作分配区可操作。
- 素材库：列表、筛选、详情抽屉、评论/工作流面板打开。
- 采集与关注：任务列表、账号下拉、创建入口可见。
- 处理队列：筛选、告警、任务日志入口。
- 系统设置：存储根、AI 时段、加工配置、诊断、版本页。
- 导出：Markdown/JSON 返回类型正确，不因联合响应崩溃。
- 窄屏：所有页面与抽屉无横向溢出。

证据目录：`platform-api/docs/plans/evidence/2026-10-21-structured-acceptance/`

必须包含：

- `result.json`：断言、视口、错误收集、截图路径。
- 桌面与 390px 截图：首页 + 每个关键流程页。
- 失败时附浏览器 console 与服务端日志片段。

### L5 部署参考环境（NAS）

只在用户确认发版后执行：

1. 通过前端「系统设置 → 版本与升级」检查更新、点击升级。
2. 验证 `/api/system/version`：版本、commit、`db_in_sync=true`。
3. 验证升级进度每一步有成功状态；失败时验证回滚终态。
4. 真实打开素材、队列、模型接入，确认静态资源与接口同版本。
5. 保留截图、版本 JSON、容器状态。

不得用命令行绕过前端按钮做“用户升级验收”；命令行只用于复现与排障。

### L6 外部依赖闭环

- 转录：正式镜像内 smoke + NAS 对失败任务重试成功。
- 视频理解：真实供应商模型导入、分配、一次成功调用。
- 历史头像：只读审计 454 条分类 + 浏览器实际显示验证。
- 发布溯源：tag commit、GHCR digest、运行版本三方一致。

## 4. 角色与责任边界

| 动作 | 开发者 | 验收者/用户 | 备注 |
|---|---|---|---|
| 代码、契约、自动化测试 | 负责 | 复核 | 必须留下实际命令输出 |
| 隔离浏览器验收 | 负责 | 抽查 | 证据必须可重放 |
| NAS 升级 | 配合 | 确认后执行 | 不可自行触发生产升级 |
| 供应商密钥/模型导入 | 提供入口 | 提供真实配置 | 不记录明文密钥 |
| 合规口径 | — | 决策 | 本项目按私有部署处理 |

## 5. 缺陷回流规则

任何一个验收失败都必须回到 `docs/known-issues.md`：

- 已有 ID：更新证据与状态，不新建同义条目。
- 新问题：新建稳定 ID，写清严重级别、架构根因、计划任务、验收标准。
- 修复完成：补日期、`Evidence:`、`Regression:`，再勾选。
- 只完成工具、文档或部分页面：保持未关闭，并在进展里写清边界。

## 6. 退出标准（Definition of Done）

一个版本可称为“验收完成”，必须同时满足：

- L0-L4 全绿，且证据归档。
- 总账无未解释的 P0/P1 代码缺陷。
- 所有 `[x]` 条目均可追溯到测试或真机证据。
- L5/L6 未完成项被明确列出，不用“应该没问题”代替证据。
- 回滚路径有可执行结论：完整回滚、部分回滚、禁止自动回滚三种终态都能在 UI 解释。
