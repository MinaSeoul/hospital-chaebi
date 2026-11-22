import Constants from 'expo-constants';
import { Platform } from 'react-native';
import { createOcrReader, LocalOcrError, type OcrEngine } from './ocrReader';
export { LocalOcrError } from './ocrReader';

export function getNativeOcrAvailability() {
  if (Platform.OS === 'web') return { available: false, reason: 'web' } as const;
  if (Constants.appOwnership === 'expo') return { available: false, reason: 'expo-go' } as const;
  return { available: true } as const;
}

const recognize = createOcrReader(() => {
  if (!getNativeOcrAvailability().available) throw new LocalOcrError('module');
  return require('react-native-nitro-ocr') as OcrEngine;
});

export const recognizeKoreanText = recognize;
