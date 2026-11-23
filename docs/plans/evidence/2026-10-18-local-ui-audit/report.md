# 本机 UI 验收报告（2026-10-18）

## 环境

- 隔离 SQLite：`/tmp/xsai-local-accept-UmLWI1/platform.db`（验收后删除）
- 后端：`127.0.0.1:9200`，`PLATFORM_AUTO_CREATE_TABLES=true`，调度关闭
- 前端：`127.0.0.1:5174`，Vite 代理指向 `:9200`
- 浏览器：Playwright Chromium（无头，真实 DOM/点击/网络）
- 管理员：临时密码，验收后销毁

## 覆盖与结果

| 流程 | 结果 |
|---|---|
| 首次登录 | 成功进入 `#/overview` |
| 九个导航页 | 总览/账号中心/关键词采集/关注列表/素材库/处理队列/模型接入/AI 接入/系统设置均渲染 |
| 账号同步开关 | 点击后接口 `PUT /api/accounts/1/sync-enabled` 200，界面变为“沉默期” |
| 订阅同步开关 | 点击后接口 `PUT /api/subscriptions/1` 200，界面变为“同步未开启” |
| 设置页标签 | 存储目录/依赖诊断/版本与升级/管理员均正常 |
| 网络 | 39 条记录的 API 请求全部 200，无 5xx |
| 控制台 | 无 error、无 warning（仅登录页 1 条无障碍提示） |

## 复现的问题

| ID | 证据 |
|---|---|
| `SEC-01` | 匿名 `curl /api/events/stream` 返回 `200`，收到 `event: hello` |
| `SEC-04` | 改密后旧 Bearer token 仍 `200`；logout 后旧 token 仍 `200` |
| `UI-05` | 同屏“队列已清空/没有待办”与“含 1 条失败，需重试” |
| `UI-08` | 素材详情直接显示绝对路径 `/tmp/xsai-local-accept-UmLWI1/storage/douyin/ui-accept` |
| `UI-09` | 390×844：`scrollWidth=719`，`main=146px`；1440×900：`scrollWidth=1440`，`main=1196px` |

## 截图

- `/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-local-ui-audit/assets-detail-absolute-path.png`
- `/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-local-ui-audit/mobile-390-overview.png`

## 未验证

- 真实平台凭证下的扫码重登、真实同步、下载、转写和评论抓取
- 真实素材删除和文件清理
- 模型供应商探测
- NAS 生产升级与回滚
