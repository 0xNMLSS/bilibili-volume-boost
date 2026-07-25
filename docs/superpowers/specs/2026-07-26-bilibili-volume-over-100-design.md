# B站主音量条突破 100% — Design Spec

**Date:** 2026-07-26  
**Status:** Draft for review  
**Repo:** `C:\Users\Nokk\bilibili-volume-boost` (independent of `unblockbilioversealimit`)

## Problem

Bilibili HTML5 player volume slider caps at 100%. Browser `HTMLMediaElement.volume` is hard-capped at `1.0`. Quiet videos need amplification beyond that.

Native「视频音效调节 → 音量增强」already boosts via Web Audio (`-12dB`…`+12dB`), but the **main volume bar** still stops at 100%. Desired UX: drag the main bar past 100% and show `150%` / `200%`.

## Goals

- Main volume control (slider + scroll / keyboard if already wired by B站) can go above 100%.
- UI shows logical percent (e.g. `150%`, `200%`).
- Actual loudness above 100% comes from a `GainNode`, not from `video.volume > 1`.
- Persist last logical volume across navigations in the same browser profile.
- Ship as a Tampermonkey / Violentmonkey userscript (same distribution style as the AV-shell script).

## Non-goals (v1)

- Redesigning or replacing「视频音效调节」UI.
- Live room player (`live.bilibili.com`) — out of scope unless trivial reuse later.
- System / OS volume control.
- Loudness normalization / auto-gain.
- Breaking browser autoplay policies beyond normal user gesture paths.

## Assumptions (confirm on review)

| # | Assumption | Default |
|---|------------|---------|
| A1 | Max logical volume | **200%** |
| A2 | Page scope | `www.bilibili.com/video/*`, `www.bilibili.com/bangumi/play/*`, `player.bilibili.com/player.html*` |
| A3 | Persistence | `localStorage` key `bili-vol-boost:logical` |
| A4 | Coexistence with「音量增强」 | Prefer **not stealing** MediaElementSource when B站 already owns it; see Architecture |
| A5 | Mute button | Mute still forces audible output to 0; restoring unmute restores last logical volume |

## Volume model

Introduce **logical volume** `L` in percent: `0 ≤ L ≤ MAX` where `MAX = 200`.

| Range | `video.volume` | Boost gain (linear) | Heard ≈ |
|-------|----------------|---------------------|---------|
| `0 < L ≤ 100` | `L / 100` | `1` | normal |
| `100 < L ≤ MAX` | `1` | `L / 100` | amplified |
| muted | unchanged (keep last `L`) | effective 0 | silence |

Conversion helpers (pure, unit-testable):

```js
function splitLogical(L, max = 200) {
  const clamped = Math.min(max, Math.max(0, L));
  if (clamped <= 100) return { elementVolume: clamped / 100, gain: 1 };
  return { elementVolume: 1, gain: clamped / 100 };
}

function logicalFromParts(elementVolume, gain, max = 200) {
  const g = Math.max(0, gain);
  if (g > 1 + 1e-6) return Math.min(max, g * 100);
  return Math.min(100, Math.max(0, elementVolume) * 100);
}
```

`+6 dB ≈ 200%` linear gain — stays inside B站 native「音量增强」range if we ever fall back to driving it.

## Architecture

```
[logical L] ──► applyVolume(L)
                  ├─ video.volume = elementVolume
                  └─ gainNode.gain.value = gain

UI (slider / tooltip / percent text) ◄── formatPercent(L)
```

### Audio graph (preferred)

1. Find player `<video>` (bpx player: under `.bpx-player-container` / `#bilibili-player`).
2. Ensure one `AudioContext` + one `GainNode` owned by the script.
3. Connect path: `MediaElementSource(video) → GainNode → destination`.

**Conflict:** B站「音效调节」also calls `createMediaElementSource(video)`. A second call throws `InvalidStateError`.

**v1 coexistence strategy (ordered):**

1. **Lazy own graph:** If `createMediaElementSource` succeeds, use our GainNode.
2. **If it fails** (B站 already owns the element): do **not** fight for the source. Instead, map excess `L > 100` onto the existing「音量增强」gain if discoverable (hook slider / stored gain), **or** splice via `AudioNode.prototype.connect` patch only when we can insert our GainNode into an existing chain without double-destination.
3. Document: if both graphs cannot be reconciled on a given build, prefer our boost and leave native EQ presets as best-effort / known limitation.

Keep the conflict path behind a small adapter (`AudioBoostBackend`) so the UI layer only talks `setLogical(L)` / `getLogical()`.

### UI hooking

B站 volume UI is typically under `.bpx-player-ctrl-volume` (exact selectors may drift — probe at implement time).

Required UI behaviors:

1. **Slider range:** Extend the interactive range so the thumb can travel past the old 100% mark up to `MAX` (stretch track mapping: pixel position → `L`).
2. **Percent label / tooltip:** When B站 shows `100%` (or equivalent), replace / overlay with `Math.round(L) + '%'`.
3. **Wheel / drag:** Intercept the same events B站 uses for volume, compute `L`, call `applyVolume(L)`, then update UI; prevent B站 from clamping back to 100 when `L > 100`.
4. **Player rebuild:** Re-bind on SPA navigations / player remount (`MutationObserver` or hook history).

Do **not** invent a second floating volume panel in v1.

### Persistence

- On `applyVolume(L)`, write `L` to `localStorage`.
- On player ready, read and apply (respect mute state).
- Changing videos in SPA should keep `L` unless user muted.

### Script packaging

Single userscript file (same style as sibling project):

- `@name` B站播放器音量突破100%
- `@match` video / bangumi / embed player hosts above
- `@run-at document-start` or `document-idle` (prefer idle unless early hooks needed)
- `@grant none` if possible
- Console prefix: `Bili Vol Boost`

## Components / files (planned)

| Path | Responsibility |
|------|----------------|
| `bilibili_volume_boost.user.js` | Userscript entry: matches, bootstrap, player observe |
| `src/volume-model.js` | Pure `splitLogical` / `logicalFromParts` / clamp (inlined into userscript for GF publish, or built) |
| `src/audio-boost.js` | AudioContext / GainNode / fallback adapter |
| `src/ui-volume-hook.js` | Slider / label / event interception |
| `tests/volume-model.test.mjs` | Node assert tests for pure math |
| `README.md` | Install, max %, known conflicts |
| `CHANGELOG.md` | Keep a Changelog |
| `package.json` | Minimal test script (`node --test`) |

**Publish shape:** Greasy Fork wants one file — plan either (a) single self-contained `.user.js`, or (b) tiny build that concatenates `src/*` into the userscript. Prefer **(a) single file** for v1 (lazy); keep pure functions copy-pastable and mirrored in `tests/`.

## Error handling

- No `<video>` yet → wait / observe; no throw.
- `AudioContext` suspended → resume on first user gesture (click/keydown on player).
- `createMediaElementSource` fails → enter fallback path; log once.
- Clipping / distortion at high gain → user responsibility; optional soft-cap warning in README only.

## Testing

1. **Unit:** `splitLogical` / `logicalFromParts` round-trip for `0, 50, 100, 150, 200`.
2. **Manual:** open a quiet BV; drag past 100; confirm label `150%`/`200%` and audible boost; reload page; value restored; mute/unmute; enable「音量增强」and note coexistence behavior.

## Success criteria

- [ ] Slider can rest above 100% with visible `>100%` label.
- [ ] At 200%, loudness ≈ 2× vs 100% on the same video (subjectively / VU if available).
- [ ] Reload restores logical volume.
- [ ] Mute still silences; unmute restores prior `L`.
- [ ] Does not break normal ≤100% volume behavior.

## Open questions for reviewer

1. Is **200%** enough, or should MAX be **300%** / **400%** (still ≤ +12 dB)?
2. Include bangumi pages in v1, or video-only first?
3. OK to ship as **one** `.user.js` with inlined helpers (no bundler)?
