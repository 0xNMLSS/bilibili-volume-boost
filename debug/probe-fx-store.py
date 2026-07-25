"""Find menuStore / setGain on live player and open panel via API."""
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
        page.wait_for_timeout(2500)

        info = page.evaluate(
            """() => {
              const p = window.player;
              if (!p) return { err: 'no player' };
              const out = {
                keys: Object.keys(p).slice(0, 80),
                proto: Object.getOwnPropertyNames(Object.getPrototypeOf(p) || {}).slice(0, 80),
              };
              // common store paths
              const paths = [
                'menuStore', 'uiStore', 'localStore', 'freeStore', 'rootStore',
                'store', 'core', 'kernel', 'plugin', 'plugins', 'components',
                'getStore', 'getPlugin',
              ];
              const found = {};
              const walk = (obj, prefix, depth) => {
                if (!obj || depth > 3) return;
                let keys = [];
                try { keys = Object.getOwnPropertyNames(obj).concat(Object.keys(obj)); } catch (e) { return; }
                for (const k of new Set(keys)) {
                  if (/menuStore|localStore|freeStore|showEffect|audioEffect|audioAtom|setGain/i.test(k)) {
                    found[prefix + k] = typeof obj[k];
                  }
                  if (depth < 2 && obj[k] && typeof obj[k] === 'object') {
                    try { walk(obj[k], prefix + k + '.', depth + 1); } catch (e) {}
                  }
                }
              };
              walk(p, 'player.', 0);
              out.found = found;

              // try player methods
              const methods = [];
              for (const k of Object.getOwnPropertyNames(Object.getPrototypeOf(p) || {})) {
                if (/store|plugin|effect|audio|menu|gain/i.test(k)) methods.push(k);
              }
              out.methods = methods;

              // dig internal _ or $ fields
              for (const k of Object.keys(p)) {
                if (k.startsWith('_') || k.startsWith('$')) {
                  try {
                    const v = p[k];
                    if (v && typeof v === 'object') {
                      const ks = Object.keys(v).filter((x) => /store|plugin|effect|audio|menu/i.test(x));
                      if (ks.length) found['player.' + k + '.{' + ks.slice(0, 20).join(',') + '}'] = 'obj';
                    }
                  } catch (e) {}
                }
              }
              return out;
            }"""
        )
        print(json.dumps(info, ensure_ascii=False, indent=2)[:8000])

        # Broader: search window for objects with showEffect in state
        store = page.evaluate(
            """() => {
              const hits = [];
              const seen = new Set();
              const walk = (obj, prefix, depth) => {
                if (!obj || depth > 4 || hits.length > 30 || seen.has(obj)) return;
                seen.add(obj);
                let state = null;
                try { state = obj.state; } catch (e) {}
                if (state && typeof state === 'object' && 'showEffect' in state) {
                  hits.push({
                    path: prefix,
                    showEffect: state.showEffect,
                    hasSetState: typeof obj.setState === 'function',
                    keys: Object.keys(obj).slice(0, 20),
                  });
                  window.__menuStore = obj;
                }
                if (typeof obj.get === 'function') {
                  try {
                    const g = obj.get();
                    if (g && g.audioEffect) {
                      hits.push({ path: prefix + '.get().audioEffect', audioEffect: g.audioEffect });
                      window.__localStore = obj;
                    }
                  } catch (e) {}
                }
                let keys = [];
                try { keys = Object.keys(obj); } catch (e) { return; }
                for (const k of keys) {
                  if (hits.length > 30) return;
                  try {
                    const v = obj[k];
                    if (v && typeof v === 'object') walk(v, prefix + '.' + k, depth + 1);
                  } catch (e) {}
                }
              };
              walk(window.player, 'player', 0);
              // also search common globals
              for (const k of ['__PLAYERS__', 'nano', 'player']) {
                try { walk(window[k], k, 0); } catch (e) {}
              }
              return hits;
            }"""
        )
        print("STORE_HITS", json.dumps(store, ensure_ascii=False, indent=2)[:6000])

        # Try setState showEffect
        opened = page.evaluate(
            """() => {
              if (!window.__menuStore || typeof window.__menuStore.setState !== 'function') {
                return { ok: false, reason: 'no menuStore' };
              }
              window.__menuStore.setState({ showEffect: true });
              return new Promise((r) => setTimeout(() => {
                r({
                  ok: true,
                  showEffect: window.__menuStore.state.showEffect,
                  panel: !!document.querySelector('.bl-audio-panel'),
                  gain: !!document.querySelector('.bl-audio-panel-left-gain-center'),
                  display: document.querySelector('.bl-audio-panel') && getComputedStyle(document.querySelector('.bl-audio-panel')).display,
                });
              }, 800));
            }"""
        )
        print("OPEN_VIA_STORE", opened)

        # Try setGain via finding audioEffect instance with setGain
        gain_api = page.evaluate(
            """() => {
              const hits = [];
              const seen = new Set();
              const walk = (obj, prefix, depth) => {
                if (!obj || depth > 5 || hits.length > 20 || seen.has(obj)) return;
                seen.add(obj);
                if (typeof obj.setGain === 'function' && (obj.audioEffect || obj.effect || obj.gain || obj.audioCtx)) {
                  hits.push(prefix);
                  window.__gainTargets = window.__gainTargets || [];
                  window.__gainTargets.push({ path: prefix, obj });
                }
                let keys = [];
                try { keys = Object.keys(obj); } catch (e) { return; }
                for (const k of keys) {
                  try {
                    const v = obj[k];
                    if (v && typeof v === 'object') walk(v, prefix + '.' + k, depth + 1);
                  } catch (e) {}
                }
              };
              walk(window.player, 'player', 0);
              return hits;
            }"""
        )
        print("GAIN_TARGETS", gain_api)

        (OUT / "fx-store.json").write_text(
            json.dumps(
                {"info": info, "store": store, "opened": opened, "gain": gain_api},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        browser.close()


if __name__ == "__main__":
    main()
