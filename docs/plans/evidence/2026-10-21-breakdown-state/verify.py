"""Drive the real assets page and assert a terminal breakdown error is visible."""

from __future__ import annotations

import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright


FRONT = os.environ["XSAI_FRONT_URL"]
SCREEN = os.environ["XSAI_SCREEN"]
WIDTH, HEIGHT = (int(v) for v in os.environ["XSAI_VIEWPORT"].split("x"))
OUT = Path(__file__).resolve().parent
CHROME = Path(os.environ.get("XSAI_CHROME", "/home/ztb/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome"))


def main() -> None:
    result = {
        "screen": SCREEN,
        "viewport": [WIDTH, HEIGHT],
        "console_errors": [],
        "page_errors": [],
        "api_5xx": [],
        "passed": False,
    }
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=str(CHROME), headless=True)
        context = browser.new_context(viewport={"width": WIDTH, "height": HEIGHT})
        page = context.new_page()
        page.on("console", lambda m: result["console_errors"].append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: result["page_errors"].append(str(e)))
        page.on(
            "response",
            lambda r: result["api_5xx"].append(f"{r.status} {r.url}")
            if r.status >= 500 and "/api/" in r.url
            else None,
        )
        page.goto(FRONT + "/#/login", wait_until="networkidle")
        page.locator("input[type=password]").fill("accept1234")
        page.get_by_role("button", name="进入工作台").click(timeout=15000)
        page.wait_for_url("**/#/overview", timeout=15000)
        page.goto(FRONT + "/#/assets", wait_until="networkidle")
        page.get_by_role("button", name="详情", exact=True).first.click(timeout=15000)
        page.get_by_role("tab", name="爆款拆解").click(timeout=15000)
        error = page.locator(".dt-pane .err").filter(has_text="模型配置失效")
        error.wait_for(state="visible", timeout=15000)
        result["visible_error"] = error.inner_text().strip()
        assert "模型配置失效" in result["visible_error"], result
        page.locator(".bd-actions").get_by_text("失败", exact=True).wait_for(state="visible", timeout=15000)
        result["scrollWidth"] = page.evaluate("document.documentElement.scrollWidth")
        result["innerWidth"] = page.evaluate("window.innerWidth")
        result["no_horizontal_overflow"] = result["scrollWidth"] <= result["innerWidth"]
        screenshot = OUT / f"breakdown-error-{SCREEN}.png"
        page.screenshot(path=str(screenshot), full_page=True)
        result["screenshot"] = str(screenshot)
        result["passed"] = (
            result["no_horizontal_overflow"]
            and not result["console_errors"]
            and not result["page_errors"]
            and not result["api_5xx"]
        )
        browser.close()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
