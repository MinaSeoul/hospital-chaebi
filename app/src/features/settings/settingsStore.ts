import { useSyncExternalStore } from 'react';

import { readStored, writeStored } from '../schedule/storage';
import { DEFAULT_SETTINGS, parseSettings, type Settings } from './settingsModel';

/** 앱 설정을 기기에 저장한다. 화면은 useSettings()와 updateSettings()만 쓴다. */
const FILE = 'settings';
let state: Settings = DEFAULT_SETTINGS;
let touched = false;
const listeners = new Set<() => void>();
let persistence = Promise.resolve();

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** 앱이 시작될 때 저장된 설정을 한 번 읽어 온다. 읽는 동안 사용자가 먼저 바꾼 값이 있으면 그 값을 지킨다. */
const ready = readStored(FILE).then(raw => {
  if (touched) return;
  state = parseSettings(raw);
  listeners.forEach(l => l());
}).catch(() => undefined);

export function useSettings(): Settings {
  return useSyncExternalStore(subscribe, () => state, () => state);
}

export function updateSettings(patch: Partial<Settings>): void {
  touched = true;
  state = { ...state, ...patch };
  listeners.forEach(l => l());
  const saved = JSON.stringify(state);
  persistence = persistence.catch(() => undefined).then(() => ready).then(() => writeStored(saved, FILE));
}
