# 存储生命周期真机验收（2026-10-18）

## 环境

- 隔离 SQLite：`/tmp/xsai-storage-accept-1sff4f/platform.db`
- 后端：`127.0.0.1:9212`；前端：Vite `127.0.0.1:5182`（代理到 9212）
- 临时存储根：`/tmp/xsai-storage-accept-1sff4f/storage`
- 被引用存储根：`/tmp/xsai-storage-accept-1sff4f/guard-storage`
- 浏览器：Playwright Chromium 148（真实 DOM、点击、网络请求）
- 管理员密码为临时值，验收后销毁

## 结果

| 流程 | 结果 |
|---|---|
| 素材详情相对目录 | 显示 `douyin/acceptance/creator/2026-10-18/ui-asset`，不含 `/tmp/...` |
| 管理员删除素材 | `DELETE /api/assets/1` 返回 202；列表立即隐藏；`/api/assets/1` 与 `/model-calls` 返回 404 |
| worker 清理 | 文件消失；素材行、转录、分析记录均为 0；两条 `delete_asset` 任务为 `done`，审计均为 `completed` |
| 被引用存储根 | 删除返回 409：`{'accounts': 0, 'subscriptions': 0, 'assets': 1}`；文件保留 |
| 孤儿扫描入口 | 设置页“扫描孤儿文件”显示 `orphan/left.bin`，只读不删除；无 console error、无 API 5xx |
| 390×844 | 修复设置页表格撑宽与移动端导航后，`documentElement.scrollWidth=390`、`innerWidth=390` |
| 错误 | 页面无 pageerror、无 API 5xx；409 是预期业务响应，浏览器 console 记录该 HTTP 状态 |

## 截图

- `/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-storage-lifecycle/assets-list-1440.png`
- `/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-storage-lifecycle/asset-detail-relative-1440.png`
- `/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-storage-lifecycle/asset-hidden-after-delete-1440.png`
- `/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-storage-lifecycle/referenced-root-409-390.png`
- `/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-storage-lifecycle/storage-roots-1440.png`
- `/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-storage-lifecycle/orphan-report-390.png`
- `/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-storage-lifecycle/orphan-report-1440.png`

## 自动化

- `uv run pytest tests/test_storage_lifecycle.py -q` -> 14 passed
- `uv run pytest tests/test_migration_0024_storage_lifecycle.py -q` -> 1 passed（真实 PostgreSQL，FK `RESTRICT`）
- `uv run pytest tests/ -q --disable-warnings -rs` -> 912 passed, 1 skipped（缺 `mcp` 依赖）
- `cd web && npm run build` -> 成功（仅有既有 chunk size warning）
