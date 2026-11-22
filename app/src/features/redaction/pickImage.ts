import * as ImagePicker from 'expo-image-picker';
import { Alert, Platform } from 'react-native';
import { createPrivateWorkingCopy, deleteCapturedPickerCopy } from './fileCleanup';
import type { LocalImage } from './types';
export async function pickDocumentImage(from: 'camera' | 'library'): Promise<LocalImage | null> {
    if (from === 'camera') {
        const permission = await ImagePicker.requestCameraPermissionsAsync();
        if (!permission.granted) {
            Alert.alert('카메라 권한이 필요해요', '안내문을 찍으려면 설정에서 카메라 접근을 허용해 주세요.');
            return null;
        }
    }
    else {
        const permission = await ImagePicker.requestMediaLibraryPermissionsAsync();
        if (!permission.granted && Platform.OS !== 'web') {
            Alert.alert('사진 권한이 필요해요', '안내문을 고르려면 설정에서 사진 접근을 허용해 주세요.');
            return null;
        }
    }
    const picked = from === 'camera'
        ? await ImagePicker.launchCameraAsync({
            mediaTypes: ['images'],
            cameraType: ImagePicker.CameraType.back,
            quality: 1,
            exif: false,
        })
        : await ImagePicker.launchImageLibraryAsync({
            mediaTypes: ['images'],
            allowsMultipleSelection: false,
            quality: 1,
            exif: false,
        });
    if (picked.canceled)
        return null;
    const asset = picked.assets[0];
    try {
        return await createPrivateWorkingCopy({ uri: asset.uri, width: asset.width, height: asset.height });
    }
    catch {
        Alert.alert('사진을 열지 못했어요', '다시 찍거나 다른 사진을 골라 주세요.');
        return null;
    }
    finally {
        if (from === 'camera')
            await deleteCapturedPickerCopy(asset.uri);
    }
}
