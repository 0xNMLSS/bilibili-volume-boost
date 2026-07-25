"""
Visual + functional debug for volume boost panel vs native .bpx-player-ctrl-volume-box
Usage: py -3 debug/volume-boost-debug.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
USERSCRIPT = ROOT / "bilibili_volume_boost.user.js"
OUT = ROOT / "debug"
TEST_URL = os.environ.get("BILI_TEST_URL", "https://www.bilibili.com/video/BV1xx411c7mD/")
HEADLESS = os.environ.get("PW_HEADLESS", "1") != "0"
CHANNEL = os.environ.get("PW_CHANNEL", "chrome")


def extract_body(src: str) -> str:
    m = "// ==/UserScript=="
    i = src.find(m)
    if i < 0:
        raise SystemExit("bad userscript")
    return src[i + len(m) :].strip()


def main() -> int:
    body = extract_body(USERSCRIPT.read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    report: dict = {"url": TEST_URL, "checks": []}

    def ok(name: str, passed: bool, detail=None):
        report["checks"].append({"name": name, "pass": passed, "detail": detail})
        mark = "PASS" if passed else "FAIL"
        print(f"[{mark}] {name}" + (f" — {detail}" if detail is not None else ""))

    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel=CHANNEL,
            headless=HEADLESS,
            args=["--disable-blink-features=AutomationControlled", "--autoplay-policy=no-user-gesture-required"],
        )
        ctx = browser.new_context(locale="zh-CN", viewport={"width": 1400, "height": 900})
        ctx.add_init_script("window.__BILI_VOL_BOOST_E2E__=true; try{localStorage.setItem('bili-vol-boost:debug','1');localStorage.setItem('bili-vol-boost:gain','1');}catch(e){}")
        ctx.add_init_script(body)
        page = ctx.new_page()
        page.on("console", lambda m: print(f"[console:{m.type}] {m.text}") if "Bili Vol Boost" in m.text or m.type == "error" else None)

        page.goto(TEST_URL, wait_until="domcontentloaded", timeout=90_000)
        page.evaluate(
            """(src) => {
              window.__BILI_VOL_BOOST_E2E__ = true;
              try { localStorage.setItem('bili-vol-boost:debug','1'); } catch(e) {}
              if (!window.__biliVolBoost) (0, eval)(src);
            }""",
            body,
        )
        page.wait_for_selector("video", state="attached", timeout=90_000)
        page.wait_for_selector(".bpx-player-ctrl-volume", timeout=60_000)
        page.locator("video").first.click(force=True)
        page.wait_for_timeout(800)

        # --- function ---
        api = page.evaluate(
            """() => {
              const b = window.__biliVolBoost;
              if (!b) return { ok:false };
              b.setBoost(1.5);
              const v = document.querySelector('video');
              const g = v && b.graphs.get(v);
              return {
                ok: true,
                gain: b.loadGain(),
                gainNode: g ? g.gain.gain.value : null,
                videoVolume: v ? v.volume : null,
                stored: localStorage.getItem('bili-vol-boost:gain'),
              };
            }"""
        )
        ok("debug api", bool(api.get("ok")), api)
        ok("setBoost 1.5 persists", abs(float(api.get("gain") or 0) - 1.5) < 1e-6, api.get("gain"))
        ok("GainNode == 1.5", api.get("gainNode") is not None and abs(float(api["gainNode"]) - 1.5) < 1e-6, api.get("gainNode"))

        # --- hover speaker icon: panel must appear without needing to enter native slider ---
        page.mouse.move(0, 0)
        page.wait_for_timeout(400)
        vol_btn = page.locator(".bpx-player-ctrl-volume").first
        vol_box = vol_btn.bounding_box()
        assert vol_box
        # hover center of speaker icon (bottom of ctrl), not the floating box
        page.mouse.move(vol_box["x"] + vol_box["width"] / 2, vol_box["y"] + vol_box["height"] - 8)
        page.wait_for_timeout(800)
        visible_on_icon_hover = page.evaluate(
            """() => {
              const p = document.getElementById('bili-vol-boost-panel');
              const card = p && p.querySelector('.bvb-card');
              if (!p || !card) return { ok: false, reason: 'no panel' };
              const r = card.getBoundingClientRect();
              const cs = getComputedStyle(p);
              return {
                ok: r.width > 8 && r.height > 8 && cs.visibility !== 'hidden' && cs.display !== 'none',
                w: r.width, h: r.height, display: cs.display, visibility: cs.visibility,
              };
            }"""
        )
        ok("visible when hovering speaker icon", bool(visible_on_icon_hover.get("ok")), visible_on_icon_hover)

        page.locator("#bili-vol-boost-panel").wait_for(state="visible", timeout=10_000)

        metrics = page.evaluate(
            """() => {
              const box = document.querySelector('.bpx-player-ctrl-volume-box');
              const panel = document.getElementById('bili-vol-boost-panel');
              const card = panel && panel.querySelector('.bvb-card');
              if (!box || !panel || !card) return null;
              const track = panel.querySelector('.bvb-track');
              const fill = panel.querySelector('.bvb-fill');
              const thumb = panel.querySelector('.bvb-thumb');
              const num = panel.querySelector('.bvb-num');
              const nativeCandidates = [...box.querySelectorAll('*')].filter(el => {
                if (el.closest('#bili-vol-boost-panel')) return false;
                const r = el.getBoundingClientRect();
                return r.height > 40 && r.width < 20 && r.width > 0;
              });
              const nativeTrack = nativeCandidates.sort((a,b) => b.getBoundingClientRect().height - a.getBoundingClientRect().height)[0];
              const br = (el) => {
                if (!el) return null;
                const r = el.getBoundingClientRect();
                const cs = getComputedStyle(el);
                return {
                  w: Math.round(r.width), h: Math.round(r.height),
                  top: Math.round(r.top), left: Math.round(r.left), bottom: Math.round(r.bottom),
                  bg: cs.backgroundColor, radius: cs.borderRadius,
                  font: cs.fontSize, color: cs.color,
                };
              };
              const boxR = box.getBoundingClientRect();
              const cardR = card.getBoundingClientRect();
              return {
                box: br(box),
                card: br(card),
                panel: br(panel),
                heightDelta: Math.abs(Math.round(cardR.height) - Math.round(boxR.height)),
                topDelta: Math.abs(Math.round(cardR.top) - Math.round(boxR.top)),
                bottomDelta: Math.abs(Math.round(cardR.bottom) - Math.round(boxR.bottom)),
                num: { text: num?.textContent, ...br(num) },
                track: br(track),
                fill: { ...br(fill), heightCss: fill?.style.height },
                thumb: br(thumb),
                fillColor: fill ? getComputedStyle(fill).backgroundColor : null,
                thumbColor: thumb ? getComputedStyle(thumb).backgroundColor : null,
                nativeTrack: br(nativeTrack),
                panelLeftOfBox: cardR.right < boxR.left + 8,
              };
            }"""
        )
        report["metrics"] = metrics
        print("metrics:", json.dumps(metrics, ensure_ascii=False, indent=2))

        ok("panel visible beside box", bool(metrics and metrics.get("panelLeftOfBox")), metrics and {
            "cardLeft": metrics["card"]["left"],
            "boxLeft": metrics["box"]["left"],
        })
        ok("number shows 150 after setBoost(1.5)", metrics and metrics["num"]["text"] == "150", metrics and metrics["num"]["text"])
        ok(
            "card height matches native box (|Δ|<=2)",
            bool(metrics and metrics.get("heightDelta", 99) <= 2),
            metrics and {"heightDelta": metrics.get("heightDelta"), "card": metrics.get("card"), "box": metrics.get("box")},
        )
        ok(
            "card top/bottom aligned (|Δ|<=2)",
            bool(metrics and metrics.get("topDelta", 99) <= 2 and metrics.get("bottomDelta", 99) <= 2),
            metrics and {"topDelta": metrics.get("topDelta"), "bottomDelta": metrics.get("bottomDelta")},
        )
        ok(
            "thumb is circle ~12px",
            bool(metrics and metrics["thumb"] and 10 <= metrics["thumb"]["w"] <= 14 and 10 <= metrics["thumb"]["h"] <= 14),
            metrics and metrics.get("thumb"),
        )
        ok(
            "track thin vertical",
            bool(metrics and metrics["track"] and metrics["track"]["w"] <= 4 and metrics["track"]["h"] >= 40),
            metrics and metrics.get("track"),
        )
        ok(
            "fill ~50% at 150",
            bool(metrics and metrics["fill"] and metrics["fill"].get("heightCss") in ("50%", "50.0%")),
            metrics and metrics.get("fill"),
        )

        def is_bili_blue(css: str | None) -> bool:
            if not css:
                return False
            return "0, 161, 214" in css or "0,161,214" in css

        ok("fill color #00a1d6", is_bili_blue(metrics and metrics.get("fillColor")), metrics and metrics.get("fillColor"))
        ok("thumb color #00a1d6", is_bili_blue(metrics and metrics.get("thumbColor")), metrics and metrics.get("thumbColor"))

        if metrics and metrics.get("nativeTrack") and metrics.get("track"):
            dh = abs(metrics["track"]["h"] - metrics["nativeTrack"]["h"])
            ok("track height close to native (|Δ|<=16)", dh <= 16, {"ours": metrics["track"]["h"], "native": metrics["nativeTrack"]["h"], "dh": dh})
        else:
            ok("found native track for compare", False, "native track probe failed")

        # Drag thumb toward top → expect near +12dB (~398%)
        track = page.locator("#bili-vol-boost-panel .bvb-track")
        box = track.bounding_box()
        assert box
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + 4)
        page.wait_for_timeout(400)
        after = page.locator("#bili-vol-boost-panel .bvb-num").inner_text().strip()
        ok("click top → high boost (~+12dB)", after.isdigit() and int(after) >= 350, after)

        gain_after = page.evaluate("() => window.__biliVolBoost.loadGain()")
        ok("GainNode follows UI", abs(float(gain_after) - int(after) / 100) < 0.06, {"gain": gain_after, "ui": after})

        # screenshots
        page.screenshot(path=str(OUT / "volume-boost-debug-full.png"), full_page=False)
        vol_area = page.locator(".bpx-player-ctrl-volume")
        vol_area.screenshot(path=str(OUT / "volume-boost-debug-vol.png"))
        page.locator("#bili-vol-boost-panel").screenshot(path=str(OUT / "volume-boost-debug-panel.png"))
        # crop both controls: bounding union
        clip = page.evaluate(
            """() => {
              const box = document.querySelector('.bpx-player-ctrl-volume-box');
              const panel = document.getElementById('bili-vol-boost-panel');
              const a = box.getBoundingClientRect();
              const b = panel.getBoundingClientRect();
              const left = Math.min(a.left, b.left) - 8;
              const top = Math.min(a.top, b.top) - 8;
              const right = Math.max(a.right, b.right) + 8;
              const bottom = Math.max(a.bottom, b.bottom) + 8;
              return { x: Math.max(0,left), y: Math.max(0,top), width: right-left, height: bottom-top };
            }"""
        )
        page.screenshot(path=str(OUT / "volume-boost-debug-pair.png"), clip=clip)
        print("screenshots written under", OUT)

        browser.close()

    (OUT / "volume-boost-debug-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    failed = [c for c in report["checks"] if not c["pass"]]
    print(f"\n=== {len(report['checks']) - len(failed)}/{len(report['checks'])} checks passed ===")
    if failed:
        print("FAILED:", json.dumps(failed, ensure_ascii=False, indent=2))
        return 1
    print("=== DEBUG OK ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
