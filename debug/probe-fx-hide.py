"""Find hide style that keeps gain track geometry; test reopen from gesture."""
from __future__ import annotations

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "debug"


OPEN_JS = """() => {
  const area = document.querySelector('.bpx-player-video-area');
  const r = area.getBoundingClientRect();
  const x = r.left + r.width * 0.5, y = r.top + r.height * 0.5;
  area.dispatchEvent(new MouseEvent('contextmenu', {
    bubbles: true, cancelable: true, clientX: x, clientY: y, button: 2, buttons: 2, view: window
  }));
  const item = document.querySelector('[data-action="audio"]');
  if (item) item.click();
  return !!item;
}"""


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

        # Trusted open
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(300)
        page.locator('[data-action="audio"]').first.click()
        page.wait_for_timeout(700)

        base = page.evaluate(
            """() => {
              const panel = document.querySelector('.bl-audio-panel');
              const root = document.querySelector('.bl-audio-panel-left-gain-center');
              const track = root && (root.querySelector('.bui-track') || root);
              const pr = panel.getBoundingClientRect();
              const tr = track.getBoundingClientRect();
              const cs = getComputedStyle(panel);
              return {
                panel: { w: pr.width, h: pr.height, display: cs.display, visibility: cs.visibility, opacity: cs.opacity },
                track: { w: tr.width, h: tr.height, l: tr.left, t: tr.top },
                tip: root.querySelector('.bui-thumb-tooltip')?.textContent,
                html: panel.outerHTML.slice(0, 200),
              };
            }"""
        )
        print("BASE", base)

        styles = [
            ("opacity0", "opacity:0; pointer-events:none;"),
            ("vis_hidden", "visibility:hidden; pointer-events:none;"),
            ("clip", "clip-path: inset(100%); pointer-events:none;"),
            ("offscreen_size", "position:fixed; left:0; top:0; opacity:0; pointer-events:none; z-index:-1;"),
            ("transform", "transform: translate(-200vw,0); pointer-events:none;"),
            ("left_neg", "position:fixed; left:-10000px; top:0; opacity:0; pointer-events:none;"),
        ]

        results = {}
        for name, css in styles:
            results[name] = page.evaluate(
                """([css]) => {
                  const panel = document.querySelector('.bl-audio-panel');
                  panel.setAttribute('style', css);
                  const root = document.querySelector('.bl-audio-panel-left-gain-center');
                  const track = root.querySelector('.bui-track') || root;
                  const tr = track.getBoundingClientRect();
                  const tipBefore = root.querySelector('.bui-thumb-tooltip')?.textContent;
                  if (tr.width >= 2 && tr.height >= 2) {
                    const ratio = (6 + 12) / 24;
                    const x = tr.left + tr.width * ratio;
                    const y = tr.top + tr.height / 2;
                    const opts = { bubbles:true, cancelable:true, composed:true, clientX:x, clientY:y, pointerId:1, pointerType:'mouse', buttons:1, view:window };
                    track.dispatchEvent(new PointerEvent('pointerdown', opts));
                    track.dispatchEvent(new MouseEvent('mousedown', opts));
                    track.dispatchEvent(new PointerEvent('pointermove', opts));
                    track.dispatchEvent(new PointerEvent('pointerup', { ...opts, buttons: 0 }));
                    track.dispatchEvent(new MouseEvent('mouseup', { ...opts, buttons: 0 }));
                    track.dispatchEvent(new MouseEvent('click', { ...opts, buttons: 0 }));
                  }
                  const tipAfter = root.querySelector('.bui-thumb-tooltip')?.textContent;
                  // reset style for next
                  panel.removeAttribute('style');
                  return { track: { w: tr.width, h: tr.height, l: tr.left }, tipBefore, tipAfter };
                }""",
                [css],
            )
            print(name, results[name])
            page.wait_for_timeout(150)

        # Close button behavior
        close_info = page.evaluate(
            """() => {
              const before = !!document.querySelector('.bl-audio-panel');
              document.querySelector('.bl-audio-panel-close')?.click();
              return new Promise((resolve) => setTimeout(() => {
                const panel = document.querySelector('.bl-audio-panel');
                if (!panel) return resolve({ before, after: false });
                const cs = getComputedStyle(panel);
                resolve({
                  before,
                  after: true,
                  display: cs.display,
                  visibility: cs.visibility,
                  opacity: cs.opacity,
                  className: panel.className,
                  rect: (() => { const r = panel.getBoundingClientRect(); return { w: r.width, h: r.height }; })(),
                });
              }, 400));
            }"""
        )
        print("CLOSE", close_info)

        # Reopen from trusted pointerup via synthetic menu (no GainNode)
        page.evaluate(
            f"""() => {{
              window.__re3 = {{}};
              document.addEventListener('pointerup', function () {{
                window.__re3.clickedMenu = ({OPEN_JS})();
                setTimeout(() => {{
                  window.__re3.panel = !!document.querySelector('.bl-audio-panel');
                  const root = document.querySelector('.bl-audio-panel-left-gain-center');
                  const track = root && (root.querySelector('.bui-track') || root);
                  const tr = track && track.getBoundingClientRect();
                  window.__re3.track = tr && {{ w: tr.width, h: tr.height }};
                }}, 500);
              }}, {{ once: true, capture: true }});
            }}"""
        )
        page.mouse.click(box["x"] + 40, box["y"] + 40)
        page.wait_for_timeout(900)
        print("REOPEN3", page.evaluate("() => window.__re3"))

        (OUT / "fx-hide-probe.json").write_text(
            json.dumps(
                {"base": base, "results": results, "close": close_info, "reopen": page.evaluate("() => window.__re3")},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        browser.close()


if __name__ == "__main__":
    main()
