import * as FileSystem from 'expo-file-system/legacy';
import { Platform } from 'react-native';

/**
 * 일정 목록을 기기에 저장하고 불러온다. (앱을 다시 켜도 일정이 남도록)
 * - 웹: localStorage / 앱: 앱 전용 문서 폴더의 JSON 파일
 * 저장소를 확인할 수 없는 환경(비공개 창, 권한 문제)에서는 조용히 건너뛰고 메모리로만 동작한다.
 *
 * 앱 SQLite 저장이 구현되면 이 파일의 두 함수만 교체한다.
 */
/** name: 저장 항목 이름. 기본값 'schedules'는 기존 일정 목록과 같은 위치다. */
function keyOf(name: string) {
  return `hospital-chaebi/${name}.v1`;
}

function filePath(name: string): string | null {
  return FileSystem.documentDirectory ? `${FileSystem.documentDirectory}${name}.json` : null;
}

export async function readStored(name = 'schedules'): Promise<string | null> {
  try {
    if (Platform.OS === 'web') return globalThis.localStorage?.getItem(keyOf(name)) ?? null;
    const path = filePath(name);
    if (!path) return null;
    const info = await FileSystem.getInfoAsync(path);
    return info.exists ? await FileSystem.readAsStringAsync(path) : null;
  } catch {
    return null;
  }
}

export async function writeStored(text: string, name = 'schedules'): Promise<void> {
  try {
    if (Platform.OS === 'web') {
      globalThis.localStorage?.setItem(keyOf(name), text);
      return;
    }
    const path = filePath(name);
    if (path) await FileSystem.writeAsStringAsync(path, text);
  } catch {
    // 저장하지 못해도 앱은 계속 쓸 수 있다.
  }
}
