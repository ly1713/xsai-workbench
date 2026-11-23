"""Real Chromium checks for PATCH semantics and account-level switch wiring."""

from __future__ import annotations

import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright


FRONT = os.environ["XSAI_FRONT_URL"]
API = os.environ["XSAI_API_URL"]
OUT = Path("/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-subscription-patch-switches")
PASSWORD = "accept1234"

console_errors: list[str] = []
page_errors: list[str] = []
api_5xx: list[str] = []
patch_requests: list[dict] = []
qr_requests: list[dict] = []


def main() -> None:
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))

        def on_response(resp):
            if resp.url.startswith(FRONT + "/api/") and resp.status >= 500:
                api_5xx.append(f"{resp.status} {resp.url}")

        def on_request(req):
            if req.method == "PATCH" and req.url.startswith(FRONT + "/api/subscriptions/"):
                patch_requests.append({"url": req.url, "body": req.post_data_json})

        page.on("response", on_response)
        page.on("request", on_request)

        page.goto(FRONT + "/#/login", wait_until="networkidle")
        page.locator("input[type=password]").fill(PASSWORD)
        page.get_by_role("button", name="进入工作台").click()
        page.wait_for_url("**/#/overview", timeout=15000)
        token = page.evaluate("localStorage.getItem('token')")
        headers = {"Authorization": f"Bearer {token}"}

        page.locator(".ui-nav-item", has_text="关注列表").click()
        page.wait_for_url("**/#/followed-creators", timeout=15000)
        row = page.locator("article.ui-card", has_text="验收收藏")
        row.wait_for(timeout=10000)
        row.get_by_role("button", name="关闭同步").click()
        page.get_by_text("同步已关闭").first.wait_for(timeout=5000)
        page.wait_for_timeout(500)
        page.screenshot(path=str(OUT / "followed-toggle-1440.png"), full_page=True)

        subs = context.request.get(API + "/api/subscriptions", headers=headers).json()
        sub = next(s for s in subs if s["title"] == "验收收藏")
        assert sub["enabled"] is False, sub
        assert sub["storage_root_id"] is not None, sub
        assert sub["interval_minutes"] == 45, sub
        assert sub["auto_transcribe"] is False, sub
        assert sub["auto_analyze"] is True, sub
        assert sub["download_quality"] == "1080", sub
        assert patch_requests and "storage_root_id" not in patch_requests[-1]["body"], patch_requests

        # Re-enable through the same local toggle, then switch the full-history mode.
        row.get_by_role("button", name="开启同步").click()
        page.get_by_text("同步已开启").first.wait_for(timeout=5000)
        row.locator(".ui-toggle").click()
        page.wait_for_timeout(500)
        subs = context.request.get(API + "/api/subscriptions", headers=headers).json()
        sub = next(s for s in subs if s["title"] == "验收收藏")
        assert sub["only_new"] is False, sub
        assert sub["storage_root_id"] is not None, sub

        # Account-level switches come from capability manifest; douyin renders favorite + creator.
        page.locator(".ui-nav-item", has_text="账号中心").click()
        page.wait_for_url("**/#/accounts", timeout=15000)
        card = page.locator("article.acc", has_text="验收抖音号")
        card.wait_for(timeout=10000)
        assert card.get_by_text("收藏同步").count() == 1
        assert card.get_by_text("关注列表").count() == 1
        assert card.get_by_text("稍后再看").count() == 0
        page.screenshot(path=str(OUT / "accounts-switches-1440.png"), full_page=True)

        # Toggle favorite off and observe the same subscription row.
        card.get_by_role("button", name="收藏同步：关闭").click()
        page.get_by_text("收藏同步已关闭").wait_for(timeout=5000)
        page.wait_for_timeout(500)
        switches = context.request.get(
            API + f"/api/accounts/{sub['account_id']}/sync-switches", headers=headers
        ).json()["switches"]
        favorite = next(s for s in switches if s["key"] == "favorite")
        assert favorite["enabled"] is False, favorite

        # Rescan sends the target account id. Intercept only the QR start call so
        # no platform network session is created; all other API traffic is real.
        page.route("**/api/accounts/qr-login", lambda route: (
            qr_requests.append(route.request.post_data_json),
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({
                    "session_id": "accept-session",
                    "platform": "douyin",
                    "qr_image_base64": "iVBORw0KGgo=",
                    "expires_in": 300,
                    "qr_image_expires_in": 60,
                }),
            ),
        ))
        card.get_by_role("button", name="重新扫码登录").click()
        page.get_by_role("button", name="获取二维码").click()
        page.locator(".qr-box").wait_for(timeout=5000)
        assert qr_requests, "QR start request was not observed"
        assert qr_requests[0].get("account_id") == sub["account_id"], qr_requests
        page.screenshot(path=str(OUT / "rescan-qr-1440.png"), full_page=False)

        # Narrow viewport must not overflow horizontally on the account page.
        page.keyboard.press("Escape")
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(300)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        page.screenshot(path=str(OUT / "accounts-390.png"), full_page=True)

        assert not page_errors, page_errors
        assert not console_errors, console_errors
        assert not api_5xx, api_5xx
        result = {
            "subscription_after_toggle": sub,
            "patch_requests": patch_requests,
            "qr_requests": qr_requests,
            "console_errors": console_errors,
            "page_errors": page_errors,
            "api_5xx": api_5xx,
        }
        (OUT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        browser.close()


if __name__ == "__main__":
    main()
