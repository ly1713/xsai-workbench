# 平台架构加固 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 先修安全与执行平面的结构性问题，再统一配置/能力、工作流、存储生命周期和发布门禁，使后续迭代有稳定边界且每个已知问题可追踪关闭。

**Architecture:** 保留 FastAPI + PostgreSQL + 单 API + 单 worker + Vue 3，采用模块化单体。路由只做认证和命令分发；worker 与 API 复用 application use case；领域状态由统一 `JobOutcome` 和 workflow DAG 推进；配置/平台能力走注册表；文件操作只经 `StorageService`；跨进程事件走 outbox。

**Tech Stack:** Python 3.11+ / FastAPI / SQLAlchemy 2.0 / Alembic / PostgreSQL / Pydantic / Vue 3 / TypeScript / Vite / pytest / OpenAPI generator

**Design source:** [`2026-10-17-platform-architecture-hardening-design.md`](2026-10-17-platform-architecture-hardening-design.md)

**Issue ledger:** [`../known-issues.md`](../known-issues.md)

## Global Constraints

- 产品代码只在 `platform-api/` 子仓库修改和提交；根仓库只放文档与工作台资产。
- 不引入 Redis/Celery/Kafka，不拆微服务，不改单管理员模式。
- 凭证只 AES-GCM 加密存储；API/前端/日志永不回显明文；秘密不进普通 `SystemSetting`。
- 文件路径只允许 `storage_root + relative_path`；外部 API 不接受绝对输出路径。
- API 只做轻活；所有长任务走 PG `job_queue`；一个 API 进程 + 一个 worker 进程。
- 每个批次先写失败测试，再实现；每个任务结束运行目标测试 + `uv run pytest tests/ -q`。
- 不得通过删除/跳过测试来“修复”问题；确需 skip 必须写原因并登记 `OPS-07` 类条目。
- 不在未获得用户确认时打 tag、推镜像、发 Release 或升级 NAS。
- 每个任务完成时更新 `docs/known-issues.md`：只有证据齐全才勾 `[x]`。
- 所有时间戳保持 naive UTC 存储；前端统一补 `Z`。
- 所有新增公开 HTTP 端点必须有 Pydantic 响应模型；禁止裸 `dict` 响应。

---

## File Map

### Phase 0：基线与门禁

| 文件 | 责任 |
|---|---|
| `scripts/check_known_issues.py` | 校验总账 ID 唯一、必填字段、勾选证据、ARC 子问题双向映射、计划任务/Targets 映射 |
| `scripts/test_check_known_issues.py` | 在标准库 unittest 中执行总账校验（已创建并通过 5 项） |
| `tests/test_status_invariants.py` | job/run/asset 状态矩阵骨架 |
| `app/transport/http/router_registry.py` | 路由分类与默认拒绝装配 |
| `tests/test_route_security.py` | 路由覆盖/鉴权契约测试 |

### Phase 1：安全与执行平面

| 文件 | 责任 |
|---|---|
| `app/domain/jobs.py` | `JobOutcome`、`RetryClass`、错误码 |
| `app/core/queue.py` | 统一的 `complete_from_outcome()` / `fail_from_outcome()` |
| `app/workers/runner.py` | 只按 `JobOutcome` 推进状态 |
| `app/workers/handlers.py` | 迁移 handler 到新协议，失败不再 `return` |
| `app/application/commands/*.py` | 同步/采集/素材长操作的统一命令入口 |
| `app/api/subscriptions.py`、`followed_creators.py`、`crawl_tasks.py`、`assets.py` | 改为提交命令并返回 `202 + job_id` |
| `app/services/run_reconciler.py` | SyncRun/CrawlRun/Asset/Probe 卡死对账 |
| `app/modules/article_import.py`、`app/services/import_service.py` | HTML 白名单清洗与 raw payload 分离 |
| `web/src/components/SafeHtml.vue` | 前端二次清洗 |
| `app/core/secrets.py` | SecretStore 端口/实现，禁止普通 KV 存秘密 |
| `app/core/storage.py`、`app/services/storage_lifecycle.py` | 根校验、引用保护、素材两阶段删除 |
| `app/workers/handlers.py:handle_delete_asset` | 文件清理任务 |

### Phase 2：配置、能力与契约

| 文件 | 责任 |
|---|---|
| `app/domain/config.py` | `SettingSpec` / `SettingsRegistry` |
| `app/domain/capabilities.py` | `PlatformCapabilities` 清单 |
| `app/core/settings_registry.py` | 现有 KV 映射与迁移入口 |
| `app/core/scheduler.py` | 统一到期扫描（订阅 + 采集） |
| `app/services/crawl_service.py`、`app/services/sync_service.py` | 评论模式/下载策略统一 |
| `app/api/subscriptions.py`、`crawl_tasks.py`、`skills.py` | 共享命令 schema 校验 |
| `web/src/api/` | 生成类型与统一客户端 |
| `web/src/pages/Accounts.vue`、`FollowedCreators.vue`、`Crawl.vue`、`Settings.vue` | 接线修复与能力驱动 UI |

### Phase 3：工作流、观测与前端一致性

| 文件 | 责任 |
|---|---|
| `app/domain/workflow.py`、`app/services/workflow_engine.py` | DAG 依赖与 ready step |
| `app/models.py`、`alembic/versions/*` | `workflow_run/workflow_step/event_outbox` |
| `app/core/events.py`、`app/services/event_outbox.py` | 跨进程事件 |
| `app/api/pipeline.py` | TaskLog 查询、summary、分页 envelope |
| `web/src/pages/Pipeline.vue`、`Assets.vue`、`Overview.vue` | 分页/轮询/状态/筛选/时区 |

### Phase 4：发布与工具链

| 文件 | 责任 |
|---|---|
| `app/updater/service.py`、`app/updater/engine.py` | 版本/DB 健康校验与不可逆迁移策略 |
| `promo-video*/scripts/audit_video.py` | required checks 与 canonical wrapper |
| `site/deploy-hk.sh` | demo smoke |
| `.github/workflows/*`、`pyproject.toml` | MCP 依赖/契约/工作区检查 |

---

## Phase 0：基线与门禁

### Task 0.1：建立总账机器校验

**Files:**
- Create: `scripts/check_known_issues.py`
- Create: `scripts/test_check_known_issues.py`
- Modify: `docs/known-issues.md`（若字段格式需要修正）

**Interfaces:**
- Consumes: Markdown 中 `### [ ] ID · 标题` / `### [x] ID · 标题` 结构。
- Produces: `validate_issue_ledger(text: str) -> list[str]`，返回错误列表；CLI 非 0 表示失败。

**Targets:** 无直接问题 ID（门禁基础设施；其存在用于防止总账漏项）

- [x] **Step 1: 写失败测试**

```python
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.check_known_issues import validate_issue_ledger


def test_ledger_has_no_errors():
    text = (Path(__file__).resolve().parents[1] / "docs" / "known-issues.md").read_text(encoding="utf-8")
    assert validate_issue_ledger(text) == []


def test_closed_issue_requires_evidence():
    text = "### [x] SEC-99 · demo\n\n- 严重级别: P0\n- 架构根因: ARC-01\n- 计划任务: T1.1\n- 关闭记录: 待修复\n"
    errors = validate_issue_ledger(text)
    assert any("缺少验收证据" in error for error in errors)
```

- [x] **Step 2: 运行并确认失败**

Run:
```bash
cd /www/wwwroot/xsai-workbench && python3 -m unittest scripts.test_check_known_issues -v
```
Expected: FAIL with `ModuleNotFoundError: scripts.check_known_issues`.

- [ ] **Step 3: 实现最小校验器**

```python
from __future__ import annotations

import re
import sys
from pathlib import Path

_ISSUE = re.compile(r"^### \[([ x])\] ([A-Z]+-\d+) · (.+)$", re.M)
_REQUIRED = ("严重级别", "架构根因", "计划任务", "关闭记录")


def validate_issue_ledger(text: str) -> list[str]:
    matches = list(_ISSUE.finditer(text))
    if not matches:
        return ["未找到任何问题条目"]
    errors: list[str] = []
    seen: set[str] = set()
    for index, match in enumerate(matches):
        checked, issue_id, _title = match.groups()
        if issue_id in seen:
            errors.append(f"重复 ID: {issue_id}")
        seen.add(issue_id)
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = text[match.end():end]
        for field in _REQUIRED:
            if f"- {field}:" not in body:
                errors.append(f"{issue_id} 缺少字段: {field}")
        if checked == "x":
            record = next((line for line in body.splitlines() if line.startswith("- 关闭记录:")), "")
            if "待修复" in record or len(record.split(":", 1)[-1].strip()) < 20:
                errors.append(f"{issue_id} 已勾选但缺少验收证据")
    return errors


def main() -> int:
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/known-issues.md")
    errors = validate_issue_ledger(path.read_text(encoding="utf-8"))
    for error in errors:
        print(error)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: 运行校验器和测试**

Run:
```bash
python3 scripts/check_known_issues.py docs/known-issues.md --plan docs/plans/2026-10-17-platform-architecture-hardening-plan.md
python3 -m unittest scripts.test_check_known_issues -v
```
Expected: CLI 输出 0 errors；unittest 5 passed。

- [ ] **Step 5: 提交（两个仓库分别提交）**

```bash
cd /www/wwwroot/xsai-workbench
git add scripts/test_check_known_issues.py scripts/check_known_issues.py
git commit -m "test: validate known issue ledger"
git add scripts/check_known_issues.py docs/known-issues.md docs/plans/2026-10-17-platform-architecture-hardening-design.md docs/plans/2026-10-17-platform-architecture-hardening-plan.md
git commit -m "docs: add architecture hardening backlog and plan"
```

### Task 0.2：路由分类与默认拒绝

**Files:**
- Create: `platform-api/app/transport/http/router_registry.py`
- Create: `platform-api/tests/test_route_security.py`
- Modify: `platform-api/app/main.py:100-125`
- Modify: `platform-api/app/api/auth.py`
- Modify: `platform-api/app/api/system.py`（公开版本路由）

**Interfaces:**
- Produces: `RouteGroup(name, prefix, auth, exposed_to_api_key, reason)`。
- Produces: `build_api_router(group) -> APIRouter`。
- Produces: `PUBLIC_ROUTES = frozenset({...})` 与 `assert_routes_classified(app)`。

**Targets:** `SEC-01`、`OPS-25`、`MCP-01`

- [x] **Step 1: 写失败测试**

```python
from app.transport.http.router_registry import CLASSIFIED_PATHS


def test_every_api_route_is_classified(client):
    paths = {route.path for route in client.app.routes if route.path.startswith("/api/")}
    public = {"/api/auth/status", "/api/auth/login", "/api/system/version"}
    assert paths == public | CLASSIFIED_PATHS


def test_sse_requires_admin(anon_client):
    assert anon_client.get("/api/events/stream").status_code == 401
```

- [x] **Step 2: 运行并确认失败**

Run: `cd platform-api && uv run pytest tests/test_route_security.py -q`
Expected: FAIL；`router_registry` 不存在，SSE 返回 200。

- [ ] **Step 3: 实现分类与 SSE 鉴权**

实现要点：
- `AuthPolicy` 枚举：`PUBLIC_READ/ADMIN/SCOPE_READ/SCOPE_OPERATE/SCOPE_ADMIN`；
- `build_api_router` 根据策略挂 `Depends(security.require_admin)` 或 `require_scope(...)`；
- `PUBLIC_ROUTES` 只包含 auth status/login、system version；
- `assert_routes_classified` 收集所有 `/api/*` 路径，未分类抛 `RuntimeError`；
- SSE 改用 admin router，并返回 401 给匿名；
- FastAPI `include_router` 顺序保持，避免路径冲突。

- [ ] **Step 4: 跑目标测试**

```bash
cd platform-api && uv run pytest tests/test_route_security.py tests/test_final_fixes.py tests/test_storage_browse_api.py tests/test_skills_surface.py -q
```
Expected: all passed；匿名 SSE/设置/素材/系统业务路由 401。

- [ ] **Step 5: 更新总账并提交**

关闭 `SEC-01`，写 pytest 与 `curl -sS -D -` 证据；运行 `check_known_issues.py --plan docs/plans/2026-10-17-platform-architecture-hardening-plan.md`；提交 `feat: enforce default-deny api routing (SEC-01)`。

### Task 0.3：状态矩阵与基线证据

**Files:**
- Create: `platform-api/tests/test_status_invariants.py`
- Modify: `docs/known-issues.md`

**Interfaces:**
- Produces: `status_pair_ok(job_status: str, run_status: str) -> bool`。
- Produces: `assert_status_consistent(job_status, run_status)`。

**Targets:** 无直接问题 ID（为 EXEC-01/02/05/06 提供共享状态矩阵基线）

**Targets:** `EXEC-01`、`EXEC-02`、`EXEC-05`、`EXEC-06`

- [ ] **Step 1: 写失败测试**

```python
import pytest


@pytest.mark.parametrize(
    ("job_status", "run_status", "expected_ok"),
    [
        ("done", "success", True),
        ("done", "error", False),
        ("error", "error", True),
    ],
)
def test_job_and_run_status_are_consistent(job_status, run_status, expected_ok):
    from app.domain.status import status_pair_ok

    assert status_pair_ok(job_status, run_status) is expected_ok
```

- [ ] **Step 2: 运行并确认失败**

Run: `cd platform-api && uv run pytest tests/test_status_invariants.py -q`
Expected: FAIL，`app.domain.status` 不存在。

- [ ] **Step 3: 实现最小状态矩阵**

```python
_ALLOWED = {
    ("done", "success"),
    ("queued", "error"),
    ("queued", "running"),
    ("running", "running"),
    ("error", "error"),
    ("cancelled", "cancelled"),
}


def status_pair_ok(job_status: str, run_status: str) -> bool:
    return (job_status, run_status) in _ALLOWED


def assert_status_consistent(job_status: str, run_status: str) -> None:
    assert status_pair_ok(job_status, run_status), (job_status, run_status)
```

- [ ] **Step 4: 运行测试并记录基线**

```bash
cd platform-api && uv run pytest tests/test_status_invariants.py -q
cd /www/wwwroot/xsai-workbench && python3 scripts/check_known_issues.py docs/known-issues.md --plan docs/plans/2026-10-17-platform-architecture-hardening-plan.md
```
Expected: passed；总账格式无错误。

- [ ] **Step 5: 提交**

```bash
cd /www/wwwroot/xsai-workbench/platform-api
git add tests/test_status_invariants.py app/domain/status.py
git commit -m "test: codify job run status invariants"
```

---

## Phase 1：安全与执行平面

### Task 1.1：HTML 清洗与秘密边界

**Files:**
- Modify: `platform-api/app/modules/article_import.py`
- Modify: `platform-api/app/services/import_service.py`
- Modify: `platform-api/app/api/system.py:194-220`
- Modify: `platform-api/web/src/pages/Assets.vue:218`
- Create: `platform-api/web/src/components/SafeHtml.vue`
- Test: `platform-api/tests/test_article_import.py`
- Test: `platform-api/tests/test_llm_settings.py`
- Test: `platform-api/tests/test_cover_ssrf.py`

**Interfaces:**
- Produces: `sanitize_article_html(html: str) -> str`。
- Produces: `SafeHtml` Vue props `{ html: string }`。
- Consumes: `raw_payload` 表（保存原始 HTML）。

**Targets:** `SEC-02`、`SEC-07`、`SEC-10`、`SEC-11`、`SEC-12`、`SEC-13`、`SEC-14`、`SEC-15`、`UI-11`

- [ ] **Step 1: 写失败测试**

```python
def test_article_html_strips_scripts():
    from app.modules.article_import import sanitize_article_html

    dirty = '<p onclick="x()">hi</p><script>alert(1)</script><a href="javascript:x">x</a>'
    clean = sanitize_article_html(dirty)
    assert "script" not in clean.lower()
    assert "onclick" not in clean.lower()
    assert "javascript:" not in clean.lower()


def test_system_settings_rejects_llm_api_key(client, session):
    resp = client.put("/api/system/settings", json={"llm_api_key": "sk-live"})
    assert resp.status_code == 422
    from app.models import SystemSetting
    assert session.get(SystemSetting, "llm_api_key") is None


@pytest.mark.parametrize("url", [
    "http://127.0.0.1/x.jpg",
    "http://169.254.169.254/latest/meta-data/",
    "http://10.0.0.1/x.jpg",
])
def test_cover_fetch_rejects_private_networks(monkeypatch, url):
    from app.core.egress import EgressClient

    called = False

    async def fail_if_called(*_a, **_k):
        nonlocal called
        called = True

    monkeypatch.setattr("httpx.AsyncClient.get", fail_if_called)
    with pytest.raises(ValueError, match="private|不允许|内网"):
        asyncio.run(EgressClient().fetch_image(url, purpose="cover"))
    assert called is False
```

- [ ] **Step 2: 运行并确认失败**

Run: `cd platform-api && uv run pytest tests/test_article_import.py tests/test_llm_settings.py -q`
Expected: FAIL；清洗函数不存在，设置接口仍接受密钥。

- [ ] **Step 3: 实现清洗与秘密拒绝**

实现要点：
- 添加 `nh3` 依赖到 `pyproject.toml`；
- 白名单标签：`p/br/strong/em/ul/ol/li/blockquote/h1-h6/img/a/figure/figcaption`；
- 属性：`href/src/alt/title/width/height`；协议只允许 `http/https`；
- `parse_article_html` 返回 `html_clean`；原始 HTML 写入 `foundation.record_raw` 的 `raw_payload`；
- `import_service` 只写 `extra={"html": html_clean}`；
- `/api/system/settings` 的 allowed 集合移除 `llm_api_key`，非法键返回 422；
- `web` 增加 `dompurify`，`Assets.vue` 改为 `<SafeHtml :html="article.html" />`；
- `SafeHtml` 内使用 `DOMPurify.sanitize`，禁止页面直接 `v-html`。

- [ ] **Step 4: 跑后端与前端验证**

```bash
cd platform-api && uv run pytest tests/test_article_import.py tests/test_llm_settings.py tests/test_skills_import.py -q
cd platform-api/web && npm run build
```
Expected: pytest passed；build passed。

- [ ] **Step 5: 更新总账并提交**

关闭 `SEC-02`、`SEC-03`、`SEC-07`；记录 XSS/SSRF 载荷和设置拒绝证据；提交 `fix: sanitize external html and block private-network fetches (SEC-02 SEC-03 SEC-07)`。

#### Task 1.x 共用测试 helper 契约

以下 helper 在 `platform-api/tests/helpers_architecture.py` 中实现一次，后续任务复用：

```python
def _seed_account(session, platform="douyin"):
    account = PlatformAccount(platform=platform, display_name=f"{platform}-test", status="active")
    session.add(account)
    session.commit()
    return account


def _seed_content(session, platform="douyin", like=0, comment=0):
    account = _seed_account(session, platform)
    content = ContentItem(
        account_id=account.id,
        platform=platform,
        external_id=f"{platform}-{uuid.uuid4().hex[:8]}",
        content_type="video",
    )
    session.add(content)
    session.flush()
    session.add(ContentMetricSnapshot(content_id=content.id, like=like, comment=comment))
    session.commit()
    return content


def _seed_subscription_with_custom_root(session):
    account = _seed_account(session)
    root = StorageRoot(name="custom", path="/tmp/custom-root")
    session.add(root)
    session.flush()
    sub = Subscription(
        account_id=account.id, platform="douyin", source_type="favorite", remote_id="f-1",
        storage_root_id=root.id, download_quality="720",
    )
    session.add(sub)
    session.commit()
    return sub, root


```

`updater_service._do_health` 必须在实现中读取响应 JSON 并比较版本；健康测试通过 monkeypatch `_probe_version` 返回结构化版本，不访问网络。

### Task 1.2：统一 JobOutcome 与终态对账

**Files:**
- Create: `platform-api/app/domain/jobs.py`
- Modify: `platform-api/app/core/queue.py`
- Modify: `platform-api/app/workers/runner.py`
- Modify: `platform-api/app/workers/handlers.py`
- Modify: `platform-api/app/services/sync_service.py`
- Modify: `platform-api/app/services/crawl_service.py`
- Modify: `platform-api/app/services/model_probe.py`
- Modify: `platform-api/app/services/asset_state.py`
- Test: `platform-api/tests/test_job_outcome.py`
- Test: `platform-api/tests/test_download_handler.py`
- Test: `platform-api/tests/test_sync_run_status.py`

**Interfaces:**
- Produces: `RetryClass`（NEVER/BACKOFF/RISK_COOLDOWN/MANUAL）。
- Produces: `JobOutcome(ok, retry, code, message, detail)`。
- Produces: `complete_from_outcome(db, job, outcome)` 与 `fail_from_outcome(db, job, outcome)`。
- Produces: `handler(db, payload, job=None) -> JobOutcome`。

**Targets:** `EXEC-01`、`EXEC-02`、`EXEC-05`、`EXEC-06`、`EXEC-08`、`DATA-07`、`EXEC-10`、`EXEC-15`

- [ ] **Step 1: 写失败测试**

```python
@pytest.mark.asyncio
async def test_download_failure_marks_job_error(session, monkeypatch):
    from app.domain.jobs import RetryClass
    from app.modules.media_download import DownloadResult
    from app.workers import handlers

    async def fake_download(*_a, **_k):
        return DownloadResult(ok=False, message="HTTP 403")

    monkeypatch.setattr(handlers.media_download, "download", fake_download)
    outcome = await handlers.handle_download(session, {"asset_id": 1})
    assert outcome.ok is False
    assert outcome.retry is RetryClass.BACKOFF


def test_sync_error_cannot_be_done():
    from app.domain.status import assert_status_consistent
    import pytest

    with pytest.raises(AssertionError):
        assert_status_consistent(job_status="done", run_status="error")
```

- [ ] **Step 2: 运行并确认失败**

Run: `cd platform-api && uv run pytest tests/test_job_outcome.py tests/test_download_handler.py -q`
Expected: FAIL；handler 返回 None，状态断言不存在。

- [ ] **Step 3: 实现 JobOutcome 与 runner 协议**

实现要点：
- `JobOutcome.ok` 与 `retry` 不矛盾：成功必须 `retry=NEVER`；
- runner 调用 handler 后必须收到 `JobOutcome`；迁移期兼容 `None`，但记 warning，新 handler 禁止；
- download 失败返回 `retry=BACKOFF`；永久输入错误返回 `NEVER`；
- sync/crawl handler 读取 `run.status`：error -> `ok=False`；`MANUAL` 用于账号掉线/路径无效；
- probe 前置失败写 `probe_status=failed`、`probe_error`，返回 `NEVER`；
- runner 在 `queue.complete/fail` 后调用 `reconcile_job_terminal`，立即更新 asset/run；
- `asset_state.reset_stale_assets` 只作为崩溃兜底；
- `queue.reset_stale_running` 同时清理 `heartbeat_at` 过期的 job。

- [ ] **Step 4: 跑状态矩阵与核心用例**

```bash
cd platform-api && uv run pytest tests/test_job_outcome.py tests/test_download_handler.py tests/test_status_invariants.py tests/test_sync_run_status.py tests/test_tiered_handlers.py tests/test_model_probe.py -q
```
Expected: all passed；任何失败 job 不会留下 `done`。

- [ ] **Step 5: 更新总账并提交**

关闭 `EXEC-01`、`EXEC-02`、`EXEC-05`、`EXEC-06`；记录测试输出；提交 `refactor: unify job outcomes and terminal reconciliation (EXEC-01 EXEC-02 EXEC-05 EXEC-06)`。

### Task 1.3：手动操作改入队与运行对账

**Files:**
- Create: `platform-api/app/application/commands/sync.py`
- Create: `platform-api/app/application/commands/crawl.py`
- Create: `platform-api/app/services/run_reconciler.py`
- Modify: `platform-api/app/api/subscriptions.py:185-198`
- Modify: `platform-api/app/api/followed_creators.py:319-336`
- Modify: `platform-api/app/api/crawl_tasks.py:112-118`
- Modify: `platform-api/app/api/skills.py:223-239`
- Modify: `platform-api/app/workers/handlers.py:453-466`
- Modify: `platform-api/app/services/sync_service.py:37-45`
- Modify: `platform-api/app/services/crawl_service.py:70-82`
- Test: `platform-api/tests/test_manual_jobs.py`
- Test: `platform-api/tests/test_run_reconciler.py`

**Interfaces:**
- Produces: `enqueue_sync(db, subscription_id, force=False) -> EnqueueResult`。
- Produces: `enqueue_crawl(db, task_id, force=False) -> EnqueueResult`。
- Produces: `reconcile_runs(db, older_than_minutes=30) -> dict[str, int]`。

**Targets:** `EXEC-03`、`SYNC-01`

- [ ] **Step 1: 写失败测试**

```python
def test_manual_sync_returns_202_and_job(client, session):
    resp = client.post("/api/subscriptions/1/sync")
    assert resp.status_code == 202
    assert resp.json()["job_id"] > 0


def test_stale_sync_run_is_marked_error(session):
    from app.services.run_reconciler import reconcile_runs
    from app.models import SyncRun
    from datetime import datetime, timedelta

    run = SyncRun(subscription_id=1, status="running", started_at=datetime.utcnow() - timedelta(hours=2))
    session.add(run); session.commit()
    assert reconcile_runs(session)["sync"] == 1
    session.refresh(run)
    assert run.status == "error"
```

- [ ] **Step 2: 运行并确认失败**

Run: `cd platform-api && uv run pytest tests/test_manual_jobs.py tests/test_run_reconciler.py -q`
Expected: FAIL；接口 200、无 reconciler。

- [ ] **Step 3: 实现命令与对账**

实现要点：
- `enqueue_sync` 校验订阅、账号、平台能力后只入队；payload 包含 `force`；
- `enqueue_crawl` 同理；API 返回 `202 + job_id`；
- `run_reconciler` 使用 `heartbeat_at` 或 `started_at`；对应 job 不存在/已终态则把 run 置 error；
- worker janitor 每 120s 调 `reconcile_runs`，启动时跑一次；
- `trigger_sync`（Skills）复用 `enqueue_sync`，禁止直接调用服务；
- 手动 sync 传 `force=True` 给 cache；不强制时 UI 显示“可能使用缓存”。

- [ ] **Step 4: 跑目标测试**

```bash
cd platform-api && uv run pytest tests/test_manual_jobs.py tests/test_run_reconciler.py tests/test_follow_sync_separation.py tests/test_pipeline_e2e.py -q
```
Expected: all passed；API 不执行平台抓取。

- [ ] **Step 5: 更新总账并提交**

关闭 `EXEC-03`、`SYNC-01`；提交 `refactor: enqueue manual sync and crawl commands (EXEC-03 SYNC-01)`。

### Task 1.4：存储根与素材生命周期

**Files:**
- Create: `platform-api/app/domain/storage.py`
- Create: `platform-api/app/services/storage_lifecycle.py`
- Modify: `platform-api/app/api/system.py:128-169`
- Modify: `platform-api/app/api/assets.py`（新增 DELETE）
- Modify: `platform-api/app/api/skills.py:418-447`
- Modify: `platform-api/app/workers/handlers.py`（新增 delete_asset）
- Modify: `platform-api/app/models.py:270-285`
- Create: `platform-api/alembic/versions/0024_storage_lifecycle.py`
- Test: `platform-api/tests/test_storage_lifecycle.py`

**Interfaces:**
- Produces: `StorageRootIn` 校验（非空、绝对/UNC、去重）。
- Produces: `StorageLifecycleService.delete_root()`；`delete_asset(db, asset_id, actor, reason) -> job_id`。
- Produces: `delete_asset` job type。

**Targets:** `DATA-01`、`DATA-02`、`DATA-03`、`DATA-04`、`DATA-05`、`DATA-06`、`EXEC-07`、`UI-08`

- [x] **Step 1: 写失败测试**

```python
def test_empty_storage_root_rejected(client):
    resp = client.post("/api/system/storage-roots", json={"name": "x", "path": ""})
    assert resp.status_code == 422


def test_delete_referenced_root_conflicts(client, session):
    resp = client.delete("/api/system/storage-roots/1")
    assert resp.status_code == 409
    assert resp.json()["detail"]["assets"] > 0


def test_delete_asset_cleans_files(client, session, tmp_path, monkeypatch):
    root = StorageRoot(name="r", path=str(tmp_path), is_default=True)
    session.add(root); session.commit()
    content = ContentItem(account_id=1, platform="douyin", external_id="del-1", content_type="video")
    session.add(content); session.commit()
    asset = MediaAsset(content_id=content.id, storage_root_id=root.id, relative_path="x", video_file="v.mp4")
    target = tmp_path / "x" / "v.mp4"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"video")
    session.add(asset); session.commit()

    resp = client.delete(f"/api/assets/{asset.id}")
    assert resp.status_code == 202
    job = session.get(JobQueue, resp.json()["job_id"])
    assert job.job_type == "delete_asset"
    from app.workers.handlers import handle_delete_asset
    asyncio.run(handle_delete_asset(session, job.payload, job))
    assert not target.exists()
```

- [x] **Step 2: 运行并确认失败**

Run: `cd platform-api && uv run pytest tests/test_storage_lifecycle.py -q`
Expected: FAIL；空根被接受，删根 500，素材删除无文件清理。

- [x] **Step 3: 实现生命周期**

实现要点：
- `StorageRootIn.path` 使用 `constr(strip_whitespace=True, min_length=1)`，并校验绝对/UNC/重复；
- `delete_root` 统计 `media_asset/platform_account/subscription` 引用，返回 409 + 计数；
- `MediaAsset.deleted_at` 可空；列表/详情默认过滤；
- `DELETE /api/assets/{id}` 创建 `delete_asset` job 并软删除；
- worker 清理 `relative_path` 下文件、封面缓存、临时文件；成功后物理删除或保留 tombstone；
- `media_download` 使用 `.part` + 原子 rename，失败清理；
- FK 迁移加 `RESTRICT` 或显式迁移，先统计再改；
- UI 删除存储根显示引用数，素材删除显示 202 + 进度。

- [x] **Step 4: 跑生命周期与回归**

```bash
cd platform-api && uv run pytest tests/test_storage_lifecycle.py tests/test_account_storage_layout.py tests/test_download_handler.py tests/test_storage_browse_api.py -q
```
Expected: all passed；删除被引用根 409；文件清理可重试。

- [x] **Step 5: 更新总账并提交**

关闭 `DATA-01`、`DATA-02`、`DATA-03`、`DATA-04`、`EXEC-07`、`UI-08`；记录 PostgreSQL 实际外键证据；证据见 `docs/plans/evidence/2026-10-18-storage-lifecycle/report.md`。提交需等待用户明确要求，当前只保留工作区改动。

### Task 1.5：秘密迁移与会话撤销

**Files:**
- Create: `platform-api/app/core/secrets.py`
- Create: `platform-api/alembic/versions/0024_secret_migration.py`
- Modify: `platform-api/app/services/understand_service.py:60-76`
- Modify: `platform-api/app/modules/analysis.py:45-70`
- Modify: `platform-api/app/api/auth.py:53-69`
- Modify: `platform-api/app/core/security.py:55-75`
- Test: `platform-api/tests/test_secret_store.py`
- Test: `platform-api/tests/test_auth_revocation.py`
- Test: `platform-api/tests/test_llm_settings.py`

**Interfaces:**
- Produces: `SecretStore.encrypt(scope, payload)` / `SecretStore.decrypt(ciphertext)`。
- Produces: `security.revoke_all_tokens()`。

**Targets:** `SEC-03`、`SEC-04`、`SEC-06`、`SEC-08`、`SEC-09`、`CFG-05`、`CFG-16`

**当前状态:** `SEC-04` 已完成会话撤销；`CFG-05` 已完成旧 LLM 配置认领与运行期单一路由。SecretStore 统一抽象、跨重启限流仍未完成，因此本任务整体保持未完成。

- [x] **Step 1: 会话撤销失败测试**（`tests/test_auth_revocation.py`）

```python
def test_logout_revokes_bearer_token(client):
    token = login(client)
    client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert client.get("/api/system/settings", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_password_change_revokes_old_token(client):
    token = login(client)
    client.post("/api/auth/change-password", json={"old_password": "pw", "new_password": "newpw"})
    assert client.get("/api/system/settings", headers={"Authorization": f"Bearer {token}"}).status_code == 401
```

- [x] **Step 2: 会话撤销测试先红**（4 个旧 token 用例失败）

Run: `cd platform-api && uv run pytest tests/test_auth_revocation.py tests/test_secret_store.py -q`
Expected: FAIL；旧 token 仍有效，SecretStore 不存在。

- [ ] **Step 3: 实现秘密与会话**（会话撤销与旧 LLM 一次性认领已实现；SecretStore 统一抽象未完成）

实现要点：
- `SecretStore` 只加密/解密，不暴露明文响应；
- 迁移扫描 `system_setting` 的 `llm_api_key`；如存在，创建/更新 `AiProvider` 后删除旧键（不打印值）；
- 所有 LLM fallback 统一走 ModelAccessService；旧 `llm_*` 缺失时返回迁移提示；
- `security` 增加 `revoke_all_tokens()`；logout/change-password 调用；
- Bearer token 与 Cookie 都失效；测试覆盖两通道。

- [x] **Step 4: 会话撤销回归通过**

```bash
cd platform-api && uv run pytest tests/test_auth_revocation.py tests/test_secret_store.py tests/test_llm_settings.py tests/test_model_access_e2e.py -q
```
Expected: all passed。

- [ ] **Step 5: 更新总账并提交**（`CFG-05` 已回填；其余目标未完成，且未提交）

关闭 `SEC-03`、`SEC-04`、`SEC-06`、`CFG-05`、`CFG-16`；提交 `feat: centralize secrets, revoke sessions, and persist rate limits (SEC-03 SEC-04 SEC-06 CFG-05 CFG-16)`。

---

## Phase 2：配置、能力与契约

### Task 2.1：SettingsRegistry 与三态配置

**Files:** `platform-api/app/domain/config.py`、`app/core/settings_registry.py`、`app/models.py`、`alembic/versions/0025_settings_registry.py`、`app/core/scheduler.py`、`app/services/auto_process.py`、`app/api/system.py`、`web/src/pages/Settings.vue`

**Targets:** `CFG-01`、`CFG-02`、`CFG-04`、`CFG-09`、`CFG-15`、`CFG-18`、`CFG-19`、`CFG-20`、`CFG-21`、`CFG-22`、`CFG-23`、`CFG-24`、`CFG-25`、`CFG-26`、`CFG-27`、`CFG-28`、`CFG-29`、`CFG-30`、`CFG-31`、`CFG-32`、`CFG-33`、`CFG-34`、`CFG-35`、`CFG-36`、`CFG-37`、`OBS-07`、`OBS-08`

**关键失败测试：**
```python
def test_subscription_interval_none_uses_global_range(session):
    sub = Subscription(
        account_id=1, platform="douyin", source_type="favorite", remote_id="f1",
        interval_minutes=None, enabled=True,
    )
    session.add(sub); session.commit()
    spec = SettingsRegistry.default().get("sync_interval_minutes")
    assert spec.nullable is True
    assert resolve_subscription_interval(sub, {"interval_min_minutes": 300, "interval_max_minutes": 360}) in range(300, 361)


def test_subscription_auto_process_inherits_global_true(session):
    sub = Subscription(
        account_id=1, platform="douyin", source_type="favorite", remote_id="f1",
        auto_transcribe=None, auto_analyze=None,
    )
    session.add(sub); session.commit()
    content = ContentItem(
        account_id=1, platform="douyin", external_id="c1", source_kind="subscription", source_id=sub.id,
    )
    session.add(content); session.commit()
    assert auto_process_flags(session, content, {"auto_transcribe": True, "auto_analyze": True}) == (True, True)


def test_every_setting_has_consumer():
    assert find_setting_specs_without_consumer() == []
```

**实现顺序：**
- [x] 建 `SettingSpec`/registry，映射现有键；
- [x] 字段改 nullable，迁移旧默认值；默认 360/False 转 NULL，显式业务值保留；
- [x] `scheduler` 与 `auto_process` 改用 registry；
- [x] 删除 `Settings.vue` 死代码，代理字段移到部署配置；
- [x] API key 变化 bump fingerprint；
- [x] 更新 UI 显示“继承全局/固定值/显式关闭”。

**2026-11-03 追加（`CFG-23`、`CFG-24`、`CFG-25`、`CFG-26`、`CFG-27`、`OBS-07`、`OBS-08`）：** 配置口径同样约束「能力描述」与「能力验证」。三处收口：

1. `CFG-24`：视频能力探针从 2 秒纯色块升级为「红→蓝→绿三段 + 每段随机 4 位 token」的 3 秒视频，要求模型按时间顺序报出三色并读出画面文字，两项分别记账；`_PROBE_VERSION` 升为 `v2` 并纳入 `capabilities_of` 的失效判定，探针变严后旧绿灯自动失效（手工覆盖除外）。
2. `CFG-23`：前端把「爆款拆解需要视觉模型」的错误描述改为「视频理解需要真视频输入，拆解只需强文本模型且依赖视频理解先完成」，并去掉全部「抽帧」措辞。

**2026-11-03 追加（实测基线）：** 用本机真实素材跑了一轮能力基线，发现三处「与任务无关的默认值」在拖质量，全部按实测改：
- `OBS-08`：默认转录 `base` 对 12 个专有名词只认对 3 个，`medium` 认对 11 个；默认改 medium。
- `CFG-25`：视频压缩原来只限高度，竖屏 1080x1920 被压成 406x720，画面文字保留率掉到 0.08；改为按短边缩放后回到 0.99。
- `CFG-26`：拆解超时 90 秒，带推理的模型实测要 77~239 秒，默认改 300 秒并可在设置页调。
- `CFG-27`：`response_format` 只是请求不是保证，两个模型无视它输出 Markdown 就被判死；加修复轮后从 0/3 变 3/3，失败归类也从 `unknown` 改成 `invalid_json`。
完整对比表、原始数据与截图见 `docs/plans/evidence/2026-11-03-model-capability-benchmark/report.md`。
3. `OBS-07`：转录上限从写死 8000 改为 `breakdown_transcript_limit`（默认 24000）；转录只送一份带时间戳的版本；截断显式告知模型；视频理解自评 `confidence` 落库（迁移 `0033`）并在拆解提示词中体现。

### Task 2.2：能力清单、采集调度与评论模式

**Files:** `platform-api/app/domain/capabilities.py`、`app/api/crawl_tasks.py`、`app/api/skills.py`、`app/services/crawl_service.py`、`app/core/scheduler.py`、`app/modules/crawler/__init__.py`、`web/src/pages/Crawl.vue`、`web/src/pages/FollowedCreators.vue`

**Targets:** `CFG-03`、`CFG-06`、`CFG-07`、`CFG-08`、`CFG-10`、`CFG-17`、`CRAWL-01`、`CRAWL-02`、`CRAWL-03`、`CRAWL-04`

**关键失败测试：**
```python
@pytest.mark.parametrize("mode", ["off", "gate", "force"])
def test_comment_mode_is_consumed(session, mode):
    content = _seed_content(session, platform="douyin", like=0, comment=0)
    policy = CommentPolicy(mode=mode)
    created = enqueue_comment_jobs(session, [content], platform="douyin", policy=policy)
    assert (created == 1) is (mode == "force")


def test_crawl_task_due_scan_enqueues_once(session, monkeypatch):
    task = CrawlTask(platform="douyin", keyword="x", enabled=True, interval_minutes=60)
    session.add(task); session.commit()
    monkeypatch.setattr(scheduler, "SessionLocal", lambda: session)
    asyncio.run(scheduler.enqueue_due_crawl_tasks())
    asyncio.run(scheduler.enqueue_due_crawl_tasks())
    jobs = session.scalars(select(JobQueue).where(JobQueue.job_type == "crawl")).all()
    assert len(jobs) == 1


def test_unsupported_source_type_returns_422(client, session, platform, source_type):
    account = _seed_account(session, platform=platform)
    resp = client.post("/api/subscriptions", json={
        "account_id": account.id, "source_type": source_type, "remote_id": "r",
    })
    assert resp.status_code == 422
    assert "不支持" in resp.text or "supported_source_types" in resp.text
```

**实现顺序：**
- [x] 能力清单暴露 source types/qualities/comment support；
- [x] 统一 `CrawlTaskIn`（HTTP/Skills 复用）；
- [x] 调度器加 `enqueue_due_crawl_tasks`，用 `last_attempt_at` 退避；
- [x] 评论布尔迁移为 `comment_mode`；
- [x] 下载策略按平台声明实现或明确拒绝；
- [x] 前端选项由能力接口生成。
- [x] 业务出站客户端统一声明代理/限速策略；封面、下载、文章、LLM 与模型协议接入 `EgressClient`/`client_kwargs`。

### Task 2.3：PATCH 语义与前端契约

**Files:** `platform-api/app/api/subscriptions.py`、`app/api/accounts.py`、`app/api/model_access.py`、`web/src/api.ts`、`web/src/pages/FollowedCreators.vue`、`web/src/pages/Accounts.vue`、`web/src/pages/ModelAccess.vue`、`web/src/utils/time.ts`

**Targets:** `CFG-09`、`CFG-11`、`CFG-12`、`CFG-13`、`CFG-14`、`SEC-05`、`UI-01`、`UI-02`、`UI-03`、`UI-04`、`UI-07`、`UI-08`、`UI-14`、`UI-16`、`UI-17`、`UI-20`、`UI-21`、`UI-22`、`UI-23`、`API-01`、`SYNC-02`、`SYNC-03`、`SYNC-04`、`SYNC-05`

**关键失败测试：**
```python
def test_patch_subscription_preserves_storage_root(client, session):
    sub, custom_root = _seed_subscription_with_custom_root(session)
    client.patch(f"/api/subscriptions/{sub.id}", json={"enabled": False})
    session.refresh(sub)
    assert sub.storage_root_id == custom_root.id


def test_rescan_sends_account_id(client, session, monkeypatch):
    calls = []

    async def fake_qr_start():
        calls.append("start")
        raise BrowserQrUnavailable("not configured in unit test")

    monkeypatch.setattr(get_adapter("douyin"), "qr_start", fake_qr_start)
    resp = client.post("/api/accounts/qr-login", json={"platform": "douyin", "account_id": 42})
    assert calls == ["start"]
    assert resp.status_code in (400, 502)
    assert qr_sessions.last_created_account_id() == 42


def test_patch_subscription_does_not_reset_unedited_fields(client, session):
    sub, _custom_root = _seed_subscription_with_custom_root(session)
    before = sub.download_quality
    client.patch(f"/api/subscriptions/{sub.id}", json={"enabled": False})
    session.refresh(sub)
    assert sub.download_quality == before
```

**实现顺序：**
- [x] 新增 PATCH 路由与 Pydantic patch model（Optional 字段，`model_fields_set` 决定更新）；
- [x] 前端开关改用 PATCH，删除 `subPayload` 全量构造；
- [x] 重新扫码带 `account_id`；
- [x] 账号卡片接入 `sync-switches`；
- [x] 模型 test/discover 统一 use case；
- [x] Cookie 更新与 QR 登录在多账号时必须显式选择目标（HTTP/MCP 同步）。
- [ ] 统一 `parseUtc`、分页组件、路由筛选清理；
- [ ] 删除重复 `weight_comment`。

**已完成补充（2026-10-18）：** `CFG-05` 旧配置认领与单一路由已完成，见 `docs/known-issues.md`。该完成不改变 Task 1.5 的整体未完成状态，因为 SecretStore 与跨重启限流仍开放。

---

## Phase 3：工作流、观测与前端

### Task 3.1：Workflow DAG 与跨进程事件

**Files:** `platform-api/app/domain/workflow.py`、`app/services/workflow_engine.py`、`app/models.py`、`alembic/versions/0026_pipeline_workflow.py`、`app/core/events.py`、`app/services/event_outbox.py`、`app/api/pipeline.py`、`web/src/pages/Assets.vue`

**Targets:** `EXEC-04`、`EXEC-08`、`EXEC-09`、`EXEC-11`、`OBS-01`、`OBS-02`、`OBS-03`、`OBS-04`、`OBS-26`、`UI-05`、`UI-12`

**关键失败测试：**
```python
def test_breakdown_waits_for_transcript(session):
    run = create_pipeline_run(session, asset_id=1, kind="auto_breakdown")
    step = get_step(session, run.id, "breakdown")
    assert step.status == "waiting_prerequisite"
    assert step.job_id is None


def test_outbox_delivers_worker_event_to_sse(session):
    row = enqueue_event(session, "sync_done", {"subscription_id": 1})
    session.commit()
    published = publish_pending_events(session)
    assert published == 1
    session.refresh(row)
    assert row.published_at is not None


def test_summary_counts_all_jobs_not_first_100(client, session):
    for _ in range(150):
        session.add(JobQueue(job_type="download", status="error"))
    session.commit()
    assert client.get("/api/pipeline/summary").json()["download"]["error"] == 150
```

**实现顺序：**
1. [x] 建 workflow 表与 DAG；
2. [x] 下载完成后只创建 run/steps，不直接入队所有步骤；
3. [x] runner 只领取 ready step；
4. [x] 事件写 outbox，SSE 鉴权 + `Last-Event-ID`；
5. [x] TaskLog 查询 API 与前端时间线；
6. [x] 队列 summary 与分页 envelope。

**已完成补充（2026-10-19）：** `EXEC-04` / `ARC-04` 的加工依赖已关闭。`pipeline_run` / `pipeline_step`、依赖闭包、失败阻断、强制重跑保护和素材详情步骤链均已落地；本机 Chromium 证据见 `docs/plans/evidence/2026-10-19-workflow-dag/`。Task 3.1 整体仍未完成，因为 outbox、跨进程 SSE、TaskLog 查询、summary/分页 envelope 仍开放。

**EXEC-08 补充（2026-10-19）：** `job_queue.dedup_key` + 活动任务部分唯一索引已落地，enqueue 由全表 Python 比较改为索引点查与原子冲突吸收；批量重试改为每 500 条一个事务。迁移 `0027_job_dedup_key.py` 与 1 万条规模回归见 `docs/known-issues.md`。

**OBS 补充（2026-10-19）：** `event_outbox`、`Last-Event-ID` 重放、TaskLog 增量查询、队列 SQL 聚合和可确认/可恢复告警已落地；证据见 `docs/plans/evidence/2026-10-19-observability/`。`OBS-04` 的批量查询性能项仍单独开放。

### Task 3.2：前端一致性与构建预算

**Files:** `platform-api/web/src/router.ts`、`web/src/pages/Assets.vue`、`web/src/pages/ModelAccess.vue`、`web/src/components/*`、`vite.config.ts`

**Targets:** `UI-06`、`UI-09`、`UI-10`、`UI-13`、`UI-15`、`UI-18`、`UI-19`

**关键命令：**
```bash
cd platform-api/web && npm run build
```

**实现顺序：**
1. [ ] 路由级懒加载与 bundle 预算；
2. [ ] 统一 `useJobPolling`/`SafeHtml`/`parseUtc`/`PagedTable`（`SafeHtml` 已落地，其余随 `UI-01`/`UI-03`/`UI-07` 推进）；
3. [ ] 把 Vite chunk 预算写进 CI，超限直接失败。

**已完成补充（2026-10-19）：** `UI-09` 的响应式布局已关闭。工作台在 `<=820px` 改用顶部导航，宽表进入 `.ui-table-scroll`，并用本机 Chromium 对 390/768/1440 三档、九个页面逐页点击验收；证据见 `docs/plans/evidence/2026-10-19-responsive/`。

---

## Phase 4：发布与工具链

### Task 4.1：升级健康检查与回滚契约

**Files:** `platform-api/app/updater/service.py`、`app/updater/engine.py`、`app/updater/versionstate.py`、`platform-api/docker-compose.yml`（边车挂载方式与边车 tag）、`platform-api/.env.example`、`tests/test_upgrade_engine.py`、`tests/test_updater_sidecar.py`、`tests/test_updater_version_pin.py`、`tests/test_deployment_contract.py`

**Targets:** `OPS-01`、`OPS-02`、`OPS-09`、`OPS-10`、`OPS-11`、`OPS-12`、`OPS-13`、`OPS-14`、`OPS-15`、`OPS-16`、`OPS-17`、`OPS-19`、`OPS-20`、`OPS-21`、`OPS-22`、`OBS-05`、`OBS-06`

**关键失败测试：**
```python
def test_health_requires_target_version(monkeypatch):
    monkeypatch.setattr(updater_service, "_probe_version", lambda: {
        "app_version": "0.1.0", "db_in_sync": True,
    })
    assert updater_service._do_health("0.1.0") is True
    assert updater_service._do_health("0.2.0") is False


def test_irreversible_migration_blocks_auto_rollback():
    job = UpgradeJob(version="0.2.0", from_version="0.1.0", reversible=False)
    engine = UpgradeEngine(backup=lambda _v: {"ok": True}, pull=lambda _v: {"ok": True})
    result = engine._guard_rollback(job)
    assert result["blocked"] is True
    assert "不可逆" in result["error"]
```

**实现顺序：**
1. `/api/system/version` 返回版本、DB 同步状态与迁移可逆性；
2. `_do_health(version)` 同时校验 `app_version` 与 `db_in_sync`；
3. 升级 manifest 标记 `reversible`；
4. 不可逆迁移要求 restore 证据，否则阻止自动回滚；
5. 回滚后再次执行版本/数据校验；
6. UI 显示兼容性与回滚限制。

### Task 4.2：审计器、官网与工作区门禁

**Files:** `platform-api/scripts/verify_release_provenance.py`、`promo-video*/scripts/audit_video.py`、`site/deploy-hk.sh`、`.github/workflows/*`、`pyproject.toml`、`scripts/check_workspace_state.sh`、`docs/license-and-usage-compliance.md`

**Targets:** `OPS-03`、`OPS-04`、`OPS-05`、`OPS-06`、`OPS-07`、`OPS-08`、`OPS-18`、`OPS-23`、`OPS-24`

**关键失败测试：**
```python
def test_audit_fails_when_required_check_is_skipped(tmp_path):
    report = run_audit(tmp_path / "missing.mp4", required={"playback", "typing"})
    assert report["pass"] is False
    assert report["skipped"] == ["playback", "typing"]
```

**实现顺序：**
1. 审计器显式声明 `required_checks`，未执行即失败并返回非 0；
2. 保留单一 canonical 审计器，另一目录改为薄 wrapper；
3. 官网发布 smoke 覆盖 `/demo/` 和关键静态资源；
4. 合规文档与公开仓库、演示站、许可证状态统一；
5. 把 `mcp` 加入开发/CI 依赖，禁止该测试静默跳过；
6. 发布前检查每个子仓库 HEAD、dirty 状态与未推送提交；
7. 所有工具检查接入 CI，不以人工目测代替。

---

## 总账关闭流程（每个任务必须执行）

1. 在 `docs/known-issues.md` 找到对应 ID；
2. 保持 `[ ]`，在 `关闭记录` 追加 `当前状态: 进行中`；
3. 完成实现与测试；
4. 运行目标测试 + `uv run pytest tests/ -q` + 前端 build（涉及 UI 时）；
5. 把 `关闭记录` 改为带日期、命令、输出的证据；
6. 把标题改为 `[x]`；
7. 运行 `python3 scripts/check_known_issues.py docs/known-issues.md --plan docs/plans/2026-10-17-platform-architecture-hardening-plan.md`；
8. 提交并在提交信息中引用 ID，例如 `git commit -m "fix(security): require admin for SSE (SEC-01)"`。

## 质量门禁

每个 PR 至少通过：

```bash
cd platform-api && uv run pytest tests/ -q
cd platform-api/web && npm run build
cd /www/wwwroot/xsai-workbench && python3 scripts/check_known_issues.py docs/known-issues.md --plan docs/plans/2026-10-17-platform-architecture-hardening-plan.md
cd /www/wwwroot/xsai-workbench && python3 -m unittest scripts.test_check_known_issues -v
```

涉及 UI 的 PR 还需：

- 在本机用真实浏览器（Playwright Chromium 无头即可）走完整流程，不以 jsdom/组件单测替代；
- 开启浏览器 console/request 采集，结束时确认无新增未解释错误或 5xx；
- 桌面 1440×900 与窄屏 390×844 各截图一次，并断言 `documentElement.scrollWidth <= innerWidth`；
- 截图使用绝对路径并写入验收记录。

涉及存储/升级/迁移的 PR 还需：

- PostgreSQL 实测（不是仅 SQLite）；
- 备份与恢复演练；
- 数据迁移 dry-run 统计；
- 明示不可逆迁移及其人工恢复路径。

## Self-Review

**Spec coverage:** 台账 61 个问题、8 个架构根因均已映射到 Phase 0-4。`SEC-01` 在 Phase 0 关闭；其余 P0 在 Phase 1 关闭；P1 分布在 Phase 1/2；P2/P3 分布在 Phase 2/3/4。`OPS-*`、`UI-*`、`DATA-*`、`CFG-*` 均有明确的主责任务。

**Placeholder scan:** 计划中没有 `TBD`/“以后再说”；各任务含目标文件、接口、失败测试、实现顺序和验收命令。Phase 2/3 的重复模板要求执行者先补测试再实现，没有用“类似 Task N”跳过内容。

**Type consistency:** `JobOutcome`、`RetryClass`、`EnqueueResult`、`StorageLease`、`SettingSpec`、`PlatformCapabilities` 在设计和计划中名称一致；API 返回统一 `202 + job_id`；状态矩阵与 runner 协议一致。

## Execution Handoff

计划与设计已落盘。建议按 Phase 0 → Phase 1 顺序执行；Phase 0 完成后先冻结新增 UI 开关，避免继续扩大接线债。

