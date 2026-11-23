"""UI-04: settings must render exactly one comment-weight input and persist it."""

import json
import os
from pathlib import Path

from PIL import Image, ImageStat
from playwright.sync_api import sync_playwright


FRONT = os.environ["XSAI_FRONT_URL"]
API = os.environ["XSAI_API_URL"]
OUT = Path("/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-19-settings-weight")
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
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))

        token = page.request.post(
            API + "/api/auth/setup", data={"password": "accept1234"}
        ).json().get("token")
        page.add_init_script(
            f"localStorage.setItem('token', {json.dumps(token)});"
        )
        page.goto(FRONT + "/#/system", wait_until="domcontentloaded")
        page.wait_for_selector(".ui-tabs", timeout=20000)

        # Open the processing tab (second tab).
        page.locator(".ui-tab", has_text="视频理解").click(timeout=15000)
        page.wait_for_timeout(500)
        labels = page.get_by_text("评论权重 weight_comment", exact=True)
        result["weight_comment_label_count"] = labels.count()
        inputs = page.locator(".el-form-item", has_text="评论权重 weight_comment").locator("input")
        result["weight_comment_input_count"] = inputs.count()
        first = inputs.first.input_value()
        inputs.first.fill("2.5")
        inputs.first.blur()
        page.get_by_role("button", name="保存").first.click(timeout=15000)
        page.wait_for_timeout(800)

        saved = page.request.get(API + "/api/system/process-settings", headers={"Authorization": f"Bearer {token}"}).json()
        result["saved_weight_comment"] = saved.get("weight_comment")
        result["initial_value"] = first

        shot = OUT / "settings-weight-comment-1440.png"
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
            result["weight_comment_label_count"] == 1
            and result["weight_comment_input_count"] == 1
            and float(result["saved_weight_comment"]) == 2.5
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
