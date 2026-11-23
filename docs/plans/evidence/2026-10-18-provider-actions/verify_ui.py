"""Real Chromium acceptance for provider test/discover actions with mocked upstream HTTP."""

from __future__ import annotations

import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright


FRONT = os.environ["XSAI_FRONT_URL"]
API = os.environ["XSAI_API_URL"]
OUT = Path("/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-provider-actions")
PASSWORD = "accept1234"

console_errors: list[str] = []
page_errors: list[str] = []
api_5xx: list[str] = []
api_responses: list[dict] = []


def main() -> None:
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.on("response", lambda r: api_5xx.append(f"{r.status} {r.url}") if r.url.startswith(API) and r.status >= 500 else None)
        page.on("response", lambda r: api_responses.append({
            "status": r.status,
            "url": r.url,
            "body": (r.text()[:300] if "/api/model-access/providers/" in r.url else ""),
        }) if r.url.startswith(API) else None)

        page.goto(FRONT + "/#/login", wait_until="networkidle")
        page.locator("input[type=password]").fill(PASSWORD)
        page.get_by_role("button", name="进入工作台").click()
        page.wait_for_url("**/#/overview", timeout=15000)
        token = page.evaluate("localStorage.getItem('token')")
        headers = {"Authorization": f"Bearer {token}"}

        page.locator(".ui-nav-item", has_text="模型接入").click()
        page.wait_for_url("**/#/models", timeout=15000)
        page.get_by_role("button", name="供应商管理").click()
        row = page.locator(".provider-row", has_text="验收供应商")
        row.wait_for(timeout=10000)
        row.get_by_role("button", name="测试连接").click()
        row.get_by_text("连接测试：通过").wait_for(timeout=5000)
        row.get_by_role("button", name="读取模型").click()
        page.locator(".discovered-models").wait_for(timeout=5000)
        page.locator(".discovered-models").get_by_text("model-a").wait_for(timeout=5000)
        page.screenshot(path=str(OUT / "provider-actions-1440.png"), full_page=True)

        providers = context.request.get(API + "/api/model-access/providers", headers=headers).json()
        provider = next(p for p in providers if p["name"] == "验收供应商")
        assert provider["last_test_status"] == "ok", provider
        assert "sk-accept-secret" not in json.dumps(provider), provider
        assert not page_errors, page_errors
        assert not console_errors, console_errors
        assert not api_5xx, api_5xx
        result = {
            "provider": provider,
            "console_errors": console_errors,
            "page_errors": page_errors,
            "api_5xx": api_5xx,
        }
        (OUT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        browser.close()


if __name__ == "__main__":
    main()
