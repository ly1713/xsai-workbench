"""Real Chromium check for asset paging and route-filter cleanup."""

import json
import os
from pathlib import Path

from PIL import Image, ImageStat
from playwright.sync_api import sync_playwright


FRONT = os.environ["XSAI_FRONT_URL"]
API = os.environ["XSAI_API_URL"]
OUT = Path("/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-19-asset-paging")
CHROME = Path(
    os.environ.get(
        "XSAI_CHROME",
        "/home/ztb/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome",
    )
)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    page_errors: list[str] = []
    five_xx: list[str] = []
    result: dict = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=str(CHROME),
            headless=True,
            args=["--disable-dev-shm-usage", "--disable-gpu", "--disable-background-timer-throttling"],
        )
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.on(
            "response",
            lambda r: five_xx.append(f"{r.status} {r.url}")
            if r.status >= 500 and "/api/" in r.url
            else None,
        )

        page.goto(FRONT + "/#/login", wait_until="networkidle")
        page.locator("input[type=password]").fill("accept1234")
        page.get_by_role("button", name="进入工作台").click(timeout=15000)
        page.wait_for_url("**/#/overview", timeout=15000)
        page.goto(FRONT + "/#/assets", wait_until="networkidle")
        page.wait_for_selector(".asset", timeout=15000)

        result["header_text"] = page.locator(".ui-head .sub").inner_text()
        result["first_page_cards"] = page.locator(".asset").count()
        result["pager_text"] = page.locator(".pager-info").inner_text()
        result["has_next"] = page.get_by_role("button", name="下一页").count() == 1

        page.get_by_role("button", name="下一页").click(timeout=15000)
        page.wait_for_function("() => document.querySelector('.pager-info')?.textContent?.includes('第 2 / 2 页')", timeout=15000)
        page.wait_for_timeout(400)
        result["second_page_cards"] = page.locator(".asset").count()
        result["second_page_pager"] = page.locator(".pager-info").inner_text()
        shot = OUT / "assets-page-2-1440.png"
        page.screenshot(path=str(shot), timeout=15000)

        # Enter with a route filter from the overview, then use the sidebar link
        # (no query) and prove the old platform filter is gone.
        page.goto(FRONT + "/#/assets?platform=bilibili", wait_until="networkidle")
        page.wait_for_timeout(500)
        result["filtered_cards"] = page.locator(".asset").count()
        result["filtered_header"] = page.locator(".ui-head .sub").inner_text()
        page.locator(".ui-side").get_by_role("link", name="素材库", exact=True).click(timeout=15000)
        page.wait_for_url("**/#/assets", timeout=15000)
        page.wait_for_timeout(700)
        result["after_nav_cards"] = page.locator(".asset").count()
        result["after_nav_header"] = page.locator(".ui-head .sub").inner_text()
        result["platform_select_value"] = page.locator(".ui-filters .el-select").first.locator("input").input_value()
        result["all_clear"] = (
            result["after_nav_cards"] == 60
            and "共 70 条" in result["after_nav_header"]
            and result["platform_select_value"] in ("", "平台")
        )
        shot2 = OUT / "assets-all-1440.png"
        page.screenshot(path=str(shot2), timeout=15000)

        image = Image.open(shot2).convert("RGB")
        stats = ImageStat.Stat(image)
        result.update(
            {
                "screenshot": str(shot2),
                "screenshot_nonblank": list(image.size) == [1440, 900] and sum(stats.stddev) > 10,
                "scroll_width": page.evaluate("document.documentElement.scrollWidth"),
                "viewport_width": page.evaluate("window.innerWidth"),
                "console_errors": errors,
                "page_errors": page_errors,
                "api_5xx": five_xx,
            }
        )
        result["passed"] = (
            "共 70 条" in result["header_text"]
            and result["first_page_cards"] == 60
            and result["second_page_cards"] == 10
            and "第 2 / 2 页" in result["second_page_pager"]
            and result["filtered_cards"] == 0
            and result["all_clear"]
            and result["screenshot_nonblank"]
            and result["scroll_width"] <= result["viewport_width"]
            and not errors
            and not page_errors
            and not five_xx
        )
        browser.close()

    (OUT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), "utf8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
