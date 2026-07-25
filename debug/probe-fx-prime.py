"""Does one trusted right-click (without choosing audio) prime silent open?"""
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


def silent_open(page) -> dict:
    return page.evaluate(
        """() => {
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
          return new Promise((resolve) => setTimeout(() => {
            const panel = document.querySelector('.bl-audio-panel');
            resolve({
              item: !!item,
              items: [...document.querySelectorAll('.bpx-player-contextmenu [data-action]')].map((e) => e.dataset.action),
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

        # Trusted right-click only (dismiss without choosing audio)
        area = page.locator(".bpx-player-video-area").first
        box = area.bounding_box()
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(400)
        primed = page.evaluate(
            """() => ({
              items: [...document.querySelectorAll('.bpx-player-contextmenu [data-action]')].map((e) => e.dataset.action),
              html: document.querySelector('.bpx-player-contextmenu')?.innerHTML.slice(0, 200),
            })"""
        )
        print("PRIMED_MENU", primed)
        # dismiss with left click
        page.mouse.click(box["x"] + 10, box["y"] + 10)
        page.wait_for_timeout(300)

        # After dismiss, are items still in DOM?
        after_dismiss = page.evaluate(
            """() => ({
              items: [...document.querySelectorAll('.bpx-player-contextmenu [data-action]')].map((e) => e.dataset.action),
              ulHtml: document.querySelector('.bpx-player-contextmenu')?.innerHTML.slice(0, 200),
            })"""
        )
        print("AFTER_DISMISS", after_dismiss)

        r = silent_open(page)
        print("SILENT_AFTER_PRIME", r)

        # Auto-hijack on contextmenu: trusted right-click → immediately invoke audio via handler
        page.evaluate("() => document.querySelector('.bl-audio-panel-close')?.click()")
        page.wait_for_timeout(200)
        # Clear menu items? hard. Reload page instead for clean hijack test - new page
        browser.close()

    # Fresh page: hijack first trusted contextmenu
    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--autoplay-policy=no-user-gesture-required"],
        )
        ctx = browser.new_context(locale="zh-CN", viewport={"width": 1400, "height": 900})
        ctx.add_init_script(INIT)
        ctx.add_init_script(
            r"""
            document.addEventListener('contextmenu', () => {
              if (window.__bvbHijacked) return;
              setTimeout(() => {
                const item = document.querySelector('[data-action="audio"]');
                const ul = document.querySelector('.bpx-player-contextmenu');
                const h = window.__bvbMenuHandler;
                if (!h || !item) { window.__bvbHijack = { ok:false, item:!!item }; return; }
                const ev = new MouseEvent('mousedown', { bubbles:true, cancelable:true, button:0, buttons:1, view:window });
                Object.defineProperty(ev, 'target', { get() { return item; } });
                h.fn.call(ul || h.target, ev);
                window.__bvbHijacked = true;
                setTimeout(() => {
                  const panel = document.querySelector('.bl-audio-panel');
                  if (panel) {
                    panel.style.cssText = 'display:block;opacity:0;pointer-events:none;position:fixed;left:8px;top:8px;z-index:-1;';
                  }
                  // hide menu
                  if (ul) ul.classList.remove('bpx-player-active');
                  window.__bvbHijack = {
                    ok: true,
                    panel: !!panel,
                    display: panel && getComputedStyle(panel).display,
                    gain: !!document.querySelector('.bl-audio-panel-left-gain-center'),
                  };
                }, 500);
              }, 0);
            }, true);
            """
        )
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
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(1000)
        hijack = page.evaluate("() => window.__bvbHijack")
        print("HIJACK_FIRST_RIGHT_CLICK", hijack)

        (OUT / "fx-prime.json").write_text(
            json.dumps(
                {
                    "primed": primed,
                    "after_dismiss": after_dismiss,
                    "silent": r,
                    "hijack": hijack,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        browser.close()


if __name__ == "__main__":
    main()
