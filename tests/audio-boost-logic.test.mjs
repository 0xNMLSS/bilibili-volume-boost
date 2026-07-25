import assert from 'node:assert/strict';
import test from 'node:test';
import { chooseBoostMode } from './audio-boost-logic.mjs';

test('chooseBoostMode', () => {
  assert.equal(chooseBoostMode(true), 'own-graph');
  assert.equal(chooseBoostMode(false), 'fallback-native');
});
