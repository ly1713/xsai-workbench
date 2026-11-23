"""Verify lazy routes, on-demand vendors and a non-blank ECharts canvas."""

import json
import os
from pathlib import Path

from PIL import Image, ImageStat
from playwright.sync_api import sync_playwright


FRONT = os.environ["XSAI_FRONT_URL"]
OUT = Path("/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-19-bundle")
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
    requested: list[str] = []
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
        page.on("request", lambda r: requested.append(r.url))

        page.goto(FRONT + "/#/login", wait_until="networkidle")
        page.locator("input[type=password]").fill("accept1234")
        page.get_by_role("button", name="进入工作台").click(timeout=15000)
        page.wait_for_url("**/#/overview", timeout=15000)
        page.wait_for_timeout(1500)

        # The overview chart is a canvas; snapshot its pixels rather than the
        # whole page so a blank canvas cannot hide behind surrounding text.
        canvas = page.locator(".echart canvas").first
        box = canvas.bounding_box()
        result["canvas_count"] = page.locator(".echart canvas").count()
        result["canvas_box"] = {k: round(v) for k, v in box.items()} if box else None
        shot = OUT / "overview-chart-1440.png"
        page.screenshot(path=str(shot), timeout=15000)
        image = Image.open(shot).convert("RGB")
        crop = image.crop((int(box["x"]), int(box["y"]), int(box["x"] + box["width"]), int(box["y"] + box["height"])))
        stats = ImageStat.Stat(crop)
        result["canvas_stddev"] = [round(v, 2) for v in stats.stddev]
        result["canvas_nonblank"] = sum(stats.stddev) > 5

        page.goto(FRONT + "/#/design-preview", wait_until="networkidle")
        page.wait_for_timeout(1500)
        result["design_canvas_count"] = page.locator(".echart canvas").count()
        result["lazy_entry_loaded"] = any(".js" in u for u in requested)
        result["requested_js"] = sorted({u.rsplit("/", 1)[-1] for u in requested if u.endswith(".js")})[:20]
        result["charts_loaded"] = any("vendor-charts" in u or "echarts" in u for u in requested)
        result["element_loaded"] = any(".css" in u for u in requested)
        result["entry_size_kb"] = round(os.path.getsize(os.environ["XSAI_ENTRY"]) / 1024, 2)
        result["entry_under_budget"] = result["entry_size_kb"] < 100
        result.update(
            {
                "screenshot": str(shot),
                "console_errors": errors,
                "page_errors": page_errors,
            }
        )
        result["passed"] = (
            result["canvas_count"] >= 1
            and result["canvas_nonblank"]
            and result["design_canvas_count"] >= 1
            and result["charts_loaded"]
            and result["element_loaded"]
            and result["entry_under_budget"]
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
