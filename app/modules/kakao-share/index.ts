import { requireOptionalNativeModule } from 'expo-modules-core';

export function getKakaoShareModule() {
  return requireOptionalNativeModule<{
    openChatPicker(appKey: string, text: string, introductionUrl: string): Promise<'opened' | 'unavailable' | 'failed'>;
    copyMessage(text: string): Promise<void>;
  }>('LocalKakaoShare');
}
