"""Drive the real UI: overview coverage -> bulk backfill -> unknown-play row."""

from __future__ import annotations

import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright


FRONT = os.environ["XSAI_FRONT_URL"]
OUT = Path(__file__).resolve().parent
SCREEN = os.environ["XSAI_SCREEN"]
WIDTH, HEIGHT = (int(v) for v in os.environ["XSAI_VIEWPORT"].split("x"))
CHROME = Path(
    os.environ.get(
        "XSAI_CHROME",
        "/home/ztb/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome",
    )
)


def main() -> None:
    result = {
        "screen": SCREEN,
        "viewport": [WIDTH, HEIGHT],
        "console_errors": [],
        "page_errors": [],
        "api_5xx": [],
        "requests": [],
        "passed": False,
    }
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=str(CHROME), headless=True)
        context = browser.new_context(viewport={"width": WIDTH, "height": HEIGHT})
        page = context.new_page()
        page.on(
            "console",
            lambda m: result["console_errors"].append(m.text) if m.type == "error" else None,
        )
        page.on("pageerror", lambda e: result["page_errors"].append(str(e)))
        page.on(
            "response",
            lambda r: result["api_5xx"].append(f"{r.status} {r.url}")
            if r.status >= 500 and "/api/" in r.url
            else None,
        )
        page.on(
            "request",
            lambda r: result["requests"].append(f"{r.method} {r.url}")
            if "/api/assets/refresh-metrics/bulk" in r.url
            else None,
        )

        page.goto(FRONT + "/#/login", wait_until="networkidle")
        page.locator("input[type=password]").fill("accept1234")
        page.get_by_role("button", name="进入工作台").click(timeout=15000)
        page.wait_for_url("**/#/overview", timeout=15000)

        coverage = page.locator(".ov-coverage")
        coverage.wait_for(state="visible", timeout=15000)
        # The overview deliberately renders a 0/0 shell before the async
        # summary arrives.  Wait for the actual response, not just visibility,
        # or the acceptance races the first render.
        page.wait_for_function(
            "() => document.querySelector('.ov-coverage')?.innerText.includes('1/3')",
            timeout=15000,
        )
        result["coverage_text"] = coverage.inner_text().strip()
        result["overview_url"] = page.url
        result["api_calls"] = [r for r in result["requests"]]
        assert "1/3" in result["coverage_text"], result
        backfill = coverage.get_by_role("button", name="补抓缺失")
        assert backfill.is_visible()
        backfill.click(timeout=15000)
        page.wait_for_timeout(1500)
        assert len(result["requests"]) == 1, result["requests"]

        if WIDTH <= 820:
            page.locator(".ui-mobile-nav").get_by_role("link", name="素材库", exact=True).click()
        else:
            page.locator(".ui-side").get_by_role("link", name="素材库", exact=True).click()
        page.wait_for_url("**/#/assets", timeout=15000)
        page.locator("article.asset").first.wait_for(state="visible", timeout=15000)
        page.wait_for_timeout(500)
        text = page.locator("body").inner_text()
        result["assets_has_unknown"] = "播放" in text and "未抓到" in text
        result["assets_has_backfill_link"] = "补抓" in text
        assert result["assets_has_unknown"]
        result["scrollWidth"] = page.evaluate("document.documentElement.scrollWidth")
        result["innerWidth"] = page.evaluate("window.innerWidth")
        result["no_horizontal_overflow"] = result["scrollWidth"] <= result["innerWidth"]
        screenshot = OUT / f"metric-backfill-{SCREEN}.png"
        page.screenshot(path=str(screenshot), full_page=True)
        result["screenshot"] = str(screenshot)
        result["passed"] = (
            result["no_horizontal_overflow"]
            and not result["console_errors"]
            and not result["page_errors"]
            and not result["api_5xx"]
            and len(result["requests"]) == 1
            and result["assets_has_unknown"]
        )
        browser.close()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
