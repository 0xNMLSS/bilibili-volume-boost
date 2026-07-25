// ==UserScript==
// @name         B站播放器音量突破100%
// @namespace    https://github.com/0xNMLSS
// @version      0.3.4
// @description  Volume-popover shortcut for B站「音量增强」(-12~+12dB). Official FX only: prime with one real right-click, then silent-open via menu handler (no GainNode).
// @author       0xNMLSS
// @match        *://www.bilibili.com/video/*
// @match        *://www.bilibili.com/bangumi/play/*
// @match        *://player.bilibili.com/player.html*
// @run-at       document-start
// @grant        none
// @license      MIT
// ==/UserScript==

/**
 * v0.3.4
 * - Manual「视频音效调节」must stay visible (don't re-hide after user opens it)
 * v0.3.3
 * - No local GainNode; capture outList handler; prime with one right-click; silent-open
 * - Hide panel with display:block kept; drag = preview, commit on pointerup
 */
(function () {
  'use strict';

  /** @type {{fn: Function, target: EventTarget}|null} */
  let menuHandler = null;

  // Must run before player binds contextmenu mousedown
  const _add = EventTarget.prototype.addEventListener;
  EventTarget.prototype.addEventListener = function (type, listener, options) {
    if (type === 'mousedown' && typeof listener === 'function') {
      try {
        const src = Function.prototype.toString.call(listener);
        if (src.indexOf('outList') !== -1 || src.indexOf('menuList') !== -1) {
          menuHandler = { fn: listener, target: this };
        }
      } catch {
        /* ignore */
      }
    }
    return _add.call(this, type, listener, options);
  };

  const MIN_DB = -12;
  const MAX_DB = 12;
  const STORAGE_KEY = 'bili-vol-boost:db';
  const PANEL_ID = 'bili-vol-boost-panel';
  const STYLE_ID = 'bili-vol-boost-style';
  const HIDE_CLASS = 'bili-vol-boost-fx-hidden';
  const LOG = (...a) => console.debug('[Bili Vol Boost]', ...a);

  let desiredDb = 0;
  let openingFx = false;
  let dragging = false;
  let applying = false;
  let lastOfficialDb = null;
  let fxReady = false;
  let booted = false;
  /** User opened FX via real menu click — do not auto-hide. */
  let fxUserVisible = false;

  function clampDb(db) {
    const n = Number(db);
    if (!Number.isFinite(n)) return 0;
    return Math.min(MAX_DB, Math.max(MIN_DB, Math.round(n * 10) / 10));
  }

  function loadDb() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw == null) return 0;
      return clampDb(parseFloat(raw));
    } catch {
      return 0;
    }
  }

  function saveDb(db) {
    try {
      localStorage.setItem(STORAGE_KEY, String(db));
    } catch {
      /* ignore */
    }
  }

  function dbToRatio(db) {
    return (clampDb(db) - MIN_DB) / (MAX_DB - MIN_DB);
  }

  function ratioToDb(ratio) {
    return clampDb(MIN_DB + Math.min(1, Math.max(0, ratio)) * (MAX_DB - MIN_DB));
  }

  function formatDb(db) {
    const v = clampDb(db);
    return Number.isInteger(v) ? String(v) : v.toFixed(1);
  }

  function findVolumeBox() {
    return (
      document.querySelector('.bpx-player-ctrl-volume .bpx-player-ctrl-volume-box') ||
      document.querySelector('.bpx-player-ctrl-volume-box')
    );
  }

  function findVolumeBtn() {
    return document.querySelector('.bpx-player-ctrl-volume');
  }

  function findFxPanel() {
    return document.querySelector('.bl-audio-panel');
  }

  function findOfficialGainRoot() {
    return document.querySelector('.bl-audio-panel-left-gain-center');
  }

  function findAudioMenuItem() {
    return document.querySelector('.bpx-player-contextmenu [data-action="audio"]');
  }

  function menuPrimed() {
    return !!findAudioMenuItem();
  }

  function readOfficialDb() {
    const tip = document.querySelector(
      '.bl-audio-panel-left-gain-center .bui-thumb-tooltip',
    );
    if (!tip) return null;
    const n = parseFloat(String(tip.textContent).replace(/[^\d.+-]/g, ''));
    return Number.isFinite(n) ? clampDb(n) : null;
  }

  function ensureFxHideStyle() {
    if (document.getElementById('bili-vol-boost-fx-hide-css')) return;
    const s = document.createElement('style');
    s.id = 'bili-vol-boost-fx-hide-css';
    // ponytail: panel CSS default is display:none; keep block or gain track rect collapses
    s.textContent = `
.bl-audio-panel.${HIDE_CLASS} {
  display: block !important;
  opacity: 0 !important;
  pointer-events: none !important;
  position: fixed !important;
  left: 8px !important;
  top: 8px !important;
  z-index: -1 !important;
}
`;
    (document.head || document.documentElement).appendChild(s);
  }

  function hideFxPanel() {
    if (fxUserVisible) return;
    const panel = findFxPanel();
    if (!panel) return;
    ensureFxHideStyle();
    panel.classList.add(HIDE_CLASS);
    if (panel.style.display === 'none' || !panel.style.display) {
      panel.style.display = 'block';
    }
    document
      .querySelector('.bpx-player-contextmenu')
      ?.classList.remove('bpx-player-active');
  }

  function showFxPanel() {
    const panel = findFxPanel();
    if (!panel) return;
    panel.classList.remove(HIDE_CLASS);
    panel.style.display = 'block';
  }

  function reviveFxPanel() {
    if (fxUserVisible) {
      const root = findOfficialGainRoot();
      if (!root) return false;
      const track = root.querySelector('.bui-track') || root;
      const rect = track.getBoundingClientRect();
      return rect.width >= 2 && rect.height >= 1;
    }
    const panel = findFxPanel();
    if (!panel || !findOfficialGainRoot()) return false;
    ensureFxHideStyle();
    panel.style.display = 'block';
    panel.classList.add(HIDE_CLASS);
    const root = findOfficialGainRoot();
    const track = root.querySelector('.bui-track') || root;
    const rect = track.getBoundingClientRect();
    if (rect.width >= 2 && rect.height >= 1) {
      fxReady = true;
      return true;
    }
    return false;
  }

  /** Invoke official contextmenu outList.click(audio item). */
  function invokeAudioMenuAction() {
    const item = findAudioMenuItem();
    const ul = document.querySelector('.bpx-player-contextmenu');
    if (!item || !menuHandler) return false;
    const ev = new MouseEvent('mousedown', {
      bubbles: true,
      cancelable: true,
      button: 0,
      buttons: 1,
      view: window,
    });
    try {
      Object.defineProperty(ev, 'target', { get: () => item });
      Object.defineProperty(ev, 'srcElement', { get: () => item });
    } catch {
      /* ignore */
    }
    try {
      menuHandler.fn.call(ul || menuHandler.target, ev);
      return true;
    } catch (err) {
      LOG(err);
      return false;
    }
  }

  function fireSyntheticContextMenu() {
    const area =
      document.querySelector('.bpx-player-video-area') ||
      document.querySelector('.bpx-player-container');
    if (!area) return;
    const r = area.getBoundingClientRect();
    const x = r.left + r.width * 0.5;
    const y = r.top + r.height * 0.5;
    const fire = (type, button) => {
      area.dispatchEvent(
        new MouseEvent(type, {
          bubbles: true,
          cancelable: true,
          clientX: x,
          clientY: y,
          button,
          buttons: button === 2 ? 2 : 0,
          view: window,
        }),
      );
    };
    fire('mousedown', 2);
    fire('contextmenu', 2);
    fire('mouseup', 2);
  }

  function openOfficialFxPanel() {
    // Our shortcut path always wants the panel hidden
    fxUserVisible = false;
    if (reviveFxPanel()) return Promise.resolve(true);
    if (findOfficialGainRoot()) {
      hideFxPanel();
      fxReady = true;
      return Promise.resolve(true);
    }
    if (openingFx) {
      return new Promise((resolve) => {
        const t0 = Date.now();
        const id = setInterval(() => {
          if (reviveFxPanel() || findOfficialGainRoot()) {
            clearInterval(id);
            hideFxPanel();
            fxReady = true;
            resolve(true);
          } else if (Date.now() - t0 > 5000) {
            clearInterval(id);
            resolve(false);
          }
        }, 80);
      });
    }

    if (!menuPrimed()) {
      LOG('menu not primed — right-click player once');
      return Promise.resolve(false);
    }

    openingFx = true;
    return new Promise((resolve) => {
      try {
        fireSyntheticContextMenu();
        invokeAudioMenuAction();
        let tries = 0;
        const id = setInterval(() => {
          tries += 1;
          if (!findOfficialGainRoot()) {
            fireSyntheticContextMenu();
            invokeAudioMenuAction();
          }
          if (findOfficialGainRoot()) {
            clearInterval(id);
            hideFxPanel();
            openingFx = false;
            fxReady = true;
            LOG('official FX ready (silent handler)');
            resolve(true);
          } else if (tries > 30) {
            clearInterval(id);
            openingFx = false;
            resolve(false);
          }
        }, 80);
      } catch (err) {
        openingFx = false;
        LOG(err);
        resolve(false);
      }
    });
  }

  function firePointer(el, type, clientX, clientY) {
    const down = type === 'pointerdown' || type === 'mousedown';
    const opts = {
      bubbles: true,
      cancelable: true,
      composed: true,
      clientX,
      clientY,
      pointerId: 1,
      pointerType: 'mouse',
      buttons: down || type === 'pointermove' || type === 'mousemove' ? 1 : 0,
      view: window,
    };
    try {
      el.dispatchEvent(new PointerEvent(type, opts));
    } catch {
      /* ignore */
    }
    const map = { pointerdown: 'mousedown', pointerup: 'mouseup', pointermove: 'mousemove' };
    const mt = map[type];
    if (mt) el.dispatchEvent(new MouseEvent(mt, opts));
    if (type === 'pointerup') el.dispatchEvent(new MouseEvent('click', opts));
  }

  function applyOfficialDbNow(db) {
    if (applying) return false;
    const target = clampDb(db);
    if (lastOfficialDb != null && Math.abs(lastOfficialDb - target) < 0.05) return true;

    if (!findOfficialGainRoot()) {
      if (!reviveFxPanel()) return false;
    } else {
      hideFxPanel();
    }

    const root = findOfficialGainRoot();
    if (!root) return false;
    const track =
      root.querySelector('.bui-track') || root.querySelector('.bui-area') || root;
    const rect = track.getBoundingClientRect();
    if (rect.width < 2 || rect.height < 1) return false;

    applying = true;
    try {
      const ratio = dbToRatio(target);
      const x = rect.left + rect.width * Math.min(0.999, Math.max(0.001, ratio));
      const y = rect.top + rect.height / 2;
      firePointer(track, 'pointerdown', x, y);
      firePointer(track, 'pointermove', x, y);
      firePointer(track, 'pointerup', x, y);
      lastOfficialDb = target;
      fxReady = true;
      return true;
    } finally {
      setTimeout(() => {
        applying = false;
      }, 0);
    }
  }

  function commitDb(db) {
    const target = clampDb(db);
    desiredDb = target;
    saveDb(target);
    paintOurUi(target);

    if (findOfficialGainRoot() || reviveFxPanel()) {
      return Promise.resolve(applyOfficialDbNow(target));
    }

    return openOfficialFxPanel().then((opened) => {
      if (!opened) return false;
      return applyOfficialDbNow(target);
    });
  }

  function ensureStyle() {
    if (document.getElementById(STYLE_ID)) return;
    const style = document.createElement('style');
    style.id = STYLE_ID;
    style.textContent = `
#${PANEL_ID} {
  position: absolute; right: 100%; top: 0; bottom: 0; z-index: 40;
  box-sizing: border-box; padding-right: 6px; display: flex;
  writing-mode: horizontal-tb; direction: ltr; pointer-events: auto; cursor: pointer;
  background: transparent;
}
#${PANEL_ID} .bvb-card {
  box-sizing: border-box; width: 32px; height: 100%; padding: 8px 0 10px;
  border-radius: 2px; background: rgba(20,20,20,.9); color: #fff;
  display: flex; flex-direction: column; align-items: center; user-select: none;
}
#${PANEL_ID} .bvb-num {
  flex: 0 0 auto; width: 100%; text-align: center; font-size: 11px;
  line-height: 16px; height: 16px; margin-bottom: 6px;
  font-variant-numeric: tabular-nums;
}
#${PANEL_ID} .bvb-track {
  position: relative; flex: 0 0 60px; width: 2px; height: 60px;
  margin: 0 auto; background: rgba(255,255,255,.3); border-radius: 1px;
}
#${PANEL_ID} .bvb-fill {
  position: absolute; left: 0; right: 0; bottom: 0; height: 0%;
  background: #00a1d6; border-radius: 1px; pointer-events: none;
}
#${PANEL_ID} .bvb-thumb {
  position: absolute; left: 50%; bottom: 0; width: 12px; height: 12px;
  margin-left: -6px; border-radius: 50%; background: #00a1d6;
  box-shadow: 0 0 0 1px rgba(0,0,0,.15); pointer-events: none;
}
.bpx-player-ctrl-volume-box { overflow: visible !important; }
`;
    (document.head || document.documentElement).appendChild(style);
  }

  function paintOurUi(db) {
    const panel = document.getElementById(PANEL_ID);
    if (panel && typeof panel._bvbPaint === 'function') panel._bvbPaint(db);
  }

  function buildPanel() {
    ensureStyle();
    const wrap = document.createElement('div');
    wrap.id = PANEL_ID;

    const card = document.createElement('div');
    card.className = 'bvb-card';
    const num = document.createElement('div');
    num.className = 'bvb-num';
    const track = document.createElement('div');
    track.className = 'bvb-track';
    const fill = document.createElement('div');
    fill.className = 'bvb-fill';
    const thumb = document.createElement('div');
    thumb.className = 'bvb-thumb';
    track.append(fill, thumb);
    card.append(num, track);
    wrap.append(card);

    const paint = (db) => {
      const v = clampDb(db);
      const r = dbToRatio(v);
      num.textContent = formatDb(v);
      fill.style.height = `${r * 100}%`;
      thumb.style.bottom = `clamp(0px, calc(${r * 100}% - 6px), calc(100% - 12px))`;
    };

    const previewFromY = (clientY) => {
      const rect = track.getBoundingClientRect();
      if (rect.height <= 0) return desiredDb;
      const ratio = Math.min(1, Math.max(0, (rect.bottom - clientY) / rect.height));
      const db = ratioToDb(ratio);
      desiredDb = db;
      paint(db);
      return db;
    };

    wrap.addEventListener(
      'pointerdown',
      (e) => {
        e.preventDefault();
        e.stopPropagation();
        dragging = true;
        wrap.setPointerCapture?.(e.pointerId);
        previewFromY(e.clientY);
        if (!fxReady && !findOfficialGainRoot() && menuPrimed()) {
          void openOfficialFxPanel();
        } else if (findOfficialGainRoot()) {
          reviveFxPanel();
        }
      },
      true,
    );

    wrap.addEventListener(
      'pointermove',
      (e) => {
        if (!dragging) return;
        e.preventDefault();
        e.stopPropagation();
        previewFromY(e.clientY);
      },
      true,
    );

    const endDrag = (e) => {
      if (!dragging) return;
      dragging = false;
      try {
        wrap.releasePointerCapture?.(e.pointerId);
      } catch {
        /* ignore */
      }
      void commitDb(desiredDb);
    };
    wrap.addEventListener('pointerup', endDrag, true);
    wrap.addEventListener('pointercancel', endDrag, true);

    wrap.addEventListener(
      'wheel',
      (e) => {
        e.preventDefault();
        e.stopPropagation();
        desiredDb = clampDb(desiredDb + (e.deltaY > 0 ? -0.5 : 0.5));
        paint(desiredDb);
        void commitDb(desiredDb);
      },
      { passive: false, capture: true },
    );

    for (const type of ['mousedown', 'touchstart', 'click']) {
      wrap.addEventListener(type, (ev) => ev.stopPropagation(), true);
    }

    paint(desiredDb);
    wrap._bvbPaint = paint;
    return wrap;
  }

  function ensurePanel() {
    if (dragging || applying) return !!document.getElementById(PANEL_ID);
    const host = findVolumeBox();
    if (!host) return false;
    ensureStyle();
    let panel = document.getElementById(PANEL_ID);
    if (!panel) {
      panel = buildPanel();
      host.appendChild(panel);
      LOG('panel mounted');
    } else if (panel.parentElement !== host) {
      host.appendChild(panel);
    }
    return true;
  }

  function bindSpeakerHover() {
    const btn = findVolumeBtn();
    if (!btn || btn.dataset.bvbBound === '1') return;
    btn.dataset.bvbBound = '1';
    btn.addEventListener('pointerenter', () => {
      ensurePanel();
      paintOurUi(desiredDb);
    });
  }

  function tick() {
    if (dragging || applying || openingFx) return;
    bindSpeakerHover();
    ensurePanel();
  }

  function onReady() {
    if (booted) return;
    booted = true;
    desiredDb = loadDb();

    // After a real right-click, menu items stay in DOM → silent open becomes possible
    document.addEventListener(
      'contextmenu',
      () => {
        setTimeout(() => {
          if (menuPrimed()) paintOurUi(desiredDb);
        }, 0);
      },
      true,
    );

    // Trusted menu →「视频音效调节」: keep panel visible (script must not re-hide)
    document.addEventListener(
      'mousedown',
      (e) => {
        if (!e.isTrusted || !(e.target instanceof Element)) return;
        if (e.target.closest('[data-action="audio"]')) {
          fxUserVisible = true;
          setTimeout(() => showFxPanel(), 0);
          setTimeout(() => showFxPanel(), 120);
          return;
        }
        if (e.target.closest('.bl-audio-panel-close')) {
          fxUserVisible = false;
        }
      },
      true,
    );

    tick();

    let moScheduled = false;
    new MutationObserver((mutations) => {
      if (dragging || applying || moScheduled) return;
      let interesting = false;
      for (const m of mutations) {
        for (const n of m.addedNodes) {
          if (!(n instanceof Element)) continue;
          if (n.id === PANEL_ID || n.closest?.(`#${PANEL_ID}`)) continue;
          if (
            n.classList?.contains('bpx-player-ctrl-volume-box') ||
            n.classList?.contains('bpx-player-ctrl-volume') ||
            n.classList?.contains('bl-audio-panel') ||
            n.classList?.contains('bpx-player-contextmenu') ||
            n.querySelector?.(
              '.bpx-player-ctrl-volume-box, .bpx-player-ctrl-volume, .bl-audio-panel, .bpx-player-contextmenu',
            )
          ) {
            interesting = true;
            break;
          }
        }
        if (interesting) break;
      }
      if (!interesting) return;
      moScheduled = true;
      requestAnimationFrame(() => {
        moScheduled = false;
        tick();
        if (findOfficialGainRoot()) {
          fxReady = true;
          if (fxUserVisible) showFxPanel();
          else hideFxPanel();
          if (desiredDb !== 0 && !dragging && !fxUserVisible) {
            applyOfficialDbNow(desiredDb);
          }
        }
      });
    }).observe(document.documentElement, { childList: true, subtree: true });

    try {
      if (
        localStorage.getItem('bili-vol-boost:debug') === '1' ||
        window.__BILI_VOL_BOOST_E2E__ === true
      ) {
        window.__biliVolBoost = {
          commitDb,
          setOfficialDb: commitDb,
          readOfficialDb,
          loadDb,
          openOfficialFxPanel,
          showFxPanel,
          hideFxPanel,
          reviveFxPanel,
          menuPrimed,
          getMode: () => (fxReady || findOfficialGainRoot() ? 'official' : 'pending'),
          getMenuHandler: () => !!menuHandler,
        };
        console.log('[Bili Vol Boost] debug api ready');
      }
    } catch {
      /* ignore */
    }

    console.log('[Bili Vol Boost] loaded v0.3.4');
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', onReady, { once: true });
  } else {
    onReady();
  }
})();
