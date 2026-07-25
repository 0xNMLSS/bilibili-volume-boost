# B站主音量条突破 100% Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship a Tampermonkey userscript that lets Bilibili’s main player volume bar go past 100% (UI shows 150%/200%) by applying Web Audio gain above 100%.

**Architecture:** Logical volume `L` (0–200) maps to `video.volume` + `GainNode`. Pure math is unit-tested; userscript observes the bpx player, hooks the volume UI, and owns an `AudioBoostBackend` with a fallback when B站 already called `createMediaElementSource`.

**Tech Stack:** Vanilla JS userscript, Node.js built-in test runner (`node --test`), optional Playwright later for smoke only if needed.

## Global Constraints

- Max logical volume `MAX = 200` (percent).
- Scope: `www.bilibili.com/video/*`, `www.bilibili.com/bangumi/play/*`, `player.bilibili.com/player.html*`.
- Persist key: `localStorage['bili-vol-boost:logical']`.
- Console prefix: `Bili Vol Boost`.
- v1 = **single self-contained** `bilibili_volume_boost.user.js` (no bundler); mirror pure helpers in `tests/`.
- Do not redesign「视频音效调节」; document coexistence limits in README.
- Code/comments/commits in English; user-facing script name may be Chinese.
- No secrets / real PII in repo.

## File structure

| Path | Role |
|------|------|
| `package.json` | `test` script via `node --test` |
| `tests/volume-model.test.mjs` | Pure volume math tests |
| `bilibili_volume_boost.user.js` | Full userscript (model + audio + UI + bootstrap) |
| `README.md` | Install + usage + known limits |
| `CHANGELOG.md` | Keep a Changelog `[Unreleased]` |

---

### Task 1: Scaffold + volume model tests

**Files:**
- Create: `package.json`
- Create: `tests/volume-model.test.mjs`
- Create: `bilibili_volume_boost.user.js` (volume model helpers only at first)
- Create: `README.md` (stub)
- Create: `CHANGELOG.md` (stub)

**Interfaces:**
- Produces: `splitLogical(L, max?) → { elementVolume, gain }`, `logicalFromParts(elementVolume, gain, max?) → number`, `clampLogical(L, max?) → number`, `formatPercent(L) → string`

- [ ] **Step 1: Write `package.json`**

```json
{
  "name": "bilibili-volume-boost",
  "private": true,
  "type": "module",
  "scripts": {
    "test": "node --test tests/**/*.test.mjs"
  }
}
```

- [ ] **Step 2: Write failing tests**

Create `tests/volume-model.test.mjs`:

```js
import assert from 'node:assert/strict';
import test from 'node:test';
import {
  splitLogical,
  logicalFromParts,
  clampLogical,
  formatPercent,
} from '../bilibili_volume_boost.user.js';

test('splitLogical at and below 100 uses element volume only', () => {
  assert.deepEqual(splitLogical(0), { elementVolume: 0, gain: 1 });
  assert.deepEqual(splitLogical(50), { elementVolume: 0.5, gain: 1 });
  assert.deepEqual(splitLogical(100), { elementVolume: 1, gain: 1 });
});

test('splitLogical above 100 uses gain', () => {
  assert.deepEqual(splitLogical(150), { elementVolume: 1, gain: 1.5 });
  assert.deepEqual(splitLogical(200), { elementVolume: 1, gain: 2 });
});

test('splitLogical clamps to max', () => {
  assert.deepEqual(splitLogical(999, 200), { elementVolume: 1, gain: 2 });
  assert.deepEqual(splitLogical(-10), { elementVolume: 0, gain: 1 });
});

test('logicalFromParts round-trips', () => {
  for (const L of [0, 50, 100, 150, 200]) {
    const parts = splitLogical(L);
    assert.equal(Math.round(logicalFromParts(parts.elementVolume, parts.gain)), L);
  }
});

test('formatPercent', () => {
  assert.equal(formatPercent(150.4), '150%');
  assert.equal(formatPercent(200), '200%');
});

test('clampLogical', () => {
  assert.equal(clampLogical(250), 200);
  assert.equal(clampLogical(-1), 0);
});
```

Note: exporting named functions from a `.user.js` IIFE is awkward. Prefer extracting pure functions to a tiny module **imported only by tests**, and **duplicate the same function bodies** inside the userscript — OR export via:

```js
// at bottom of userscript when running under Node:
export { splitLogical, logicalFromParts, clampLogical, formatPercent };
```

Userscript managers ignore ESM `export` if the file is wrapped; for Node `--test`, use a **separate** `tests/volume-model.mjs` that holds the canonical pure functions, and have the userscript **inline a verbatim copy**. Simplest for v1:

- Create `tests/volume-model.mjs` with the four functions (canonical for tests).
- Task 1 tests import from `./volume-model.mjs`.
- Later tasks paste the same functions into the userscript and add a comment: `// synced with tests/volume-model.mjs`.

**Adjust Step 2 import to:**

```js
import {
  splitLogical,
  logicalFromParts,
  clampLogical,
  formatPercent,
} from './volume-model.mjs';
```

- [ ] **Step 3: Run tests — expect FAIL**

Run: `npm test`  
Expected: FAIL (module not found / functions missing)

- [ ] **Step 4: Implement `tests/volume-model.mjs`**

```js
export function clampLogical(L, max = 200) {
  return Math.min(max, Math.max(0, Number(L) || 0));
}

export function splitLogical(L, max = 200) {
  const clamped = clampLogical(L, max);
  if (clamped <= 100) return { elementVolume: clamped / 100, gain: 1 };
  return { elementVolume: 1, gain: clamped / 100 };
}

export function logicalFromParts(elementVolume, gain, max = 200) {
  const g = Math.max(0, Number(gain) || 0);
  if (g > 1 + 1e-6) return clampLogical(g * 100, max);
  return clampLogical((Number(elementVolume) || 0) * 100, 100);
}

export function formatPercent(L) {
  return `${Math.round(clampLogical(L))}%`;
}
```

- [ ] **Step 5: Run tests — expect PASS**

Run: `npm test`  
Expected: all tests PASS

- [ ] **Step 6: Stub docs + empty userscript header**

`README.md`:

```md
# B站播放器音量突破100%

Tampermonkey userscript: extend Bilibili main volume bar past 100% (up to 200%).

See `docs/superpowers/specs/2026-07-26-bilibili-volume-over-100-design.md`.

## Install

1. Install Tampermonkey
2. Create new script → paste `bilibili_volume_boost.user.js`
3. Open any BV video and drag volume past 100%
```

`CHANGELOG.md`:

```md
# Changelog

## [Unreleased]

### Added

- Project scaffold, volume model, userscript (WIP)
```

`bilibili_volume_boost.user.js` (header only for now):

```js
// ==UserScript==
// @name         B站播放器音量突破100%
// @namespace    https://github.com/0xNMLSS
// @version      0.1.0
// @description  Extend Bilibili main volume bar past 100% (up to 200%) via Web Audio gain.
// @author       0xNMLSS
// @match        *://www.bilibili.com/video/*
// @match        *://www.bilibili.com/bangumi/play/*
// @match        *://player.bilibili.com/player.html*
// @run-at       document-idle
// @grant        none
// @license      MIT
// ==/UserScript==

(function () {
  'use strict';
  // synced with tests/volume-model.mjs
  const MAX = 200;
  const STORAGE_KEY = 'bili-vol-boost:logical';
  const LOG = (...a) => console.debug('[Bili Vol Boost]', ...a);

  function clampLogical(L, max = MAX) {
    return Math.min(max, Math.max(0, Number(L) || 0));
  }
  function splitLogical(L, max = MAX) {
    const clamped = clampLogical(L, max);
    if (clamped <= 100) return { elementVolume: clamped / 100, gain: 1 };
    return { elementVolume: 1, gain: clamped / 100 };
  }
  function logicalFromParts(elementVolume, gain, max = MAX) {
    const g = Math.max(0, Number(gain) || 0);
    if (g > 1 + 1e-6) return clampLogical(g * 100, max);
    return clampLogical((Number(elementVolume) || 0) * 100, 100);
  }
  function formatPercent(L) {
    return `${Math.round(clampLogical(L))}%`;
  }

  LOG('loaded');
})();
```

- [ ] **Step 7: Commit**

```bash
git add package.json tests/volume-model.mjs tests/volume-model.test.mjs bilibili_volume_boost.user.js README.md CHANGELOG.md docs
git commit -m "feat: scaffold volume model and tests"
```

---

### Task 2: AudioBoostBackend (GainNode + fallback stub)

**Files:**
- Modify: `bilibili_volume_boost.user.js`
- Create: `tests/audio-boost-logic.test.mjs` (pure decide-path helper only)

**Interfaces:**
- Consumes: `splitLogical`
- Produces: `createAudioBoostBackend()` → `{ attach(video), setLogical(L), getLogical(), setMuted(boolean), dispose() }`
- Produces: `chooseBoostMode(canCreateMediaElementSource)` → `'own-graph' | 'fallback-native'`

- [ ] **Step 1: Write failing mode helper test**

`tests/audio-boost-logic.test.mjs`:

```js
import assert from 'node:assert/strict';
import test from 'node:test';
import { chooseBoostMode } from './audio-boost-logic.mjs';

test('chooseBoostMode', () => {
  assert.equal(chooseBoostMode(true), 'own-graph');
  assert.equal(chooseBoostMode(false), 'fallback-native');
});
```

- [ ] **Step 2: Run — expect FAIL**

Run: `node --test tests/audio-boost-logic.test.mjs`  
Expected: FAIL module not found

- [ ] **Step 3: Implement `tests/audio-boost-logic.mjs` + wire backend in userscript**

`tests/audio-boost-logic.mjs`:

```js
export function chooseBoostMode(canCreateMediaElementSource) {
  return canCreateMediaElementSource ? 'own-graph' : 'fallback-native';
}
```

In userscript, add (inside IIFE):

```js
function chooseBoostMode(canCreate) {
  return canCreate ? 'own-graph' : 'fallback-native';
}

function createAudioBoostBackend() {
  let video = null;
  let ctx = null;
  let source = null;
  let gainNode = null;
  let mode = 'own-graph';
  let logical = 100;
  let muted = false;

  function ensureGraph(v) {
    if (gainNode && video === v) return;
    disposeGraphOnly();
    video = v;
    try {
      ctx = new (window.AudioContext || window.webkitAudioContext)();
      source = ctx.createMediaElementSource(v);
      gainNode = ctx.createGain();
      source.connect(gainNode);
      gainNode.connect(ctx.destination);
      mode = 'own-graph';
    } catch (err) {
      mode = 'fallback-native';
      LOG('own-graph failed, fallback-native', err);
      // fallback: only drive video.volume for L<=100; for L>100 set video.volume=1
      // and leave a TODO hook for native 音量增强 if discovered
      gainNode = null;
      source = null;
    }
  }

  function resume() {
    if (ctx && ctx.state === 'suspended') void ctx.resume();
  }

  function apply() {
    if (!video) return;
    const { elementVolume, gain } = splitLogical(logical);
    video.volume = muted ? 0 : elementVolume;
    if (gainNode) gainNode.gain.value = muted ? 0 : gain;
    else if (!muted && logical > 100) {
      // fallback ceiling: element already at 1; cannot boost without graph
      video.volume = 1;
    }
  }

  return {
    attach(v) {
      if (!(v instanceof HTMLMediaElement)) return;
      ensureGraph(v);
      apply();
    },
    setLogical(L) {
      logical = clampLogical(L);
      try {
        localStorage.setItem(STORAGE_KEY, String(logical));
      } catch {}
      apply();
      resume();
    },
    getLogical() {
      return logical;
    },
    setMuted(m) {
      muted = Boolean(m);
      apply();
    },
    getMode() {
      return mode;
    },
    dispose() {
      disposeGraphOnly();
      video = null;
    },
  };

  function disposeGraphOnly() {
    try {
      source && source.disconnect();
      gainNode && gainNode.disconnect();
      ctx && ctx.close();
    } catch {}
    source = null;
    gainNode = null;
    ctx = null;
  }
}
```

- [ ] **Step 4: Run unit tests**

Run: `npm test`  
Expected: PASS (model + chooseBoostMode)

- [ ] **Step 5: Commit**

```bash
git add tests/audio-boost-logic.mjs tests/audio-boost-logic.test.mjs bilibili_volume_boost.user.js
git commit -m "feat: add AudioBoostBackend with own-graph fallback"
```

---

### Task 3: Persistence load + player video discovery

**Files:**
- Modify: `bilibili_volume_boost.user.js`

**Interfaces:**
- Consumes: `createAudioBoostBackend`
- Produces: `findPlayerVideo() → HTMLVideoElement | null`, `loadStoredLogical() → number`, `watchPlayer(onVideo)`

- [ ] **Step 1: Add helpers in userscript**

```js
function loadStoredLogical() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw == null) return 100;
    return clampLogical(parseFloat(raw));
  } catch {
    return 100;
  }
}

function findPlayerVideo() {
  const root =
    document.querySelector('.bpx-player-container') ||
    document.querySelector('#bilibili-player') ||
    document.querySelector('#playerWrap') ||
    document;
  return root.querySelector('video') || document.querySelector('video');
}

function watchPlayer(onVideo) {
  let current = null;
  const tick = () => {
    const v = findPlayerVideo();
    if (v && v !== current) {
      current = v;
      onVideo(v);
    }
  };
  tick();
  const mo = new MutationObserver(tick);
  mo.observe(document.documentElement, { childList: true, subtree: true });
  return () => mo.disconnect();
}
```

- [ ] **Step 2: Bootstrap**

```js
const backend = createAudioBoostBackend();
backend.setLogical(loadStoredLogical());

watchPlayer((video) => {
  backend.attach(video);
  backend.setLogical(backend.getLogical());
  LOG('attached', backend.getMode(), formatPercent(backend.getLogical()));
});

document.addEventListener(
  'pointerdown',
  () => {
    /* resume AudioContext via setLogical no-op path */
    backend.setLogical(backend.getLogical());
  },
  { once: true, capture: true },
);
```

- [ ] **Step 3: Manual smoke checklist (no automated browser in this task)**

Verify in Tampermonkey on a BV page:

1. Console shows `[Bili Vol Boost] loaded` and `attached own-graph 100%` (or stored value).
2. In console: run conceptually by temporarily exposing `window.__biliVolBoost = backend` for debug, call `setLogical(200)` and hear boost; remove expose before release commit if undesired — keep a `unsafeWindow`/`window` debug flag `localStorage bili-vol-boost:debug=1` instead:

```js
if (localStorage.getItem('bili-vol-boost:debug') === '1') {
  window.__biliVolBoost = backend;
}
```

- [ ] **Step 4: Commit**

```bash
git add bilibili_volume_boost.user.js
git commit -m "feat: attach boost backend to bilibili player video"
```

---

### Task 4: Hook main volume UI past 100%

**Files:**
- Modify: `bilibili_volume_boost.user.js`
- Modify: `README.md`
- Modify: `CHANGELOG.md`

**Interfaces:**
- Consumes: `backend.setLogical/getLogical`, `formatPercent`
- Produces: `hookVolumeUi(backend)` — binds slider mapping + percent label

- [ ] **Step 1: Probe selectors (manual)**

On a live BV page, confirm actual nodes (write findings into a short comment in the userscript). Expected starting points:

- `.bpx-player-ctrl-volume`
- volume bar / drag handle descendants (names drift — prefer closest interactive track under the control)
- any percent text node under the volume control

- [ ] **Step 2: Implement UI hook**

```js
function hookVolumeUi(backend) {
  const ROOT_SEL = '.bpx-player-ctrl-volume';
  let boundRoot = null;

  function percentEls(root) {
    return [...root.querySelectorAll('*')].filter((el) =>
      /^\s*\d{1,3}\s*%\s*$/.test(el.textContent || ''),
    );
  }

  function paint(root) {
    const label = formatPercent(backend.getLogical());
    for (const el of percentEls(root)) {
      if (el.childElementCount === 0) el.textContent = label;
    }
    // Optional: set CSS variable on root for progress width
    root.style.setProperty('--bili-vol-boost-pct', String(backend.getLogical() / MAX));
  }

  function logicalFromClientX(track, clientX) {
    const rect = track.getBoundingClientRect();
    if (rect.width <= 0) return backend.getLogical();
    const t = Math.min(1, Math.max(0, (clientX - rect.left) / rect.width));
    return clampLogical(t * MAX);
  }

  function bind(root) {
    if (!root || root === boundRoot) return;
    boundRoot = root;

    const onMove = (e) => {
      const track =
        root.querySelector('[class*="volume-bar"]') ||
        root.querySelector('[class*="Bar"]') ||
        root;
      if (!track) return;
      // Only remap when modifier path: always remap vertical/horizontal bar drags
      const L = logicalFromClientX(track, e.clientX);
      backend.setLogical(L);
      paint(root);
    };

    root.addEventListener(
      'pointerdown',
      (e) => {
        onMove(e);
        const move = (ev) => onMove(ev);
        const up = () => {
          window.removeEventListener('pointermove', move, true);
          window.removeEventListener('pointerup', up, true);
        };
        window.addEventListener('pointermove', move, true);
        window.addEventListener('pointerup', up, true);
      },
      true,
    );

    root.addEventListener(
      'wheel',
      (e) => {
        e.preventDefault();
        e.stopImmediatePropagation();
        const delta = e.deltaY > 0 ? -5 : 5;
        backend.setLogical(backend.getLogical() + delta);
        paint(root);
      },
      { passive: false, capture: true },
    );

    // Sync mute from video events
    paint(root);
  }

  const scan = () => {
    const root = document.querySelector(ROOT_SEL);
    if (root) bind(root);
  };
  scan();
  new MutationObserver(scan).observe(document.documentElement, {
    childList: true,
    subtree: true,
  });
}
```

**Important implementer note:** First live probe may require adjusting `logicalFromClientX` axis (B站 volume popover is often **vertical**). If the bar is vertical, use `clientY` and invert:

```js
const t = Math.min(1, Math.max(0, (rect.bottom - clientY) / rect.height));
```

Verify before commit; keep both horizontal/vertical detection by `rect.height > rect.width`.

- [ ] **Step 3: Wire mute**

```js
watchPlayer((video) => {
  backend.attach(video);
  backend.setLogical(backend.getLogical());
  video.addEventListener('volumechange', () => {
    backend.setMuted(video.muted);
    // When B站 sets volume while L<=100 and mode own-graph, optionally resync:
    if (!video.muted && backend.getLogical() <= 100) {
      const guessed = logicalFromParts(video.volume, 1);
      // only adopt if user moved native control — heuristic: ignore if gain path active
      if (backend.getLogical() <= 100) backend.setLogical(guessed);
    }
  });
});
hookVolumeUi(backend);
```

Refine the `volumechange` heuristic if it fights the slider: prefer updating UI paint only, and only adopt `video.volume` when `backend.getLogical() <= 100` and last input was not from our hook (flag `let ourWrite = false` around `apply`).

- [ ] **Step 4: Manual acceptance**

On BV page:

1. Drag volume to ~150% — label shows `150%`, louder than 100%.
2. Drag to 200% — label `200%`.
3. Reload — restores ~200%.
4. Mute — silence; unmute — back to prior `L`.
5. Wheel on volume control — steps by 5%.

- [ ] **Step 5: Update README + CHANGELOG**

README: document max 200%, debug flag, known conflict with「音效调节」when fallback mode.

CHANGELOG under Unreleased:

```md
### Added

- Userscript: main volume bar up to 200% with Web Audio gain
```

- [ ] **Step 6: Commit**

```bash
git add bilibili_volume_boost.user.js README.md CHANGELOG.md
git commit -m "feat: hook volume UI for logical levels above 100%"
```

---

### Task 5: Fallback polish + self-check + release notes

**Files:**
- Modify: `bilibili_volume_boost.user.js`
- Modify: `README.md`
- Modify: `CHANGELOG.md`

**Interfaces:**
- Consumes: backend `getMode()`
- Produces: one-time console warn in `fallback-native` when user requests `L > 100`; README conflict section finalized

- [ ] **Step 1: Fallback behavior**

When `mode === 'fallback-native'` and user sets `L > 100`:

1. Keep `video.volume = 1`.
2. Log once: cannot boost until page reload without native audio FX graph — or attempt to find B站 gain slider range and set equivalent dB:

```js
// dB = 20 * log10(L/100); 200% => ~+6dB
const db = 20 * Math.log10(Math.max(1e-6, L / 100));
```

If a stable selector for the「音量增强」slider appears during probe, set it; otherwise document limitation.

- [ ] **Step 2: Add assert self-check in `tests/volume-model.test.mjs`**

Already covered; add one loudness mapping comment test:

```js
test('200% is +6dB linear gain 2', () => {
  assert.equal(splitLogical(200).gain, 2);
});
```

- [ ] **Step 3: Run full tests**

Run: `npm test`  
Expected: PASS

- [ ] **Step 4: Final README success criteria checklist**

Mirror design success criteria as a short “Verify” section.

- [ ] **Step 5: Commit**

```bash
git add bilibili_volume_boost.user.js README.md CHANGELOG.md tests
git commit -m "fix: harden fallback mode and document limits"
```

---

## Plan self-review

1. **Spec coverage:** Goals (UI >100%, gain, persist, userscript) → Tasks 1–5. Coexistence → Task 2 + 5. Non-goals left out. Open questions remain for human (MAX / bangumi / single-file) — plan uses defaults from spec (200%, include bangumi, single file).
2. **Placeholders:** None intentional; UI selectors marked as probe-adjust because DOM drifts — implementer must replace after live probe in Task 4 Step 1.
3. **Type consistency:** `splitLogical` / `createAudioBoostBackend` / `STORAGE_KEY` / `MAX=200` consistent across tasks.
