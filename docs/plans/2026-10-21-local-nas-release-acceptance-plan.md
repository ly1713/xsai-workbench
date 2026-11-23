# 本机验收 → NAS 验收 → 正式发布升级 实施计划

> **执行者须知：** 本计划按顺序执行，每个阶段都有「通过标准」和「停止条件」。**阶段 4（正式发版）与阶段 5（NAS 前端升级）是发布动作，必须由用户明确确认版本号并授权后才能执行。** 未获授权时，只能执行到阶段 3。
>
> 项目：`/www/wwwroot/xsai-workbench/platform-api`（分支 `main`）
> 编写日期：2026-10-21
> 唯一问题真源：`/www/wwwroot/xsai-workbench/docs/known-issues.md`

**目标：** 在不动生产环境的前提下完成本机全量验收，并在 NAS 隔离副本上完成同版本预演；用户确认版本号并授权后，发布正式 tag，最后全程使用 NAS 前端按钮完成升级与功能验收，无误后关闭剩余 4 个问题项。

**架构：** 先锁定「可发布的提交」，再把验收拆成两层：本机隔离环境证明代码与契约正确，NAS 隔离副本证明真实部署形态（PG、Docker、真实数据规模）正确，正式发版只负责把已验证的字节打成受签名/可追溯的发行物。NAS 正式升级只作为**已验证内容的落地动作**，不承担首次发现问题。回退策略由本次是否含数据库迁移决定：本次含 `0032`，因此回滚必须依赖升级前备份，不能假设可以换回旧镜像。

**技术栈：** FastAPI + SQLAlchemy/Alembic + PostgreSQL 17、Vue 3 + Vite、Docker Compose + updater 边车、Playwright Chromium（本机真实验收）、pytest、`gh` + `docker buildx`（发行物核验）。

## 全局约束

- 未经用户明确确认，**不得**打 tag、推 tag、推镜像、建 GitHub Release、切换 NAS 的 `PLATFORM_VERSION`、调用升级接口。
- 版本号由用户指定，执行者不得自行递增或猜测。
- 产品代码只改 `platform-api/`；`docs/` 位于工作区根目录，不是 git 仓库。
- 不 reset、不 clean、不 revert 任何现有未提交改动；用户的改动一律保留。
- 本机浏览器验收统一使用 `http://127.0.0.1:5300` 隔离环境与 Playwright Chromium（`/home/ztb/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome`），不用 jsdom 代替 UI 验收。
- NAS 验收必须优先真实前端按钮与真实表单登录；SSE 场景禁止只用 Bearer token。
- 所有证据写到 `platform-api/docs/plans/evidence/<批次>/`，文件名可回溯到阶段与时间。
- 台账勾选必须同时具备：日期、`Evidence:`、`Regression:`，且不含「待修复/进行中/未验证/TODO」等占位词。

## 当前基线（2026-10-21 核对）

| 事实 | 当前值 |
|---|---|
| 分支 / HEAD | `main` / `a6646c2`（领先 `origin/main` 1 个提交） |
| 最新 tag | `v1.0.9` → `061ef74` |
| 工作区 | 99 个未提交路径（含新增脚本、测试、证据；执行阶段 0 后应收敛为 0） |
| 数据库 head | `0032`（`v1.0.9` 为 `0031`） |
| 未关闭问题 | `OBS-05`、`CFG-19`、`UI-14`、`OPS-14` |
| 已关闭问题 | 103 项 |
| 本机最近一次全量回归 | 1212 passed, 2 skipped |
| 本机浏览器验收 | 9 页 × 2 视口，28 个点击步骤，无 console/pageerror/5xx |

## 阶段总览

| 阶段 | 内容 | 是否发布动作 | 结束状态 |
|---|---|---|---|
| 0 | 冻结候选提交、确认版本号 | 否 | 有一个明确的 `RELEASE_COMMIT` |
| 1 | 本机 L0-L4 全量验收 | 否 | 本机证据齐、全绿 |
| 2 | 本地候选镜像构建与镜像内 smoke | 否 | 镜像可启动、转录可用 |
| 3 | NAS 隔离副本预演 | 否 | 真实部署形态通过 |
| 4 | 正式发版（tag → CI → GHCR → Release） | **是，需授权** | 发行物三方一致 |
| 5 | NAS 前端按钮升级 | **是，需授权** | NAS 运行新版本且 `db_in_sync=true` |
| 6 | NAS 功能验收 | 生产业务写入 | 4 个问题项有真实证据 |
| 7 | 失败回退 | 仅在失败时 | 数据完好、服务恢复 |
| 8 | 台账收口与归档 | 否 | 未关闭项归零 |

---

## 阶段 0：冻结候选提交与确认版本号

**目的：** 先回答「到底发布哪一份代码」。当前工作区有 99 个未提交路径，若直接构建，镜像内容无法从 tag 追溯，`OPS-14` 必然无法关闭。

- [ ] **Step 0.1 记录发布前现场**

```bash
cd /www/wwwroot/xsai-workbench/platform-api
mkdir -p docs/plans/evidence/2026-10-21-release-readiness
{
  echo "captured_at=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "branch=$(git branch --show-current)"
  echo "head=$(git rev-parse HEAD)"
  echo "describe=$(git describe --tags --always)"
  echo "latest_tag=$(git tag --sort=-v:refname | head -1)"
  echo "dirty_paths=$(git status --porcelain | wc -l)"
  git status --porcelain
} | tee docs/plans/evidence/2026-10-21-release-readiness/git-baseline.txt
```

通过标准：文件存在，`head`、`latest_tag`、`dirty_paths` 三项有值。

- [ ] **Step 0.2 确认待发布改动范围**

```bash
cd /www/wwwroot/xsai-workbench/platform-api
git diff --stat
git status --porcelain | awk '{print $2}' | sed 's#/[^/]*$##' | sort | uniq -c | sort -rn | head -20
```

通过标准：执行者能逐项说明每个改动属于本次发布（源码、测试、脚本）还是仅验收证据；**证据目录可以随提交入库，但不能把临时数据库、日志、`.env`、备份包提交进去**。

- [ ] **Step 0.3 检查敏感文件不会被提交**

```bash
cd /www/wwwroot/xsai-workbench/platform-api
git status --porcelain | rg -i '\.env$|secret\.key|\.sqlite|\.db$|\.log$|backups/' || echo "no sensitive paths in worktree"
```

通过标准：输出 `no sensitive paths staged`，或逐条确认命中的是 `.env.example` / 测试固件这类允许入库的文件。

- [ ] **Step 0.4 向用户确认版本号（阻断点）**

必须获得明确答复，例如「用 v1.0.10」。判断依据：

- 本次相对 `v1.0.9` 含新迁移 `0032`，但无对外 breaking change，按项目语义化规则应为 **patch**。
- 若用户希望把本批能力作为功能版本对外，也可选 minor；由用户决定。

记录到证据文件：

```bash
cd /www/wwwroot/xsai-workbench/platform-api
echo "release_version=<用户确认的版本号>" >> docs/plans/evidence/2026-10-21-release-readiness/git-baseline.txt
```

停止条件：用户未给出明确版本号 → 停在阶段 0，不进入构建。

- [ ] **Step 0.5 整理提交并确认最终候选 SHA**

```bash
cd /www/wwwroot/xsai-workbench/platform-api
git add -A
# 暂存区复检：命中即中止提交
git diff --cached --name-only | rg -i '(^|/)\.env$|secret\.key|\.sqlite$|\.db$|(^|/)backups/|\.tar\.gz$' \
  && { echo "暂存区含敏感/临时产物，停止"; exit 1; } || true
git diff --cached --stat
git commit -m "fix: 收口结构化验收与发布可追溯性"
git push origin main
```


> 若用户要求拆成多个提交，按「一个可验收的小特性一个提交」拆分，但最终仍必须记录唯一的 `RELEASE_COMMIT`。

---

## 阶段 1：本机全量验收（L0-L4）

**目的：** 在隔离环境证明「代码本身是对的」。这一阶段不接触 NAS、不构建正式镜像。

### Task 1.1 L0 静态契约与台账门禁

- [ ] **Step 1.1.1 前端 API 调用审计**

```bash
cd /www/wwwroot/xsai-workbench/platform-api
.venv/bin/python scripts/audit_frontend_api_calls.py --json | tee docs/plans/evidence/2026-10-21-release-readiness/l0-api-audit.json
```

通过标准：`total=0`、`reads=0`、`writes=0`。

- [ ] **Step 1.1.2 生成类型与源码一致**

```bash
cd /www/wwwroot/xsai-workbench/platform-api
.venv/bin/python scripts/generate_api_types.py --check
```

通过标准：退出码 0，无 `out of date` 输出。

- [ ] **Step 1.1.3 台账结构与证据校验**

```bash
cd /www/wwwroot/xsai-workbench
python3 scripts/check_known_issues.py docs/known-issues.md \
  --plan docs/plans/2026-10-17-platform-architecture-hardening-plan.md \
  | tee platform-api/docs/plans/evidence/2026-10-21-release-readiness/l0-ledger.txt
python3 -m unittest scripts.test_check_known_issues -v
```

通过标准：台账输出 `known-issues ledger OK`；单元测试全通过。

- [ ] **Step 1.1.4 私有部署合规边界**

```bash
cd /www/wwwroot/xsai-workbench
python3 scripts/check_compliance_state.py
```

通过标准：输出 `private-deployment compliance boundary is intact`，退出码 0。

### Task 1.2 L1 后端回归

- [ ] **Step 1.2.1 全量测试**

```bash
cd /www/wwwroot/xsai-workbench/platform-api
.venv/bin/python -m pytest tests/ -q --disable-warnings -rs \
  | tee docs/plans/evidence/2026-10-21-release-readiness/l1-pytest.txt
```

通过标准：`0 failed`；skip 必须逐条解释（当前基线为 2 个 skip，均为需要显式 PG 地址的集成测试）。

- [ ] **Step 1.2.2 PostgreSQL 专项**

```bash
cd /www/wwwroot/xsai-workbench/platform-api
docker run -d --rm --name xsai-pg-verify-$$ \
  -e POSTGRES_USER=platform -e POSTGRES_PASSWORD=platform -e POSTGRES_DB=platform \
  -p 55432:5432 postgres:17-alpine
sleep 8
XSAI_TEST_PG_URL='postgresql+psycopg2://platform:platform@127.0.0.1:55432/platform' \
  .venv/bin/python -m pytest tests/test_dashboard_postgres_smoke.py \
  tests/test_alembic_url_with_special_characters.py -q -rs \
  | tee docs/plans/evidence/2026-10-21-release-readiness/l1-pg.txt
docker stop xsai-pg-verify-$$ >/dev/null
```

通过标准：无 skip、无 failed；至少覆盖特殊字符密码与 Alembic 迁移。

### Task 1.3 L2 前端构建与类型

- [ ] **Step 1.3.1 类型检查 + 契约生成检查**

```bash
cd /www/wwwroot/xsai-workbench/platform-api/web
npm run check | tee ../docs/plans/evidence/2026-10-21-release-readiness/l2-check.txt
```

通过标准：`api:check` 与 `tsc --noEmit` 均通过。

- [ ] **Step 1.3.2 生产构建**

```bash
cd /www/wwwroot/xsai-workbench/platform-api/web
npm run build | tee ../docs/plans/evidence/2026-10-21-release-readiness/l2-build.txt
```

通过标准：构建成功，产物位于 `web/dist`；**不要**在开发阶段执行 `build:release` 覆盖 `app/static`。

### Task 1.4 L3/L4 真实浏览器验收

- [ ] **Step 1.4.1 启动隔离后端与前端**

```bash
cd /www/wwwroot/xsai-workbench/platform-api
ACC_DIR="/tmp/xsai-acceptance-$(date +%Y%m%d%H%M%S)"
mkdir -p "$ACC_DIR/storage" "$ACC_DIR/data"
# 验收脚本固定访问 5300：5300 给 Vite，后端放 5302，通过 VITE_API_TARGET 代理。
setsid env PLATFORM_DATABASE_URL="sqlite:///$ACC_DIR/acceptance.db" \
  PLATFORM_STORAGE_ROOT="$ACC_DIR/storage" \
  PLATFORM_DATA_DIR="$ACC_DIR/data" \
  PLATFORM_SERVE_FRONTEND=false \
  .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 5302 \
  > /tmp/xsai-acceptance-backend.log 2>&1 < /dev/null &
cd web
setsid env VITE_API_TARGET='http://127.0.0.1:5302' \
  npm run dev -- --port 5300 --strictPort \
  > /tmp/xsai-acceptance-vite.log 2>&1 < /dev/null &
sleep 10
curl -fsS http://127.0.0.1:5302/api/system/version >/dev/null
curl -fsS http://127.0.0.1:5300/api/system/version >/dev/null
```

通过标准：两个 curl 都返回 200；`/tmp/xsai-acceptance-vite.log` 无代理错误。若 5300 已被占用，先查明占用进程，不得直接复用他人服务。

- [ ] **Step 1.4.2 九页双视口冒烟**

```bash
cd /www/wwwroot/xsai-workbench/platform-api
.venv/bin/python docs/plans/evidence/2026-10-21-structured-acceptance/verify_pages.py \
  | tee docs/plans/evidence/2026-10-21-release-readiness/l3-pages.txt
```

通过标准：`passed=true`；所有页面 `overflow=false`；`console_errors=[]`、`page_errors=[]`、`api_5xx=[]`；截图生成在证据目录。

- [ ] **Step 1.4.3 深度点击流程**

```bash
cd /www/wwwroot/xsai-workbench/platform-api
.venv/bin/python docs/plans/evidence/2026-10-21-structured-acceptance/verify_deep.py \
  | tee docs/plans/evidence/2026-10-21-release-readiness/l4-deep.txt
```

通过标准：28 个步骤全部 `ok=true`；十个设置页签可切换；模型工作分配页可到达；无 console/pageerror/5xx。

- [ ] **Step 1.4.4 写操作闭环**

```bash
cd /www/wwwroot/xsai-workbench/platform-api
.venv/bin/python docs/plans/evidence/2026-10-21-structured-acceptance/verify_write.py \
  | tee docs/plans/evidence/2026-10-21-release-readiness/l4-write.txt
```

通过标准：通过真实表单创建 API Key 成功；列表出现新记录；页面提示成功；无未处理异常。

- [ ] **Step 1.4.5 清理隔离环境**

```bash
pkill -f 'uvicorn app.main:app --host 127.0.0.1 --port 5302' || true
pkill -f 'vite.*5300' || true
rm -rf "${ACC_DIR:?}" 2>/dev/null || true
```

通过标准：5300/5301 端口释放；临时库与目录删除。

**阶段 1 汇总门槛：** `l0-api-audit.json`、`l0-ledger.txt`、`l1-pytest.txt`、`l1-pg.txt`、`l2-check.txt`、`l2-build.txt`、`l3-pages.txt`、`l4-deep.txt`、`l4-write.txt` 全部存在且为通过状态。任一失败 → 修复后从失败项重跑，不进入阶段 2。

---

## 阶段 2：本地候选镜像构建与镜像内 smoke

**目的：** 证明「打进镜像里的东西」确实能跑，且能被版本端点识别。此阶段只在本机构建 `linux/amd64`，**不 push、不打 tag、不改任何部署**。

- [ ] **Step 2.1 构建候选镜像**

```bash
cd /www/wwwroot/xsai-workbench/platform-api
RELEASE_VERSION='<用户确认的版本号>'
RELEASE_COMMIT="$(git rev-parse HEAD)"
docker build \
  --build-arg PLATFORM_BUILD_VERSION="$RELEASE_VERSION" \
  --build-arg PLATFORM_BUILD_COMMIT="$RELEASE_COMMIT" \
  --build-arg PLATFORM_BUILD_TIME="$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  -t "platform-api:candidate-$RELEASE_VERSION" . \
  2>&1 | tee docs/plans/evidence/2026-10-21-release-readiness/l2-candidate-build.log
docker image inspect "platform-api:candidate-$RELEASE_VERSION" --format '{{json .Config.Env}}' \
  | tee docs/plans/evidence/2026-10-21-release-readiness/l2-candidate-env.json
```

通过标准：构建成功；`PLATFORM_BUILD_VERSION` 与 `PLATFORM_BUILD_COMMIT` 出现在镜像环境变量里，且 commit 等于 `RELEASE_COMMIT`。

- [ ] **Step 2.2 镜像内转录 smoke**

```bash
docker run --rm --entrypoint bash "platform-api:candidate-$RELEASE_VERSION" -c '
set -euo pipefail
ffmpeg -hide_banner -loglevel error -f lavfi -i sine=frequency=440:duration=1 -ar 16000 /tmp/smoke.wav
python - <<"PY"
import av, faster_whisper
from faster_whisper import WhisperModel
model = WhisperModel("tiny.en", device="cpu", compute_type="int8")
segments, info = model.transcribe("/tmp/smoke.wav", vad_filter=True)
list(segments)
assert info.language
print("transcription smoke ok", av.__version__, faster_whisper.__version__, info.language)
PY
' 2>&1 | tee docs/plans/evidence/2026-10-21-release-readiness/l2-image-transcribe-smoke.log
```

通过标准：输出包含 `transcription smoke ok`，且 `av` 与 `faster_whisper` 版本被记录。

- [ ] **Step 2.3 候选镜像启动与版本端点**

```bash
docker volume create xsai-candidate-data-$$
docker network create xsai-candidate-net-$$
docker run -d --rm --name xsai-candidate-db-$$ --network xsai-candidate-net-$$ \
  -e POSTGRES_USER=platform -e POSTGRES_PASSWORD=platform -e POSTGRES_DB=platform \
  postgres:17-alpine
sleep 8
docker run -d --rm --name xsai-candidate-api-$$ --network xsai-candidate-net-$$ \
  -p 5399:9100 \
  -e PLATFORM_DATABASE_URL="postgresql+psycopg2://platform:platform@xsai-candidate-db-$$:5432/platform" \
  -e PLATFORM_SERVE_FRONTEND=true \
  -v "xsai-candidate-data-$$:/data" \
  "platform-api:candidate-$RELEASE_VERSION"
sleep 12
curl -fsS http://127.0.0.1:5399/api/system/version \
  | tee docs/plans/evidence/2026-10-21-release-readiness/l2-candidate-version.json
docker logs xsai-candidate-api-$$ 2>&1 | tail -40 \
  | tee docs/plans/evidence/2026-10-21-release-readiness/l2-candidate-api.log
```

通过标准：`app_version` 等于版本号、`git_commit` 等于 `RELEASE_COMMIT`、`db_in_sync=true`、`version_source=release_image`（构建时传入了 `PLATFORM_BUILD_VERSION`，因此该标签成立）；`GET /` 返回带 `id="app"` 的 HTML。

- [ ] **Step 2.4 清理候选环境**

```bash
docker stop xsai-candidate-api-$$ xsai-candidate-db-$$ >/dev/null 2>&1 || true
docker network rm xsai-candidate-net-$$ >/dev/null 2>&1 || true
docker volume rm xsai-candidate-data-$$ >/dev/null 2>&1 || true
docker rmi "platform-api:candidate-$RELEASE_VERSION" >/dev/null 2>&1 || true
```

**阶段 2 门槛：** 四条证据齐全且通过。失败 → 修 Dockerfile/依赖锁后重跑，不进入 NAS。

---

## 阶段 3：NAS 隔离副本预演（不动生产栈）

**目的：** 在真实 NAS 的 Docker + PostgreSQL + 真实数据规模下演练升级，但使用**独立 compose 项目、独立端口、独立卷、数据库从生产备份恢复到副本**，生产栈全程不切版本。

> 这阶段会读取生产备份，因此要求先做一次**新的**生产备份（只读 `backup.sh`，不改版本）。

- [ ] **Step 3.0 验证 SSH 入口（不通过则停止）**

```bash
ssh -o BatchMode=yes -o ConnectTimeout=6 nas-host \
  'whoami; test -f /srv/platform-api/src/.env && echo DEPLOY_DIR_OK'
```

通过标准：输出 `DEPLOY_DIR_OK`。本机 `~/.ssh/config` 的 `Host nas-host` 使用 `ztb` + `~/.ssh/<ssh-key-file>`；不要改写成 `nas-host@192.0.2.10` 的密码登录（当前会被拒绝）。

- [ ] **Step 3.1 登录 NAS 并记录基线**

```bash
ssh nas-host
cd /srv/platform-api/src
mkdir -p docs/plans/evidence/2026-10-21-nas-preflight
{
  echo "captured_at=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "pwd=$(pwd)"
  grep -E '^(PLATFORM_VERSION|COMPOSE_PROJECT_NAME|PLATFORM_PORT|PLATFORM_BROWSE_ROOTS)=' .env || true
  docker compose ps
  df -h /vol1
  docker system df
} 2>&1 | tee docs/plans/evidence/2026-10-21-nas-preflight/baseline.txt
curl -fsS "http://127.0.0.1:$(grep -E '^PLATFORM_PORT=' .env | cut -d= -f2 | tr -d '\r' || echo 9100)/api/system/version" \
  | tee docs/plans/evidence/2026-10-21-nas-preflight/version-before.json
```

通过标准：记录到当前 `PLATFORM_VERSION`、`COMPOSE_PROJECT_NAME`、`db_in_sync`、`git_commit`；`/vol1` 剩余空间至少为当前数据量的 3 倍（不足则停止）。

- [ ] **Step 3.2 只读检查运行健康**

```bash
cd /srv/platform-api/src
docker compose ps platform-api platform-worker platform-updater 2>&1 | tee -a docs/plans/evidence/2026-10-21-nas-preflight/baseline.txt
docker compose exec -T platform-api python - <<'PY'
import json, urllib.request
for path in ("/api/system/diagnostics", "/api/pipeline/summary", "/api/pipeline/alerts"):
    with urllib.request.urlopen("http://127.0.0.1:9100" + path, timeout=15) as r:
        print(path, r.status, r.read().decode()[:800])
PY
```

通过标准：三个接口均 200；记录 worker 心跳、转录能力、当前失败任务数、活跃告警数。**这些是基线数字，不要求此刻为零。**

- [ ] **Step 3.3 历史头像只读审计（UI-14 基线）**

```bash
cd /srv/platform-api/src
docker compose exec -T platform-api python scripts/audit_archive_avatars.py --json \
  | tee docs/plans/evidence/2026-10-21-nas-preflight/avatar-audit.json
```

通过标准：输出四类 bucket 计数；记录 `restorable_archive_file` 数量（历史记录称 454 条以 `/api/` 开头）。此步**只读**，不修数据。

- [ ] **Step 3.4 创建一个新的生产备份**

```bash
cd /srv/platform-api/src
BACKUP_DIR=/srv/platform-api/backups \
  ./scripts/backup.sh 2>&1 | tee docs/plans/evidence/2026-10-21-nas-preflight/backup.log
ls -lh /srv/platform-api/backups | tail -3
```

通过标准：生成 `backup-*.tar.gz` 与 `.sha256`；包内含 `manifest.json`、`db.dump`、`data.tar.gz`；校验和验证通过：

```bash
cd /srv/platform-api/backups
LATEST="$(ls -t backup-*.tar.gz | head -1)"
echo "$LATEST" > /srv/platform-api/src/docs/plans/evidence/2026-10-21-nas-preflight/backup-basename.txt
sha256sum -c "$LATEST.sha256"
tar tzf "$LATEST" | rg 'manifest.json|db.dump|data.tar.gz'
```

- [ ] **Step 3.5 把候选镜像送到 NAS**

```bash
# 本机：导出候选镜像（不 push、不打 tag）
cd /www/wwwroot/xsai-workbench/platform-api
RELEASE_VERSION='<用户确认的版本号>'
docker save "platform-api:candidate-$RELEASE_VERSION" | gzip -1 > "/tmp/platform-api-candidate-$RELEASE_VERSION.tar.gz"
scp "/tmp/platform-api-candidate-$RELEASE_VERSION.tar.gz" nas-host:/tmp/
# NAS：导入到本地镜像库
ssh nas-host "gunzip -c '/tmp/platform-api-candidate-$RELEASE_VERSION.tar.gz' | docker load"
```

通过标准：NAS 上 `docker image inspect "platform-api:candidate-$RELEASE_VERSION"` 成功，OCI revision 等于 `RELEASE_COMMIT`。

- [ ] **Step 3.6 建立隔离副本的 env 与卷**

```bash
ssh nas-host
cd /srv/platform-api/src
RELEASE_VERSION='<用户确认的版本号>'
PROJECT="xsai-preflight-$(date +%Y%m%d%H%M)"
ENV_FILE="/tmp/$PROJECT.env"
cat > "$ENV_FILE" <<EOF
COMPOSE_PROJECT_NAME=$PROJECT
PLATFORM_IMAGE=platform-api
PLATFORM_VERSION=candidate-$RELEASE_VERSION
PLATFORM_PORT=19100
PLATFORM_CREDENTIAL_ENC_KEY=$(grep -E '^PLATFORM_CREDENTIAL_ENC_KEY=' .env | cut -d= -f2-)
PLATFORM_BROWSE_ROOTS=/data:/mnt/douyin-archive
PLATFORM_ACCOUNT_CHECK_INTERVAL=0
PLATFORM_SUBSCRIPTION_SCAN_INTERVAL=0
PLATFORM_UPDATE_REPO=lianying1716/platform-api
EOF
docker compose --env-file "$ENV_FILE" -p "$PROJECT" up -d db
```

通过标准：副本 `db` 容器启动；项目名与生产 `COMPOSE_PROJECT_NAME` 不同；宿主端口 19100 未被生产占用。

- [ ] **Step 3.7 把生产备份恢复到副本数据库**

```bash
ssh nas-host
cd /srv/platform-api/src
PROJECT='<上一步的 PROJECT>'
BACKUP_DIR=/srv/platform-api/backups
LATEST="$(ls -t "$BACKUP_DIR"/backup-*.tar.gz | head -1)"
WORK="/tmp/$PROJECT-restore"
mkdir -p "$WORK"
tar xzf "$LATEST" -C "$WORK" db.dump
docker compose --env-file "/tmp/$PROJECT.env" -p "$PROJECT" exec -T db \
  pg_restore -U platform -d platform --clean --if-exists --no-owner < "$WORK/db.dump"
docker compose --env-file "/tmp/$PROJECT.env" -p "$PROJECT" exec -T db \
  psql -U platform -d platform -tAc 'SELECT version_num FROM alembic_version'
```

通过标准：输出 `0031`（生产当前 revision）；副本数据量与生产同量级。

- [ ] **Step 3.8 把生产 data 卷恢复到副本（头像与 secret.key）**

`data` 卷包含本地归档头像与 `secret.key`；只恢复数据库会让头像验收与凭证解密失真。

```bash
ssh nas-host
cd /srv/platform-api/src
PROJECT='<上一步的 PROJECT>'
BACKUP_DIR=/srv/platform-api/backups
LATEST="$(ls -t "$BACKUP_DIR"/backup-*.tar.gz | head -1)"
WORK="/tmp/$PROJECT-restore"
tar xzf "$LATEST" -C "$WORK" data.tar.gz
DATA_VOLUME="${PROJECT}_platform-data"
docker run --rm -v "$DATA_VOLUME":/data -v "$WORK":/backup alpine sh -c \
  'rm -rf /data/.restore-stage && mkdir -p /data/.restore-stage && \
   tar xzf /backup/data.tar.gz -C /data/.restore-stage && \
   find /data -mindepth 1 -maxdepth 1 ! -name ".restore-stage" -exec rm -rf {} + && \
   find /data/.restore-stage -mindepth 1 -maxdepth 1 -exec mv {} /data/ \; && \
   rmdir /data/.restore-stage'
docker run --rm -v "$DATA_VOLUME":/data alpine sh -c 'test -f /data/secret.key && echo secret-ok'
```

通过标准：输出 `secret-ok`；副本 `data` 卷内存在归档头像文件。

- [ ] **Step 3.9 在副本上启动候选版本并迁移**

```bash
ssh nas-host
cd /srv/platform-api/src
PROJECT='<上一步的 PROJECT>'
docker compose --env-file "/tmp/$PROJECT.env" -p "$PROJECT" up -d platform-api platform-worker
for i in $(seq 1 60); do
  curl -fsS http://127.0.0.1:19100/api/system/version && break
  sleep 2
done
curl -fsS http://127.0.0.1:19100/api/system/version \
  | tee docs/plans/evidence/2026-10-21-nas-preflight/version-preflight.json
```

通过标准：`app_version` 为新版本、`git_commit` 等于 `RELEASE_COMMIT`、`db_revision=0032`、`db_in_sync=true`；`version_source=release_image`（候选镜像同样在构建时传入版本，标签应成立）。

- [ ] **Step 3.10 副本上跑关键读接口与头像复验**

```bash
ssh nas-host
curl -fsS http://127.0.0.1:19100/api/pipeline/summary   > /srv/platform-api/src/docs/plans/evidence/2026-10-21-nas-preflight/pipeline-preflight.json
curl -fsS http://127.0.0.1:19100/api/system/diagnostics   > /srv/platform-api/src/docs/plans/evidence/2026-10-21-nas-preflight/diagnostics-preflight.json
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:19100/api/media/avatars/456
```

通过标准：`/api/media/avatars/456` 返回 200 且为图片；`diagnostics` 中转录能力为可用；不再出现 422。

- [ ] **Step 3.11 清理副本并保留生产**

```bash
ssh nas-host
RELEASE_VERSION='<用户确认的版本号>'
PROJECT='<上一步的 PROJECT>'
cd /srv/platform-api/src
docker compose --env-file "/tmp/$PROJECT.env" -p "$PROJECT" down -v --remove-orphans
docker rmi "platform-api:candidate-$RELEASE_VERSION" || true
rm -rf "/tmp/$PROJECT.env" "/tmp/$PROJECT-restore"
docker compose ps
```

通过标准：副本容器与卷全部删除；生产栈仍健康、版本未变。

**阶段 3 门槛：** 备份可恢复、迁移可前进、副本页面/接口可用、生产未受影响。任一失败 → 停止，修代码后回到阶段 1。

---

## 阶段 4：正式发版（阻断点，必须用户授权）

**目的：** 把已验证的 `RELEASE_COMMIT` 变成可追溯的发行物。此处每个动作都是发布动作。

- [ ] **Step 4.1 获得用户明确授权**

需要用户同时确认两点：

1. 版本号（阶段 0 已记录）。
2. 「同意发版并升级 NAS」。

把确认原文记录到：

```bash
cd /www/wwwroot/xsai-workbench/platform-api
printf 'authorized_by_user=%s\nversion=%s\ncommit=%s\n' \
  "<确认原文摘要>" "$RELEASE_VERSION" "$(git rev-parse HEAD)" \
  >> docs/plans/evidence/2026-10-21-release-readiness/git-baseline.txt
```

停止条件：缺任一项 → 不得继续。

- [ ] **Step 4.2 打 annotated tag 并推送**

```bash
cd /www/wwwroot/xsai-workbench/platform-api
RELEASE_VERSION='<用户确认的版本号>'
test "$(git rev-parse HEAD)" = "$RELEASE_COMMIT" || { echo "HEAD 与冻结提交不一致，停止"; exit 1; }
test -z "$(git status --porcelain)" || { echo "工作区不干净，停止"; exit 1; }
git tag -a "$RELEASE_VERSION" -m "release $RELEASE_VERSION"
git push origin main
git push origin "$RELEASE_VERSION"
```

通过标准：`git rev-list -n1 "$RELEASE_VERSION"` 等于 `RELEASE_COMMIT`。

- [ ] **Step 4.3 等 CI 全部成功**

```bash
cd /www/wwwroot/xsai-workbench/platform-api
gh run list --workflow release --limit 3
gh run watch "$(gh run list --workflow release --limit 1 --json databaseId --jq '.[0].databaseId')" --exit-status
```

通过标准：workflow 结论为 `success`；日志中能看到：

- 全量测试通过；
- `镜像内真实转录 smoke` 输出 `transcription smoke ok`；
- 多架构镜像推送完成；
- updater 镜像推送完成；
- GitHub Release 创建完成。

证据保存：

```bash
gh run view "$(gh run list --workflow release --limit 1 --json databaseId --jq '.[0].databaseId')" --log \
  > docs/plans/evidence/2026-10-21-release-readiness/l4-release-ci.log
```

- [ ] **Step 4.4 核验发行物三方一致（OPS-14 证据）**

```bash
cd /www/wwwroot/xsai-workbench/platform-api
docker buildx imagetools inspect "ghcr.io/lianying1716/platform-api:$RELEASE_VERSION" \
  | tee docs/plans/evidence/2026-10-21-release-readiness/l4-ghcr-manifest.txt
gh release view "$RELEASE_VERSION" --json tagName,targetCommitish,body \
  | tee docs/plans/evidence/2026-10-21-release-readiness/l4-release.json
```

通过标准：tag commit = 镜像 OCI `org.opencontainers.image.revision` = Release 指向的 commit。

> 运行实例的那一半证据在阶段 5 升级后由 `verify_release_provenance.py` 一次核完。

---

## 阶段 5：NAS 前端按钮升级（阻断点）

**目的：** 完全按真实用户路径升级：浏览器登录 → 系统设置 → 版本与升级 → 检查更新 → 升级。命令行只用于**升级前准备**与**升级后只读核对**，不用来替代按钮。

- [ ] **Step 5.1 升级前把 updater 边车对齐到新版本**

历史缺陷：边车跑旧代码会导致 pin/回滚失败。因此先单独更新边车（不改 API/worker）：

```bash
ssh nas-host
cd /srv/platform-api/src
cp .env ".env.bak-$(date +%Y%m%dT%H%M%SZ)"
RELEASE_VERSION='<用户确认的版本号>'
test -n "$RELEASE_VERSION" || { echo "RELEASE_VERSION 为空，停止"; exit 1; }
PLATFORM_VERSION="$RELEASE_VERSION" docker compose --profile updater pull platform-updater
PLATFORM_VERSION="$RELEASE_VERSION" docker compose --profile updater up -d --no-deps platform-updater
docker compose ps platform-updater
curl -fsS http://127.0.0.1:9200/health 2>/dev/null || docker compose exec -T platform-updater python -c "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:9200/health').status)"
```

通过标准：边车镜像 tag 为新版本且健康；API/worker 仍是旧版本（`docker compose ps` 核对）。

- [ ] **Step 5.2 打开 NAS 前端、登录并检查更新（真实点击）**

```bash
cd /www/wwwroot/xsai-workbench/platform-api
NAS_PORT="$(ssh nas-host "grep -E '^PLATFORM_PORT=' /srv/platform-api/src/.env | cut -d= -f2 | tr -d '\r'")"
export NAS_BASE="http://192.0.2.10:${NAS_PORT:-9100}"
export NAS_PASSWORD='lianying666'
mkdir -p docs/plans/evidence/2026-10-21-nas-upgrade
.venv/bin/python scripts/acceptance_nas_upgrade.py --phase preflight
```

通过标准：退出码 0；`01-login.png`、`02-version-before.png`、`03-check-update.png` 存在；`login-and-check.json` 中 `passed=true`、`updater_enabled=true`、`expected_commit_visible=true`、`api_5xx=[]`、`console_errors=[]`、`page_errors=[]`。脚本自测：`.venv/bin/python -m py_compile scripts/acceptance_nas_upgrade.py` 通过。

脚本 `platform-api/scripts/acceptance_nas_upgrade.py` 已落盘并通过 `py_compile`，内部真实使用以下选择器：

```python
await pg.fill('input[type=password]', os.environ['NAS_PASSWORD'])
await pg.click('button:has-text("进入工作台")')
await pg.click('.ui-nav a:has-text("系统设置")')
await pg.click('.ui-tab:has-text("版本与升级")')
```

- [ ] **Step 5.3 点击「升级到 <版本号>」并在确认框点「开始升级」**

```bash
cd /www/wwwroot/xsai-workbench/platform-api
NAS_PORT="$(ssh nas-host "grep -E '^PLATFORM_PORT=' /srv/platform-api/src/.env | cut -d= -f2 | tr -d '\r'")"
export NAS_BASE="http://192.0.2.10:${NAS_PORT:-9100}"
export NAS_PASSWORD='lianying666'
.venv/bin/python scripts/acceptance_nas_upgrade.py --phase upgrade
```

确认框按钮文案是「开始升级」，不是「确定」；脚本内部使用：

```python
await pg.click('.el-message-box button:has-text("开始升级")')
```

通过标准：脚本退出码 0；`04-upgrade-progress.png`、`05-upgrade-done.png` 存在；`upgrade-run.json` 中 `passed=true`、`target` 含新版本号、`api_5xx=[]`；页面终态含「升级完成/升级成功」，不含「失败/回滚」。

- [ ] **Step 5.4 页面核对提交核验与备份路径**

读取 `05-upgrade-done.png` 与页面文本，必须同时出现：应用版本 = 新版本、「提交已核验」（不是「仅核验版本」）、备份路径。若出现「仅核验版本」→ `OPS-14` 未通过，停止后续验收并按阶段 7 回退。

- [ ] **Step 5.5 保存终态证据**

```bash
cd /www/wwwroot/xsai-workbench/platform-api
cp docs/plans/evidence/2026-10-21-nas-upgrade/05-upgrade-done.png \
   docs/plans/evidence/2026-10-21-nas-upgrade/06-version-after.png
```

- [ ] **Step 5.6 升级后只读核对**

```bash
ssh nas-host
cd /srv/platform-api/src
curl -fsS "http://127.0.0.1:$(grep -E '^PLATFORM_PORT=' .env | cut -d= -f2 | tr -d '\r' || echo 9100)/api/system/version" \
  | tee docs/plans/evidence/2026-10-21-nas-upgrade/version-after.json
grep -E '^PLATFORM_VERSION=' .env
docker compose ps platform-api platform-worker platform-updater
docker compose logs --tail=60 platform-api
docker compose logs --tail=60 platform-worker
```

通过标准：

- `app_version` = 新版本；
- `git_commit` = `RELEASE_COMMIT`；
- `version_source=release_image`；
- `db_in_sync=true`；
- `db_revision=0032`；
- `.env` 的 `PLATFORM_VERSION` 已被 pin 为新版本；
- API/worker/updater 均 `healthy` 或 `running`。

- [ ] **Step 5.7 正式发行物三方一致性（关闭 OPS-14 的核心证据）**

```bash
cd /www/wwwroot/xsai-workbench/platform-api
RELEASE_VERSION='<用户确认的版本号>'
NAS_PORT="$(ssh nas-host "grep -E '^PLATFORM_PORT=' /srv/platform-api/src/.env | cut -d= -f2 | tr -d '\r'")"
.venv/bin/python scripts/verify_release_provenance.py \
  --repo lianying1716/platform-api \
  --tag "$RELEASE_VERSION" \
  --image ghcr.io/lianying1716/platform-api \
  --version-url "http://192.0.2.10:${NAS_PORT:-9100}/api/system/version" \
  | tee docs/plans/evidence/2026-10-21-nas-upgrade/provenance.json
```

通过标准：`passed=true`，`facts.commit`、`facts.image_commit`、`facts.running_commit` 三者前缀一致，`running_source=release_image`。

---

## 阶段 6：NAS 功能验收

**目的：** 用真实用户操作验证本次修复的四类问题，同时做九页回归。

### Task 6.1 转录与失败任务重试（OBS-05）

- [ ] **Step 6.1.1 依赖诊断**

在「系统设置 → 依赖诊断」页面确认转录能力为可用（不是仅 FFmpeg 可用）。截图 `06-diagnostics.png`。

- [ ] **Step 6.1.2 处理队列重试历史失败任务**

真实点击路径：「处理队列」→ 筛选 `error` → 对转录失败任务点击「重试」。

通过标准：至少 3 个原 `transcribe:error` 任务在新版本下重试后变为 `done`，或进入新的可解释状态（例如源文件缺失）而非 `No module named 'faster_whisper'`。

证据：`07-pipeline-retry.png`、`pipeline-after-retry.json`。

- [ ] **Step 6.1.3 告警恢复**

通过标准：原 3 条转录相关活跃告警自动消失或转为已恢复；页面「告警」区域不再持续显示。

证据：`08-alerts.png`、`alerts.json`。

### Task 6.2 模型导入、分配与视频理解（CFG-19）

- [ ] **Step 6.2.1 通过页面导入模型**

路径：「模型接入」→「供应商管理」/「已导入模型」→ 通过已有供应商导入一个 video 模型。

通过标准：模型列表出现新模型，供应商显示可用。

- [ ] **Step 6.2.2 分配 `video_understanding`**

路径：「模型接入」→「工作分配」→ 为「视频理解」选择刚导入的模型并保存。

通过标准：三个工作槽位均显示已配置；页面不再提示「还没有分配：视频理解」。

- [ ] **Step 6.2.3 跑通一次真实视频理解**

路径：「素材库」→ 选一个有视频的素材 → 触发视频理解/重新分析。

通过标准：任务完成且产生非空理解结果；模型调用记录显示成功；不再出现「未配置 Base URL」。

证据：`09-model-assignment.png`、`10-understand-result.png`、`understand-job.json`。

- [ ] **Step 6.2.4 重试历史 119 个失败任务中的可重试项**

通过标准：重试后失败原因变为可解释的真实原因（配额/素材/模型能力），而不是配置缺失；统计失败数下降。

### Task 6.3 历史头像复验（UI-14）

- [ ] **Step 6.3.1 关注列表真实浏览**

路径：「关注列表」→ 滚动加载至少 100 条 → 观察头像。

通过标准：浏览器网络中 `/api/media/avatars/*` 无 422；头像正常显示或有明确兜底，不出现破图批量。

- [ ] **Step 6.3.2 抽样接口复验**

```bash
ssh nas-host
cd /srv/platform-api/src
for id in 456 100 200 300; do
  printf '%s -> ' "$id"
  PPORT="$(grep -E '^PLATFORM_PORT=' .env | cut -d= -f2 | tr -d '\r')"
  curl -s -o /dev/null -w '%{http_code}\n' "http://127.0.0.1:${PPORT:-9100}/api/media/avatars/$id"
done
```

通过标准：可恢复归档头像返回 200；仅缺文件的返回 404（而不是 422）。

- [ ] **Step 6.3.3 全量只读审计对比**

通过标准：`restorable_archive_file` 数量与升级前一致或更多；`invalid_archive_reference` 为 0。

### Task 6.4 九页双视口回归

- [ ] **Step 6.4.1 1440×900 与 390×844 全页检查**

```bash
cd /www/wwwroot/xsai-workbench/platform-api
NAS_PORT="$(ssh nas-host "grep -E '^PLATFORM_PORT=' /srv/platform-api/src/.env | cut -d= -f2 | tr -d '\r'")"
export NAS_BASE="http://192.0.2.10:${NAS_PORT:-9100}"
export NAS_PASSWORD='lianying666'
export ACCEPTANCE_EVIDENCE_DIR='docs/plans/evidence/2026-10-21-nas-upgrade'
.venv/bin/python scripts/acceptance_nas_pages.py
```

该脚本按 `verify_pages.py` 的九页清单和双视口运行，断言 `scrollWidth <= innerWidth`、无 console/pageerror、无 5xx。

通过标准：九页全部无横向溢出；无 console/pageerror/5xx；关键页截图齐全。

证据：`11-nas-1440-*.png`、`12-nas-390-*.png`、`nas-pages.json`。

### Task 6.5 同步与核心业务回归

- [ ] **Step 6.5.1 切换同步开关验证调度承接**

账号页没有“立即同步”按钮；同步由开关 + 订阅周期驱动。路径：「账号中心」→ 关闭某账号的同步开关 → 等 5 秒 → 再开启；同时观察「处理队列」是否出现新的同步任务或明确的下一次调度时间。

通过标准：同步任务完成；最近 24 小时同步成功数不低于升级前基线；无新增 5xx。

- [ ] **Step 6.5.2 API Key 与外部访问回归**

路径：「AI 接入」→ 确认已有 Key 可用（只读列表与一次受控调用）。

通过标准：鉴权、scope、速率限制行为不变。

---

## 阶段 7：失败回退

**原则：** 本次含 `0032` 迁移，**旧版本无法读取新库**，因此「换回旧镜像」不是有效回退。唯一可靠回退是恢复升级前备份（数据库 + data 卷）。

- [ ] **Step 7.1 判定是否需要回退**

满足任一条即回退：

- 升级后 API/worker 无法健康；
- `db_in_sync=false` 持续超过 5 分钟；
- 迁移失败且页面显示 `partially_rolled_back`；
- 核心业务（登录、同步、素材、队列）出现阻断性回归。

- [ ] **Step 7.2 自动回退（页面已触发）**

若升级任务显示 `rolled_back`：核对页面提示、备份路径、API/worker 状态；不要重复点击升级。

通过标准：`/api/system/version` 回到旧版本且 `db_in_sync=true`；若显示 `partially_rolled_back`，worker 必须保持停止。

- [ ] **Step 7.3 人工完整回退**

```bash
ssh nas-host
cd /srv/platform-api/src
BACKUP='/srv/platform-api/backups/<升级前备份>.tar.gz'
sha256sum -c "$BACKUP.sha256"
./scripts/restore.sh "$BACKUP"
```

通过标准：恢复后旧版本 API + worker 均健康；`db_in_sync=true`；抽查关键表记录数与备份前一致。

- [ ] **Step 7.4 回退后禁止直接重试**

必须先在阶段 3 的隔离副本复现失败原因、修复、重跑阶段 1-3；不得在生产反复试错。

---

## 阶段 8：台账收口与归档

- [ ] **Step 8.1 逐项关闭 4 个问题**

在 `docs/known-issues.md` 中把 `OBS-05`、`CFG-19`、`UI-14`、`OPS-14` 改为 `[x]`，每项关闭记录必须包含：

- 日期（2026-10-21）；
- `Evidence:` 指向本批次真实文件（截图/JSON/日志/tag/digest）；
- `Regression:` 指向本次全量回归命令与结果；
- 不含「待修复/进行中/未验证/TODO」。

- [ ] **Step 8.2 跑台账门禁**

```bash
cd /www/wwwroot/xsai-workbench
python3 scripts/check_known_issues.py docs/known-issues.md \
  --plan docs/plans/2026-10-17-platform-architecture-hardening-plan.md
python3 -m unittest scripts.test_check_known_issues -v
```

通过标准：`known-issues ledger OK`，且未关闭项为 0。

- [ ] **Step 8.3 更新版本兼容矩阵**

在 `platform-api/docs/upgrade-compatibility.md` 的兼容矩阵追加一行：目标版本、最低可直升版本、是否改结构（`0032`）、可否原地回退（否，需备份）。

- [ ] **Step 8.4 归档证据与清理**

```bash
cd /www/wwwroot/xsai-workbench/platform-api
find docs/plans/evidence/2026-10-21-release-readiness docs/plans/evidence/2026-10-21-nas-upgrade \
  -type f | sort
# 清理本机临时端口、容器、镜像、隧道
docker ps -a --filter name=xsai- --format '{{.Names}}' | xargs -r docker rm -f
docker rmi platform-api:candidate-* 2>/dev/null || true
pkill -f 'ssh -N -L' || true
```

通过标准：证据目录文件齐全；无遗留测试容器/镜像；NAS 隔离副本已删除。

- [ ] **Step 8.5 最终汇报**

必须给出：

- 发布版本号、tag commit、GHCR digest；
- NAS `/api/system/version` 实际输出；
- 4 个问题项关闭证据路径；
- 仍存在的真实限制（例如某些失败任务因源文件缺失无法重试成功）。

---

## 风险与判断依据

| 风险 | 判断依据 | 应对 |
|---|---|---|
| 工作区未提交改动导致镜像不可追溯 | 99 个 dirty 路径，`v1.0.9` 指向旧提交 | 阶段 0 先提交并记录 `RELEASE_COMMIT` |
| `0032` 迁移后无法换回旧镜像 | `upgrade-compatibility.md` 明确「只前进」 | 回退只走备份恢复，阶段 7 |
| updater 边车旧代码导致 pin 失败 | 2026-10-13 NAS 实测 EBUSY / 回滚 pull 硬前置 | 阶段 5.1 先对齐边车 |
| 发布与 NAS 升级混为一谈 | 用户要求「本机 → NAS → 更新版本」 | 阶段 2-3 零发布动作，阶段 4 明确阻断 |
| 用接口调用冒充页面验收 | 项目规则要求真实按钮 | 阶段 5-6 全部 Playwright 真实点击 + 截图 |
| 证据复用导致台账虚假关闭 | `check_known_issues.py` 拒绝重复 claim | 每个问题独立证据文件与 Regression |

## 需要用户确认的事项

1. **版本号**：本批含 `0032` 迁移，建议 `v1.0.10`；最终由你决定。
2. **是否授权发版**：阶段 4 打 tag、推 GHCR、建 Release。
3. **是否授权 NAS 升级**：阶段 5 通过前端按钮把生产栈切到新版本。

未收到以上确认前，执行范围止于阶段 3。
