"""Find official FX panel open callback / internals with trusted right-click."""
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

        # Install hooks before opening menu
        page.evaluate(
            """() => {
              window.__bvbHooks = { clicks: [], menus: [] };
              const orig = EventTarget.prototype.addEventListener;
              EventTarget.prototype.addEventListener = function (type, listener, options) {
                try {
                  if (type === 'click' || type === 'contextmenu') {
                    const name = this.className || this.id || this.tagName;
                    if (String(name).match(/context|menu|player|audio|bpx/i)) {
                      window.__bvbHooks.menus.push({
                        type,
                        name: String(name).slice(0, 80),
                        listenerType: typeof listener,
                      });
                    }
                  }
                } catch (e) {}
                return orig.call(this, type, listener, options);
              };
            }"""
        )

        area = page.locator(".bpx-player-video-area").first
        box = area.bounding_box()
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(600)

        info = page.evaluate(
            """() => {
              const item = [...document.querySelectorAll('*')].find(
                (e) => e.childElementCount === 0 && (e.textContent || '').trim() === '视频音效调节'
              );
              if (!item) return { err: 'no item', hooks: window.__bvbHooks };
              // walk react fiber
              const key = Object.keys(item).find((k) => k.startsWith('__reactFiber') || k.startsWith('__reactInternalInstance'));
              let fiberInfo = null;
              let onClick = null;
              if (key) {
                let fiber = item[key];
                for (let i = 0; i < 12 && fiber; i++) {
                  const props = fiber.memoizedProps || fiber.pendingProps;
                  if (props && typeof props.onClick === 'function') {
                    onClick = props.onClick;
                    fiberInfo = { depth: i, keys: Object.keys(props).slice(0, 20) };
                    break;
                  }
                  fiber = fiber.return;
                }
              }
              // also check parent props
              let parent = item.parentElement;
              let parentClick = null;
              for (let i = 0; i < 6 && parent; i++) {
                const pk = Object.keys(parent).find((k) => k.startsWith('__reactFiber') || k.startsWith('__reactInternalInstance'));
                if (pk) {
                  let fiber = parent[pk];
                  for (let j = 0; j < 10 && fiber; j++) {
                    const props = fiber.memoizedProps || fiber.pendingProps;
                    if (props && typeof props.onClick === 'function') {
                      parentClick = { depth: i, j, keys: Object.keys(props).slice(0, 30), text: props.children || props.title || props.label };
                      // stash callable
                      window.__bvbFxOnClick = props.onClick;
                      window.__bvbFxProps = props;
                      break;
                    }
                    fiber = fiber.return;
                  }
                }
                if (window.__bvbFxOnClick) break;
                parent = parent.parentElement;
              }
              return {
                itemClass: item.className,
                itemHtml: item.outerHTML.slice(0, 400),
                fiberInfo,
                parentClick,
                hasStashed: typeof window.__bvbFxOnClick === 'function',
                hooks: (window.__bvbHooks.menus || []).slice(0, 30),
              };
            }"""
        )
        print(json.dumps(info, ensure_ascii=False, indent=2)[:5000])

        # Click to open FX, then close/hide, then try calling stashed onClick again after reload state
        page.locator(".bpx-player-contextmenu >> text=视频音效调节").first.click(timeout=5000)
        page.wait_for_timeout(800)
        has = page.evaluate("() => !!document.querySelector('.bl-audio-panel-left-gain-center')")
        print("opened", has)

        # Search player for methods containing audio panel
        methods = page.evaluate(
            """() => {
              const out = [];
              const p = window.player;
              if (!p) return out;
              const names = Object.getOwnPropertyNames(p).concat(Object.keys(p));
              for (const k of new Set(names)) {
                try {
                  const v = p[k];
                  if (typeof v === 'function' && /audio|effect|sound|panel|menu|context/i.test(k)) {
                    out.push('player.' + k);
                  }
                  if (v && typeof v === 'object') {
                    for (const k2 of Object.keys(v).slice(0, 40)) {
                      if (/audio|effect|sound|panel|eq|gain/i.test(k2)) out.push('player.' + k + '.' + k2);
                    }
                  }
                } catch (e) {}
              }
              // prototype
              const proto = Object.getPrototypeOf(p);
              if (proto) {
                for (const k of Object.getOwnPropertyNames(proto)) {
                  if (/audio|effect|sound|panel|menu|context/i.test(k)) out.push('proto.' + k);
                }
              }
              return out.slice(0, 80);
            }"""
        )
        print("methods", methods)

        # Try invoking stashed onClick without menu
        page.evaluate("() => document.querySelector('.bl-audio-panel')?.remove()")
        page.wait_for_timeout(200)
        invoked = page.evaluate(
            """() => {
              if (typeof window.__bvbFxOnClick !== 'function') return { ok: false, reason: 'no fn' };
              try {
                window.__bvbFxOnClick({ preventDefault() {}, stopPropagation() {} });
                return { ok: true, hasPanel: !!document.querySelector('.bl-audio-panel') };
              } catch (e) {
                return { ok: false, reason: String(e) };
              }
            }"""
        )
        print("invoke stash", invoked)
        page.wait_for_timeout(500)
        print(
            "after invoke",
            page.evaluate(
                "() => !!document.querySelector('.bl-audio-panel-left-gain-center')"
            ),
        )

        (OUT / "fx-onclick-probe.json").write_text(
            json.dumps(
                {"info": info, "methods": methods, "invoked": invoked},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        browser.close()


if __name__ == "__main__":
    main()
