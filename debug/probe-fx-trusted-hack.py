"""Can we forge isTrusted or intercept contextmenu action without GainNode?"""
from __future__ import annotations

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "debug"

INIT = r"""
window.__bvbPatchLog = [];
try {
  const desc = Object.getOwnPropertyDescriptor(Event.prototype, 'isTrusted');
  window.__bvbPatchLog.push({ hasDesc: !!desc, configurable: !!(desc && desc.configurable) });
  Object.defineProperty(Event.prototype, 'isTrusted', {
    get() { return true; },
    configurable: true,
  });
  window.__bvbPatchLog.push({ patched: true, sample: (new Event('x')).isTrusted });
} catch (e) {
  window.__bvbPatchLog.push({ patchErr: String(e) });
}

const orig = EventTarget.prototype.addEventListener;
window.__bvbListeners = [];
EventTarget.prototype.addEventListener = function(type, listener, options) {
  if (typeof listener === 'function' && (type === 'click' || type === 'contextmenu' || type === 'mousedown')) {
    try {
      const src = Function.prototype.toString.call(listener);
      if (/action|audio|context|menu|showEffect|data-action/i.test(src)) {
        window.__bvbListeners.push({ type, src: src.slice(0, 600) });
        window.__bvbCtxHandler = window.__bvbCtxHandler || {};
        window.__bvbCtxHandler[type] = { fn: listener, target: this };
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

        patch = page.evaluate("() => window.__bvbPatchLog")
        listeners = page.evaluate("() => (window.__bvbListeners||[]).slice(0, 30)")
        print("PATCH", patch)
        print("LISTENERS", json.dumps(listeners, ensure_ascii=False, indent=2)[:8000])

        syn = page.evaluate(
            """() => {
              const area = document.querySelector('.bpx-player-video-area');
              const r = area.getBoundingClientRect();
              const x = r.left + r.width/2, y = r.top + r.height/2;
              const ev = new MouseEvent('contextmenu', {
                bubbles:true, cancelable:true, clientX:x, clientY:y, button:2, buttons:2, view:window
              });
              area.dispatchEvent(ev);
              const ul = document.querySelector('.bpx-player-contextmenu');
              if (ul) {
                ul.classList.add('bpx-player-active');
                ul.style.display = 'block';
              }
              const item = document.querySelector('[data-action="audio"]');
              if (item) {
                const opts = { bubbles:true, cancelable:true, view:window, clientX:x, clientY:y, button:0 };
                item.dispatchEvent(new MouseEvent('click', opts));
                item.click();
              }
              return new Promise((resolve) => setTimeout(() => {
                resolve({
                  forgedTrusted: ev.isTrusted,
                  panel: !!document.querySelector('.bl-audio-panel'),
                  display: document.querySelector('.bl-audio-panel') && getComputedStyle(document.querySelector('.bl-audio-panel')).display,
                  listenerCount: (window.__bvbListeners||[]).length,
                  handlers: window.__bvbCtxHandler && Object.keys(window.__bvbCtxHandler),
                });
              }, 800));
            }"""
        )
        print("SYN", syn)

        area = page.locator(".bpx-player-video-area").first
        box = area.bounding_box()
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(400)
        after_trusted = page.evaluate(
            """() => {
              const item = document.querySelector('[data-action="audio"]');
              const clickEv = new MouseEvent('click', { bubbles:true, cancelable:true, view:window });
              item && item.dispatchEvent(clickEv);
              return new Promise((r) => setTimeout(() => r({
                forgedOnClick: clickEv.isTrusted,
                panel: !!document.querySelector('.bl-audio-panel'),
                display: document.querySelector('.bl-audio-panel') && getComputedStyle(document.querySelector('.bl-audio-panel')).display,
              }), 600));
            }"""
        )
        print("AFTER_TRUSTED_MENU_FORGED_CLICK", after_trusted)

        # Call captured click handler directly with fake event pointing at audio item
        call_handler = page.evaluate(
            """() => {
              const h = window.__bvbCtxHandler && (window.__bvbCtxHandler.click || window.__bvbCtxHandler.mousedown);
              if (!h) return { ok: false, reason: 'no handler', keys: window.__bvbCtxHandler && Object.keys(window.__bvbCtxHandler) };
              const item = document.querySelector('[data-action="audio"]') || document.createElement('li');
              item.setAttribute('data-action', 'audio');
              const ev = new MouseEvent('click', { bubbles:true, cancelable:true, view:window });
              try {
                Object.defineProperty(ev, 'target', { value: item });
                Object.defineProperty(ev, 'currentTarget', { value: h.target });
                Object.defineProperty(ev, 'srcElement', { value: item });
              } catch (e) {}
              try {
                h.fn.call(h.target, ev);
              } catch (e) {
                return { ok: false, err: String(e) };
              }
              return new Promise((r) => setTimeout(() => r({
                ok: true,
                panel: !!document.querySelector('.bl-audio-panel'),
                display: document.querySelector('.bl-audio-panel') && getComputedStyle(document.querySelector('.bl-audio-panel')).display,
              }), 800));
            }"""
        )
        print("CALL_HANDLER", call_handler)

        (OUT / "fx-trusted-hack.json").write_text(
            json.dumps(
                {
                    "patch": patch,
                    "listeners": listeners,
                    "syn": syn,
                    "after": after_trusted,
                    "call_handler": call_handler,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        browser.close()


if __name__ == "__main__":
    main()
