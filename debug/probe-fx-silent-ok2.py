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
        window.__bvbMenuHandler = { fn: listener, target: this };
      }
    } catch (e) {}
  }
  return orig.call(this, type, listener, options);
};
"""

def run_case(page, box, name, js_body):
    page.evaluate("() => document.querySelector('.bl-audio-panel-close')?.click()")
    page.wait_for_timeout(250)
    page.evaluate(f"""() => {{
      window.__r = null;
      document.addEventListener('pointerup', () => {{
        {js_body}
        setTimeout(() => {{
          const panel = document.querySelector('.bl-audio-panel');
          window.__r = {{
            name: '{name}',
            item: !!document.querySelector('[data-action="audio"]'),
            panel: !!panel,
            display: panel && getComputedStyle(panel).display,
            gain: !!document.querySelector('.bl-audio-panel-left-gain-center'),
            tip: document.querySelector('.bl-audio-panel-left-gain-center .bui-thumb-tooltip')?.textContent,
          }};
        }}, 800);
      }}, {{ once:true, capture:true }});
    }}""")
    page.mouse.click(box["x"] + 40, box["y"] + 40)
    page.wait_for_timeout(1200)
    return page.evaluate("() => window.__r")

def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True, args=["--autoplay-policy=no-user-gesture-required"])
        ctx = browser.new_context(locale="zh-CN", viewport={"width": 1400, "height": 900})
        ctx.add_init_script(INIT)
        page = ctx.new_page()
        page.goto("https://www.bilibili.com/video/BV1xx411c7mD/", wait_until="domcontentloaded", timeout=90000)
        page.wait_for_selector("video", state="attached", timeout=90000)
        page.locator("video").first.click(force=True)
        page.wait_for_timeout(2500)
        print("handler", page.evaluate("() => !!window.__bvbMenuHandler"))
        box = page.locator(".bpx-player-video-area").first.bounding_box()

        a = run_case(page, box, "handler", """
          const area = document.querySelector('.bpx-player-video-area');
          const r = area.getBoundingClientRect();
          const x = r.left + r.width/2, y = r.top + r.height/2;
          area.dispatchEvent(new MouseEvent('contextmenu', { bubbles:true, cancelable:true, clientX:x, clientY:y, button:2, buttons:2, view:window }));
          const item = document.querySelector('[data-action="audio"]');
          const ul = document.querySelector('.bpx-player-contextmenu');
          const h = window.__bvbMenuHandler;
          if (h && item) {
            const ev = new MouseEvent('mousedown', { bubbles:true, cancelable:true, button:0, buttons:1, view:window });
            Object.defineProperty(ev, 'target', { get() { return item; } });
            Object.defineProperty(ev, 'srcElement', { get() { return item; } });
            h.fn.call(ul || h.target, ev);
          }
        """)
        print("A", a)

        b = run_case(page, box, "dispatch", """
          const area = document.querySelector('.bpx-player-video-area');
          const r = area.getBoundingClientRect();
          const x = r.left + r.width/2, y = r.top + r.height/2;
          area.dispatchEvent(new MouseEvent('contextmenu', { bubbles:true, cancelable:true, clientX:x, clientY:y, button:2, buttons:2, view:window }));
          const item = document.querySelector('[data-action="audio"]');
          item && item.dispatchEvent(new MouseEvent('mousedown', { bubbles:true, cancelable:true, button:0, buttons:1, view:window }));
        """)
        print("B", b)

        c = run_case(page, box, "hide_set", """
          const area = document.querySelector('.bpx-player-video-area');
          const r = area.getBoundingClientRect();
          const x = r.left + r.width/2, y = r.top + r.height/2;
          area.dispatchEvent(new MouseEvent('contextmenu', { bubbles:true, cancelable:true, clientX:x, clientY:y, button:2, buttons:2, view:window }));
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
            if (panel) panel.style.cssText = 'display:block;opacity:0;pointer-events:none;position:fixed;left:8px;top:8px;z-index:-1;';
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
            window.__tip = root && root.querySelector('.bui-thumb-tooltip')?.textContent;
            window.__tw = tr && tr.width;
          }, 500);
        """)
        # tip stored separately due to nested timeout
        page.wait_for_timeout(400)
        c2 = page.evaluate("() => ({ tip: window.__tip, tw: window.__tw, ...window.__r })")
        print("C", c2)
        (OUT / "fx-silent-ok.json").write_text(json.dumps({"a": a, "b": b, "c": c2}, ensure_ascii=False, indent=2), encoding="utf-8")
        browser.close()

if __name__ == "__main__":
    main()
