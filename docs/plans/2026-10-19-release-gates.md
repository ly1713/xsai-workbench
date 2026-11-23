# 发布门禁与升级安全（OPS 收口记录）

> 日期：2026-10-20
> 范围：`platform-api/app/updater/*`、`site/deploy-hk.sh`、`promo-video*`、工作区状态检查。
> 约束：未经用户确认不发布、不打 tag、不升级 NAS；本文件记录的是“可执行门禁”，不是发版公告。

## 1. 升级健康与回滚（OPS-01 / OPS-02）

- 健康探针读取 `/api/system/version`，要求 `app_version == job.version` 且 `db_in_sync=true`；旧的 200 不再视为健康。
- 升级失败先恢复升级前备份的数据库与 data 卷，再切回旧镜像。
- 备份包必须同时包含 `manifest.json`、`db.dump`、`data.tar.gz`；缺任一都在动库前拒绝恢复。
- data 卷含媒体、封面和 `secret.key`；只恢复数据库会造成数据库与文件/凭证不一致。两半任一失败显示 `partially_rolled_back`，不得显示“已自动回滚”。
- 回滚顺序固定为：旧镜像预检 → 停 API/worker → 恢复数据库 → 恢复 data → 完整恢复重启两者；部分恢复只恢复旧 API，worker 保持停止。
- data 恢复使用卷内 staging + 原子换入；无法恢复时按备份在同一窗口人工恢复，完成前不启用 worker。
- 升级请求可携带 `reversible=false`；不可逆迁移禁止自动回滚，只允许按备份人工恢复。

## 2. 宣传片审计（OPS-03 / OPS-04）

- canonical：`promo-video-pipeline/scripts/audit_video.py`。
- `promo-video/scripts/audit_video.py` 是薄 wrapper，不再维护第二套判定。
- 报告记录 `checks.required / executed / skipped / missing_required / failed_or_skipped`；未显式 `--allow-skipped` 时，任何跳过都使 `pass=false`。

## 3. 官网与演示站（OPS-05）

- 部署前检查 `platform-api/web/dist-demo/index.html`、`demo-data/snapshot.json` 和引用的指纹资源。
- 部署后 smoke 清单包含 `/`、`/mobile.html`、`/demo/`、`/demo/demo-data/snapshot.json`、GSAP 与关键图。
- 任一非 200 立即非 0 退出。

## 4. MCP（OPS-07）

- 开发/验收环境安装 `--extra mcp`，`tests/test_skills_surface.py` 不再 skip。
- `python -m mcp_server.server --self-check` 需对真实临时后端与真实 API Key 跑通。

## 5. 工作区状态（OPS-08）

- `scripts/check_workspace_state.sh` 只读；记录每个子仓库 HEAD、dirty、未推送提交。
- 发布前由人确认哪些上游项目属于产品构建，哪些只是参考源；不自动清理用户文件。

## 6. 自动化复核（2026-10-20）

- `tests/test_upgrade_health_version.py`、`test_upgrade_engine.py`、`test_upgrade_rollback_db.py`、`test_updater_restore_archive.py`、`test_updater_sidecar.py` -> 30 passed。
- `promo-video-pipeline/tests/test_audit_policy.py` -> 5 passed；wrapper 与 canonical 继续共用 CLI 契约。
- `bash -n site/deploy-hk.sh` -> OK；`scripts/check_compliance_state.py` -> exit 0（私有部署边界已确认）。
- `scripts/check_workspace_state.sh` -> 按设计 exit 1（`platform-api` dirty=178、`MediaCrawler` dirty=2、`wechat-article-exporter` 未推送=1）。

## 7. 仍需人工确认（OPS-06）

2026-10-21 项目所有者确认按私有、内部部署处理：GitHub 与 `/demo/` 只作内部协作和界面预览，不构成公开授权；`docs/license-and-usage-compliance.md` 已明确该边界，`scripts/check_compliance_state.py` 改为校验私有条款与第三方版权/非商业限制。

## 8. 本轮未验证（不得当作已通过）

- **OPS-02 真机恢复**：本机没有 `pg_restore`/`psql`，只验证了归档契约与注入式引擎路径；真实数据库恢复必须在有 PG 客户端的目标机执行，并对恢复后的 `/api/system/version` 与关键表做校验。本机 PostgreSQL 通过 Docker 暴露 5433，但宿主机没有 CLI。
- **OPS-05 线上 smoke**：用户未授权发布，只验证本地 demo 产物与脚本语法；`/demo/` 的真实 200 需在发布动作中记录。
- **OPS-06 公开口径**：待产品/法务确认后修订合规文档与官网；在此之前不能声称已一致。
- **ARC-07 OpenAPI→TS**：2026-10-21 已完成生成器、成功响应类型、`apiRoutes`/`apiCall`、统一分页与时间入口；`npm run api:check`、`npm run typecheck`、`npm run build` 与契约测试均通过。生成器会拒绝前端请求未注册的 API 路径。
- **OPS-03/04 成片审计**：已在 v9 成片上验证判定策略；若要把 `pass=true` 当成“全量检查”的证据，仍需补 `--scale-windows/--playback/--typing/--countup`。
