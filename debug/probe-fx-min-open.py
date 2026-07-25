"""Minimal silent-open sequence under real gesture."""
from __future__ import annotations

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "debug"


CASES = {
    "full": """
      const area = document.querySelector('.bpx-player-video-area');
      const r = area.getBoundingClientRect();
      const x = r.left + r.width/2, y = r.top + r.height/2;
      area.dispatchEvent(new MouseEvent('contextmenu', {
        bubbles:true, cancelable:true, clientX:x, clientY:y, button:2, buttons:2, view:window
      }));
      const ul = document.querySelector('.bpx-player-contextmenu');
      if (ul) {
        ul.classList.add('bpx-player-active');
        ul.style.display = 'block';
        ul.style.visibility = 'visible';
      }
      const item = document.querySelector('[data-action="audio"]');
      if (item) {
        const opts = { bubbles:true, cancelable:true, view:window, clientX:x, clientY:y, button:0, buttons:1 };
        item.dispatchEvent(new MouseEvent('mousedown', opts));
        item.dispatchEvent(new MouseEvent('mouseup', { ...opts, buttons:0 }));
        item.dispatchEvent(new MouseEvent('click', { ...opts, buttons:0 }));
      }
    """,
    "no_force_active": """
      const area = document.querySelector('.bpx-player-video-area');
      const r = area.getBoundingClientRect();
      const x = r.left + r.width/2, y = r.top + r.height/2;
      area.dispatchEvent(new MouseEvent('contextmenu', {
        bubbles:true, cancelable:true, clientX:x, clientY:y, button:2, buttons:2, view:window
      }));
      const item = document.querySelector('[data-action="audio"]');
      if (item) {
        const opts = { bubbles:true, cancelable:true, view:window, clientX:x, clientY:y, button:0, buttons:1 };
        item.dispatchEvent(new MouseEvent('mousedown', opts));
        item.dispatchEvent(new MouseEvent('mouseup', { ...opts, buttons:0 }));
        item.dispatchEvent(new MouseEvent('click', { ...opts, buttons:0 }));
      }
    """,
    "mouse_only_no_contextmenu_first": """
      // rely on existing inactive menu from previous?
      const item = document.querySelector('[data-action="audio"]');
      const ul = document.querySelector('.bpx-player-contextmenu');
      if (ul) { ul.classList.add('bpx-player-active'); ul.style.display='block'; }
      if (item) {
        const r = item.getBoundingClientRect();
        const opts = { bubbles:true, cancelable:true, view:window, clientX:r.left+2, clientY:r.top+2, button:0, buttons:1 };
        item.dispatchEvent(new MouseEvent('mousedown', opts));
        item.dispatchEvent(new MouseEvent('mouseup', { ...opts, buttons:0 }));
        item.dispatchEvent(new MouseEvent('click', { ...opts, buttons:0 }));
      }
    """,
    "click_only_under_gesture": """
      const area = document.querySelector('.bpx-player-video-area');
      const r = area.getBoundingClientRect();
      const x = r.left + r.width/2, y = r.top + r.height/2;
      area.dispatchEvent(new MouseEvent('contextmenu', {
        bubbles:true, cancelable:true, clientX:x, clientY:y, button:2, buttons:2, view:window
      }));
      const ul = document.querySelector('.bpx-player-contextmenu');
      if (ul) { ul.classList.add('bpx-player-active'); ul.style.display='block'; }
      document.querySelector('[data-action="audio"]')?.click();
    """,
}


def run_case(page, name: str, code: str, box) -> dict:
    page.evaluate("() => document.querySelector('.bl-audio-panel-close')?.click()")
    page.wait_for_timeout(200)
    page.mouse.click(box["x"] + 8, box["y"] + 8)
    page.wait_for_timeout(200)
    page.evaluate(
        f"""() => {{
          window.__case = {{ name: {name!r} }};
          document.addEventListener('pointerup', () => {{
            {code}
            setTimeout(() => {{
              window.__case.panel = !!document.querySelector('.bl-audio-panel');
              window.__case.gain = !!document.querySelector('.bl-audio-panel-left-gain-center');
              const ul = document.querySelector('.bpx-player-contextmenu');
              window.__case.active = ul && ul.classList.contains('bpx-player-active');
            }}, 600);
          }}, {{ once:true, capture:true }});
        }}"""
    )
    page.mouse.click(box["x"] + 50, box["y"] + 50)
    page.wait_for_timeout(900)
    return page.evaluate("() => window.__case")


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

        results = {}
        for name, code in CASES.items():
            results[name] = run_case(page, name, code, box)
            print(name, results[name])

        (OUT / "fx-min-open.json").write_text(
            json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        browser.close()


if __name__ == "__main__":
    main()
