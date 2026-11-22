import * as FileSystem from 'expo-file-system/legacy';
import * as ImageManipulator from 'expo-image-manipulator';
import { Platform } from 'react-native';
import type { LocalImage } from './types';
const WORK_DIRECTORY = FileSystem.cacheDirectory
    ? `${FileSystem.cacheDirectory}redaction-work/`
    : null;
async function ensureWorkDirectory() {
    if (!WORK_DIRECTORY)
        return;
    await FileSystem.makeDirectoryAsync(WORK_DIRECTORY, { intermediates: true });
}
export async function createPrivateWorkingCopy(image: LocalImage): Promise<LocalImage> {
    if (Platform.OS === 'web')
        return image;
    await ensureWorkDirectory();
    if (!WORK_DIRECTORY)
        throw new Error('앱 임시 저장소를 사용할 수 없어요.');
    const rendered = await ImageManipulator.manipulateAsync(image.uri, [], {
        compress: 0.96,
        format: ImageManipulator.SaveFormat.JPEG,
    });
    const target = `${WORK_DIRECTORY}source-${Date.now()}.jpg`;
    await FileSystem.copyAsync({ from: rendered.uri, to: target });
    await FileSystem.deleteAsync(rendered.uri, { idempotent: true });
    return { uri: target, width: rendered.width, height: rendered.height };
}
export async function deleteWorkingCopy(uri?: string | null) {
    if (WORK_DIRECTORY && uri?.startsWith(WORK_DIRECTORY)) {
        await FileSystem.deleteAsync(uri, { idempotent: true });
    }
}
export async function deleteTemporaryRedactedImage(uri?: string | null) {
    const inCache = uri?.startsWith(FileSystem.cacheDirectory ?? 'file:///__never__/');
    const inViewShotTmp = uri?.startsWith('file://') && uri.includes('/tmp/ReactNative/');
    if (uri && (inCache || inViewShotTmp)) {
        await FileSystem.deleteAsync(uri, { idempotent: true });
    }
}
export async function deleteCapturedPickerCopy(uri?: string | null) {
    if (uri?.startsWith(FileSystem.cacheDirectory ?? 'file:///__never__/')) {
        await FileSystem.deleteAsync(uri, { idempotent: true });
    }
}
export async function sweepWorkDirectory() {
    if (WORK_DIRECTORY)
        await FileSystem.deleteAsync(WORK_DIRECTORY, { idempotent: true });
}
