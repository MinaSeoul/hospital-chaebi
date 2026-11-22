import Constants from 'expo-constants';
import { Platform } from 'react-native';
import type { OCRLine } from './types';
export type NativeOcrAvailability = {
    available: true;
} | {
    available: false;
    reason: 'web' | 'expo-go';
};
export class LocalOcrError extends Error {
    constructor(public readonly code: 'module' | 'image' | 'language' | 'recognition') {
        super(code);
        this.name = 'LocalOcrError';
    }
}
export function getNativeOcrAvailability(): NativeOcrAvailability {
    if (Platform.OS === 'web')
        return { available: false, reason: 'web' };
    if (Constants.appOwnership === 'expo')
        return { available: false, reason: 'expo-go' };
    return { available: true };
}
export async function recognizeKoreanText(imageUri: string, width: number, height: number): Promise<OCRLine[]> {
    const availability = getNativeOcrAvailability();
    if (!availability.available) {
        throw new Error(availability.reason === 'expo-go'
            ? 'Expo Go에는 기기 내 OCR 모듈이 포함되어 있지 않아요.'
            : '기기 내 OCR은 iOS·Android 개발 빌드에서 사용할 수 있어요.');
    }
    try {
        const { getSupportedLanguages, recognize } = require('react-native-nitro-ocr') as typeof import('react-native-nitro-ocr');
        const supported = await getSupportedLanguages();
        const korean = ['ko-KR', 'ko'].find((language) => supported.includes(language));
        const english = ['en-US', 'en-GB', 'en'].find((language) => supported.includes(language));
        const languages = [korean, english].filter((language): language is string => Boolean(language));
        const result = await recognize(imageUri, {
            languages,
            scriptHints: ['korean', 'latin'],
            recognitionLevel: 'accurate',
            languageCorrection: true,
        });
        const toFrame = (box: {
            x: number;
            y: number;
            width: number;
            height: number;
        }) => ({
            x: box.x * width,
            y: box.y * height,
            w: box.width * width,
            h: box.height * height,
        });
        return result.blocks.flatMap((block) => block.lines.map((line) => ({
            text: line.text,
            frame: toFrame(line.boundingBox),
            elements: line.elements.map((element) => ({ text: element.text, frame: toFrame(element.boundingBox) })),
        })));
    }
    catch (error) {
        const message = error instanceof Error ? error.message : String(error);
        if (message.includes('UNSUPPORTED_LANGUAGE'))
            throw new LocalOcrError('language');
        if (message.includes('IMAGE_LOAD_FAILED') || message.includes('INVALID_SOURCE'))
            throw new LocalOcrError('image');
        if (message.includes('NitroOcr') || message.includes('HybridObject'))
            throw new LocalOcrError('module');
        throw new LocalOcrError('recognition');
    }
}
