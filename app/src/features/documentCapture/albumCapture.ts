import { Platform } from 'react-native';
import { getDocumentScannerModule } from '../../../modules/document-scanner';
import { deleteWorkingCopy } from '../redaction/fileCleanup';
import { createAlbumProcessor } from './albumWorkflow';

export const albumCapture = createAlbumProcessor({
  engine() {
    const module = getDocumentScannerModule();
    if (Platform.OS === 'web' || !module?.detectDocument || !module.rectifyDocument) {
      throw new Error('사진 보정 기능을 포함한 개발 앱이 필요해요.');
    }
    return {
      detectDocument: uri => module.detectDocument!(uri),
      rectifyDocument: (uri, corners) => module.rectifyDocument!(uri, corners),
      rotateDocument: module.rotateDocument ? uri => module.rotateDocument!(uri) : undefined,
    };
  },
  remove: deleteWorkingCopy,
});
