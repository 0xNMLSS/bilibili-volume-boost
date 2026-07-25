"""Why contextmenu sometimes yields no menu; compare trusted vs synthetic."""
from __future__ import annotations

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "debug"


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--autoplay-policy=no-user-gesture-required"],
        )
        ctx = browser.new_context(locale="zh-CN", viewport={"width": 1400, "height": 900})
        page = ctx.new_page()
        page.goto(
            "https://www.bilibili.com/video/BV1xx411c7mD/",
            wait_until="domcontentloaded",
            timeout=90_000,
        )
        page.wait_for_selector("video", state="attached", timeout=90_000)
        page.locator("video").first.click(force=True)
        page.wait_for_timeout(2500)

        area = page.locator(".bpx-player-video-area").first
        box = area.bounding_box()
        assert box
        print("area", box)

        # Trusted right-click
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(500)
        trusted = page.evaluate(
            """() => {
              const ul = document.querySelector('.bpx-player-contextmenu');
              const item = document.querySelector('[data-action="audio"]');
              return {
                ul: !!ul,
                ulClass: ul && ul.className,
                item: !!item,
                allActions: [...document.querySelectorAll('[data-action]')].map((e) => e.getAttribute('data-action')),
              };
            }"""
        )
        print("TRUSTED", trusted)

        # dismiss by left click
        page.mouse.click(box["x"] + 10, box["y"] + 10)
        page.wait_for_timeout(300)

        # Synthetic only contextmenu
        syn = page.evaluate(
            """() => {
              const area = document.querySelector('.bpx-player-video-area');
              const r = area.getBoundingClientRect();
              const x = r.left + r.width/2, y = r.top + r.height/2;
              const fire = (type, button) => area.dispatchEvent(new MouseEvent(type, {
                bubbles:true, cancelable:true, clientX:x, clientY:y, button, buttons: button===2?2:0, view:window
              }));
              fire('mousedown', 2);
              fire('contextmenu', 2);
              fire('mouseup', 2);
              const ul = document.querySelector('.bpx-player-contextmenu');
              return {
                ul: !!ul,
                active: ul && ul.classList.contains('bpx-player-active'),
                item: !!document.querySelector('[data-action="audio"]'),
                html: ul && ul.outerHTML.slice(0, 300),
              };
            }"""
        )
        print("SYN_ALONE", syn)

        # Synthetic from inside trusted left-click handler
        page.evaluate(
            """() => {
              window.__s = null;
              document.addEventListener('pointerup', () => {
                const area = document.querySelector('.bpx-player-video-area');
                const r = area.getBoundingClientRect();
                const x = r.left + r.width/2, y = r.top + r.height/2;
                const fire = (type, button) => area.dispatchEvent(new MouseEvent(type, {
                  bubbles:true, cancelable:true, clientX:x, clientY:y, button, buttons: button===2?2:0, view:window
                }));
                fire('mousedown', 2);
                fire('contextmenu', 2);
                fire('mouseup', 2);
                const ul = document.querySelector('.bpx-player-contextmenu');
                window.__s = {
                  ul: !!ul,
                  active: ul && ul.classList.contains('bpx-player-active'),
                  item: !!document.querySelector('[data-action="audio"]'),
                  actions: [...document.querySelectorAll('[data-action]')].map((e) => e.getAttribute('data-action')),
                };
              }, { once:true, capture:true });
            }"""
        )
        page.mouse.click(box["x"] + 30, box["y"] + 30)
        page.wait_for_timeout(400)
        print("SYN_FROM_GESTURE", page.evaluate("() => window.__s"))

        # If trusted menu works, click audio and leave panel; then test revive
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(300)
        page.locator('[data-action="audio"]').first.click(timeout=5000)
        page.wait_for_timeout(600)
        print(
            "AFTER_TRUSTED_OPEN",
            page.evaluate(
                "() => ({ gain: !!document.querySelector('.bl-audio-panel-left-gain-center'), display: document.querySelector('.bl-audio-panel') && getComputedStyle(document.querySelector('.bl-audio-panel')).display })"
            ),
        )

        (OUT / "fx-gesture-path2.json").write_text(
            json.dumps(
                {
                    "trusted": trusted,
                    "syn_alone": syn,
                    "syn_from_gesture": page.evaluate("() => window.__s"),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        browser.close()


if __name__ == "__main__":
    main()
