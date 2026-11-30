# MCP resource 修复：三个 resource 此前全部不可用（2026-11-29）

> 项目：`platform-api/`（分支 `main`）
> 前置：`docs/plans/2026-11-23-breakdown-external-mcp-design.md`、`docs/plans/evidence/2026-11-23-breakdown-external-mcp/report.md`
> 现场：临时后端 `127.0.0.1:9188` + 独立库 `platform/postgres` 中的临时数据 + 真 MCP stdio 会话 + 真 Chromium。

## 0. 一句话

上一轮验收的结论「MCP 表面完成」只对**工具**成立。**三个 resource 一个都读不出来**，
而当时的测试只断言「resource 注册了」，没断言「读得出内容」——所以全绿也掩盖了这个缺陷。

## 1. 三个缺陷（都是真跑才暴露）

### 1.1 `breakdown://contract` 完全不可用

`server.py` 的 `_get()` 无条件调 `resp.json()`，而 `/api/agent/contract` 返回
`content-type: text/plain`。客户端看到的是一句没有任何信息量的
`Error reading resource breakdown://contract`，真实原因（`JSONDecodeError`）留在服务端日志里。

原始证据（`resources-before-fix.txt`）：

```
=== breakdown://contract ===
  无 JSON-RPC 响应
  stderr: json.decoder.JSONDecodeError: Expecting value: line 1 column 1 (char 0)
  stderr: mcp.server.mcpserver.exceptions.UnexpectedResourceError: Error reading resource breakdown://contract
```

### 1.2 `breakdown://rules/hook-criteria` 同样不可用

端点返回 JSON `{criteria, max_matches, text}`，`_get` 能解析，但 resource 直接把整个
dict 当文本返回——类型不对，同样读不出来。

### 1.3 `breakdown://packet/{asset_id}` 报错丢失真实原因

素材不存在时后端给的是 `404 {"detail":"素材不存在"}`，但 `resp.raise_for_status()`
把 detail 丢掉了，客户端只看到 `Error creating resource from template ...`。

### 1.4 工具侧同源问题（顺带暴露）

只读 Key 调 `claim_breakdown` 时，agent 看到的是 `Error executing tool claim_breakdown`，
**看不到「需要 scope: breakdown」**。这正是 MCP SDK 的既定行为：只有 `ToolError` /
`ResourceError` 的文本会原样送到客户端，其他异常一律被抹成通用信息。

## 2. 根因

一个错误的设计假设：**「HTTP 状态码能靠 `raise_for_status()` 传出去」**。

MCP server 是薄封装，它的唯一反馈渠道就是错误文本。而当时：

| 层 | 实际行为 | 后果 |
|---|---|---|
| httpx `raise_for_status()` | 只有 URL + 码 | 后端 `detail` 丢失 |
| MCP SDK | 非 `ToolError`/`ResourceError` → 通用文案 | 连 URL 和码都看不到 |

两层叠加，agent 越权时得到的信息量是零。

## 3. 修法

### 3.1 分离「读文本」与「读 JSON」

```python
def _get_text(path, **params) -> str:   # 契约端点专用
```

不再让 `_get` 猜内容类型。无条件 `.json()` 是这次 1.1 的直接原因。

### 3.2 错误统一翻译，在注册边界转成对侧类型

```python
class BackendError(RuntimeError): ...    # 保存已翻译好的「人话」+ status

def _as_tool(fn):      # 包成 ToolError
def _as_resource(fn):  # 包成 ResourceError
def tool():            # @mcp.tool() 的替代，注册时自动包 _as_tool
```

为什么把 `@mcp.tool()` 换成 `@tool()`：19 个工具逐个手加 `@_as_tool` 需要每个人都记得写，
**新加一个忘了写就静默退回哑巴错误**。合成一个装饰器后，注册工具时不可能漏。

错误文本按状态码分级：

| 状态 | 文本 |
|---|---|
| 401/403 | `权限不足（HTTP 403）：<后端 detail>` |
| 404 | `目标不存在（HTTP 404）：素材不存在` |
| 409 | `冲突（HTTP 409）：<后端 detail>` |
| 其他 | `后端返回 HTTP <n>：<detail 或正文前 200 字>` |

### 3.3 resource 内容按「读者」返回

- `breakdown://contract` → 纯文本契约（转发 `_get_text`）
- `breakdown://rules/hook-criteria` → 只取 `["text"]`（模型要能照抄的清单，不是包一层的 JSON）
- `breakdown://packet/{id}` → `json.dumps(packet, ensure_ascii=False, indent=2)`

## 4. 修复后实测

### 4.1 真 MCP stdio 会话（`mcp_loop.txt`）

```
[1] initialize → xsai-platform
[2] list_tools → 19 个
[3] list_resources → ['breakdown://contract', 'breakdown://rules/hook-criteria']
[4] list_resource_templates → ['breakdown://packet/{asset_id}']
[5] breakdown://contract → ok=True 1134 字符 | # 拆解报告结构（ext-v1）
[6] breakdown://rules/hook-criteria → ok=True 399 字符 | 1. [hook] 钩子时刻：…
[7] breakdown://packet/1 → ok=False | 目标不存在（HTTP 404）：素材不存在   ← 原因现在可见
[8] list_pending_breakdowns → {items, count, max_attempts}
[9] 只读Key claim → isError=True Error executing tool claim_breakdown: 权限不足（HTTP 403）：需要 scope: breakdown, operate, admin
[10] 只读Key 读 contract → ok=True 1134 字符
```

第 7 条仍是 ok=False，但**这是正确的失败**：素材 1 当时还没造出来，报错现在写明了
「素材不存在」，agent 能据此判断是 id 写错而不是网络问题。

### 4.2 正向全流程（`flow.txt`）

造一条带转录/理解/指标/评论的素材后，走完整链路：

```
[1] pending → 1 条（asset_id=1, status=pending）
[2] resource 料包 → 7567 字符，contract=ext-v1
    转录分段=4 评论=3 判据=8
[3] claim → agent=accept-2026-agent attempts=1 lease_until=2026-11-29T20:27:32 token=1f16d9aa…
[4] submit → status=done score=86.0 produced_by=external:accept-2026-agent contract=ext-v1
    dropped=["hook_matches[1]: criterion 'made_up_id' 不在当前判据表内（可用: conflict, emotion_peak, hook, opinion_bomb, practical, quotable, revelation, story_peak）",
             "hook_matches[2] (emotion_peak): 缺少 evidence"]
[5] 回传后 pending → 0 条
[6] 重复回传 → isError=True 冲突（HTTP 409）：素材 1 当前无人认领，不接受回传
```

第 2 条是这次修复的直接收益：**料包 resource 从「读不出来」变成一次拿到 7567 字符完整料包**。

### 4.3 真 Chromium 页面（`ai-access.png`）

```
标题行: 可用工具（19）
分组数: 3
   平台能力 14
   爆款拆解（外部 Agent 执行） 5
   规则资源 3
渲染工具总数: 22（19 工具 + 3 资源）
表头与 manifest 一致(19): true
1440 溢出: 否      390 溢出: 否
console.error: 0   pageerror: 0
```

## 5. 回归测试（`tests/test_agent_mcp_surface.py`）

新增 5 条，**修前全红、修后全绿**（已验证）：

| 测试 | 守什么 |
|---|---|
| `test_contract_resource_reads_as_plain_text` | 契约 resource 读得出且等于后端的渲染结果 |
| `test_criteria_resource_returns_rendered_text_not_raw_dict` | 判据 resource 返回可照抄的文本，不是 dict |
| `test_packet_resource_serializes_packet_and_reports_missing_asset` | 缺素材时错误里带「素材不存在」 |
| `test_packet_resource_rejects_non_integer_asset_id` | 模板参数写错时给人话 |
| `test_tool_error_keeps_backend_detail_visible_to_agent` | 越权时 agent 看得到「权限不足」 |

复跑结果：`tests/test_agent_mcp_surface.py` → **11 passed**；
全量 `uv run pytest tests/ -q` → **1492 passed, 2 skipped**（修前是 1487）。

## 6. 顺带修的两处文档

- `docs/mcp-integration.md`：自检示例里的 `工具数 : 14` → `19`；工具清单补上 5 个拆解工具和 3 个 resource。
- `README.md`：`转成 14 个工具` → `19 个工具 + 3 个规则 resource`。

代码注释里保留着「14 个工具」的历史描述（`agent_manifest.py`、`test_agent_manifest.py` 等），
那是解释「为什么不能写死数量」的由来，不是使用说明，故不改。

## 7. 环境与清理

- 临时后端 `127.0.0.1:9188`、vite `127.0.0.1:5199`、headless Chromium `:9223`
- 数据写进 `platform-pg-dev` 容器的 `postgres` 库（`accept-mcp-2026` 素材）
- 收工：进程已全部停止（复验 0 个残留）；临时目录 `/tmp/xsai-mcp-accept` 保留脚本与原始输出，
  关键几份已复制进本目录

## 8. 本次没验到的（不粉饰）

1. **后端 422 契约路径仍无法从 MCP 侧触发**：工具声明 `report: dict`，客户端在参数序列化
   阶段就挡下了。这一条与上一轮报告的盲区相同，仍未取证。
2. **多 agent 并发抢占**：本次仍是串行单 agent，跨 agent 并发只依赖数据库唯一约束。
3. **长料包截断**：`transcript.truncated` 分支未触发（本次素材转录较短）。
4. 本次验收用的是 `postgres` 库而非上一轮专用的 `accept_bd_mcp` 库；考虑到只是新增了
   一条素材和一个 Key，且验收后未删除（如需清理应删 `accept-mcp-2026` 相关行），如实记在此。
