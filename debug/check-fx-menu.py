"""Check whether 视频音效调节 panel opens with/without eager MediaElementSource."""
from __future__ import annotations

from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
body = (ROOT / "bilibili_volume_boost.user.js").read_text(encoding="utf-8").split(
    "// ==/UserScript==", 1
)[1].strip()


def run(label: str, force_boost: bool) -> dict:
    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--autoplay-policy=no-user-gesture-required"],
        )
        ctx = browser.new_context(locale="zh-CN", viewport={"width": 1400, "height": 900})
        ctx.add_init_script("window.__BILI_VOL_BOOST_E2E__=true")
        ctx.add_init_script(body)
        page = ctx.new_page()
        page.goto(
            "https://www.bilibili.com/video/BV1xx411c7mD/",
            wait_until="domcontentloaded",
            timeout=90_000,
        )
        page.evaluate(
            "(s)=>{window.__BILI_VOL_BOOST_E2E__=true;if(!window.__biliVolBoost)(0,eval)(s);}",
            body,
        )
        page.wait_for_selector("video", state="attached", timeout=90_000)
        page.wait_for_selector(".bpx-player-ctrl-volume", timeout=60_000)
        page.locator("video").first.click(force=True)
        page.wait_for_timeout(800)
        if force_boost:
            page.evaluate("() => window.__biliVolBoost && window.__biliVolBoost.setBoost(2)")
            page.wait_for_timeout(300)

        graph = page.evaluate(
            """() => {
              const v = document.querySelector('video');
              const b = window.__biliVolBoost;
              return {
                hasGraph: !!(b && v && b.graphs && b.graphs.get(v)),
                gain: b ? b.loadGain() : null,
              };
            }"""
        )

        area = page.locator(".bpx-player-video-area, .bpx-player-container").first
        box = area.bounding_box()
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(500)

        # click 视频音效调节
        item = page.get_by_text("视频音效调节", exact=True)
        opened = False
        err = None
        try:
            item.click(timeout=5000)
            page.wait_for_timeout(1000)
            opened = page.evaluate(
                """() => {
                  const texts = [...document.querySelectorAll('*')]
                    .filter(e => e.childElementCount === 0)
                    .map(e => (e.textContent || '').trim());
                  return texts.some(t => t.includes('音量增强') || t.includes('3D环绕') || t.includes('+12dp') || t.includes('+12dB') || t.includes('-12'));
                }"""
            )
        except Exception as e:
            err = str(e)

        browser.close()
        return {"label": label, "graph": graph, "fxPanelOpened": opened, "err": err}


def main() -> None:
    # After fix: default should not create graph
    print(run("default", force_boost=False))
    print(run("after boost", force_boost=True))


if __name__ == "__main__":
    main()
