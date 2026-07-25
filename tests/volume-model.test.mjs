import assert from 'node:assert/strict';
import test from 'node:test';
import {
  splitLogical,
  logicalFromParts,
  clampLogical,
  formatPercent,
} from './volume-model.mjs';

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

test('200% is +6dB linear gain 2', () => {
  assert.equal(splitLogical(200).gain, 2);
});
