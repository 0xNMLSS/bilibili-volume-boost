"""Can first volume gesture silent-open without any prior trusted right-click?"""
from __future__ import annotations

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "debug"
INIT = r"""
const orig = EventTarget.prototype.addEventListener;
EventTarget.prototype.addEventListener = function(type, listener, options) {
  if (typeof listener === 'function' && type === 'mousedown') {
    try {
      const src = Function.prototype.toString.call(listener);
      if (src.indexOf('outList') !== -1 || src.indexOf('menuList') !== -1) {
        window.__bvbMenuHandler = { fn: listener, target: this };
      }
    } catch (e) {}
  }
  return orig.call(this, type, listener, options);
};
"""


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--autoplay-policy=no-user-gesture-required"],
        )
        ctx = browser.new_context(locale="zh-CN", viewport={"width": 1400, "height": 900})
        ctx.add_init_script(INIT)
        page = ctx.new_page()
        page.goto(
            "https://www.bilibili.com/video/BV1xx411c7mD/",
            wait_until="domcontentloaded",
            timeout=90_000,
        )
        page.wait_for_selector("video", state="attached", timeout=90_000)
        page.locator("video").first.click(force=True)
        page.wait_for_timeout(2500)

        before = page.evaluate(
            """() => {
              const ul = document.querySelector('.bpx-player-contextmenu');
              return {
                handler: !!window.__bvbMenuHandler,
                ul: !!ul,
                ulHtml: ul && ul.innerHTML.slice(0, 300),
                items: [...document.querySelectorAll('[data-action]')].map((e) => e.getAttribute('data-action')),
              };
            }"""
        )
        print("BEFORE", before)

        page.evaluate(
            """() => {
              window.__v = null;
              const btn = document.querySelector('.bpx-player-ctrl-volume');
              btn.addEventListener('pointerdown', () => {
                const area = document.querySelector('.bpx-player-video-area');
                const r = area.getBoundingClientRect();
                const x = r.left + r.width/2, y = r.top + r.height/2;
                area.dispatchEvent(new MouseEvent('mousedown', {
                  bubbles:true, cancelable:true, clientX:x, clientY:y, button:2, buttons:2, view:window
                }));
                area.dispatchEvent(new MouseEvent('contextmenu', {
                  bubbles:true, cancelable:true, clientX:x, clientY:y, button:2, buttons:2, view:window
                }));
                area.dispatchEvent(new MouseEvent('mouseup', {
                  bubbles:true, cancelable:true, clientX:x, clientY:y, button:2, buttons:0, view:window
                }));
                const ul = document.querySelector('.bpx-player-contextmenu');
                const item = document.querySelector('[data-action="audio"]');
                const h = window.__bvbMenuHandler;
                let called = false;
                if (h && item) {
                  const ev = new MouseEvent('mousedown', { bubbles:true, cancelable:true, button:0, buttons:1, view:window });
                  Object.defineProperty(ev, 'target', { get() { return item; } });
                  Object.defineProperty(ev, 'srcElement', { get() { return item; } });
                  h.fn.call(ul || h.target, ev);
                  called = true;
                }
                window.__vMid = {
                  ulHtml: ul && ul.innerHTML.slice(0, 400),
                  items: [...document.querySelectorAll('[data-action]')].map((e) => e.getAttribute('data-action')),
                  item: !!item,
                  active: ul && ul.classList.contains('bpx-player-active'),
                  called,
                };
                setTimeout(() => {
                  window.__v = {
                    ...window.__vMid,
                    panel: !!document.querySelector('.bl-audio-panel'),
                    display: document.querySelector('.bl-audio-panel') && getComputedStyle(document.querySelector('.bl-audio-panel')).display,
                    gain: !!document.querySelector('.bl-audio-panel-left-gain-center'),
                  };
                }, 800);
              }, { once:true, capture:true });
            }"""
        )
        btn = page.locator(".bpx-player-ctrl-volume").first
        bb = btn.bounding_box()
        page.mouse.move(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2)
        page.mouse.down()
        page.wait_for_timeout(1100)
        page.mouse.up()
        print("FIRST_GESTURE", json.dumps(page.evaluate("() => window.__v"), ensure_ascii=False, indent=2))

        (OUT / "fx-first-gesture.json").write_text(
            json.dumps(
                {"before": before, "v": page.evaluate("() => window.__v")},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        browser.close()


if __name__ == "__main__":
    main()
