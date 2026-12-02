import { DocumentImageError } from '../../api/documentImages';
import { isExpired, type GuidePhotoEntry } from '../archive/guidePhotoRules';
import type { EvidenceImageRef } from './evidenceImage';
import type { EvidenceView } from './viewModel';

/** 업로드 때 기록한 문서·장 번호가 일치하는 기기 사진만 사용한다. */
export function localEvidencePhoto(image: EvidenceImageRef | null, entry?: GuidePhotoEntry, now = Date.now()): string | null {
  if (!image || !entry || !Number.isFinite(entry.savedAt) || isExpired(entry, now)) return null;
  const docs = entry.documents?.filter(doc => doc.id === image.sourceDocumentId) ?? [];
  if (docs.length !== 1) return null;
  const index = docs[0].pages[image.sourcePage - 1];
  if (!Number.isInteger(index) || index < 0 || index >= entry.files.length) return null;
  const uri = entry.files[index];
  return uri?.startsWith('file://') ? uri : null;
}

export function evidencePhotoGroups(evidence: readonly EvidenceView[]): EvidenceView[][] {
  const groups = new Map<string, EvidenceView[]>();
  const seen = new Set<string>();
  for (const item of evidence) {
    if (seen.has(item.id)) continue;
    seen.add(item.id);
    const key = item.image?.maskedImageId ?? `unknown:${item.id}`;
    const group = groups.get(key) ?? [];
    group.push(item);
    groups.set(key, group);
  }
  return [...groups.values()];
}

export async function loadEvidencePhoto(
  image: EvidenceImageRef | null,
  localUri: string | null,
  dependencies: {
    exists: (uri: string) => Promise<boolean>;
    remote: (documentId: string, page: number, signal: AbortSignal) => Promise<string>;
  },
  signal: AbortSignal,
): Promise<{ uri: string; source: 'local' | 'server' }> {
  const checkCancelled = () => { if (signal.aborted) throw new DocumentImageError('cancelled'); };
  checkCancelled();
  if (localUri) {
    let exists = false;
    try { exists = await dependencies.exists(localUri); } catch {}
    checkCancelled();
    if (exists) return { uri: localUri, source: 'local' };
  }
  if (!image) throw new DocumentImageError('missing');
  const uri = await dependencies.remote(image.sourceDocumentId, image.sourcePage, signal);
  checkCancelled();
  return { uri, source: 'server' };
}
