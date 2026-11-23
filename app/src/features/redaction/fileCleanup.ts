import * as FileSystem from 'expo-file-system/legacy';
import * as ImageManipulator from 'expo-image-manipulator';
import { Platform } from 'react-native';
import type { LocalImage } from './types';
import { cleanupFiles, isExpiredWorkFile, isOwnedWorkFile, newWorkFileName } from './workFiles';

const WORK_DIRECTORY = FileSystem.cacheDirectory ? `${FileSystem.cacheDirectory}redaction-work/` : null;
async function ensureWorkDirectory() {
  if (!WORK_DIRECTORY) throw new Error('앱 임시 저장소를 사용할 수 없어요.');
  await FileSystem.makeDirectoryAsync(WORK_DIRECTORY, { intermediates: true });
  return WORK_DIRECTORY;
}

export async function createScannedWorkingCopy(uri: string): Promise<LocalImage> {
  if (!uri.startsWith('file://')) throw new Error('기기에 저장한 사진만 처리할 수 있어요.');
  const root = await ensureWorkDirectory();
  const rendered = await ImageManipulator.manipulateAsync(uri, [], { compress: 0.96, format: ImageManipulator.SaveFormat.JPEG });
  const target = `${root}${newWorkFileName('source')}`;
  try {
    await FileSystem.copyAsync({ from: rendered.uri, to: target });
    if (rendered.uri !== uri) await deleteCapturedPickerCopy(rendered.uri);
    return { uri: target, width: rendered.width, height: rendered.height };
  } catch (error) {
    const remaining = await cleanupFiles([target, rendered.uri !== uri ? rendered.uri : null], deleteCapturedPickerCopy);
    if (remaining) throw new Error('사진을 준비하지 못했고 일부 임시 사진도 삭제하지 못했어요.');
    throw error;
  }
}

export async function createPrivateWorkingCopy(image: LocalImage): Promise<LocalImage> {
  return Platform.OS === 'web' ? image : createScannedWorkingCopy(image.uri);
}

export async function saveRedactedPreview(uri: string): Promise<string> {
  const root = await ensureWorkDirectory();
  const target = `${root}${newWorkFileName('redacted')}`;
  try {
    await FileSystem.copyAsync({ from: uri, to: target });
    return target;
  } catch (error) {
    await FileSystem.deleteAsync(target, { idempotent: true });
    throw error;
  }
}

export async function deleteWorkingCopy(uri?: string | null) {
  if (uri && WORK_DIRECTORY && isOwnedWorkFile(uri, WORK_DIRECTORY)) {
    await FileSystem.deleteAsync(uri, { idempotent: true });
  }
}
export const deleteTemporaryRedactedImage = deleteWorkingCopy;

export async function deleteCapturedPickerCopy(uri?: string | null) {
  if (uri?.startsWith(FileSystem.cacheDirectory ?? 'file:///__never__/')) {
    await FileSystem.deleteAsync(uri, { idempotent: true });
  }
}

export async function sweepWorkDirectory(activeUris: string[] = []) {
  if (!WORK_DIRECTORY) return;
  await ensureWorkDirectory();
  const active = new Set(activeUris);
  for (const name of await FileSystem.readDirectoryAsync(WORK_DIRECTORY)) {
    const uri = `${WORK_DIRECTORY}${name}`;
    if (active.has(uri) || !isOwnedWorkFile(uri, WORK_DIRECTORY)) continue;
    const info = await FileSystem.getInfoAsync(uri);
    if (info.exists && !info.isDirectory && isExpiredWorkFile(name, info.modificationTime * 1000)) {
      await deleteWorkingCopy(uri);
    }
  }
}
