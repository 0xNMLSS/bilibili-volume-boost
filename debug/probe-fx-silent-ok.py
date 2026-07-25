"""Full silent open: gesture → contextmenu → call captured handler / item mousedown."""
from __future__ import annotations

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "debug"

INIT = r"""
window.__bvbMenuFns = [];
const orig = EventTarget.prototype.addEventListener;
EventTarget.prototype.addEventListener = function(type, listener, options) {
  if (typeof listener === 'function' && type === 'mousedown') {
    try {
      const src = Function.prototype.toString.call(listener);
      if (src.indexOf('outList') !== -1 || src.indexOf('menuList') !== -1) {
        window.__bvbMenuFns.push({ fn: listener, target: this });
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

        print("handler", page.evaluate("() => !!window.__bvbMenuHandler"))

        # A: only call handler (no prior trusted menu)
        a = page.evaluate(
            """() => new Promise((resolve) => {
              document.addEventListener('pointerup', () => {
                const area = document.querySelector('.bpx-player-video-area');
                const r = area.getBoundingClientRect();
                const x = r.left + r.width/2, y = r.top + r.height/2;
                area.dispatchEvent(new MouseEvent('contextmenu', {
                  bubbles:true, cancelable:true, clientX:x, clientY:y, button:2, buttons:2, view:window
                }));
                const item = document.querySelector('[data-action="audio"]');
                const h = window.__bvbMenuHandler;
                const ul = document.querySelector('.bpx-player-contextmenu');
                if (h && item) {
                  // refresh target to current ul if needed
                  const fn = h.fn;
                  const target = ul || h.target;
                  const ev = new MouseEvent('mousedown', { bubbles:true, cancelable:true, button:0, buttons:1, view:window });
                  Object.defineProperty(ev, 'target', { get() { return item; } });
                  Object.defineProperty(ev, 'srcElement', { get() { return item; } });
                  fn.call(target, ev);
                }
                setTimeout(() => {
                  resolve({
                    item: !!item,
                    panel: !!document.querySelector('.bl-audio-panel'),
                    display: document.querySelector('.bl-audio-panel') && getComputedStyle(document.querySelector('.bl-audio-panel')).display,
                    gain: !!document.querySelector('.bl-audio-panel-left-gain-center'),
                  });
                }, 800);
              }, { once:true, capture:true });
            })"""
        )
        # trigger
        area = page.locator(".bpx-player-video-area").first
        box = area.bounding_box()
        page.mouse.click(box["x"] + 40, box["y"] + 40)
        page.wait_for_timeout(1200)
        # The promise was created but we need to get result - fix by storing on window
        # Re-do properly:
        page.evaluate("() => { window.__a = null; }")
        page.evaluate(
            """() => {
              document.addEventListener('pointerup', () => {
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
                  Object.defineProperty(ev, 'srcElement', { get() { return item; } });
                  h.fn.call(ul || h.target, ev);
                }
                setTimeout(() => {
                  const panel = document.querySelector('.bl-audio-panel');
                  window.__a = {
                    item: !!item,
                    panel: !!panel,
                    display: panel && getComputedStyle(panel).display,
                    gain: !!document.querySelector('.bl-audio-panel-left-gain-center'),
                  };
                }, 800);
              }, { once:true, capture:true });
            }"""
        )
        page.mouse.click(box["x"] + 50, box["y"] + 50)
        page.wait_for_timeout(1200)
        print("A_handler_only", page.evaluate("() => window.__a"))

        # Close
        page.evaluate("() => document.querySelector('.bl-audio-panel-close')?.click()")
        page.wait_for_timeout(400)

        # B: only item.dispatchEvent mousedown (bubble)
        page.evaluate(
            """() => {
              window.__b = null;
              document.addEventListener('pointerup', () => {
                const area = document.querySelector('.bpx-player-video-area');
                const r = area.getBoundingClientRect();
                const x = r.left + r.width/2, y = r.top + r.height/2;
                area.dispatchEvent(new MouseEvent('contextmenu', {
                  bubbles:true, cancelable:true, clientX:x, clientY:y, button:2, buttons:2, view:window
                }));
                const item = document.querySelector('[data-action="audio"]');
                item && item.dispatchEvent(new MouseEvent('mousedown', {
                  bubbles:true, cancelable:true, button:0, buttons:1, view:window
                }));
                setTimeout(() => {
                  const panel = document.querySelector('.bl-audio-panel');
                  window.__b = {
                    item: !!item,
                    panel: !!panel,
                    display: panel && getComputedStyle(panel).display,
                    gain: !!document.querySelector('.bl-audio-panel-left-gain-center'),
                  };
                }, 800);
              }, { once:true, capture:true });
            }"""
        )
        page.mouse.click(box["x"] + 60, box["y"] + 60)
        page.wait_for_timeout(1200)
        print("B_dispatch_only", page.evaluate("() => window.__b"))

        # C: hide + set gain after A-style open
        page.evaluate("() => document.querySelector('.bl-audio-panel-close')?.click()")
        page.wait_for_timeout(300)
        page.evaluate(
            """() => {
              window.__c = null;
              document.addEventListener('pointerup', () => {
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
                  const panel = document.querySelector('.bl-audio-panel');
                  if (panel) {
                    panel.style.cssText = 'display:block;opacity:0;pointer-events:none;position:fixed;left:8px;top:8px;z-index:-1;';
                  }
                  const root = document.querySelector('.bl-audio-panel-left-gain-center');
                  const track = root && (root.querySelector('.bui-track') || root);
                  const tr = track && track.getBoundingClientRect();
                  if (tr && tr.width >= 2) {
                    const ratio = (6+12)/24;
                    const cx = tr.left + tr.width * ratio, cy = tr.top + tr.height/2;
                    const opts = { bubbles:true, cancelable:true, composed:true, clientX:cx, clientY:cy, pointerId:1, pointerType:'mouse', buttons:1, view:window };
                    track.dispatchEvent(new PointerEvent('pointerdown', opts));
                    track.dispatchEvent(new MouseEvent('mousedown', opts));
                    track.dispatchEvent(new PointerEvent('pointerup', { ...opts, buttons:0 }));
                    track.dispatchEvent(new MouseEvent('mouseup', { ...opts, buttons:0 }));
                  }
                  window.__c = {
                    panel: !!panel,
                    track: tr && { w: tr.width, h: tr.height },
                    tip: root && root.querySelector('.bui-thumb-tooltip')?.textContent,
                  };
                }, 700);
              }, { once:true, capture:true });
            }"""
        )
        page.mouse.click(box["x"] + 70, box["y"] + 70)
        page.wait_for_timeout(1200)
        print("C_hide_set", page.evaluate("() => window.__c"))

        (OUT / "fx-silent-ok.json").write_text(
            json.dumps(
                {
                    "a": page.evaluate("() => window.__a"),
                    "b": page.evaluate("() => window.__b"),
                    "c": page.evaluate("() => window.__c"),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        browser.close()


if __name__ == "__main__":
    main()
