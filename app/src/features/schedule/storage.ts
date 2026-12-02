import * as FileSystem from 'expo-file-system/legacy';
import { Platform } from 'react-native';
import { LocalStorageGuard } from '../../utils/localStorageGuard';

function keyOf(name: string) { return `hospital-chaebi/${name}.v1`; }
function filePath(name: string): string {
  if (!FileSystem.documentDirectory) throw new Error('Device storage unavailable');
  return `${FileSystem.documentDirectory}${name}.json`;
}
function webStorage(): Storage {
  if (!globalThis.localStorage) throw new Error('Browser storage unavailable');
  return globalThis.localStorage;
}

export const storageGuard = new LocalStorageGuard({
  async read(name) {
    if (Platform.OS === 'web') return webStorage().getItem(keyOf(name));
    const path = filePath(name);
    const info = await FileSystem.getInfoAsync(path);
    return info.exists ? await FileSystem.readAsStringAsync(path) : null;
  },
  async write(name, text) {
    if (Platform.OS === 'web') webStorage().setItem(keyOf(name), text);
    else await FileSystem.writeAsStringAsync(filePath(name), text);
  },
}, text => { JSON.parse(text); });

export function readStored(name = 'schedules'): Promise<string | null> { return storageGuard.read(name); }
export function writeStored(text: string, name = 'schedules'): Promise<void> { return storageGuard.write(name, text); }
