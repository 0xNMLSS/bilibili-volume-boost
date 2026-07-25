export function chooseBoostMode(canCreateMediaElementSource) {
  return canCreateMediaElementSource ? 'own-graph' : 'fallback-native';
}
