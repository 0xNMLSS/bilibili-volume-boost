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

export function formatPercent(L, max = 200) {
  return `${Math.round(clampLogical(L, max))}%`;
}
