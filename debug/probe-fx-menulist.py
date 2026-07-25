"""Find context menu menuList.click('audio') API."""
from __future__ import annotations

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "debug"

INIT = r"""
window.__bvbMenus = [];
const orig = EventTarget.prototype.addEventListener;
EventTarget.prototype.addEventListener = function(type, listener, options) {
  if (typeof listener === 'function' && (type === 'mousedown' || type === 'click')) {
    try {
      const src = Function.prototype.toString.call(listener);
      if (/menuList|outList|dataset\.action|dataset\.id|showEffect|hideAllPopupPanel/.test(src)) {
        window.__bvbMenus.push({ type, src: src.slice(0, 800), targetTag: this && this.tagName, targetCls: this && String(this.className||'').slice(0,80) });
        // stash fn so we can later try to find bound this via trial
        window.__bvbMenuFns = window.__bvbMenuFns || [];
        window.__bvbMenuFns.push({ type, fn: listener, target: this, src: src.slice(0, 200) });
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

        menus = page.evaluate("() => window.__bvbMenus")
        print("MENUS", json.dumps(menus, ensure_ascii=False, indent=2)[:8000])

        area = page.locator(".bpx-player-video-area").first
        box = area.bounding_box()
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(400)

        attrs = page.evaluate(
            """() => {
              const ul = document.querySelector('.bpx-player-contextmenu');
              return {
                ulCls: ul && ul.className,
                items: [...(ul ? ul.querySelectorAll('li') : [])].map((li) => ({
                  text: (li.textContent||'').trim().slice(0,40),
                  attrs: Object.fromEntries([...li.attributes].map((a) => [a.name, a.value])),
                  dataset: {...li.dataset},
                })),
              };
            }"""
        )
        print("ATTRS", json.dumps(attrs, ensure_ascii=False, indent=2)[:5000])

        # Search for objects with menuList.audio or menuList containing click fns
        found = page.evaluate(
            """() => {
              const hits = [];
              const seen = new Set();
              const roots = [];
              // from stashed listener targets upward
              for (const item of (window.__bvbMenuFns || [])) {
                roots.push(item.target);
              }
              roots.push(window.player);
              try { roots.push(window.player.__core()); } catch (e) {}

              const walk = (obj, prefix, depth) => {
                if (!obj || depth > 5 || hits.length > 30 || seen.has(obj)) return;
                seen.add(obj);
                try {
                  if (obj.menuList && typeof obj.menuList === 'object') {
                    const keys = Object.keys(obj.menuList);
                    hits.push({ path: prefix + '.menuList', keys: keys.slice(0, 40) });
                    window.__menuHost = obj;
                    if (obj.menuList.audio && typeof obj.menuList.audio.click === 'function') {
                      window.__audioClick = obj.menuList.audio.click.bind(obj.menuList.audio);
                      hits.push({ path: prefix + '.menuList.audio.click', found: true });
                    }
                  }
                  if (obj.outList && typeof obj.outList.click === 'function') {
                    hits.push({ path: prefix + '.outList.click' });
                  }
                } catch (e) {}
                let keys = [];
                try { keys = Object.keys(obj); } catch (e) { return; }
                for (const k of keys) {
                  if (/menu|list|store|plugin|context|panel|audio|effect/i.test(k) || depth < 2) {
                    try {
                      const v = obj[k];
                      if (v && typeof v === 'object') walk(v, prefix + '.' + k, depth + 1);
                    } catch (e) {}
                  }
                }
              };
              for (const r of roots) walk(r, 'r', 0);

              // Also: fire mousedown handler with data-action audio as target
              let fired = null;
              const md = (window.__bvbMenuFns || []).find((x) => /menuList/.test(x.src));
              if (md) {
                const item = document.querySelector('[data-action="audio"]');
                try {
                  const ev = new MouseEvent('mousedown', { bubbles:true, cancelable:true, button:0, buttons:1, view:window });
                  Object.defineProperty(ev, 'target', { get: () => item });
                  Object.defineProperty(ev, 'srcElement', { get: () => item });
                  md.fn.call(md.target, ev);
                  fired = 'called';
                } catch (e) {
                  fired = String(e);
                }
              }
              return new Promise((r) => setTimeout(() => {
                r({
                  hits,
                  fired,
                  panel: !!document.querySelector('.bl-audio-panel'),
                  display: document.querySelector('.bl-audio-panel') && getComputedStyle(document.querySelector('.bl-audio-panel')).display,
                  hasAudioClick: typeof window.__audioClick === 'function',
                  menuHostKeys: window.__menuHost && Object.keys(window.__menuHost).slice(0, 40),
                  menuListKeys: window.__menuHost && window.__menuHost.menuList && Object.keys(window.__menuHost.menuList),
                });
              }, 800));
            }"""
        )
        print("FOUND", json.dumps(found, ensure_ascii=False, indent=2)[:8000])

        # If we have audio click, call it
        called = page.evaluate(
            """() => {
              if (typeof window.__audioClick !== 'function') {
                // try menuList keys
                const host = window.__menuHost;
                if (!host || !host.menuList) return { ok: false };
                const keys = Object.keys(host.menuList);
                const results = [];
                for (const k of keys) {
                  const item = host.menuList[k];
                  if (item && typeof item.click === 'function') {
                    try {
                      item.click(k);
                      results.push({ k, ok: true, panel: !!document.querySelector('.bl-audio-panel') });
                      if (document.querySelector('.bl-audio-panel')) break;
                    } catch (e) {
                      results.push({ k, err: String(e).slice(0, 100) });
                    }
                  }
                }
                return new Promise((r) => setTimeout(() => r({ results, panel: !!document.querySelector('.bl-audio-panel'), display: document.querySelector('.bl-audio-panel') && getComputedStyle(document.querySelector('.bl-audio-panel')).display }), 800));
              }
              try { window.__audioClick('audio'); } catch (e) { return { err: String(e) }; }
              return new Promise((r) => setTimeout(() => r({
                ok: true,
                panel: !!document.querySelector('.bl-audio-panel'),
                display: document.querySelector('.bl-audio-panel') && getComputedStyle(document.querySelector('.bl-audio-panel')).display,
              }), 800));
            }"""
        )
        print("CALLED", called)

        (OUT / "fx-menulist.json").write_text(
            json.dumps(
                {"menus": menus, "attrs": attrs, "found": found, "called": called},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        browser.close()


if __name__ == "__main__":
    main()
