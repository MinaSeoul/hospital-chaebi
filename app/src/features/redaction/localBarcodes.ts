import Constants from 'expo-constants';
import { Platform } from 'react-native';
import { getDocumentBarcodesModule } from '../../../modules/document-barcodes';
import { createBarcodeReader, LocalBarcodeError } from './barcodeReader';

export const detectBarcodeMasks = createBarcodeReader(() => {
  if (Platform.OS === 'web' || Constants.appOwnership === 'expo') throw new LocalBarcodeError('module');
  const module = getDocumentBarcodesModule();
  if (!module) throw new LocalBarcodeError('module');
  return module;
});
