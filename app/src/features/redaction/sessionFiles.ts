import { deleteWorkingCopy, sweepWorkDirectory } from './fileCleanup';
import { clearImageSession, clearPreviews, getImageSession, removePage, setPendingImage } from './sessionStore';
import { cleanupFiles } from './workFiles';

export async function discardPendingImage() {
  const pending = getImageSession().pending;
  setPendingImage(null);
  return cleanupFiles([pending?.image.uri], deleteWorkingCopy);
}
export async function discardPreviews() {
  return cleanupFiles(clearPreviews(), deleteWorkingCopy);
}
export async function discardPage(id: string) {
  const page = removePage(id);
  return cleanupFiles([page?.source.uri, page?.previewUri], deleteWorkingCopy);
}
export async function discardImageSession() {
  const { pending, pages } = getImageSession();
  clearImageSession();
  return cleanupFiles([pending?.image.uri, ...pages.flatMap(page => [page.source.uri, page.previewUri])], deleteWorkingCopy);
}
export async function sweepInactiveFiles() {
  const { pending, pages } = getImageSession();
  const active = [pending?.image.uri, ...pages.flatMap(page => [page.source.uri, page.previewUri])]
    .filter((uri): uri is string => !!uri);
  await sweepWorkDirectory(active);
}
