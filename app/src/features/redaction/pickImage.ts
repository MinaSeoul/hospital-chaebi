import * as ImagePicker from 'expo-image-picker';
import { Platform } from 'react-native';
import { createPrivateWorkingCopy, deleteCapturedPickerCopy, deleteWorkingCopy } from './fileCleanup';
import { cleanupFiles } from './workFiles';
import type { LocalImage } from './types';

export async function pickDocumentImage(): Promise<LocalImage | null> {
  const picked = await ImagePicker.launchImageLibraryAsync({
    mediaTypes: ['images'], allowsMultipleSelection: false, quality: 1, exif: false,
  });
  if (picked.canceled) return null;
  const asset = picked.assets[0];
  let image: LocalImage | null = null;
  try {
    image = await createPrivateWorkingCopy({ uri: asset.uri, width: asset.width, height: asset.height });
    if (Platform.OS !== 'web') await deleteCapturedPickerCopy(asset.uri);
    return image;
  } catch (error) {
    const failures = await cleanupFiles([image?.uri], deleteWorkingCopy)
      + (Platform.OS !== 'web' ? await cleanupFiles([asset.uri], deleteCapturedPickerCopy) : 0);
    if (failures) throw new Error('사진을 준비하지 못했고 일부 임시 사진도 삭제하지 못했어요.');
    throw error;
  }
}
