# 部署硬编码与首次上机可用性审查

> 日期：2026-10-20
> 范围：`platform-api/` 的安装、Compose、配置消费、备份恢复、升级、诊断与 MCP 接入。
> 结论口径：只登记会让用户安装后直接不可用、表面成功但任务不执行、或数据无法恢复的
> 部署层问题；平台站点域名是业务适配，不算可配置性缺陷。

## 判定原则

1. 用户只按 README / `.env.example` 操作，不改源码，也必须能跑通。
2. “能打开网页”不等于可用：下载、转录、同步、备份和升级都要有真实执行者与可恢复路径。
3. 默认值可以有产品倾向，但必须能被部署环境覆盖，且覆盖后真的进入目标进程。
4. 运维脚本不得从 checkout 目录名、调用终端偶然变量或固定 `localhost:9100` 推断部署事实。
5. 密码、路径、端口、项目名等输入不得要求用户手工转义或知道内部实现。

## 已确认问题

| ID | 严重级别 | 触发条件 | 用户后果 | 通用修复 |
|---|---|---|---|---|
| OPS-11 | P1 | macOS/Linux 使用 `install-local.sh` | 缺转录依赖；worker 不启动，下载/同步永久 queued | 默认安装 transcribe + Chromium；API 与 worker 同生命周期 |
| CFG-20 | P1 | Docker 用户改 `.env` 的端口、worker、转录、扫描参数 | 页面看似正常，配置被 Compose 字面值覆盖；换端口打不开 | Compose 真实透传并用 `docker compose config` 契约测试 |
| OPS-12 | P1 | 部署目录不叫 `platform-api` | backup/restore 猜错卷名，升级在第一步失败 | 从 Compose 解析卷名、账号与端口 |
| OPS-13 | P1 | 文档中的 `MODE=local upgrade.sh` | 源码安装仍调 Docker 备份，升级直接失败 | 独立本地备份路径；API/worker 一起重启 |
| CFG-21 | P2 | 数据库密码含 `@ : /` | 手工拼 DSN 被截断，容器连不上库 | 结构化 DB 字段 + SQLAlchemy URL 编码；DSN 仅作兼容覆盖 |
| UI-15 | P2 | 首次打开 AI 接入向导 | `/home/you/platform-api` 被写进 Agent 提示词，复制后路径不存在 | 不再伪造默认路径；缺目录时阻断复制并提示 |
| OBS-06 | P2 | worker 没启动或静默挂掉 | 页面没有任务失败，只看到永久排队；诊断页也不报 | worker 心跳 + 必需项诊断 + 可执行修复提示 |

## 逐项证据与验收

### OPS-11

- 证据：`scripts/install-local.sh` 只安装 `--extra browser`，只启动 `uvicorn`；`--service`
  也只注册 API 单元。README 却把 worker 作为下载/转录/同步的必要条件。
- 验收：安装日志显示 transcribe；安装完成后 API、worker 均存活；`--no-start` 打印两条启动命令；
  `--service` 生成并启用两个单元/两个 launchd plist；Chromium 已安装。

### CFG-20

- 证据：原 Compose 固定 `"9100:9100"`、`PLATFORM_ACCOUNT_CHECK_INTERVAL: "15"`，
  worker 无 whisper/concurrency；`.env` 中的 `PLATFORM_UPDATE_REPO` 未映射。
- 验收：`docker compose config --format json` 中端口 published、API 仓库/扫描间隔、
  worker 并发/模型/代理与输入一致；该检查进入 pytest，不再靠 grep YAML。

### OPS-12 / OPS-13

- 证据：原备份/恢复使用 `basename("$ROOT")_platform-data`，而 Compose 固定项目名
  `platform-api`；原 `upgrade.sh` 在判断 `MODE=local` 之前就调用 Docker `backup.sh`。
- 验收：在任意目录名下用 Compose 解析得到卷名；本地模式生成包含 SQLite 或 `db.dump`
  与 `data.tar.gz` 的备份；恢复提示使用真实宿主端口。

源码恢复使用同一安装配置 `PLATFORM_LOCAL_ENV_FILE`：`restore-local.sh` 先校验
sha256、manifest 与数据库类型，再停服务；数据目录以 staging → 原子替换落地，最后
同时启动 API 与 worker。真实演练覆盖“写标记 → 备份 → 篡改 → 恢复”，恢复后标记与
备份时点一致，服务保持 `db_in_sync=true`。

### CFG-21

- 证据：原 Compose 把 `PLATFORM_DB_PASSWORD` 直接拼进 URL；实测 `p@ss:word/` 会被
  解析成 host=`ss:word/` 一类错误连接。
- 验收：结构化字段在进程内生成编码后的 SQLAlchemy URL；`make_url` 解码后的密码与输入完全一致。

### UI-15 / OBS-06

- 证据：AI 接入页把示例目录写进可复制的提示词；诊断页只检查 API 侧依赖。
- 验收：未填真实项目目录时不能复制；诊断页有“任务执行器”必需项，显示最后心跳和队列数，
  worker 不在时给出启动命令。

## 本次未纳入“硬编码”的项目

- 平台 API 域名、请求头和签名参数：属于平台协议，不是用户部署配置。
- 中国大陆浏览器 UA / `zh-CN` / `Asia/Shanghai`：面向中文平台风控的一致性设计，需保持。
- MCP 默认 `127.0.0.1:9100`：同机默认，界面和文档均允许覆盖。
- 测试、演示脚本中的 `/tmp`、示例数据库密码：不进入产品运行路径。
