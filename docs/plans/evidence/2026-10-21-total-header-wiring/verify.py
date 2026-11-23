"""Drive asset paging and model-call audit with real Chromium interactions."""

from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.parse import urlparse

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
        "total_header_responses": [],
        "passed": False,
    }
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=str(CHROME), headless=True)
        context = browser.new_context(viewport={"width": WIDTH, "height": HEIGHT})
        page = context.new_page()
        page.on("console", lambda m: result["console_errors"].append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: result["page_errors"].append(str(e)))

        def watch(response):
            if "/api/" in response.url and response.status >= 500:
                result["api_5xx"].append(f"{response.status} {response.url}")
            path = urlparse(response.url).path
            if path in {"/api/assets", "/api/model-access/calls"}:
                result["total_header_responses"].append(
                    {
                        "url": response.url,
                        "status": response.status,
                        "x_total_count": response.headers.get("x-total-count"),
                    }
                )

        page.on("response", watch)
        page.goto(FRONT + "/#/login", wait_until="networkidle")
        page.locator("input[type=password]").fill("accept1234")
        page.get_by_role("button", name="进入工作台").click(timeout=15000)
        page.wait_for_url("**/#/overview", timeout=15000)

        page.goto(FRONT + "/#/assets", wait_until="networkidle")
        page.wait_for_selector(".asset", timeout=15000)
        result["assets_first_header"] = page.locator(".ui-head .sub").inner_text().strip()
        result["assets_first_cards"] = page.locator(".asset").count()
        page.get_by_role("button", name="下一页").click(timeout=15000)
        page.wait_for_function(
            "() => document.querySelector('.pager-info')?.textContent?.includes('第 2 / 2 页')",
            timeout=15000,
        )
        result["assets_second_header"] = page.locator(".ui-head .sub").inner_text().strip()
        result["assets_second_cards"] = page.locator(".asset").count()
        asset_shot = OUT / f"assets-page-2-{SCREEN}.png"
        page.screenshot(path=str(asset_shot), full_page=True)

        page.goto(FRONT + "/#/models", wait_until="networkidle")
        page.get_by_role("button", name="调用审计", exact=True).click(timeout=15000)
        page.get_by_text("共 3 条调用", exact=True).wait_for(state="visible", timeout=15000)
        result["calls_total_label"] = page.get_by_text("共 3 条调用", exact=True).inner_text().strip()
        # PagedBar intentionally hides its controls for a single page.  The
        # meaningful assertion is that three rows do not invent a second page.
        result["calls_pager_visible"] = page.locator(".ui-pager").count() > 0
        models_shot = OUT / f"calls-total-{SCREEN}.png"
        page.screenshot(path=str(models_shot), full_page=True)

        result["scrollWidth"] = page.evaluate("document.documentElement.scrollWidth")
        result["innerWidth"] = page.evaluate("window.innerWidth")
        result["no_horizontal_overflow"] = result["scrollWidth"] <= result["innerWidth"]
        result["screenshots"] = [str(asset_shot), str(models_shot)]
        asset_counts = [
            r["x_total_count"]
            for r in result["total_header_responses"]
            if urlparse(r["url"]).path == "/api/assets"
        ]
        call_counts = [
            r["x_total_count"]
            for r in result["total_header_responses"]
            if urlparse(r["url"]).path == "/api/model-access/calls"
        ]
        result["passed"] = (
            result["assets_first_header"].startswith("共 70 条")
            and result["assets_first_cards"] == 60
            and result["assets_second_header"].startswith("共 70 条")
            and result["assets_second_cards"] == 10
            and result["calls_total_label"] == "共 3 条调用"
            and result["calls_pager_visible"] is False
            and asset_counts == ["70", "70"]
            and call_counts == ["3"]
            and result["no_horizontal_overflow"]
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
