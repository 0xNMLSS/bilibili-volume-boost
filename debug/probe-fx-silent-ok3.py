"""Isolate: synthetic contextmenu + handler call, with/without prior trusted menu."""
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


def open_via_handler(page) -> dict:
    return page.evaluate(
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
          const item = document.querySelector('[data-action="audio"]');
          const ul = document.querySelector('.bpx-player-contextmenu');
          const h = window.__bvbMenuHandler;
          let called = false;
          if (h && item) {
            const ev = new MouseEvent('mousedown', { bubbles:true, cancelable:true, button:0, buttons:1, view:window });
            Object.defineProperty(ev, 'target', { get() { return item; } });
            Object.defineProperty(ev, 'srcElement', { get() { return item; } });
            h.fn.call(ul || h.target, ev);
            called = true;
          }
          return new Promise((resolve) => setTimeout(() => {
            const panel = document.querySelector('.bl-audio-panel');
            resolve({
              handler: !!h,
              item: !!item,
              ul: !!ul,
              active: ul && ul.classList.contains('bpx-player-active'),
              called,
              panel: !!panel,
              display: panel && getComputedStyle(panel).display,
              gain: !!document.querySelector('.bl-audio-panel-left-gain-center'),
            });
          }, 800));
        }"""
    )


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
        print("handler", page.evaluate("() => !!window.__bvbMenuHandler"))

        # 1) pure synthetic, no trusted menu first
        r1 = open_via_handler(page)
        print("SYN_ONLY", r1)

        page.evaluate("() => document.querySelector('.bl-audio-panel-close')?.click()")
        page.wait_for_timeout(300)

        # 2) trusted menu once, close panel, then synthetic+handler
        area = page.locator(".bpx-player-video-area").first
        box = area.bounding_box()
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(400)
        page.locator(".bpx-player-contextmenu.bpx-player-active [data-action='audio']").click()
        page.wait_for_timeout(500)
        page.evaluate("() => document.querySelector('.bl-audio-panel-close')?.click()")
        page.wait_for_timeout(300)
        # dismiss menu
        page.mouse.click(box["x"] + 10, box["y"] + 10)
        page.wait_for_timeout(200)

        r2 = open_via_handler(page)
        print("AFTER_TRUSTED_ONCE", r2)

        # 3) from volume pointerdown gesture
        page.evaluate("() => document.querySelector('.bl-audio-panel-close')?.click()")
        page.wait_for_timeout(200)
        page.evaluate(
            """() => {
              window.__v = null;
              const btn = document.querySelector('.bpx-player-ctrl-volume');
              btn.addEventListener('pointerdown', () => {
                const area = document.querySelector('.bpx-player-video-area');
                const r = area.getBoundingClientRect();
                const x = r.left + r.width/2, y = r.top + r.height/2;
                area.dispatchEvent(new MouseEvent('contextmenu', {
                  bubbles:true, cancelable:true, clientX:x, clientY:y, button:2, buttons:2, view:window
                }));
                const item = document.querySelector('[data-action="audio"]');
                const ul = document.querySelector('.bpx-player-contextmenu');
                const h = window.__bvbMenuHandler;
                if (h && item) {
                  const ev = new MouseEvent('mousedown', { bubbles:true, cancelable:true, button:0, buttons:1, view:window });
                  Object.defineProperty(ev, 'target', { get() { return item; } });
                  h.fn.call(ul || h.target, ev);
                }
                setTimeout(() => {
                  window.__v = {
                    item: !!item,
                    panel: !!document.querySelector('.bl-audio-panel'),
                    display: document.querySelector('.bl-audio-panel') && getComputedStyle(document.querySelector('.bl-audio-panel')).display,
                  };
                }, 800);
              }, { once:true, capture:true });
            }"""
        )
        btn = page.locator(".bpx-player-ctrl-volume").first
        bb = btn.bounding_box()
        page.mouse.move(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2)
        page.mouse.down()
        page.wait_for_timeout(1000)
        page.mouse.up()
        print("VOLUME_GESTURE", page.evaluate("() => window.__v"))

        (OUT / "fx-silent-ok3.json").write_text(
            json.dumps(
                {
                    "r1": r1,
                    "r2": r2,
                    "v": page.evaluate("() => window.__v"),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        browser.close()


if __name__ == "__main__":
    main()
