"""Click through the incomplete model setup state in a real Chromium."""

from __future__ import annotations

import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright


FRONT = os.environ["XSAI_FRONT_URL"]
SCREEN = os.environ["XSAI_SCREEN"]
WIDTH, HEIGHT = (int(v) for v in os.environ["XSAI_VIEWPORT"].split("x"))
OUT = Path(__file__).resolve().parent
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
        page.goto(FRONT + "/#/models", wait_until="networkidle")

        hint = page.get_by_role("status").filter(has_text="还没有分配：封面判类、视频理解").first
        hint.wait_for(state="visible", timeout=15000)
        result["setup_text"] = hint.inner_text().strip()
        assert "还没有分配：封面判类、视频理解" in result["setup_text"], result
        assert "补齐后才能运行这些工作" in result["setup_text"], result

        assign = page.get_by_role("button", name="去分配", exact=True)
        assert assign.is_visible()
        assign.click(timeout=15000)
        tab = page.get_by_role("button", name="工作分配", exact=True)
        tab.wait_for(state="visible", timeout=15000)
        page.wait_for_function(
            "() => [...document.querySelectorAll('.ui-tab')].find((e) => e.textContent.trim() === '工作分配')?.classList.contains('on')",
            timeout=15000,
        )
        result["assignment_tab_selected"] = True
        assert result["assignment_tab_selected"], result
        page.get_by_role("heading", name="视频理解").wait_for(state="visible", timeout=15000)

        result["scrollWidth"] = page.evaluate("document.documentElement.scrollWidth")
        result["innerWidth"] = page.evaluate("window.innerWidth")
        result["no_horizontal_overflow"] = result["scrollWidth"] <= result["innerWidth"]
        screenshot = OUT / f"model-setup-{SCREEN}.png"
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
