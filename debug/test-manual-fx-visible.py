"""Trusted menu open of FX must stay visible (not re-hidden by script)."""
from __future__ import annotations

from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
body = (ROOT / "bilibili_volume_boost.user.js").read_text(encoding="utf-8").split(
    "// ==/UserScript==", 1
)[1].strip()


def main() -> int:
    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--autoplay-policy=no-user-gesture-required"],
        )
        ctx = browser.new_context(locale="zh-CN", viewport={"width": 1400, "height": 900})
        ctx.add_init_script(
            "window.__BILI_VOL_BOOST_E2E__=true;"
            "try{localStorage.setItem('bili-vol-boost:debug','1');}catch(e){}"
        )
        ctx.add_init_script(body)
        page = ctx.new_page()
        page.goto(
            "https://www.bilibili.com/video/BV1xx411c7mD/",
            wait_until="domcontentloaded",
            timeout=90_000,
        )
        page.wait_for_selector("video", state="attached", timeout=90_000)
        page.locator("video").first.click(force=True)
        page.wait_for_timeout(1500)

        area = page.locator(".bpx-player-video-area").first
        box = area.bounding_box()
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(400)
        page.locator(".bpx-player-contextmenu.bpx-player-active [data-action='audio']").click()
        page.wait_for_timeout(900)

        info = page.evaluate(
            """() => {
              const panel = document.querySelector('.bl-audio-panel');
              if (!panel) return { ok: false, reason: 'no panel' };
              const cs = getComputedStyle(panel);
              return {
                ok: true,
                display: cs.display,
                opacity: cs.opacity,
                hiddenClass: panel.classList.contains('bili-vol-boost-fx-hidden'),
                gain: !!document.querySelector('.bl-audio-panel-left-gain-center'),
              };
            }"""
        )
        print(info)
        browser.close()
        if (
            not info.get("ok")
            or info.get("display") == "none"
            or float(info.get("opacity") or 0) < 0.5
            or info.get("hiddenClass")
        ):
            print("FAIL manual panel not visible")
            return 1
        print("=== MANUAL FX VISIBLE OK ===")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
