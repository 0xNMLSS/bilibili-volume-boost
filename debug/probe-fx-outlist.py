"""Call contextmenu outList.click(audioLi) via captured mousedown handler."""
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
      if (src.indexOf('menuList') !== -1 || src.indexOf('outList') !== -1) {
        window.__bvbMenuFns.push({ fn: listener, target: this, src: src.slice(0, 400) });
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

        n = page.evaluate("() => (window.__bvbMenuFns||[]).length")
        print("captured", n)

        area = page.locator(".bpx-player-video-area").first
        box = area.bounding_box()
        # Trusted open menu
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(400)

        result = page.evaluate(
            """() => {
              const fns = window.__bvbMenuFns || [];
              const item = document.querySelector('[data-action="audio"]');
              const ul = document.querySelector('.bpx-player-contextmenu');
              const out = { fns: fns.length, hasItem: !!item, hasUl: !!ul };

              // Find handler whose target is the ul or contains contextmenu
              let md = fns.find((x) => x.target === ul);
              if (!md) md = fns.find((x) => x.target && x.target.classList && x.target.classList.contains('bpx-player-contextmenu'));
              if (!md) md = fns[0];
              out.mdSrc = md && md.src;
              out.mdTargetCls = md && md.target && String(md.target.className || '');

              if (!md || !item) return out;

              const ev = new MouseEvent('mousedown', {
                bubbles: true, cancelable: true, button: 0, buttons: 1, view: window,
                clientX: 1, clientY: 1,
              });
              // Override target — some browsers ignore defineProperty on target
              let ok = false;
              try {
                Object.defineProperty(ev, 'target', { get() { return item; } });
                Object.defineProperty(ev, 'srcElement', { get() { return item; } });
                ok = ev.target === item;
              } catch (e) {
                out.defErr = String(e);
              }
              out.targetOverride = ok;

              try {
                md.fn.call(md.target, ev);
                out.called = true;
              } catch (e) {
                out.callErr = String(e);
              }

              // Fallback: temporarily put handler logic by setting data-id?
              // Also try dispatching real mousedown on the item (bubbles to ul)
              try {
                item.dispatchEvent(new MouseEvent('mousedown', {
                  bubbles: true, cancelable: true, button: 0, buttons: 1, view: window
                }));
                out.dispatchedOnItem = true;
              } catch (e) {}

              return new Promise((r) => setTimeout(() => {
                out.panel = !!document.querySelector('.bl-audio-panel');
                out.display = document.querySelector('.bl-audio-panel') && getComputedStyle(document.querySelector('.bl-audio-panel')).display;
                out.gain = !!document.querySelector('.bl-audio-panel-left-gain-center');
                r(out);
              }, 900));
            }"""
        )
        print("RESULT", json.dumps(result, ensure_ascii=False, indent=2))

        # If still closed, try Playwright click for baseline then extract outList from somewhere
        if not result.get("panel"):
            page.locator(".bpx-player-contextmenu.bpx-player-active [data-action='audio']").click(timeout=5000)
            page.wait_for_timeout(600)
            print("PW open", page.evaluate("() => !!document.querySelector('.bl-audio-panel')"))

        (OUT / "fx-outlist.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        browser.close()


if __name__ == "__main__":
    main()
