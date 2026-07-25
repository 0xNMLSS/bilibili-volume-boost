# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Changed

- **v0.3.4:** fix official「视频音效调节」being immediately re-hidden — only auto-hide after our silent open; trusted menu open keeps the panel visible
- **v0.3.3:** remove GainNode again — capture player contextmenu `outList` handler at `document-start`; after one real right-click primes menu items, silent-open FX via that handler; hide with `display:block` kept so gain track stays writable
- **v0.3.2:** slider works without prior right-click — try open official FX on gesture, else local GainNode fallback (never both)
- **v0.3.1:** fix freeze while dragging — preview locally, commit official gain only on pointerup; throttle MutationObserver
- **v0.3.0:** rewrite as shortcut to official「音量增强」(-12~+12 dB). **Removed** own Web Audio GainNode (fixes freeze after using FX panel)
- **v0.2.8:** don't steal MediaElementSource until boost > 100% (fixes B站「视频音效调节」等菜单打不开); avoid inline style mutation / pointermove capture on volume btn
- **v0.2.7:** max boost = +12 dB (≈398%), matching B站「音量增强」ceiling (was 200% / +6 dB)
- **v0.2.6:** fix zero/min thumb position — match native (thumb stays inside track, no -6px overhang)
- **v0.2.5:** match native popover height (`top/bottom:0`); show on speaker icon hover (no opacity gate / MutationObserver-only); hover bridge across gap
- **v0.2.4:** align boost slider metrics to native (bg rgba(20,20,20,.9), track 60px)
- **v0.2.3:** official-style vertical slider (number + blue track/thumb) beside `.bpx-player-ctrl-volume-box`
- **v0.2.2:** fix broken layout — side card beside `.bpx-player-ctrl-volume-box` (not in-flow into narrow vertical menu)
- **v0.2.1:** move「增强」slider into native volume popover (`.bpx-player-ctrl-volume-box`)
- **v0.2.0:** stop hijacking native volume bar (MutationObserver paint loop froze the page)
- GainNode boost only; never rewrite B站 volume number/progress DOM

### Added

- Userscript volume boost via Web Audio
- Volume model unit tests (`npm test`)
- Playwright E2E smoke test (`npm run test:e2e`)
- Project scaffold, design spec, implementation plan
- README links to GreasyFork community alternatives
