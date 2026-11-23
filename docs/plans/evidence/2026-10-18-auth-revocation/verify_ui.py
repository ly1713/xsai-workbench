"""Real Chromium acceptance for logout and password-change session revocation."""

from __future__ import annotations

import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright


FRONT = os.environ["XSAI_FRONT_URL"]
API = os.environ["XSAI_API_URL"]
OUT = Path("/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-auth-revocation")

console_errors: list[str] = []
page_errors: list[str] = []
api_5xx: list[str] = []


def main() -> None:
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.on("response", lambda r: api_5xx.append(f"{r.status} {r.url}") if r.url.startswith(FRONT + "/api/") and r.status >= 500 else None)

        page.goto(FRONT + "/#/login", wait_until="networkidle")
        # First run is an isolated database: setup establishes the admin password.
        page.locator("input[type=password]").first.fill("accept1234")
        if page.locator("input[type=password]").count() > 1:
            page.locator("input[type=password]").nth(1).fill("accept1234")
        page.get_by_role("button", name="设置密码并进入").click()
        page.wait_for_url("**/#/overview", timeout=15000)
        token = page.evaluate("localStorage.getItem('token')")
        headers = {"Authorization": f"Bearer {token}"}

        assert context.request.get(API + "/api/accounts", headers=headers).status == 200
        page.get_by_role("button", name="退出登录").click()
        page.wait_for_url("**/#/login", timeout=10000)
        assert context.request.get(API + "/api/accounts", headers=headers).status == 401

        # Log back in, change the password through the real settings UI.
        page.locator("input[type=password]").first.fill("accept1234")
        page.get_by_role("button", name="进入工作台").click()
        page.wait_for_url("**/#/overview", timeout=15000)
        old_token = page.evaluate("localStorage.getItem('token')")
        page.locator(".ui-nav-item", has_text="系统设置").click()
        page.wait_for_url("**/#/system", timeout=15000)
        page.locator(".ui-tab", has_text="管理员").click()
        page.locator(".el-tab-pane").filter(has_text="原密码").locator("input[type=password]").nth(0).fill("accept1234")
        page.locator(".el-tab-pane").filter(has_text="原密码").locator("input[type=password]").nth(1).fill("accept5678")
        page.get_by_role("button", name="修改密码").click()
        page.wait_for_url("**/#/login", timeout=10000)
        assert page.evaluate("localStorage.getItem('token')") is None
        assert context.request.get(
            API + "/api/accounts", headers={"Authorization": f"Bearer {old_token}"}
        ).status == 401
        page.screenshot(path=str(OUT / "relogin-after-password-change-1440.png"), full_page=True)

        assert not page_errors, page_errors
        assert not console_errors, console_errors
        assert not api_5xx, api_5xx
        result = {
            "logout_old_token_status": 401,
            "password_change_old_token_status": 401,
            "token_cleared": True,
            "console_errors": console_errors,
            "page_errors": page_errors,
            "api_5xx": api_5xx,
        }
        (OUT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        browser.close()


if __name__ == "__main__":
    main()
