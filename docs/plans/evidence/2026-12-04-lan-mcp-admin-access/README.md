# 2026-12-04 · 本机 → 飞牛 NAS 的 MCP，管理员级直连

目标（用户原话）：「确定本机是否可以连接到我们飞牛的 mcp 并进行管理员级别的管理，不要搞得太复杂」。

结论：**能。** 本机（`192.168.2.7`）直连 `http://192.168.2.4:9101/mcp`，用一把
`read+operate+admin` 的 Key，43 个工具全部可用，删除/建任务/扫码登录都放行。
platform-api 源码一行没改，也没发版。

## 拓扑（改动后）

```
本机开发机 192.168.2.7
   │  局域网直连（新增）
   ▼
NAS 192.168.2.4:9101 ──▶ platform-api-mcp 容器 :9101
   ▲                              │
   │  SSH 反向隧道 :9101          └─▶ 同一个 Postgres（与主栈同一份真实数据）
香港 nginx (mcp.xsai5.xyz)        （网页仍走主栈 :9100，未受影响）
```

## 本次动的东西（全在 NAS 的 compose 里，不动源码）

`/vol1/1000/docker/platform-api-mcp/docker-compose.yml`，备份：
`docker-compose.yml.bak-lanaccess`、`.bak-portfix`。

| 项 | 改前 | 改后 | 为什么 |
|---|---|---|---|
| `ports` | `127.0.0.1:9101:9100` | `0.0.0.0:9101:9101` | 局域网可达；且宿主端口=容器端口（见下） |
| `command` | 无（Dockerfile 写死 `--port 9100`） | `uvicorn ... --port 9101` | 让容器真听 9101 |
| `PLATFORM_API_BASE` | `http://127.0.0.1:9100` | `http://127.0.0.1:9101` | 跟着容器端口走 |
| `healthcheck` | 探 9100 | 探 9101 | 同上 |
| `PLATFORM_MCP_ALLOWED_HOSTS` | `mcp.xsai5.xyz` | `mcp.xsai5.xyz,192.168.2.4:9101` | 局域网直连必须带端口的 Host |

## 挖到的真 bug：Host 头端口 ≠ 容器监听端口

第一次改完 `ports: 0.0.0.0:9101:9100` + 加白名单后，握手成功、工具却全报：

```
Error executing tool list_accounts: 连不上后端 http://127.0.0.1:9101：[Errno 111] Connection refused
```

根因在 `app/core/mcp_remote.py::_scope_port()`：它把**请求 Host 头里的端口**
当成「本进程监听的端口」，工具转发就打 `http://127.0.0.1:<那个端口>`。

| 通道 | Host 头 | 取到的端口 | 容器内实际监听 | 结果 |
|---|---|---|---|---|
| 香港隧道（HTTPS 443） | `mcp.xsai5.xyz`（无端口） | 取不到 → 回落 `PLATFORM_API_BASE` | 9100 | ✅（**恰好**对） |
| 局域网直连 | `192.168.2.4:9101` | `9101` | 只有 9100 | ❌ 拒连 |

容器内实测确认：`9100 → 200`，`9101 → URLError [Errno 111] Connection refused`。

修法是让宿主端口 == 容器端口（9101:9101 + `--port 9101`），两条路就都成立，
不需要改代码。这个 bug 的恶劣之处在于：握手、列工具、`healthz` 全都正常，
只有真正调工具才失败，而错误信息指的是「后端」而不是端口映射。

## 证据

- `admin_ops.txt` —— 本机直连、admin Key，**9/9 PASS**（含真数据、真写操作）
- `public_regress.txt` —— 香港隧道那条老路 **2/2 PASS**（改端口后未被搞坏）
- `scope_probe.txt` —— 同一端点用 read-only Key 调用管理工具，确认 403

## 安全边界（必须留档）

1. **端点现在对整个局域网可达**，不再只经隧道与 TLS。谁能调取决于 Key 的 scope。
2. 这次在 NAS 上建了一把 `nas-admin-local`（`read+operate+admin`），
   明文只在本机 `/tmp/nas_admin_key.json`（600）。**不要外借**。
3. 现在有 `operate+admin` 的 Key 能删素材、能改 Cookie、能扫码登录 ——
   等于平台管理员。原有 key id=2/3 是禁用状态的同级别 Key。
4. 退回原姿态：`ports` 改回 `127.0.0.1:9101:9101`，删掉 `ALLOWED_HOSTS`
   里的 `192.168.2.4:9101`，`docker compose up -d`。

## 未做 / 边界

- **没发版**：所有改动都在 NAS 的 compose 上，`main` 未动。
- `export_assets(format="breakdown")` 仍是 422（v1.0.21 无该格式）。
- 扫码登录实测被**抖音风控**拦（`平台触发了风控验证码`）——是业务侧限制，
  不是通道问题；这恰好证明请求真的打到了平台、且 operate 权限已放行。
