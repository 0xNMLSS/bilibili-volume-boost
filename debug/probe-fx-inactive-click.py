"""Does [data-action=audio].click() work when menu lacks bpx-player-active?"""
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
        page.wait_for_timeout(2000)

        area = page.locator(".bpx-player-video-area").first
        box = area.bounding_box()
        assert box

        # 1) Synthetic menu (inactive) + element.click()
        r1 = page.evaluate(
            """() => {
              const area = document.querySelector('.bpx-player-video-area');
              const r = area.getBoundingClientRect();
              const x = r.left + r.width/2, y = r.top + r.height/2;
              const fire = (type, button) => area.dispatchEvent(new MouseEvent(type, {
                bubbles:true, cancelable:true, clientX:x, clientY:y, button, buttons: button===2?2:0, view:window
              }));
              fire('mousedown', 2); fire('contextmenu', 2); fire('mouseup', 2);
              const ul = document.querySelector('.bpx-player-contextmenu');
              const item = document.querySelector('[data-action="audio"]');
              const before = {
                active: ul && ul.classList.contains('bpx-player-active'),
                visible: item && !!(item.offsetWidth || item.offsetHeight),
              };
              item && item.click();
              return new Promise((resolve) => setTimeout(() => {
                resolve({
                  before,
                  panel: !!document.querySelector('.bl-audio-panel'),
                  gain: !!document.querySelector('.bl-audio-panel-left-gain-center'),
                  display: document.querySelector('.bl-audio-panel') && getComputedStyle(document.querySelector('.bl-audio-panel')).display,
                });
              }, 600));
            }"""
        )
        print("INACTIVE_CLICK", r1)

        # 2) Force-add active class then click
        page.evaluate("() => document.querySelector('.bl-audio-panel-close')?.click()")
        page.wait_for_timeout(300)
        r2 = page.evaluate(
            """() => {
              const area = document.querySelector('.bpx-player-video-area');
              const r = area.getBoundingClientRect();
              const x = r.left + r.width/2, y = r.top + r.height/2;
              area.dispatchEvent(new MouseEvent('contextmenu', {
                bubbles:true, cancelable:true, clientX:x, clientY:y, button:2, buttons:2, view:window
              }));
              const ul = document.querySelector('.bpx-player-contextmenu');
              ul && ul.classList.add('bpx-player-active');
              const item = document.querySelector('[data-action="audio"]');
              item && item.click();
              return new Promise((resolve) => setTimeout(() => {
                resolve({
                  active: ul && ul.classList.contains('bpx-player-active'),
                  panel: !!document.querySelector('.bl-audio-panel'),
                  gain: !!document.querySelector('.bl-audio-panel-left-gain-center'),
                });
              }, 600));
            }"""
        )
        print("FORCE_ACTIVE_CLICK", r2)

        # 3) Trusted right-click + JS click (not playwright click)
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(400)
        r3 = page.evaluate(
            """() => {
              const ul = document.querySelector('.bpx-player-contextmenu');
              const item = document.querySelector('[data-action="audio"]');
              const before = {
                active: ul && ul.classList.contains('bpx-player-active'),
                visible: item && !!(item.offsetParent),
              };
              item && item.click();
              return new Promise((resolve) => setTimeout(() => {
                resolve({
                  before,
                  panel: !!document.querySelector('.bl-audio-panel'),
                  gain: !!document.querySelector('.bl-audio-panel-left-gain-center'),
                });
              }, 600));
            }"""
        )
        print("TRUSTED_MENU_JS_CLICK", r3)

        # 4) Trusted right-click + playwright click
        page.evaluate("() => document.querySelector('.bl-audio-panel-close')?.click()")
        page.wait_for_timeout(200)
        page.mouse.click(box["x"] + 10, box["y"] + 10)
        page.wait_for_timeout(200)
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(400)
        page.locator(".bpx-player-contextmenu.bpx-player-active [data-action='audio']").click(timeout=5000)
        page.wait_for_timeout(600)
        r4 = page.evaluate(
            "() => ({ panel: !!document.querySelector('.bl-audio-panel'), gain: !!document.querySelector('.bl-audio-panel-left-gain-center') })"
        )
        print("TRUSTED_MENU_PW_CLICK", r4)

        # 5) From gesture: trusted-like — can we call player internal?
        # Inspect contextmenu handler: force active + dispatch click event with more detail
        page.evaluate("() => document.querySelector('.bl-audio-panel-close')?.click()")
        page.wait_for_timeout(200)
        page.evaluate(
            """() => {
              window.__g = {};
              document.addEventListener('pointerup', () => {
                const area = document.querySelector('.bpx-player-video-area');
                const r = area.getBoundingClientRect();
                const x = r.left + r.width/2, y = r.top + r.height/2;
                // Try to open menu the way player expects
                area.dispatchEvent(new MouseEvent('contextmenu', {
                  bubbles:true, cancelable:true, clientX:x, clientY:y, button:2, buttons:2, view:window
                }));
                const ul = document.querySelector('.bpx-player-contextmenu');
                if (ul) {
                  ul.classList.add('bpx-player-active');
                  ul.style.display = 'block';
                  ul.style.visibility = 'visible';
                  ul.style.pointerEvents = 'auto';
                }
                const item = document.querySelector('[data-action="audio"]');
                if (item) {
                  const opts = { bubbles:true, cancelable:true, view:window, clientX:x, clientY:y, button:0, buttons:1 };
                  item.dispatchEvent(new MouseEvent('mousedown', opts));
                  item.dispatchEvent(new MouseEvent('mouseup', { ...opts, buttons:0 }));
                  item.dispatchEvent(new MouseEvent('click', { ...opts, buttons:0 }));
                  item.click();
                }
                setTimeout(() => {
                  window.__g = {
                    active: ul && ul.classList.contains('bpx-player-active'),
                    panel: !!document.querySelector('.bl-audio-panel'),
                    gain: !!document.querySelector('.bl-audio-panel-left-gain-center'),
                  };
                }, 600);
              }, { once:true, capture:true });
            }"""
        )
        page.mouse.click(box["x"] + 40, box["y"] + 40)
        page.wait_for_timeout(900)
        print("GESTURE_FORCE_ACTIVE", page.evaluate("() => window.__g"))

        (OUT / "fx-inactive-click.json").write_text(
            json.dumps(
                {"r1": r1, "r2": r2, "r3": r3, "r4": r4, "g": page.evaluate("() => window.__g")},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        browser.close()


if __name__ == "__main__":
    main()
