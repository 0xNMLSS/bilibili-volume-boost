"""Keep display:block while hiding; verify gain + reopen."""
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

        area = page.locator(".bpx-player-video-area").first
        box = area.bounding_box()
        assert box

        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(300)
        page.locator('[data-action="audio"]').first.click()
        page.wait_for_timeout(700)

        # Hide while keeping display:block
        r1 = page.evaluate(
            """() => {
              const panel = document.querySelector('.bl-audio-panel');
              panel.style.cssText = 'display:block; opacity:0; pointer-events:none; position:fixed; left:8px; top:8px; z-index:-1;';
              const root = document.querySelector('.bl-audio-panel-left-gain-center');
              const track = root.querySelector('.bui-track') || root;
              const tr = track.getBoundingClientRect();
              const ratio = (6 + 12) / 24;
              const x = tr.left + tr.width * ratio;
              const y = tr.top + tr.height / 2;
              const fire = (type, buttons) => {
                const opts = { bubbles:true, cancelable:true, composed:true, clientX:x, clientY:y, pointerId:1, pointerType:'mouse', buttons, view:window };
                track.dispatchEvent(new PointerEvent(type, opts));
                const map = { pointerdown:'mousedown', pointerup:'mouseup', pointermove:'mousemove' };
                if (map[type]) track.dispatchEvent(new MouseEvent(map[type], opts));
                if (type === 'pointerup') track.dispatchEvent(new MouseEvent('click', { ...opts, buttons:0 }));
              };
              fire('pointerdown', 1);
              fire('pointermove', 1);
              fire('pointerup', 0);
              return {
                track: { w: tr.width, h: tr.height, l: tr.left, t: tr.top },
                tip: root.querySelector('.bui-thumb-tooltip')?.textContent,
              };
            }"""
        )
        print("HIDE_KEEP_DISPLAY", r1)

        # Close then reopen via gesture synthetic; force display block after
        page.evaluate("() => document.querySelector('.bl-audio-panel-close')?.click()")
        page.wait_for_timeout(400)

        page.evaluate(
            """() => {
              window.__r = {};
              document.addEventListener('pointerup', () => {
                const area = document.querySelector('.bpx-player-video-area');
                const r = area.getBoundingClientRect();
                const x = r.left + r.width * 0.5, y = r.top + r.height * 0.5;
                area.dispatchEvent(new MouseEvent('contextmenu', {
                  bubbles:true, cancelable:true, clientX:x, clientY:y, button:2, buttons:2, view:window
                }));
                document.querySelector('[data-action="audio"]')?.click();
                setTimeout(() => {
                  const panel = document.querySelector('.bl-audio-panel');
                  if (panel) {
                    panel.style.cssText = 'display:block; opacity:0; pointer-events:none; position:fixed; left:8px; top:8px; z-index:-1;';
                  }
                  const root = document.querySelector('.bl-audio-panel-left-gain-center');
                  const track = root && (root.querySelector('.bui-track') || root);
                  const tr = track && track.getBoundingClientRect();
                  window.__r = {
                    panel: !!panel,
                    display: panel && getComputedStyle(panel).display,
                    track: tr && { w: tr.width, h: tr.height },
                    tip: root && root.querySelector('.bui-thumb-tooltip')?.textContent,
                  };
                  // set to +3
                  if (tr && tr.width >= 2) {
                    const ratio = (3 + 12) / 24;
                    const cx = tr.left + tr.width * ratio;
                    const cy = tr.top + tr.height / 2;
                    const opts = { bubbles:true, cancelable:true, composed:true, clientX:cx, clientY:cy, pointerId:1, pointerType:'mouse', buttons:1, view:window };
                    track.dispatchEvent(new PointerEvent('pointerdown', opts));
                    track.dispatchEvent(new MouseEvent('mousedown', opts));
                    track.dispatchEvent(new PointerEvent('pointerup', { ...opts, buttons:0 }));
                    track.dispatchEvent(new MouseEvent('mouseup', { ...opts, buttons:0 }));
                    window.__r.tipAfter = root.querySelector('.bui-thumb-tooltip')?.textContent;
                  }
                }, 500);
              }, { once:true, capture:true });
            }"""
        )
        page.mouse.click(box["x"] + 50, box["y"] + 50)
        page.wait_for_timeout(1000)
        print("REOPEN_SILENT", page.evaluate("() => window.__r"))

        # Alternative: panel already in DOM with display:none — just set display:block without menu
        page.evaluate("() => document.querySelector('.bl-audio-panel-close')?.click()")
        page.wait_for_timeout(300)
        just_show = page.evaluate(
            """() => {
              const panel = document.querySelector('.bl-audio-panel');
              if (!panel) return { err: 'gone' };
              panel.style.cssText = 'display:block; opacity:0; pointer-events:none; position:fixed; left:8px; top:8px; z-index:-1;';
              const root = document.querySelector('.bl-audio-panel-left-gain-center');
              const track = root && (root.querySelector('.bui-track') || root);
              const tr = track && track.getBoundingClientRect();
              return {
                track: tr && { w: tr.width, h: tr.height },
                tip: root && root.querySelector('.bui-thumb-tooltip')?.textContent,
              };
            }"""
        )
        print("JUST_DISPLAY_BLOCK", just_show)

        (OUT / "fx-hide2.json").write_text(
            json.dumps(
                {
                    "hide": r1,
                    "reopen": page.evaluate("() => window.__r"),
                    "just_show": just_show,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        browser.close()


if __name__ == "__main__":
    main()
