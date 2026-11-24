import { requireOptionalNativeModule } from 'expo-modules-core';

export function getDocumentBarcodesModule() {
  return requireOptionalNativeModule<{ detect(uri: string): Promise<unknown> }>('LocalDocumentBarcodes');
}
