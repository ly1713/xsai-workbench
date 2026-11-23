"""Real Chromium acceptance for legacy LLM claim and single model route."""

from __future__ import annotations

import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright


FRONT = os.environ["XSAI_FRONT_URL"]
API = os.environ["XSAI_API_URL"]
OUT = Path("/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-llm-single-route")
PASSWORD = "accept1234"

console_errors: list[str] = []
page_errors: list[str] = []
api_5xx: list[str] = []


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    result: dict = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))

        def on_response(resp):
            if resp.url.startswith(FRONT + "/api/") and resp.status >= 500:
                api_5xx.append(f"{resp.status} {resp.url}")

        page.on("response", on_response)
        page.goto(FRONT + "/#/login", wait_until="networkidle")
        page.locator("input[type=password]").fill(PASSWORD)
        page.get_by_role("button", name="进入工作台").click()
        page.wait_for_url("**/#/overview", timeout=15000)

        page.goto(FRONT + "/#/models", wait_until="networkidle")
        page.wait_for_selector("text=模型接入", timeout=15000)
        legacy = page.locator(".legacy-strip")
        result["legacy_visible"] = legacy.is_visible()
        result["legacy_text"] = legacy.inner_text() if result["legacy_visible"] else ""
        result["legacy_claimed"] = "旧配置已认领" in result["legacy_text"] or "已认领" in result["legacy_text"] and "待检测" in result["legacy_text"]
        result["no_duplicate_model_picker"] = page.locator("text=测试连接").count() == 0
        result["scroll_width"] = page.evaluate("document.documentElement.scrollWidth")
        result["viewport_width"] = page.evaluate("window.innerWidth")
        page.screenshot(path=str(OUT / "models-1440.png"), full_page=True)

        page.get_by_role("button", name="工作分配").click()
        page.wait_for_timeout(300)
        result["assignment_probe_action"] = page.get_by_role("button", name="检测主模型").count() > 0
        page.screenshot(path=str(OUT / "assignments-1440.png"), full_page=True)

        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(400)
        result["narrow_scroll_width"] = page.evaluate("document.documentElement.scrollWidth")
        result["narrow_viewport_width"] = page.evaluate("window.innerWidth")
        page.screenshot(path=str(OUT / "models-390.png"), full_page=True)
        browser.close()

    result["console_errors"] = console_errors
    result["page_errors"] = page_errors
    result["api_5xx"] = api_5xx
    result["legacy_message_accurate"] = (
        "已认领" in result["legacy_text"]
        and "待检测" in result["legacy_text"]
        and "未发现旧版" not in result["legacy_text"]
    )
    result["passed"] = (
        result["legacy_visible"]
        and result["legacy_message_accurate"]
        and result["legacy_claimed"]
        and result["assignment_probe_action"]
        and result["no_duplicate_model_picker"]
        and result["scroll_width"] <= result["viewport_width"]
        and result["narrow_scroll_width"] <= result["narrow_viewport_width"]
        and not console_errors
        and not page_errors
        and not api_5xx
    )
    (OUT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
