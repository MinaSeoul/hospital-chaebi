import { deleteTemporaryRedactedImage, deleteWorkingCopy } from './fileCleanup';
import { clearImageSession, getImageSession, setPagePreview, setPendingImage } from './imageSession';
export async function discardPendingImage() {
    const { pending } = getImageSession();
    if (!pending)
        return;
    setPendingImage(null);
    await deleteWorkingCopy(pending.image.uri);
}
export async function discardPreviews() {
    for (const page of getImageSession().pages) {
        if (!page.previewUri)
            continue;
        setPagePreview(page.id, null);
        await deleteTemporaryRedactedImage(page.previewUri);
    }
}
export async function discardImageSession() {
    const { pending, pages } = getImageSession();
    clearImageSession();
    await deleteWorkingCopy(pending?.image.uri);
    for (const page of pages) {
        await deleteWorkingCopy(page.source.uri);
        await deleteTemporaryRedactedImage(page.previewUri);
    }
}
