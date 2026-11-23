"""UI-07: a started probe whose poll expires must surface a timeout and recover."""
import json
import os
from pathlib import Path

from PIL import Image, ImageStat
from playwright.sync_api import sync_playwright

FRONT = os.environ["XSAI_FRONT_URL"]
OUT = Path("/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-19-probe-timeout")
CHROME = Path(os.environ.get("XSAI_CHROME", "/home/ztb/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome"))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    errors, page_errors = [], []
    result = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=str(CHROME), headless=True,
                                     args=["--disable-dev-shm-usage", "--disable-gpu"])
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.goto(FRONT + "/#/login", wait_until="networkidle")
        page.locator("input[type=password]").fill("accept1234")
        page.get_by_role("button", name="进入工作台").click(timeout=15000)
        page.wait_for_url("**/#/overview", timeout=15000)
        page.goto(FRONT + "/#/models", wait_until="domcontentloaded")
        row = page.locator("tr", has_text="卡住的检测模型")
        row.wait_for(timeout=20000)
        result["stuck_row_visible"] = row.count() > 0

        # Install the fake clock before starting a probe so the timer created by
        # probe() is captured; the component is already mounted at this point.
        page.clock.install()
        row.get_by_role("button", name="检测").click(timeout=15000)
        page.get_by_role("button", name="不含视频").click(timeout=15000)
        page.wait_for_timeout(800)  # let POST /probe and startProbePolling settle
        # Virtual time only moves the browser.  Age the server rows so the
        # 7-minute lease is genuinely expired when the client gives up.
        env = dict(os.environ)
        env["PLATFORM_DATABASE_URL"] = os.environ["XSAI_DB_URL"]
        env["PLATFORM_DATA_DIR"] = os.environ["XSAI_DATA_DIR"]
        env["PLATFORM_CREDENTIAL_ENC_KEY"] = os.environ["XSAI_ENC_KEY"]
        import subprocess
        subprocess.run(
            ["python", str(OUT / "age_probe.py")],
            env=env,
            check=True,
            cwd=os.environ["XSAI_PLATFORM"],
        )

        toast_text = ""
        for _ in range(145):
            page.clock.run_for(3000)
            page.wait_for_timeout(20)
            messages = page.locator(".el-message")
            if messages.count():
                toast_text = messages.last.inner_text()
                break
        result["toast"] = toast_text
        result["has_timeout_toast"] = "超时" in toast_text
        result["probe_button_enabled"] = row.get_by_role("button", name="检测").is_enabled()
        result["row_status_text"] = row.inner_text()

        shot = OUT / "model-probe-timeout-1440.png"
        page.screenshot(path=str(shot), timeout=15000)
        image = Image.open(shot).convert("RGB")
        stats = ImageStat.Stat(image)
        result.update({
            "screenshot": str(shot),
            "screenshot_nonblank": list(image.size) == [1440, 900] and sum(stats.stddev) > 10,
            "console_errors": errors,
            "page_errors": page_errors,
        })
        result["passed"] = (
            result["stuck_row_visible"] and result["has_timeout_toast"]
            and result["probe_button_enabled"] and result["screenshot_nonblank"]
            and not errors and not page_errors
        )
        browser.close()
    (OUT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), "utf8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
