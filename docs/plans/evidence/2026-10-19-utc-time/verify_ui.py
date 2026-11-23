"""Render naive UTC backend timestamps under Asia/Shanghai and assert 12:30."""

import json
import os
from pathlib import Path

from PIL import Image, ImageStat
from playwright.sync_api import sync_playwright


FRONT = os.environ["XSAI_FRONT_URL"]
OUT = Path("/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-19-utc-time")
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
    result: dict = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=str(CHROME),
            headless=True,
            args=["--disable-dev-shm-usage", "--disable-gpu", "--disable-background-timer-throttling"],
        )
        context = browser.new_context(viewport={"width": 1440, "height": 900}, timezone_id="Asia/Shanghai")
        page = context.new_page()
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))

        page.goto(FRONT + "/#/login", wait_until="networkidle")
        page.locator("input[type=password]").fill("accept1234")
        page.get_by_role("button", name="进入工作台").click(timeout=15000)
        page.wait_for_url("**/#/overview", timeout=15000)

        page.goto(FRONT + "/#/accounts", wait_until="networkidle")
        page.wait_for_selector(".acc-card, .ui-empty", timeout=15000)
        page.wait_for_timeout(500)
        accounts_text = page.locator("main").inner_text()
        result["accounts_has_1230"] = "12:30" in accounts_text
        result["accounts_has_0430"] = "04:30" in accounts_text
        result["timezone"] = page.evaluate("Intl.DateTimeFormat().resolvedOptions().timeZone")

        page.goto(FRONT + "/#/followed-creators", wait_until="networkidle")
        page.wait_for_timeout(700)
        creators_text = page.locator("main").inner_text()
        result["creators_has_1230"] = "12:30" in creators_text
        result["creators_has_0430"] = "04:30" in creators_text

        shot = OUT / "accounts-shanghai-1440.png"
        page.goto(FRONT + "/#/accounts", wait_until="networkidle")
        page.wait_for_timeout(500)
        page.screenshot(path=str(shot), timeout=15000)
        image = Image.open(shot).convert("RGB")
        stats = ImageStat.Stat(image)
        result.update(
            {
                "screenshot": str(shot),
                "screenshot_nonblank": list(image.size) == [1440, 900] and sum(stats.stddev) > 10,
                "console_errors": errors,
                "page_errors": page_errors,
            }
        )
        result["passed"] = (
            result["timezone"] == "Asia/Shanghai"
            and result["accounts_has_1230"]
            and not result["accounts_has_0430"]
            and result["creators_has_1230"]
            and not result["creators_has_0430"]
            and result["screenshot_nonblank"]
            and not errors
            and not page_errors
        )
        browser.close()

    (OUT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), "utf8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
