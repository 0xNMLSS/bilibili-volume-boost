/**
 * Playwright smoke test for bilibili_volume_boost.user.js (Node)
 * Usage: npm run test:e2e
 * Prefer Python runner if Node/npm missing: npm run test:e2e:py
 */
import { chromium } from 'playwright';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');
const USERSCRIPT = path.join(ROOT, 'bilibili_volume_boost.user.js');
const TEST_URL = process.env.BILI_TEST_URL || 'https://www.bilibili.com/video/BV1GJ411x7h7/';

function extractUserscriptBody(source) {
  const end = source.indexOf('// ==/UserScript==');
  if (end === -1) throw new Error('Invalid userscript header');
  return source.slice(end + '// ==/UserScript=='.length).trim();
}

const body = extractUserscriptBody(fs.readFileSync(USERSCRIPT, 'utf8'));
const logs = [];

const browser = await chromium.launch({
  channel: process.env.PW_CHANNEL || 'chrome',
  headless: process.env.PW_HEADLESS !== '0',
  args: ['--disable-blink-features=AutomationControlled', '--autoplay-policy=no-user-gesture-required'],
});

const context = await browser.newContext({
  locale: 'zh-CN',
  viewport: { width: 1400, height: 900 },
});

await context.addInitScript(() => {
  try {
    localStorage.setItem('bili-vol-boost:debug', '1');
  } catch {
    /* ignore */
  }
});
await context.addInitScript({ content: body });

const page = await context.newPage();
page.on('console', (msg) => {
  const text = msg.text();
  logs.push({ type: msg.type(), text });
  if (text.includes('Bili Vol Boost') || msg.type() === 'error') {
    console.log(`[console:${msg.type()}]`, text);
  }
});

console.log('Navigating to', TEST_URL);
await page.goto(TEST_URL, { waitUntil: 'domcontentloaded', timeout: 90_000 });
await page.waitForSelector('video', { timeout: 60_000 });
await page.waitForTimeout(5000);
await page.locator('video').first().click({ force: true }).catch(() => {});

const backend = await page.evaluate(async () => {
  const deadline = Date.now() + 15_000;
  while (Date.now() < deadline) {
    const b = window.__biliVolBoost;
    if (b?.setBoost) {
      b.setBoost(2);
      const video = document.querySelector('video');
      const g = video ? b.graphs?.get(video) : null;
      return {
        ok: true,
        gain: b.loadGain(),
        gainNode: g?.gain?.gain?.value ?? null,
        videoVolume: video?.volume ?? null,
      };
    }
    await new Promise((r) => setTimeout(r, 200));
  }
  return { ok: false, reason: '__biliVolBoost not exposed' };
});

console.log('backend', backend);
assert.equal(backend.ok, true, backend.reason || 'backend missing');
assert.ok(Math.abs(backend.gain - 2) < 1e-6);

const stored = await page.evaluate(() => localStorage.getItem('bili-vol-boost:gain'));
assert.ok(stored === '2' || stored === '2.0', `storage=${stored}`);

await page.locator('.bpx-player-ctrl-volume').first().hover({ timeout: 15_000 });
await page.waitForTimeout(1000);
const panel = page.locator('#bili-vol-boost-panel');
await panel.waitFor({ state: 'visible', timeout: 10_000 });
const num = (await panel.locator('.bvb-num').innerText()).trim();
console.log('boost panel number:', num);
assert.ok(Number(num) >= 100);

const box = await panel.locator('.bvb-track').boundingBox();
assert.ok(box);
await page.mouse.move(box.x + box.width / 2, box.y + box.height * 0.1);
await page.mouse.down();
await page.mouse.move(box.x + box.width / 2, box.y + 2, { steps: 8 });
await page.mouse.up();
await page.waitForTimeout(300);
const numAfter = (await panel.locator('.bvb-num').innerText()).trim();
console.log('boost after drag:', numAfter);
assert.ok(Number(numAfter) >= 150);

const boostLogs = logs.filter((l) => l.text.includes('Bili Vol Boost'));
assert.ok(boostLogs.some((l) => l.text.includes('loaded')));

const screenshotPath = path.join(ROOT, 'debug', 'volume-boost-e2e.png');
fs.mkdirSync(path.dirname(screenshotPath), { recursive: true });
await page.screenshot({ path: screenshotPath, fullPage: false });
console.log('Screenshot:', screenshotPath);
console.log('\n=== E2E PASS ===');
await browser.close();
