# 2026-12-04 · Gemini MCP 连接器打通（公网网关）

目标：让 Google Gemini 的「MCP 连接器」能填表接入自建 NAS，且 **platform-api 一行源码不改**。

## 拓扑

```
Gemini ──HTTPS──▶ 香港 nginx (mcp-gw.xsai5.xyz, Let's Encrypt)
                     │  全量转发（OAuth 需要 /.well-known/* /register /authorize /token 同源可达）
                     └─ SSH 反向隧道 :9300 ─▶ NAS: mcp-oauth-gateway 容器 (:9300)
                                                   │
                                                   └─ 内网 ▶ platform-api-mcp:9100/mcp
```

老的 `mcp.xsai5.xyz`（直连 API Key、只中继 `/mcp`）保持原样，两条路并存。

## 为什么不用 Cloudflare Tunnel / 不改 `fnos.xsai5.xyz`

| 域名 | 现状 | 结论 |
|---|---|---|
| `fnos.xsai5.xyz` | A `192.168.2.4`（内网）+ 公网 AAAA | **飞牛管理界面，不要动** |
| `fnos-cf.xsai5.xyz` | CNAME → CF Tunnel `fnos-nas`（proxied） | 同一界面的隧道入口 |
| `mcp.xsai5.xyz` | A `64.90.11.56`（香港），未过 CF | 老 MCP 端点 |
| `mcp-gw.xsai5.xyz` | A `64.90.11.56`，**`proxied=False`** | 本次新增 |

把 `fnos` 改指香港 = 把 NAS 后台公开到公网。且 CF 代理会缓冲 SSE，MCP 的流式响应会被攒住，所以 `mcp-gw` 明确不走 CF 代理。

## 三个只在真实拓扑下暴露的坑

1. **网关丢 Host → 421。** 转发层按设计丢弃客户端 Host，httpx 自动填服务名，platform-api 的
   DNS-rebinding 白名单只认外部域名。表现为「OAuth 全绿、工具全 421」。修：`GATEWAY_UPSTREAM_HOST`。
2. **`permitlisten="9101,9300"` 是非法值。** `man sshd` 要求多端口写成重复选项；写错后 sshd
   静默跳过整条公钥 → 回退密码 → 两次失败 → fail2ban 封家宽 IP → 隧道连不回来。修：重复选项写法。
3. **v1.0.21 的远程写闸门是粗粒度的。** 它把「导出文档」「认领/回传拆解」一起拦掉。
   处置：开 `PLATFORM_MCP_REMOTE_ALLOW_OPERATE=true`，护栏交给上游 Key 的 scope。

## 证据

- `acceptance_public.txt` —— 公网端到端 **18/18 PASS**（含真实 MCP SDK 握手与真实数据）
- `unit_tests.txt` —— 网关单测 **27 passed**
- `breakdown_doc_sample.md` —— 只用只读工具渲染出的爆款拆解文档（不依赖未发版修复）

## 剩余边界

- `export_assets(format="breakdown")` 在 v1.0.21 上仍 422，需等含该修复的版本上线。
- 香港那台是单点。
