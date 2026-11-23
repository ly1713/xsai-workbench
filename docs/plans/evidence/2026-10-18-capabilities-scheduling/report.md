# 配置能力、采集调度与评论模式真机验收（2026-10-18）

## 环境

- 隔离 SQLite：`/tmp/xsai-cfg-accept-20261018/platform.db`
- 后端：`127.0.0.1:9201`；Vite：`127.0.0.1:5201`
- 浏览器：本机 Playwright Chromium（真实 DOM 点击与网络请求）
- 用户原有的 `:9100` 与 `:5173` 未触碰；临时服务、数据库与存储目录验收后清理

## 结果

| 验收项 | 结果 |
|---|---|
| 平台能力清单 | `/api/platforms` 返回来源类型、画质、采集/评论/关注导入能力；抖音不含 `audio`，微信公众号没有订阅来源 |
| 采集任务评论模式 | UI 显示“强制抓评论”；编辑保存后 API 返回 `comment_mode=force` |
| 周期采集 | 隔离数据库执行一次 `enqueue_due_crawl_tasks()`：`jobs=1`，`last_attempt_at` 已写入 |
| 订阅三态 | `/api/subscriptions` 返回 `interval_minutes=null`、`auto_transcribe=null`、`auto_analyze=null`；UI 提供“继承全局随机区间/继承全局” |
| 设置页死控件 | 页面不再出现 `proxy_url` 等无消费者字段 |
| 移动端 | 390×844 下 `documentElement.scrollWidth <= innerWidth` |
| 浏览器错误 | `console_errors=[]`、`page_errors=[]`、`api_5xx=[]` |

## 截图与证据

- `/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-capabilities-scheduling/crawl-list-1440.png`
- `/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-capabilities-scheduling/followed-list-1440.png`
- `/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-capabilities-scheduling/settings-390.png`
- `/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-capabilities-scheduling/scheduler-result.json`
- 截图尺寸：`1440×906`、`1440×906`、`390×850`

## 自动化

- `uv run pytest tests/test_capabilities_and_commands.py tests/test_comment_policy.py tests/test_download_policy.py tests/test_crawl_mode_consumption.py -q` -> 24 passed
- `uv run pytest tests/test_migration_0025_capabilities.py -q` -> 1 passed（真实 PostgreSQL）
- `uv run pytest tests/ -q --disable-warnings -rs` -> 938 passed, 1 skipped（缺 `mcp`）
- `cd web && npm run build` -> 成功（仅既有 chunk size warning）
