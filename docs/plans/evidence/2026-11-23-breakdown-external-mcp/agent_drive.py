"""验收：用真实 MCP 客户端（stdio）当外部 agent 跑一条素材的完整闭环。

为什么不用 curl 冒充：P6 的通过标准是「**真实 agent** 跑通 claim → packet →
submit」。curl 只证明 HTTP 路由可用，证明不了 MCP 这层封装（工具定义、参数名、
返回值能否被客户端解析）是对的。这里起的是真正的 MCP 会话。
"""

import asyncio
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

BASE = os.environ["PLATFORM_API_BASE"]
KEY = os.environ["PLATFORM_API_KEY"]

# 一份符合契约的报告。刻意带一条非法判据（不存在的 id）和一条缺 evidence 的，
# 用来验证 dropped_entries 会如实回报——否则「部分丢弃」这条路从未被真实验证过。
REPORT = {
    "verdict": "反常识盲测钩子 + 配料表揭秘，把「贵=好」的默认认知拆掉，复看与转发动机都在。",
    "score": 86,
    "hook": {
        "first_line": "你有没有想过，最贵的那瓶不一定最好",
        "first_frame": "三瓶不同价位产品并排的近景",
        "hook_type": "反常识",
        "why": "直接否定一个默认消费信念，观众必须看下去才能确认自己有没有被坑",
    },
    "structure": [
        {"segment": "0-3s", "role": "钩子", "summary": "反常识提问：最贵≠最好"},
        {"segment": "3-12s", "role": "展开", "summary": "盲测设计 + 结果推翻预期"},
        {"segment": "12-28s", "role": "转折", "summary": "把差异归因到配料表第二行"},
        {"segment": "28-42s", "role": "CTA", "summary": "给出可执行记忆点：别再为包装付钱"},
    ],
    "pacing": {
        "pattern_interrupts": ["0s 并排近景", "揭晓时画面切黑再亮"],
        "re_engagement_points": [3, 12, 30],
        "emotion_curve": "质疑 → 好奇 → 意外 → 获得感",
    },
    "script": {
        "reusable_phrases": ["最贵的那瓶不一定最好", "差别在配料表的第二行"],
        "money_lines": ["别再为包装付钱"],
    },
    "psych_triggers": ["好奇", "损失厌恶", "认同"],
    "cta": {"type": "记忆点提醒（非购买引导）", "placement": "结尾 28-42s"},
    "comment_insights": {
        "top_themes": ["想直接知道该买哪瓶", "配料表怎么看"],
        "controversies": ["价位与品质是否真无关"],
        "questions": ["第二行到底看什么成分"],
    },
    "blueprint": [
        "选一个大众默认信念，用一次可复现的小实验正面否定它",
        "把结论落到一个普通人能立刻检查的具体位置（这里是配料表第二行）",
        "结尾给一句可复述的记忆点，替代购买引导",
    ],
    "replication_tips": ["前三秒必须出现被否定的那个信念本身", "揭晓处用画面变化标点，不要靠口播强调"],
    "hook_matches": [
        {"criterion": "hook", "segment": "0-3s", "evidence": "你有没有想过，最贵的那瓶不一定最好"},
        {"criterion": "revelation", "segment": "12-28s", "evidence": "差别在配料表的第二行，不是品牌"},
        {"criterion": "made_up_id", "segment": "0-3s", "evidence": "这条判据不存在，应被丢弃"},
        {"criterion": "quotable", "segment": "28-42s"},  # 缺 evidence，应被丢弃
    ],
}


async def main(asset_id: int) -> int:
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "mcp_server.server"],
        env={**os.environ, "PLATFORM_API_BASE": BASE, "PLATFORM_API_KEY": KEY},
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            print(f"[1] initialize → {init.server_info.name} v{init.server_info.version}")

            tools = await session.list_tools()
            print(f"[2] list_tools → {len(tools.tools)} 个")

            pending = await session.call_tool("list_pending_breakdowns", {"limit": 10})
            body = json.loads(pending.content[0].text)
            print(f"[3] list_pending_breakdowns → count={body['count']} assets={[i['asset_id'] for i in body['items']]}")

            peek = await session.call_tool("get_breakdown_packet", {"asset_id": asset_id})
            packet = json.loads(peek.content[0].text)
            print(
                "[4] get_breakdown_packet(不认领) → "
                f"contract={packet['contract_version']} "
                f"评论={len(packet['comments'])} "
                f"判据={len(packet['rules']['hook_criteria'])} "
                f"claim={packet['claim']}"
            )

            claimed = await session.call_tool(
                "claim_breakdown", {"asset_id": asset_id, "agent_name": "accept-mcp-agent"}
            )
            claim = json.loads(claimed.content[0].text)
            token = claim["lease_token"]
            print(
                f"[5] claim_breakdown → agent={claim['agent_name']} "
                f"attempts={claim['attempts']} lease_until={claim['lease_until']} "
                f"token={token[:8]}… 料包键={sorted(claim['packet'])}"
            )

            # 先传一个**结构性错误**的报告（顶层是数组），验证 422 会把原因说清楚：
            # 外部执行方只有这一份反馈可以自纠。
            bad = await session.call_tool(
                "submit_breakdown_report",
                {"asset_id": asset_id, "lease_token": token, "report": ["不是对象"], "model": "accept"},
            )
            print(
                f"[6] submit（顶层非对象）→ is_error={bad.is_error} "
                f"{bad.content[0].text[:300]}"
            )

            # 再传一份合法报告，但里面夹两条非法 hook_matches（不存在的 id / 缺 evidence）：
            # 这类错误**不入库失败**，而是被丢弃并逐条回报。
            # ``model`` 留空，验证后端会落到 ``external:<agent>``。
            ok = await session.call_tool(
                "submit_breakdown_report",
                {"asset_id": asset_id, "lease_token": token, "report": REPORT},
            )
            result = json.loads(ok.content[0].text)
            print(
                f"[7] submit → status={result['status']} score={result['score']} "
                f"produced_by={result['produced_by']} contract={result['contract_version']} "
                f"dropped={result['dropped_entries']}"
            )

            after = await session.call_tool("list_pending_breakdowns", {"limit": 10})
            print(f"[8] 再查队列 → count={json.loads(after.content[0].text)['count']}")
            return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 1)))
