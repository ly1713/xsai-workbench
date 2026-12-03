"""同意页 HTML。

为什么不用前端框架：这一页只在「管理员自己授权一次」时出现，一辈子看不了几次。
引入构建链、打包产物的运维成本远超收益。手写 HTML 反而能保证**离线可用**——
授权时若还要去 CDN 拉一个 JS 框架，网络一断就授权不了。

设计上只做一件事：让管理员看清「哪个应用、要什么权限」，然后做一个明确的选择。
不做美化动画，不做营销话术——这是一次安全确认，不是产品落地页。
"""

from __future__ import annotations

from html import escape


def render_consent_page(
    *,
    ticket: str,
    client_name: str,
    client_id: str,
    scope: str,
    redirect_uri: str,
    action: str = "/oauth/consent",
    error: str = "",
) -> str:
    """渲染同意页。

    所有插入值都过 ``escape``：client_name 是**客户端自己填的**，属于不可信输入，
    不转义就是存储型 XSS，而这一页恰好是输入管理员密码的地方。
    """
    scope_text = scope or "（默认）"
    error_html = (
        f'<div class="err" role="alert">{escape(error)}</div>' if error else ""
    )
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>授权确认 · MCP 网关</title>
<style>
  :root {{
    --bg: #f4f2ec; --ink: #1a1a1a; --ink-2: #555; --line: #cfcabf;
    --accent: #b03a2e; --panel: #fffdf8;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 32px 16px; background: var(--bg); color: var(--ink);
    font: 15px/1.6 -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC",
          "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
  }}
  .card {{
    max-width: 560px; margin: 0 auto; background: var(--panel);
    border: 1px solid var(--line); box-shadow: 2px 2px 0 var(--ink); padding: 28px;
  }}
  h1 {{ font-size: 19px; margin: 0 0 6px; letter-spacing: .02em; }}
  .sub {{ color: var(--ink-2); font-size: 13px; margin: 0 0 20px; }}
  .row {{ border-top: 1px solid var(--line); padding: 12px 0; }}
  .row:first-of-type {{ border-top: 0; }}
  .k {{ color: var(--ink-2); font-size: 12px; text-transform: uppercase;
        letter-spacing: .08em; margin-bottom: 3px; }}
  .v {{ word-break: break-all; }}
  code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 13px; }}
  .warn {{
    margin: 18px 0; padding: 12px 14px; border-left: 3px solid var(--accent);
    background: #fbf0ee; font-size: 13.5px;
  }}
  .err {{
    margin-bottom: 16px; padding: 10px 12px; border: 1px solid var(--accent);
    background: #fbf0ee; font-size: 13.5px;
  }}
  label {{ display: block; margin: 18px 0 6px; font-size: 13px; color: var(--ink-2); }}
  input[type=password] {{
    width: 100%; padding: 10px 12px; border: 1px solid var(--ink); background: #fff;
    font-size: 15px; font-family: inherit;
  }}
  .actions {{ display: flex; gap: 10px; margin-top: 20px; }}
  button {{
    flex: 1; padding: 11px 16px; font-size: 14px; font-family: inherit;
    border: 1px solid var(--ink); cursor: pointer; background: #fff; color: var(--ink);
  }}
  button.primary {{ background: var(--ink); color: #fff; }}
  button.primary:hover {{ background: #000; }}
  button:not(.primary):hover {{ background: #f0ece2; }}
  .foot {{ margin-top: 18px; font-size: 12px; color: var(--ink-2); }}
</style>
</head>
<body>
<div class="card">
  <h1>授权确认</h1>
  <p class="sub">有一个应用正在请求访问你的素材平台。</p>
  {error_html}

  <div class="row">
    <div class="k">应用</div>
    <div class="v"><b>{escape(client_name)}</b></div>
  </div>
  <div class="row">
    <div class="k">申请的权限</div>
    <div class="v"><code>{escape(scope_text)}</code></div>
  </div>
  <div class="row">
    <div class="k">授权后将跳回</div>
    <div class="v"><code>{escape(redirect_uri)}</code></div>
  </div>
  <div class="row">
    <div class="k">客户端 ID</div>
    <div class="v"><code>{escape(client_id)}</code></div>
  </div>

  <div class="warn">
    授权后，该应用将能以<b>本网关配置的那把 API Key</b> 的身份调用平台工具。<br>
    如果你没有主动发起这次连接，请点「拒绝」。
  </div>

  <form method="post" action="{escape(action)}">
    <input type="hidden" name="ticket" value="{escape(ticket)}">
    <label for="pw">输入管理员密码以确认是你本人</label>
    <input id="pw" type="password" name="password" autocomplete="current-password"
           required autofocus>
    <div class="actions">
      <button type="submit" name="decision" value="deny" formnovalidate>拒绝</button>
      <button type="submit" name="decision" value="approve" class="primary">同意并授权</button>
    </div>
  </form>

  <p class="foot">权限范围由上游那把 API Key 决定，本网关不额外放大。</p>
</div>
</body>
</html>"""
