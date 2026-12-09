# MCP 端点跨版本升级后的真机验收（v1.0.25 → v1.0.30 → v1.0.32）

**结论：功能面完整，没有跨版本回归。**

背景：MCP 独立实例（`/vol1/1000/docker/platform-api-mcp/`）此前一直钉在 v1.0.25。
主栈从 v1.0.25 一路升到 v1.0.30 期间，这个实例**没有被碰过**——
`api_call_log` 里最后一次 MCP 工具调用是 `2026-12-07 23:16`（当时还是 v1.0.25）。
也就是说，「MCP 在 v1.0.30 上能不能用」这件事**从来没有被验证过**，
只是它自己没坏掉而已。跨 5 个版本不加验证，等于赌。

本次把它一起升到 v1.0.30，并用真实 Key 打真实端点验收。

## 环境

| 项 | 值 |
|---|---|
| NAS | fnOS，`192.168.2.4` |
| 主栈 | `/vol1/1000/docker/platform-api/`，API 端口 9100 |
| MCP 独立栈 | `/vol1/1000/docker/platform-api-mcp/`，项目名 `platform-api-mcp` |
| MCP 端口 | `0.0.0.0:9101`（局域网直连 + SSH 反向隧道） |
| 公网入口 | `https://mcp.xsai5.xyz` → 香港 nginx → `xingsuan-mcp-tunnel.service` |
| 共用数据库 | 主栈 `platform-api-db-1`（postgres:17-alpine） |

## 验收项与结果

### 1. 鉴权：无效 Key 必须被挡住

```
$ curl -o /dev/null -w "%{http_code}" -X POST https://mcp.xsai5.xyz/mcp \
    -H "Authorization: Bearer sk-invalid-key-test" ... -d '{"method":"tools/list",...}'
401
```

✅ 401。鉴权在 JSON-RPC 层之前生效，没有退化成「知道路径即可调用」。

### 2. 工具表面：49 个工具

```
tools/list → 工具数: 49
前几个: ['list_accounts', 'check_account', 'start_qr_login', 'poll_qr_login',
         'update_cookie', 'create_crawl_task', 'list_crawl_tasks', 'run_crawl_task']
```

✅ 49 个。采集（`create_crawl_task` / `run_crawl_task`）、账号（`start_qr_login` /
`poll_qr_login` / `update_cookie`）两条主线都在。

### 3. 资源表面：3 个资源全部可读

这条最关键——v1.0.29 之前的 EXEC 系列事故里，**三个 MCP resource 曾经全部失效**
（能 list 出来，读的时候报错），当时的教训就是「list 成功不等于能用」。

```
breakdown://contract                -> OK, 1134 字符
breakdown://rules/hook-criteria     -> OK,  399 字符
understand://contract               -> OK,  402 字符
```

✅ 三个都能真读出内容，不是空串。

### 4. 真实工具调用：局域网直连

```
tools/call list_accounts -> isError: False
{
  "items": [
    {"id": 2, "platform": "bilibili", "display_name": "众推帮", "status": "active", "status_message": "在线"},
    {"id": 1, "platform": "douyin", "display_name": "星算xsai5点xyz", "status": "active", ...}
  ]
}
```

✅ 返回真实账号数据，两个账号都是 `active`／「在线」。

### 5. 真实工具调用：公网入口（香港隧道）

```
$ curl -X POST https://mcp.xsai5.xyz/mcp ... tools/call get_analytics
isError: False
{
  "accounts": {"total": 2, "abnormal": 0},
  "accounts_error": 0,
  "crawled_today": 24,
  "jobs_pending": 4,
  "jobs_failed": 0,
  "hot_assets": [...]
}
```

✅ 公网这条路也通，返回的是同一个库的真实统计。

### 6. 隧道与健康检查

```
$ curl -o /dev/null -w "%{http_code}" https://mcp.xsai5.xyz/healthz
200
$ systemctl is-active xingsuan-mcp-tunnel.service
active
```

✅

## 顺带确认的采集/加工健康度

| 指标 | 值 |
|---|---|
| 近 24h 任务 | `sync` 165、`fetch_comments` 26、`download` 21、`transcribe` 8，**全部 done，0 失败** |
| 近 7 天失败/死信 | **0 行** |
| 账号状态 | bilibili / douyin 均 `active`「在线」 |

## v1.0.32 复验（同日）

主栈升 v1.0.32 时，MCP 独立栈一起跟到 v1.0.32（`platform-api-mcp/.env`
`PLATFORM_VERSION=v1.0.32`，回滚备份 `.env.bak-20261209100612`）。升完重跑同一组断言：

| 项 | v1.0.30 | v1.0.32 |
|---|---|---|
| `tools/list` 工具数 | 49 | **49** |
| `resources/read` 三个资源字符数 | 1134 / 399 / 402 | **1134 / 399 / 402** |
| 无效 Key | 401 | **401** |
| 局域网 `tools/call` | `list_accounts` 正常 | `list_accounts` 正常，两账号 `active`「在线」 |
| 公网 `tools/call` | `get_analytics` 正常 | `get_analytics` 正常（`accounts.total=2`、`jobs_failed=0`） |
| 公网 `/healthz` | 200 | **200** |

✅ v1.0.32 上零回归，工具面与资源面与 v1.0.30 完全一致。

（附注：MCP 容器启动后需要等 healthcheck 转 `healthy` 才监听端口，过程中端口是拒绝连接
状态——升级脚本里如果紧跟着验就会误判成“挂了”，等 `healthy` 再打即可。）

## 未验证到的部分（如实记录）

- ~~**`crawl_task` 表 0 行**~~ —— **已补验**，见
  `docs/plans/evidence/2026-12-09-crawl-chain-acceptance/`：整条链路在 v1.0.32 出厂镜像上
  真实跑通（建任务 → 入库 → 建候选 → 下载 1.75GB 落盘），并顺手修掉 CRAWL-03。
- **长视频转录（110 分钟级）从未观察到跑完**。NAS 上 CPU 转录这类视频要 5–7 小时，
  只能确认「在跑」，不能确认「跑完且转写正确」。**这一条到 v1.0.32 仍未验证。**
